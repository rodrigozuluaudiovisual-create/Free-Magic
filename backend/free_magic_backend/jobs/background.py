"""Remoção de fundo — BiRefNet (MIT), executado no subprocesso da tarefa.

- Segmenta o objeto principal em 1024×1024 e aplica a máscara (suave, com bordas finas) na resolução original.
- Saídas: fundo transparente (PNG/WebP), cor sólida, ou só a máscara em tons de cinza.
- GPU NVIDIA (FP16) ou processador. Totalmente offline: o código do modelo (`birefnet.py`) e os pesos vêm da
  pasta já verificada por SHA-256 numa revisão fixa do repositório oficial; nada é baixado aqui.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, field_validator

if TYPE_CHECKING:
    from .tasks import TaskContext

SIZE = 1024  # resolução de treino do BiRefNet


class RemoveBgParams(BaseModel):
    model: str
    output: Literal["transparent", "color", "mask"] = "transparent"
    color: str = Field(default="#ffffff", description="cor do fundo quando output='color'")
    format: Literal["png", "webp", "jpeg"] = "png"
    quality: int = Field(default=95, ge=1, le=100)
    device: Literal["auto", "cuda", "cpu"] = "auto"
    model_path: str | None = None
    max_pixels: int = 400_000_000

    @field_validator("color")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("cor deve estar no formato #rrggbb")
        return v.lower()

    def model_post_init(self, _ctx: Any) -> None:
        if self.output == "transparent" and self.format == "jpeg":
            raise ValueError("JPEG não tem transparência: use PNG ou WebP")


def remove_background(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    p = RemoveBgParams(**params)
    if not p.model_path:
        raise RuntimeError("modelo não informado")
    import torch
    from PIL import Image, ImageOps

    from ..media import to_display_mode

    if p.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA indisponível neste computador")
    device = torch.device("cuda" if p.device != "cpu" and torch.cuda.is_available() else "cpu")
    half = device.type == "cuda"

    ctx.progress(0.02, "Lendo imagem")
    with Image.open(input_path) as src:
        src.load()
        icc = src.info.get("icc_profile")
        im = ImageOps.exif_transpose(src)
    rgb = to_display_mode(im).convert("RGB")
    w, h = rgb.size
    if w * h > p.max_pixels:
        raise RuntimeError(f"imagem de {w}×{h} px excede o limite de {p.max_pixels // 1_000_000} megapixels")

    ctx.progress(0.08, f"Carregando modelo em {'GPU' if half else 'CPU'}")
    alpha = segment(rgb, p.model_path, device, on_loaded=lambda: ctx.progress(0.5, "Segmentando"))

    ctx.progress(0.9, "Compondo")
    if p.output == "mask":
        out = alpha
    elif p.output == "transparent":
        out = rgb.copy()
        out.putalpha(alpha)
    else:
        out = Image.new("RGB", (w, h), p.color)
        out.paste(rgb, mask=alpha)

    ctx.progress(0.95, "Gravando arquivo")
    kwargs: dict[str, Any] = {"icc_profile": icc} if icc and p.output != "mask" else {}
    if p.format == "png":
        out.save(ctx.output_path, "PNG", compress_level=6, **kwargs)
    elif p.format == "webp":
        out.save(ctx.output_path, "WEBP", quality=p.quality, lossless=p.quality == 100, **kwargs)
    else:
        out.convert("RGB" if out.mode != "L" else "L").save(
            ctx.output_path, "JPEG", quality=p.quality, subsampling=0 if p.quality >= 90 else 2, **kwargs)
    ctx.progress(1.0, "Concluído")
    coverage = sum(i * n for i, n in enumerate(alpha.histogram())) / (255 * w * h)
    return {"width": w, "height": h, "device": device.type, "output": p.output, "coverage": round(coverage, 4)}


def segment(rgb: Any, model_path: str, device: Any, on_loaded: Any = None) -> Any:
    """Máscara (PIL "L", tamanho da imagem) do objeto principal, via BiRefNet. Também usada pelo relighting."""
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    # o código do modelo é copiado como módulo Python: mantém essa cópia junto aos modelos, não no perfil
    os.environ.setdefault("HF_MODULES_CACHE", str(Path(model_path).parent / "_hf_modules"))
    import torch
    from PIL import Image
    from transformers import AutoModelForImageSegmentation

    half = device.type == "cuda"
    w, h = rgb.size
    model = AutoModelForImageSegmentation.from_pretrained(model_path, trust_remote_code=True, local_files_only=True)
    model.to(device).eval()
    if half:
        model.half()
    if on_loaded:
        on_loaded()
    x = torch.from_numpy(_normalized(rgb.resize((SIZE, SIZE), Image.Resampling.BILINEAR))).to(device)
    with torch.inference_mode():
        pred = model(x.half() if half else x)[-1].sigmoid()
    mask = torch.nn.functional.interpolate(pred.float(), size=(h, w), mode="bilinear", align_corners=False)
    alpha = Image.fromarray(mask[0, 0].clamp(0, 1).mul(255).round().byte().cpu().numpy(), "L")
    del model, x, pred, mask
    if half:
        torch.cuda.empty_cache()
    return alpha


def _normalized(im: Any) -> Any:
    """RGB → tensor NCHW float32 normalizado (média/desvio do ImageNet), como no treino do BiRefNet."""
    import numpy as np

    a = np.asarray(im, dtype=np.float32) / 255.0
    a = (a - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    return np.ascontiguousarray(a.transpose(2, 0, 1)[None])
