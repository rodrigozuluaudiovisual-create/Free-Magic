"""Validação e conversão de imagens (Pillow)."""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

# Assinaturas (magic bytes). O formato é decidido pelo conteúdo, nunca pela extensão.
SIGNATURES: list[tuple[str, bytes, int]] = [
    ("PNG", b"\x89PNG\r\n\x1a\n", 0),
    ("JPEG", b"\xff\xd8\xff", 0),
    ("TIFF", b"II*\x00", 0),
    ("TIFF", b"MM\x00*", 0),
    ("BMP", b"BM", 0),
    ("GIF", b"GIF8", 0),
]

EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp", "TIFF": "tif", "BMP": "bmp", "GIF": "gif"}
# Formatos que o WebView exibe nativamente. Os demais (TIFF) recebem uma pré-visualização PNG.
BROWSER_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF"}


class InvalidImage(ValueError):
    pass


def sniff_format(head: bytes) -> str | None:
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "WEBP"
    for fmt, sig, offset in SIGNATURES:
        if head[offset : offset + len(sig)] == sig:
            return fmt
    return None


@dataclass(frozen=True)
class ImageInfo:
    format: str
    width: int
    height: int


def inspect_image(path: Path, max_pixels: int) -> ImageInfo:
    """Valida a imagem por completo (assinatura, estrutura e limite de pixels)."""
    with path.open("rb") as f:
        sniffed = sniff_format(f.read(16))
    if sniffed is None:
        raise InvalidImage("formato não suportado (aceitos: PNG, JPEG, WEBP, TIFF, BMP, GIF)")

    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as im:
                im.verify()
            with Image.open(path) as im:  # verify() invalida o objeto; reabre para ler dimensões
                fmt = (im.format or sniffed).upper()
                width, height = im.size
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise InvalidImage(f"imagem excede o limite de {max_pixels // 1_000_000} megapixels") from e
    except InvalidImage:
        raise
    except Exception as e:  # Pillow levanta vários tipos para arquivos corrompidos
        raise InvalidImage(f"arquivo de imagem inválido ou corrompido: {e}") from e

    if fmt == "MPO":  # JPEG multiimagem de câmeras
        fmt = "JPEG"
    if fmt not in EXTENSIONS:
        raise InvalidImage(f"formato {fmt} não suportado")
    return ImageInfo(fmt, width, height)


def to_display_mode(im: Image.Image) -> Image.Image:
    """Converte modos exóticos (16 bits, CMYK, paleta) para RGB/RGBA exibíveis."""
    if im.mode in ("I;16", "I;16B", "I;16L", "I"):
        im = im.point(lambda v: v * (1 / 256)).convert("L")
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        return im.convert("RGBA")
    if im.mode != "RGB":
        return im.convert("RGB")
    return im


def flatten_alpha(im: Image.Image, background=(255, 255, 255)) -> Image.Image:
    if im.mode == "RGBA":
        bg = Image.new("RGB", im.size, background)
        bg.paste(im, mask=im.getchannel("A"))
        return bg
    return im.convert("RGB")


def make_thumbnail(src: Path, dst: Path, size: int = 320) -> None:
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
        im = flatten_alpha(to_display_mode(im), (18, 18, 22))
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".part")
        im.save(tmp, "JPEG", quality=85)
        tmp.replace(dst)


def make_preview(src: Path, dst: Path) -> None:
    """PNG em resolução total para formatos que o WebView não exibe (ex.: TIFF)."""
    with Image.open(src) as im:
        im = to_display_mode(im)
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".part")
        im.save(tmp, "PNG", compress_level=1)
        tmp.replace(dst)
