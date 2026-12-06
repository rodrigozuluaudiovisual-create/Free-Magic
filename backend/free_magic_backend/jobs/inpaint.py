"""Inpainting e outpainting — SDXL Inpainting 0.1 via Diffusers, executado no subprocesso da tarefa.

- **Inpainting**: a área pintada na máscara é regenerada segundo o prompt (apagar objetos, substituir elementos).
- **Outpainting**: a tela é expandida nas bordas escolhidas e só a área nova é gerada.
- A geração roda em ~1 megapixel (resolução nativa do SDXL); o resultado é reamostrado e **composto só dentro
  da máscara** (com borda suavizada), então os pixels fora dela permanecem exatamente os originais.
- Somente GPU NVIDIA (FP16). A UNet de inpainting usa os codificadores de texto, tokenizadores e o VAE do
  SDXL base já instalado. Totalmente offline.
"""

from __future__ import annotations

import base64
import binascii
import io
import math
import os
import secrets
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, model_validator

if TYPE_CHECKING:
    from PIL import Image as PILImage

    from .tasks import TaskContext

GIB = 1024**3
WORK_PIXELS = 1024 * 1024
MAX_MASK_CHARS = 12_000_000  # ~9 MB de PNG em base64


class InpaintParams(BaseModel):
    model: str
    mode: Literal["inpaint", "outpaint"] = "inpaint"
    prompt: str = Field(default="", max_length=2000)
    negative_prompt: str = Field(default="", max_length=2000)
    #: inpaint: PNG da máscara (branco = regenerar) em base64, opcionalmente como data URL
    mask: str | None = Field(default=None, max_length=MAX_MASK_CHARS)
    expand_left: int = Field(default=0, ge=0, le=4096)
    expand_right: int = Field(default=0, ge=0, le=4096)
    expand_top: int = Field(default=0, ge=0, le=4096)
    expand_bottom: int = Field(default=0, ge=0, le=4096)
    #: expande e suaviza a borda da máscara (px na resolução original)
    grow: int = Field(default=12, ge=0, le=128)
    steps: int = Field(default=30, ge=1, le=100)
    guidance: float = Field(default=7.0, ge=0.0, le=20.0)
    strength: float = Field(default=0.99, ge=0.05, le=1.0)
    seed: int = Field(default=-1, ge=-1, le=2**32 - 1)
    format: Literal["png", "jpeg"] = "png"
    quality: int = Field(default=95, ge=1, le=100)
    model_path: str | None = None
    base_model_path: str | None = None
    max_pixels: int = 400_000_000

    @model_validator(mode="after")
    def _check(self) -> InpaintParams:
        if self.seed == -1:
            self.seed = secrets.randbelow(2**32)
        if self.mode == "inpaint" and not self.mask:
            raise ValueError("pinte a área a ser editada (máscara vazia)")
        if self.mode == "outpaint":
            if not (self.expand_left or self.expand_right or self.expand_top or self.expand_bottom):
                raise ValueError("escolha quanto expandir em pelo menos uma borda")
            self.mask = None  # a máscara do outpainting é a área nova
        return self


def decode_mask(data: str) -> PILImage.Image:
    """Decodifica e valida a máscara enviada pela interface (PNG/WebP em base64)."""
    from PIL import Image

    if data.startswith("data:"):
        head, _, data = data.partition(",")
        if ";base64" not in head:
            raise ValueError("máscara inválida")
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError("máscara inválida") from e
    if not raw.startswith((b"\x89PNG", b"RIFF")):
        raise ValueError("máscara deve ser PNG ou WebP")
    with Image.open(io.BytesIO(raw)) as im:
        if im.width * im.height > 100_000_000:
            raise ValueError("máscara grande demais")
        im.load()
        if im.mode in ("RGBA", "LA"):
            return im.getchannel("A")  # pintura sobre fundo transparente
        return im.convert("L")


def work_size(w: int, h: int) -> tuple[int, int]:
    """Dimensões ~1 MP com a mesma proporção, múltiplos de 8, entre 512 e 2048."""
    k = math.sqrt(WORK_PIXELS / (w * h))
    return tuple(min(2048, max(512, round(x * k / 8) * 8)) for x in (w, h))  # type: ignore[return-value]


def inpaint_image(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    import torch
    from diffusers import StableDiffusionXLInpaintPipeline, UNet2DConditionModel
    from PIL import Image, ImageFilter, ImageOps, PngImagePlugin

    from ..media import to_display_mode

    p = InpaintParams(**params)
    if not p.model_path or not p.base_model_path:
        raise RuntimeError("modelo não informado")
    if not torch.cuda.is_available():
        raise RuntimeError("inpainting requer uma GPU NVIDIA com CUDA")

    ctx.progress(0.01, "Lendo imagem")
    with Image.open(input_path) as src:
        src.load()
        icc = src.info.get("icc_profile")
        im = ImageOps.exif_transpose(src)
    rgb = to_display_mode(im).convert("RGB")
    w, h = rgb.size

    # --- tela e máscara na resolução final ---------------------------------
    if p.mode == "outpaint":
        cw, ch = w + p.expand_left + p.expand_right, h + p.expand_top + p.expand_bottom
        if cw * ch > p.max_pixels:
            raise RuntimeError(f"resultado de {cw}×{ch} px excede o limite de {p.max_pixels // 1_000_000} MP")
        # preenchimento inicial: a própria imagem esticada e desfocada (cores plausíveis para o modelo partir)
        canvas = rgb.resize((cw, ch), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(max(cw, ch) / 40))
        canvas.paste(rgb, (p.expand_left, p.expand_top))
        mask = Image.new("L", (cw, ch), 255)
        mask.paste(0, (p.expand_left, p.expand_top, p.expand_left + w, p.expand_top + h))
    else:
        if w * h > p.max_pixels:
            raise RuntimeError(f"imagem de {w}×{h} px excede o limite de {p.max_pixels // 1_000_000} MP")
        canvas, (cw, ch) = rgb, (w, h)
        mask = decode_mask(p.mask or "").resize((w, h), Image.Resampling.BILINEAR).point(
            lambda v: 255 if v >= 128 else 0)
    if not mask.getbbox():
        raise RuntimeError("a máscara está vazia")

    # dilata (desfoque + limiar) e suaviza a borda para a costura ficar invisível. No outpainting a faixa
    # regenerada avança ~4% sobre a imagem original, para o modelo continuar luz e cores sem emenda visível.
    grow = max(p.grow, round(0.04 * max(cw, ch))) if p.mode == "outpaint" else p.grow
    radius = max(1, grow)
    hard = mask.filter(ImageFilter.GaussianBlur(radius / 2)).point(lambda v: 255 if v > 8 else 0) if grow else mask
    soft = hard.filter(ImageFilter.GaussianBlur(radius / 2)) if grow else hard

    ww, wh = work_size(cw, ch)
    work_img = canvas.resize((ww, wh), Image.Resampling.LANCZOS)
    work_mask = hard.resize((ww, wh), Image.Resampling.BILINEAR)

    ctx.progress(0.04, "Carregando modelo")
    unet = UNet2DConditionModel.from_pretrained(
        p.model_path, subfolder="unet", torch_dtype=torch.float16, variant="fp16", use_safetensors=True,
        local_files_only=True)
    pipe = StableDiffusionXLInpaintPipeline.from_pretrained(
        p.base_model_path, unet=unet, torch_dtype=torch.float16, variant="fp16", use_safetensors=True,
        local_files_only=True)
    pipe.set_progress_bar_config(disable=True)
    if torch.cuda.get_device_properties(0).total_memory < 12 * GIB:
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cuda")
    ctx.progress(0.1, "Modelo carregado")

    # 0.99 em vez de 1.0: com 1.0 o SDXL Inpainting 0.1 tende a lavar cores na área nova
    strength = 0.99 if p.mode == "outpaint" else p.strength
    total = max(1, int(p.steps * strength))

    def on_step(_pipe: Any, step: int, _t: Any, kw: dict[str, Any]) -> dict[str, Any]:
        ctx.progress(0.1 + 0.8 * min(step + 1, total) / total, f"Passo {min(step + 1, total)}/{total}")
        return kw

    with torch.inference_mode():
        out = pipe(
            prompt=p.prompt, negative_prompt=p.negative_prompt or None, image=work_img, mask_image=work_mask,
            width=ww, height=wh, strength=strength, num_inference_steps=p.steps, guidance_scale=p.guidance,
            generator=torch.Generator("cuda").manual_seed(p.seed), callback_on_step_end=on_step,
        ).images[0]
    del pipe, unet
    torch.cuda.empty_cache()

    ctx.progress(0.92, "Compondo na resolução original")
    result = Image.composite(out.resize((cw, ch), Image.Resampling.LANCZOS), canvas, soft)

    ctx.progress(0.96, "Gravando arquivo")
    if p.format == "png":
        info = PngImagePlugin.PngInfo()
        info.add_text("parameters", f"{p.prompt}\nNegative prompt: {p.negative_prompt}\nMode: {p.mode}, "
                                    f"Steps: {p.steps}, CFG: {p.guidance}, Seed: {p.seed}, Model: {p.model}")
        result.save(ctx.output_path, "PNG", pnginfo=info, compress_level=6, **({"icc_profile": icc} if icc else {}))
    else:
        result.save(ctx.output_path, "JPEG", quality=p.quality, subsampling=0 if p.quality >= 90 else 2,
                    **({"icc_profile": icc} if icc else {}))
    ctx.progress(1.0, "Concluído")
    return {"seed": p.seed, "width": cw, "height": ch, "mode": p.mode, "workSize": f"{ww}x{wh}"}
