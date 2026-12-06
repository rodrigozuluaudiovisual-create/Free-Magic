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
    #: False = a tarefa não parte de uma imagem (ex.: texto → imagem)
    needs_input: bool = True
    #: nome exibido na fila quando não há arquivo de entrada
    title: Callable[[BaseModel], str] = lambda _p: "tarefa"
    #: só roda em GPU NVIDIA (CPU seria impraticável)
    needs_cuda: bool = False
    #: tipo do arquivo gerado (define a pasta na biblioteca)
    output_kind: Literal["image", "video"] = "image"
    #: tipo exigido do arquivo de entrada
    input_kind: Literal["image", "video"] = "image"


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


from .background import RemoveBgParams  # noqa: E402
from .generate import GenerateParams  # noqa: E402
from .inpaint import InpaintParams  # noqa: E402
from .relight import RelightParams  # noqa: E402
from .textedit import TextEditParams  # noqa: E402
from .upscale import EnhanceParams, UpscaleParams  # noqa: E402
from .video_tasks import VideoGenerateParams, VideoInterpolateParams, VideoUpscaleParams  # noqa: E402

TASKS: dict[str, TaskSpec] = {
    "generate": TaskSpec(
        label="Geração",
        entrypoint="free_magic_backend.jobs.generate:generate_image",
        params_model=GenerateParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg"}[p.format],  # type: ignore[attr-defined]
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        needs_input=False,
        needs_cuda=True,
        title=lambda p: "Geração · " + p.prompt[:60],  # type: ignore[attr-defined]
        suffix=lambda p: f"seed{p.seed}",  # type: ignore[attr-defined]
    ),
    "enhance": TaskSpec(
        label="Enhance",
        entrypoint="free_magic_backend.jobs.upscale:enhance_image",
        params_model=EnhanceParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg", "tiff": "tif"}[p.format],  # type: ignore[attr-defined]
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        suffix=lambda p: f"enhance{round(p.strength * 100)}",  # type: ignore[attr-defined]
    ),
    "upscale": TaskSpec(
        label="Upscale",
        entrypoint="free_magic_backend.jobs.upscale:upscale_image",
        params_model=UpscaleParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg", "tiff": "tif"}[p.format],  # type: ignore[attr-defined]
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        suffix=lambda p: f"upscale{p.scale}x",  # type: ignore[attr-defined]
    ),
    "inpaint": TaskSpec(
        label="Inpainting",
        entrypoint="free_magic_backend.jobs.inpaint:inpaint_image",
        params_model=InpaintParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg"}[p.format],  # type: ignore[attr-defined]
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        needs_cuda=True,
        suffix=lambda p: f"{p.mode}-seed{p.seed}",  # type: ignore[attr-defined]
    ),
    "text_edit": TaskSpec(
        label="Edição por texto",
        entrypoint="free_magic_backend.jobs.textedit:edit_by_text",
        params_model=TextEditParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg"}[p.format],  # type: ignore[attr-defined]
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        needs_cuda=True,
        suffix=lambda p: f"texto-seed{p.seed}",  # type: ignore[attr-defined]
    ),
    "relight": TaskSpec(
        label="Relighting",
        entrypoint="free_magic_backend.jobs.relight:relight_image",
        params_model=RelightParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg"}[p.format],  # type: ignore[attr-defined]
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        needs_cuda=True,
        suffix=lambda p: f"luz-{p.direction}-seed{p.seed}",  # type: ignore[attr-defined]
    ),
    "remove_bg": TaskSpec(
        label="Remoção de fundo",
        entrypoint="free_magic_backend.jobs.background:remove_background",
        params_model=RemoveBgParams,
        output_ext=lambda p: {"png": "png", "webp": "webp", "jpeg": "jpg"}[p.format],  # type: ignore[attr-defined]
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        suffix=lambda p: {"transparent": "sem-fundo", "color": "fundo", "mask": "mascara"}[p.output],  # type: ignore[attr-defined]
    ),
    "video_upscale": TaskSpec(
        label="Upscale de vídeo",
        entrypoint="free_magic_backend.jobs.video_tasks:upscale_video",
        params_model=VideoUpscaleParams,
        output_ext=lambda _p: "mp4",
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        suffix=lambda p: f"upscale{p.scale}x",  # type: ignore[attr-defined]
        output_kind="video",
        input_kind="video",
    ),
    "video_interpolate": TaskSpec(
        label="Interpolação de quadros",
        entrypoint="free_magic_backend.jobs.video_tasks:interpolate_video",
        params_model=VideoInterpolateParams,
        output_ext=lambda _p: "mp4",
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        suffix=lambda p: f"rife{p.multiplier}x",  # type: ignore[attr-defined]
        output_kind="video",
        input_kind="video",
    ),
    "video_generate": TaskSpec(
        label="Geração de vídeo",
        entrypoint="free_magic_backend.jobs.video_tasks:generate_video",
        params_model=VideoGenerateParams,
        output_ext=lambda _p: "mp4",
        model=lambda p: p.model,  # type: ignore[attr-defined]
        needs_model=True,
        needs_input=False,
        needs_cuda=True,
        title=lambda p: "Vídeo · " + p.prompt[:60],  # type: ignore[attr-defined]
        suffix=lambda p: f"wan-seed{p.seed}",  # type: ignore[attr-defined]
        output_kind="video",
        input_kind="image",
    ),
    "export": TaskSpec(
        label="Exportação",
        entrypoint="free_magic_backend.jobs.tasks:export_image",
        params_model=ExportParams,
        output_ext=lambda p: {"png": "png", "jpeg": "jpg", "tiff": "tif"}[p.format],  # type: ignore[attr-defined]
    ),
}
