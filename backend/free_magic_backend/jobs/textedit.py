"""Edição por comandos de texto — InstructPix2Pix (MIT) via Diffusers, executado no subprocesso da tarefa.

O modelo recebe a imagem e uma instrução em inglês ("make it winter", "turn the car red") e devolve a imagem
editada. Trabalha na resolução escolhida (lado maior de 512 a 1024 px, mesma proporção); para mais resolução,
use o Upscaler no resultado. GPU NVIDIA (FP16). Totalmente offline.
"""

from __future__ import annotations

import os
import secrets
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, model_validator

if TYPE_CHECKING:
    from .tasks import TaskContext


class TextEditParams(BaseModel):
    model: str
    instruction: str = Field(min_length=1, max_length=2000)
    negative_prompt: str = Field(default="", max_length=2000)
    #: lado maior da imagem de trabalho
    resolution: Literal[512, 768, 1024] = 768
    steps: int = Field(default=20, ge=1, le=100)
    #: quanto seguir o texto
    guidance: float = Field(default=7.5, ge=1.0, le=20.0)
    #: quanto preservar a imagem original (maior = mais fiel)
    image_guidance: float = Field(default=1.5, ge=1.0, le=5.0)
    seed: int = Field(default=-1, ge=-1, le=2**32 - 1)
    format: Literal["png", "jpeg"] = "png"
    quality: int = Field(default=95, ge=1, le=100)
    model_path: str | None = None
    max_pixels: int = 400_000_000

    @model_validator(mode="after")
    def _seed(self) -> TextEditParams:
        if self.seed == -1:
            self.seed = secrets.randbelow(2**32)
        return self


def fit_long_side(w: int, h: int, side: int, multiple: int = 8) -> tuple[int, int]:
    k = side / max(w, h)
    return max(multiple, round(w * k / multiple) * multiple), max(multiple, round(h * k / multiple) * multiple)


def edit_by_text(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    import torch
    from diffusers import StableDiffusionInstructPix2PixPipeline
    from PIL import Image, ImageOps, PngImagePlugin

    from ..media import to_display_mode

    p = TextEditParams(**params)
    if not p.model_path:
        raise RuntimeError("modelo não informado")
    if not torch.cuda.is_available():
        raise RuntimeError("a edição por texto requer uma GPU NVIDIA com CUDA")

    ctx.progress(0.01, "Lendo imagem")
    with Image.open(input_path) as src:
        src.load()
        im = ImageOps.exif_transpose(src)
    rgb = to_display_mode(im).convert("RGB")
    ww, wh = fit_long_side(*rgb.size, p.resolution)
    work = rgb.resize((ww, wh), Image.Resampling.LANCZOS)

    ctx.progress(0.04, "Carregando modelo")
    pipe = StableDiffusionInstructPix2PixPipeline.from_pretrained(
        p.model_path, torch_dtype=torch.float16, variant="fp16", use_safetensors=True, local_files_only=True,
        safety_checker=None, feature_extractor=None, requires_safety_checker=False)
    pipe.set_progress_bar_config(disable=True)
    pipe.to("cuda")
    ctx.progress(0.12, "Modelo carregado")

    def on_step(_pipe: Any, step: int, _t: Any, kw: dict[str, Any]) -> dict[str, Any]:
        ctx.progress(0.12 + 0.8 * (step + 1) / p.steps, f"Passo {step + 1}/{p.steps}")
        return kw

    with torch.inference_mode():
        out = pipe(
            prompt=p.instruction, negative_prompt=p.negative_prompt or None, image=work,
            num_inference_steps=p.steps, guidance_scale=p.guidance, image_guidance_scale=p.image_guidance,
            generator=torch.Generator("cuda").manual_seed(p.seed), callback_on_step_end=on_step,
        ).images[0]
    del pipe
    torch.cuda.empty_cache()

    ctx.progress(0.95, "Gravando arquivo")
    if p.format == "png":
        info = PngImagePlugin.PngInfo()
        info.add_text("parameters", f"{p.instruction}\nNegative prompt: {p.negative_prompt}\nSteps: {p.steps}, "
                                    f"CFG: {p.guidance}, Image CFG: {p.image_guidance}, Seed: {p.seed}, "
                                    f"Model: {p.model}")
        out.save(ctx.output_path, "PNG", pnginfo=info, compress_level=6)
    else:
        out.save(ctx.output_path, "JPEG", quality=p.quality, subsampling=0 if p.quality >= 90 else 2)
    ctx.progress(1.0, "Concluído")
    return {"seed": p.seed, "width": out.width, "height": out.height}
