"""AI Image Generator — Stable Diffusion XL via Diffusers, executado no subprocesso da tarefa.

- Texto → imagem; ou imagem → imagem quando a tarefa tem um arquivo de entrada.
- Somente GPU NVIDIA (CUDA, FP16). Com menos de 12 GB de VRAM, partes do modelo ficam na RAM
  e sobem para a GPU sob demanda (`enable_model_cpu_offload`).
- Totalmente offline: carrega apenas a pasta do modelo já verificada por SHA-256.
- O prompt é só texto para o modelo; nunca é interpretado como comando.
- Seed aleatória é sorteada ao criar a tarefa e fica registrada (reprocessar repete o resultado).
"""

from __future__ import annotations

import os
import secrets
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, model_validator

if TYPE_CHECKING:
    from .tasks import TaskContext

GIB = 1024**3


class GenerateParams(BaseModel):
    model: str
    prompt: str = Field(min_length=1, max_length=2000)
    negative_prompt: str = Field(default="", max_length=2000)
    width: int = Field(default=1024, ge=512, le=2048, multiple_of=8)
    height: int = Field(default=1024, ge=512, le=2048, multiple_of=8)
    steps: int = Field(default=30, ge=1, le=100)
    guidance: float = Field(default=7.0, ge=0.0, le=20.0)
    seed: int = Field(default=-1, ge=-1, le=2**32 - 1)
    strength: float = Field(default=0.6, ge=0.05, le=1.0, description="img2img: quanto a imagem muda")
    format: Literal["png", "jpeg"] = "png"
    quality: int = Field(default=95, ge=1, le=100)
    model_path: str | None = None
    max_pixels: int = 400_000_000

    @model_validator(mode="after")
    def _resolve_seed(self) -> GenerateParams:
        if self.seed == -1:
            self.seed = secrets.randbelow(2**32)
        return self


def generate_image(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    import torch
    from diffusers import StableDiffusionXLImg2ImgPipeline, StableDiffusionXLPipeline
    from PIL import Image, ImageOps, PngImagePlugin

    p = GenerateParams(**params)
    if not p.model_path:
        raise RuntimeError("modelo não informado")
    if not torch.cuda.is_available():
        raise RuntimeError("o Generator requer uma GPU NVIDIA com CUDA")

    ctx.progress(0.01, "Carregando modelo")
    pipe = StableDiffusionXLPipeline.from_pretrained(
        p.model_path, torch_dtype=torch.float16, variant="fp16", use_safetensors=True, local_files_only=True)
    pipe.set_progress_bar_config(disable=True)
    vram = torch.cuda.get_device_properties(0).total_memory
    if vram < 12 * GIB:
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cuda")
    ctx.progress(0.08, "Modelo carregado")

    generator = torch.Generator("cuda").manual_seed(p.seed)
    common: dict[str, Any] = {
        "prompt": p.prompt, "negative_prompt": p.negative_prompt or None, "guidance_scale": p.guidance,
        "num_inference_steps": p.steps, "generator": generator,
    }

    if input_path:
        with Image.open(input_path) as src:
            src.load()
            init = ImageOps.exif_transpose(src).convert("RGB")
        init = init.resize((p.width, p.height), Image.Resampling.LANCZOS)
        total = max(1, int(p.steps * p.strength))
        pipe = StableDiffusionXLImg2ImgPipeline.from_pipe(pipe)
        common |= {"image": init, "strength": p.strength}
    else:
        total = p.steps
        common |= {"width": p.width, "height": p.height}

    def on_step(_pipe: Any, step: int, _t: Any, kw: dict[str, Any]) -> dict[str, Any]:
        ctx.progress(0.1 + 0.82 * min(step + 1, total) / total, f"Passo {min(step + 1, total)}/{total}")
        return kw

    with torch.inference_mode():
        image = pipe(**common, callback_on_step_end=on_step).images[0]

    ctx.progress(0.95, "Gravando arquivo")
    meta = (f"{p.prompt}\nNegative prompt: {p.negative_prompt}\nSteps: {p.steps}, CFG: {p.guidance}, "
            f"Seed: {p.seed}, Size: {p.width}x{p.height}, Model: {p.model}"
            + (f", Strength: {p.strength}" if input_path else ""))
    if p.format == "png":
        info = PngImagePlugin.PngInfo()
        info.add_text("parameters", meta)
        image.save(ctx.output_path, "PNG", pnginfo=info, compress_level=6)
    else:
        image.save(ctx.output_path, "JPEG", quality=p.quality, subsampling=0 if p.quality >= 90 else 2)
    del pipe
    torch.cuda.empty_cache()
    ctx.progress(1.0, "Concluído")
    return {"seed": p.seed, "width": image.width, "height": image.height, "img2img": bool(input_path)}
