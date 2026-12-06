"""Image Upscaler — executado no subprocesso da tarefa.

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


def upscale_image(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    import numpy as np
    import torch
    from PIL import Image, ImageOps
    from spandrel import ImageModelDescriptor, ModelLoader

    from ..media import to_display_mode

    p = UpscaleParams(**params)
    if not p.model_path:
        raise RuntimeError("modelo não informado")
    if p.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA indisponível neste computador")
    device = torch.device("cuda" if p.device != "cpu" and torch.cuda.is_available() else "cpu")

    ctx.progress(0.01, "Lendo imagem")
    with Image.open(input_path) as src:
        src.load()
        icc = src.info.get("icc_profile")
        im = ImageOps.exif_transpose(src)
    im = to_display_mode(im)
    alpha = im.getchannel("A") if im.mode == "RGBA" else None
    rgb = im.convert("RGB")
    w, h = rgb.size
    if w * h * p.scale * p.scale > p.max_pixels:
        raise RuntimeError(f"resultado de {w * p.scale}×{h * p.scale} px excede o limite de "
                           f"{p.max_pixels // 1_000_000} megapixels; use uma escala menor")

    ctx.progress(0.03, f"Carregando modelo em {'GPU' if device.type == 'cuda' else 'CPU'}")
    desc = ModelLoader(device=device).load_from_file(p.model_path)
    if not isinstance(desc, ImageModelDescriptor):
        raise RuntimeError("o arquivo não é um modelo de imagem compatível")
    desc.eval()
    half = device.type == "cuda" and desc.supports_half
    if half:
        desc.half()
    native = desc.scale
    passes = max(1, math.ceil(math.log(p.scale, native))) if native > 1 else 1
    tile = p.tile or (512 if device.type == "cuda" else 256)

    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    for i in range(passes):
        arr = _run_tiles(arr, desc, device, half, tile, native, ctx,
                         start=0.05 + 0.85 * i / passes, span=0.85 / passes, label=f"Passe {i + 1}/{passes}")

    ctx.progress(0.92, "Finalizando")
    out = Image.fromarray((np.clip(arr, 0, 1) * 255.0 + 0.5).astype(np.uint8), "RGB")
    target = (w * p.scale, h * p.scale)
    if out.size != target:
        out = out.resize(target, Image.Resampling.LANCZOS)
    if alpha is not None and p.format != "jpeg":
        out.putalpha(alpha.resize(target, Image.Resampling.LANCZOS))

    ctx.progress(0.95, "Gravando arquivo")
    kw: dict[str, Any] = {"icc_profile": icc} if icc else {}
    if p.format == "jpeg":
        out.save(ctx.output_path, "JPEG", quality=p.quality, subsampling=0 if p.quality >= 90 else 2, **kw)
    elif p.format == "png":
        out.save(ctx.output_path, "PNG", compress_level=6, **kw)
    else:
        out.save(ctx.output_path, "TIFF", compression="tiff_lzw", **kw)
    ctx.progress(1.0, "Concluído")
    return {"device": device.type, "scale": p.scale, "passes": passes, "width": target[0], "height": target[1]}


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
