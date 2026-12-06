"""Image Upscaler e Image Enhancer — executados no subprocesso da tarefa.

- Arquiteturas carregadas pelo spandrel (Real-ESRGAN/RRDBNet, SRVGGNet…), sem código arbitrário.
- Processamento em blocos (tiles) com sobreposição: o uso de VRAM é limitado e independe do tamanho da imagem.
- 8x (ou mais que a escala nativa) = passes encadeados do modelo; escalas menores que a nativa são reduzidas
  com Lanczos depois da inferência.
- Canal alfa é ampliado com Lanczos (os modelos trabalham em RGB).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from .tasks import TaskContext

OVERLAP = 16


class UpscaleParams(BaseModel):
    model: str
    scale: Literal[2, 4, 8] = 4
    format: Literal["png", "jpeg", "tiff"] = "png"
    quality: int = Field(default=95, ge=1, le=100)
    tile: int = Field(default=0, ge=0, le=2048, description="0 = automático")
    device: Literal["auto", "cuda", "cpu"] = "auto"
    # Preenchido pelo gerenciador da fila: caminho do peso já verificado
    model_path: str | None = None
    max_pixels: int = 400_000_000


class EnhanceParams(BaseModel):
    """Image Enhancer: o modelo reconstrói detalhes; o resultado volta à escala pedida (1x/2x) e é
    misturado com o original conforme a intensidade (0 = original, 1 = só o modelo)."""

    model: str
    scale: Literal[1, 2] = 1
    strength: float = Field(default=0.7, ge=0.0, le=1.0)
    format: Literal["png", "jpeg", "tiff"] = "png"
    quality: int = Field(default=95, ge=1, le=100)
    tile: int = Field(default=0, ge=0, le=2048)
    device: Literal["auto", "cuda", "cpu"] = "auto"
    model_path: str | None = None
    max_pixels: int = 400_000_000


def upscale_image(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    p = UpscaleParams(**params)
    out, alpha, icc, (w, h), info = _infer(input_path, p.model_path, p.device, p.tile, p.scale, p.max_pixels, ctx)
    _save(out, alpha, icc, p.format, p.quality, ctx)
    return {**info, "scale": p.scale, "width": w * p.scale, "height": h * p.scale}


def enhance_image(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    from PIL import Image

    p = EnhanceParams(**params)
    out, alpha, icc, (w, h), info = _infer(input_path, p.model_path, p.device, p.tile, p.scale, p.max_pixels, ctx,
                                           keep_original=True)
    original = info.pop("original")
    if p.strength < 1.0:
        ctx.progress(0.93, "Misturando com o original")
        base = original.resize(out.size, Image.Resampling.LANCZOS) if original.size != out.size else original
        out = Image.blend(base, out, p.strength)
    _save(out, alpha, icc, p.format, p.quality, ctx)
    return {**info, "scale": p.scale, "strength": p.strength, "width": w * p.scale, "height": h * p.scale}


def _infer(input_path, model_path, device_pref, tile, scale, max_pixels, ctx, *, keep_original=False):  # noqa: ANN001, ANN202
    """Carrega a imagem e o modelo, roda a inferência em blocos e devolve o RGB na escala `scale`."""
    import numpy as np
    import torch
    from PIL import Image, ImageOps
    from spandrel import ImageModelDescriptor, ModelLoader

    from ..media import to_display_mode

    if not model_path:
        raise RuntimeError("modelo não informado")
    if device_pref == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA indisponível neste computador")
    device = torch.device("cuda" if device_pref != "cpu" and torch.cuda.is_available() else "cpu")

    ctx.progress(0.01, "Lendo imagem")
    with Image.open(input_path) as src:
        src.load()
        icc = src.info.get("icc_profile")
        im = ImageOps.exif_transpose(src)
    im = to_display_mode(im)
    alpha = im.getchannel("A") if im.mode == "RGBA" else None
    rgb = im.convert("RGB")
    w, h = rgb.size
    if w * h * max(scale, 1) ** 2 > max_pixels:
        raise RuntimeError(f"resultado de {w * scale}×{h * scale} px excede o limite de "
                           f"{max_pixels // 1_000_000} megapixels; use uma escala menor")

    ctx.progress(0.03, f"Carregando modelo em {'GPU' if device.type == 'cuda' else 'CPU'}")
    desc = ModelLoader(device=device).load_from_file(model_path)
    if not isinstance(desc, ImageModelDescriptor):
        raise RuntimeError("o arquivo não é um modelo de imagem compatível")
    desc.eval()
    half = device.type == "cuda" and desc.supports_half
    if half:
        desc.half()
    native = desc.scale
    passes = max(1, math.ceil(math.log(scale, native))) if native > 1 and scale > 1 else 1
    tile = tile or (512 if device.type == "cuda" else 256)

    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    for i in range(passes):
        arr = _run_tiles(arr, desc, device, half, tile, native, ctx,
                         start=0.05 + 0.85 * i / passes, span=0.85 / passes, label=f"Passe {i + 1}/{passes}")

    ctx.progress(0.92, "Finalizando")
    out = Image.fromarray((np.clip(arr, 0, 1) * 255.0 + 0.5).astype(np.uint8), "RGB")
    del arr
    target = (w * scale, h * scale)
    if out.size != target:
        out = out.resize(target, Image.Resampling.LANCZOS)
    if alpha is not None:
        alpha = alpha.resize(target, Image.Resampling.LANCZOS)
    info: dict[str, Any] = {"device": device.type, "passes": passes}
    if keep_original:
        info["original"] = rgb
    return out, alpha, icc, (w, h), info


def _save(out, alpha, icc, fmt, quality, ctx) -> None:  # noqa: ANN001
    ctx.progress(0.95, "Gravando arquivo")
    if alpha is not None and fmt != "jpeg":
        out.putalpha(alpha)
    kw: dict[str, Any] = {"icc_profile": icc} if icc else {}
    if fmt == "jpeg":
        out.save(ctx.output_path, "JPEG", quality=quality, subsampling=0 if quality >= 90 else 2, **kw)
    elif fmt == "png":
        out.save(ctx.output_path, "PNG", compress_level=6, **kw)
    else:
        out.save(ctx.output_path, "TIFF", compression="tiff_lzw", **kw)
    ctx.progress(1.0, "Concluído")


def _run_tiles(arr, desc, device, half, tile, scale, ctx, *, start, span, label):  # noqa: ANN001
    import numpy as np
    import torch

    h, w, _ = arr.shape
    out = np.zeros((h * scale, w * scale, 3), dtype=np.float32)
    ys = list(range(0, h, tile))
    xs = list(range(0, w, tile))
    total = len(ys) * len(xs)
    n = 0
    with torch.inference_mode():
        for y in ys:
            for x in xs:
                y0, x0 = max(y - OVERLAP, 0), max(x - OVERLAP, 0)
                y1, x1 = min(y + tile + OVERLAP, h), min(x + tile + OVERLAP, w)
                t = torch.from_numpy(np.ascontiguousarray(arr[y0:y1, x0:x1].transpose(2, 0, 1)))[None].to(device)
                if half:
                    t = t.half()
                r = desc(t)[0].float().clamp_(0, 1).cpu().numpy().transpose(1, 2, 0)
                # recorta a sobreposição e cola só o centro do bloco
                cy, cx = (y - y0) * scale, (x - x0) * scale
                th, tw = (min(y + tile, h) - y) * scale, (min(x + tile, w) - x) * scale
                out[y * scale:y * scale + th, x * scale:x * scale + tw] = r[cy:cy + th, cx:cx + tw]
                n += 1
                ctx.progress(start + span * n / total, f"{label} · bloco {n}/{total}")
    if device.type == "cuda":
        torch.cuda.empty_cache()
    return out
