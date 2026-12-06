"""Validação e inspeção de vídeos (PyAV — BSD, sobre as bibliotecas do FFmpeg incluídas na roda do PyPI).

O contêiner é identificado pelo conteúdo (assinatura), nunca pela extensão, e o arquivo é aberto pelo
FFmpeg para confirmar que há uma faixa de vídeo decodificável dentro dos limites de resolução e duração.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

VIDEO_EXTENSIONS = {"MP4": "mp4", "MOV": "mov", "MKV": "mkv", "WEBM": "webm", "AVI": "avi"}
#: contêineres que o WebView2 reproduz diretamente (com H.264/VP9/AV1)
BROWSER_VIDEO_FORMATS = {"MP4", "WEBM"}
MAX_VIDEO_SIDE = 7680
MAX_VIDEO_SECONDS = 30 * 60


class InvalidVideo(ValueError):
    pass


def sniff_video(head: bytes) -> str | None:
    """Assinatura do contêiner nos primeiros 16+ bytes (None se não for vídeo)."""
    if head[4:8] == b"ftyp":
        return "MOV" if head[8:10] == b"qt" else "MP4"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "WEBM" if b"webm" in head[:64] else "MKV"
    if head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return "AVI"
    return None


@dataclass(frozen=True)
class VideoInfo:
    format: str
    width: int
    height: int
    fps: float
    duration: float
    frames: int
    codec: str
    has_audio: bool

    def public(self) -> dict[str, object]:
        return {"format": self.format, "width": self.width, "height": self.height, "fps": round(self.fps, 3),
                "duration": round(self.duration, 3), "frames": self.frames, "codec": self.codec,
                "hasAudio": self.has_audio}


def inspect_video(path: Path) -> VideoInfo:
    with path.open("rb") as f:
        fmt = sniff_video(f.read(64))
    if fmt is None:
        raise InvalidVideo("formato de vídeo não suportado (aceitos: MP4, MOV, MKV, WEBM, AVI)")
    import av

    try:
        with av.open(str(path)) as c:
            if not c.streams.video:
                raise InvalidVideo("o arquivo não contém uma faixa de vídeo")
            s = c.streams.video[0]
            w, h = s.codec_context.width, s.codec_context.height
            rate = s.average_rate or s.guessed_rate or Fraction(30)
            fps = float(rate)
            if s.duration is not None and s.time_base:
                duration = float(s.duration * s.time_base)
            elif c.duration:
                duration = c.duration / 1_000_000
            else:
                duration = 0.0
            frames = s.frames or round(duration * fps)
            # decodifica o primeiro quadro: confirma que o codec é suportado e o arquivo não está corrompido
            next(c.decode(s), None)
            info = VideoInfo(fmt, w, h, fps, duration, frames, s.codec_context.name, bool(c.streams.audio))
    except InvalidVideo:
        raise
    except Exception as e:  # PyAV levanta vários tipos para arquivos corrompidos
        raise InvalidVideo(f"vídeo inválido ou corrompido: {e}") from e
    if not w or not h or max(w, h) > MAX_VIDEO_SIDE:
        raise InvalidVideo(f"resolução de vídeo não suportada ({w}×{h}; máximo {MAX_VIDEO_SIDE} px)")
    if not 1 <= fps <= 240:
        raise InvalidVideo(f"taxa de quadros não suportada ({fps:.2f} fps)")
    if duration > MAX_VIDEO_SECONDS:
        raise InvalidVideo(f"vídeo longo demais (máximo {MAX_VIDEO_SECONDS // 60} minutos)")
    return info


def video_thumbnail(src: Path, dst: Path, size: int = 320) -> None:
    import av
    from PIL import Image

    with av.open(str(src)) as c:
        frame = next(c.decode(c.streams.video[0]), None)
        if frame is None:
            raise InvalidVideo("vídeo sem quadros")
        im = frame.to_image()
    im.thumbnail((size, size), Image.Resampling.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(dst, "JPEG", quality=85)
