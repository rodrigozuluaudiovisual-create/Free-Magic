"""AI Image Generator — Stable Diffusion XL ou Qwen-Image 2512 via Diffusers, no subprocesso da tarefa.

- Texto → imagem; ou imagem → imagem quando a tarefa tem um arquivo de entrada.
- Somente GPU NVIDIA (CUDA). SDXL em FP16; com menos de 12 GB de VRAM, partes do modelo ficam na RAM
  e sobem para a GPU sob demanda (`enable_model_cpu_offload`).
- Qwen-Image: transformer GGUF Q5_K_M (BF16 no cálculo). Com 20 GB+ de VRAM o prompt é codificado primeiro
  (text encoder de ~16 GB na GPU, depois liberado) e só então o transformer sobe; com menos, offload para a RAM.
  `fast` usa o LoRA Lightning de 8 passos (sem CFG).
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
    #: Qwen-Image: LoRA Lightning (8 passos, sem CFG)
    fast: bool = False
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

    p = GenerateParams(**params)
    if not p.model_path:
        raise RuntimeError("modelo não informado")
    if not torch.cuda.is_available():
        raise RuntimeError("o Generator requer uma GPU NVIDIA com CUDA")

    if p.model.startswith("qwen-image"):
        return _generate_qwen(input_path, p, ctx)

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
        init = _load_init(input_path, p)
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

    del pipe
    torch.cuda.empty_cache()
    return _save(image, p, input_path, ctx)


def _load_init(input_path: str, p: GenerateParams) -> Any:
    from PIL import Image, ImageOps

    with Image.open(input_path) as src:
        src.load()
        init = ImageOps.exif_transpose(src).convert("RGB")
    return init.resize((p.width, p.height), Image.Resampling.LANCZOS)


def _save(image: Any, p: GenerateParams, input_path: str, ctx: TaskContext) -> dict[str, Any]:
    from PIL import PngImagePlugin

    ctx.progress(0.95, "Gravando arquivo")
    meta = (f"{p.prompt}\nNegative prompt: {p.negative_prompt}\nSteps: {p.steps}, CFG: {p.guidance}, "
            f"Seed: {p.seed}, Size: {p.width}x{p.height}, Model: {p.model}"
            + (", Mode: fast (Lightning 8 steps)" if p.fast else "")
            + (f", Strength: {p.strength}" if input_path else ""))
    if p.format == "png":
        info = PngImagePlugin.PngInfo()
        info.add_text("parameters", meta)
        image.save(ctx.output_path, "PNG", pnginfo=info, compress_level=6)
    else:
        image.save(ctx.output_path, "JPEG", quality=p.quality, subsampling=0 if p.quality >= 90 else 2)
    ctx.progress(1.0, "Concluído")
    return {"seed": p.seed, "width": image.width, "height": image.height, "img2img": bool(input_path)}


def _generate_qwen(input_path: str, p: GenerateParams, ctx: TaskContext) -> dict[str, Any]:
    import gc
    from pathlib import Path

    import torch
    from diffusers import (
        GGUFQuantizationConfig,
        QwenImageImg2ImgPipeline,
        QwenImagePipeline,
        QwenImageTransformer2DModel,
    )

    from ..engines.catalog import QWEN_GGUF, QWEN_LIGHTNING

    root = Path(p.model_path or "")
    dt = torch.bfloat16
    steps, cfg = (8, 1.0) if p.fast else (p.steps, p.guidance)
    big_gpu = torch.cuda.get_device_properties(0).total_memory >= 19 * GIB
    cls = QwenImageImg2ImgPipeline if input_path else QwenImagePipeline
    negative = p.negative_prompt or " "  # o Qwen-Image espera um negativo (mesmo vazio) quando há CFG

    embeds: dict[str, Any] = {}
    if big_gpu:
        ctx.progress(0.01, "Lendo o prompt")
        enc = QwenImagePipeline.from_pretrained(root, transformer=None, vae=None, torch_dtype=dt,
                                                local_files_only=True).to("cuda")
        with torch.inference_mode():
            embeds["prompt_embeds"], embeds["prompt_embeds_mask"] = enc.encode_prompt(p.prompt, device="cuda")
            if cfg > 1:
                embeds["negative_prompt_embeds"], embeds["negative_prompt_embeds_mask"] = enc.encode_prompt(
                    negative, device="cuda")
        del enc
        gc.collect()
        torch.cuda.empty_cache()

    ctx.progress(0.05, "Carregando modelo")
    transformer = QwenImageTransformer2DModel.from_single_file(
        str(root / QWEN_GGUF), quantization_config=GGUFQuantizationConfig(compute_dtype=dt), torch_dtype=dt,
        config=str(root), subfolder="transformer", local_files_only=True)
    extra: dict[str, Any] = {"text_encoder": None, "tokenizer": None} if big_gpu else {}
    pipe = cls.from_pretrained(root, transformer=transformer, torch_dtype=dt, local_files_only=True, **extra)
    pipe.set_progress_bar_config(disable=True)
    if p.fast:
        pipe.load_lora_weights(str(root), weight_name=QWEN_LIGHTNING)
    if big_gpu:
        pipe.to("cuda")
    else:
        pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    ctx.progress(0.1, "Modelo carregado")

    common: dict[str, Any] = {"true_cfg_scale": cfg, "num_inference_steps": steps,
                              "generator": torch.Generator("cuda").manual_seed(p.seed),
                              "width": p.width, "height": p.height}
    if big_gpu:
        common |= embeds
    else:
        common |= {"prompt": p.prompt, "negative_prompt": negative if cfg > 1 else None}
    total = steps
    if input_path:
        common |= {"image": _load_init(input_path, p), "strength": p.strength}
        total = max(1, int(steps * p.strength))

    def on_step(_pipe: Any, step: int, _t: Any, kw: dict[str, Any]) -> dict[str, Any]:
        ctx.progress(0.1 + 0.82 * min(step + 1, total) / total, f"Passo {min(step + 1, total)}/{total}")
        return kw

    with torch.inference_mode():
        image = pipe(**common, callback_on_step_end=on_step).images[0]
    del pipe, transformer
    gc.collect()
    torch.cuda.empty_cache()
    return _save(image, p, input_path, ctx)
