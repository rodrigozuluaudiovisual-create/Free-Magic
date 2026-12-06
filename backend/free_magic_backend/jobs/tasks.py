"""Registro de tipos de tarefa da fila.

Cada tarefa roda em um **subprocesso** (ver worker.py). A função recebe os parâmetros já validados e um
`ctx` para relatar progresso real. O arquivo de saída é escrito em `ctx.output_path` e o gerenciador
o registra na biblioteca ao final.

Novos motores de IA (Fases 5+) entram aqui como novos `TaskSpec`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class TaskContext(Protocol):
    output_path: Path

    def progress(self, fraction: float, message: str | None = None) -> None: ...


@dataclass(frozen=True)
class TaskSpec:
    label: str
    #: "modulo:funcao" — importado dentro do subprocesso
    entrypoint: str
    params_model: type[BaseModel]
    #: extensão do arquivo de saída a partir dos parâmetros
    output_ext: Callable[[BaseModel], str]
    #: Pausa exige que o motor suporte checkpoints; nenhuma tarefa atual suporta.
    pausable: bool = False
    model: Callable[[BaseModel], str | None] = lambda _p: None
    #: a tarefa usa um modelo do AI Engine Manager (verificado antes de entrar na fila)
    needs_model: bool = False
    #: sufixo do nome do arquivo de saída
    suffix: Callable[[BaseModel], str] = lambda _p: "export"


# --- Exportação / conversão de formato ---------------------------------------

class ExportParams(BaseModel):
    format: Literal["png", "jpeg", "tiff"]
    quality: int = Field(default=95, ge=1, le=100, description="Qualidade JPEG")


def export_image(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    from PIL import Image, ImageOps

    from ..media import flatten_alpha, to_display_mode

    p = ExportParams(**params)
    ctx.progress(0.05, "Lendo imagem")
    with Image.open(input_path) as src:
        src.load()
        icc = src.info.get("icc_profile")
        im = ImageOps.exif_transpose(src)
    ctx.progress(0.4, "Convertendo")
    if p.format == "jpeg":
        im = flatten_alpha(to_display_mode(im))
        save_kwargs: dict[str, Any] = {
            "quality": p.quality, "optimize": True, "subsampling": 0 if p.quality >= 90 else 2,
        }
    elif p.format == "png":
        im = to_display_mode(im) if im.mode not in ("RGB", "RGBA", "L", "LA", "I;16") else im
        save_kwargs = {"optimize": False, "compress_level": 6}
    else:  # tiff
        save_kwargs = {"compression": "tiff_lzw"}
    if icc:
        save_kwargs["icc_profile"] = icc  # preserva o perfil de cor
    ctx.progress(0.6, "Gravando arquivo")
    im.save(ctx.output_path, {"jpeg": "JPEG", "png": "PNG", "tiff": "TIFF"}[p.format], **save_kwargs)
    ctx.progress(1.0, "Concluído")
    return {"format": p.format.upper()}


from .upscale import UpscaleParams  # noqa: E402

TASKS: dict[str, TaskSpec] = {
    "upscale": TaskSpec(
        label="Upscale",
        entrypoint="free_magic_backend.jobs.upscale:upscale_image",
        params_model=UpscaleParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg", "tiff": "tif"}[p.format],  # type: ignore[attr-defined]
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        suffix=lambda p: f"upscale{p.scale}x",  # type: ignore[attr-defined]
    ),
    "export": TaskSpec(
        label="Exportação",
        entrypoint="free_magic_backend.jobs.tasks:export_image",
        params_model=ExportParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg", "tiff": "tif"}[p.format],  # type: ignore[attr-defined]
    ),
}
