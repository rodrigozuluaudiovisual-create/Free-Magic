"""Registro de motores, variantes do runtime e modelos.

Cada modelo traz URL oficial, SHA-256 e tamanho conferidos na fonte, e as licenças do código e dos pesos
avaliadas separadamente (ver docs/MODEL_LICENSES.md). Downloads só são aceitos de hosts permitidos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ALLOWED_HOSTS = frozenset({
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "huggingface.co",
    "cdn-lfs.huggingface.co",
    "cdn-lfs.hf.co",
})


@dataclass(frozen=True)
class RuntimeVariant:
    id: Literal["cu132", "cu126", "cpu"]
    label: str
    device: Literal["cuda", "cpu"]
    download_bytes: int  # tamanho aproximado do download (rodas do PyTorch + dependências)
    note: str


RUNTIME_VARIANTS: dict[str, RuntimeVariant] = {
    v.id: v for v in (
        RuntimeVariant("cu132", "PyTorch 2.15 · CUDA 13.2", "cuda", 2_250_000_000,
                       "GPUs NVIDIA RTX 20 ou mais novas, driver 580.88 ou superior."),
        RuntimeVariant("cu126", "PyTorch 2.14 · CUDA 12.6", "cuda", 2_750_000_000,
                       "GPUs NVIDIA antigas (GTX 900/1000) ou driver entre 528.33 e 580."),
        RuntimeVariant("cpu", "PyTorch 2.15 · somente CPU", "cpu", 270_000_000,
                       "Sem GPU NVIDIA. Funciona em qualquer PC, porém bem mais lento."),
    )
}


@dataclass(frozen=True)
class ModelFile:
    url: str
    sha256: str
    size: int

    @property
    def filename(self) -> str:
        return self.url.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class ModelSpec:
    id: str
    engine: str
    name: str
    description: str
    version: str
    scale: int
    files: tuple[ModelFile, ...]
    code_license: str
    weights_license: str
    license_url: str
    commercial_use: bool
    verified_at: str
    tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files)


@dataclass(frozen=True)
class EngineSpec:
    id: str
    name: str
    description: str
    module: str
    homepage: str
    code_license: str


ENGINES: dict[str, EngineSpec] = {
    "realesrgan": EngineSpec(
        "realesrgan", "Real-ESRGAN", "Super-resolução de imagens reais (fotos, texturas, compressão JPEG).",
        "upscaler", "https://github.com/xinntao/Real-ESRGAN", "BSD-3-Clause"),
}

_ESRGAN_LICENSE = "https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE"
_REL = "https://github.com/xinntao/Real-ESRGAN/releases/download"

MODELS: dict[str, ModelSpec] = {
    m.id: m for m in (
        ModelSpec("realesrgan-x4plus", "realesrgan", "Real-ESRGAN x4plus",
                  "Modelo geral 4x para fotografias. Melhor equilíbrio entre detalhe e naturalidade.",
                  "v0.1.0", 4, (ModelFile(f"{_REL}/v0.1.0/RealESRGAN_x4plus.pth",
                                          "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1",
                                          67040989),),
                  "BSD-3-Clause", "BSD-3-Clause", _ESRGAN_LICENSE, True, "2026-12-05", ("foto", "padrão")),
        ModelSpec("realesrgan-x2plus", "realesrgan", "Real-ESRGAN x2plus",
                  "Modelo geral 2x para fotografias: ampliações moderadas com menos artefatos.",
                  "v0.2.1", 2, (ModelFile(f"{_REL}/v0.2.1/RealESRGAN_x2plus.pth",
                                          "49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb",
                                          67061725),),
                  "BSD-3-Clause", "BSD-3-Clause", _ESRGAN_LICENSE, True, "2026-12-05", ("foto",)),
        ModelSpec("realesr-general-x4v3", "realesrgan", "Real-ESR general x4v3",
                  "Modelo compacto e rápido (5 MB), bom para CPU e pré-visualizações.",
                  "v0.2.5.0", 4, (ModelFile(f"{_REL}/v0.2.5.0/realesr-general-x4v3.pth",
                                            "8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292",
                                            4885111),),
                  "BSD-3-Clause", "BSD-3-Clause", _ESRGAN_LICENSE, True, "2026-12-05", ("rápido",)),
        ModelSpec("realesrgan-x4plus-anime", "realesrgan", "Real-ESRGAN x4plus anime 6B",
                  "Otimizado para ilustrações, anime e arte com traços.",
                  "v0.2.2.4", 4, (ModelFile(f"{_REL}/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth",
                                            "f872d837d3c90ed2e05227bed711af5671a6fd1c9f7d7e91c911a61f155e99da",
                                            17938799),),
                  "BSD-3-Clause", "BSD-3-Clause", _ESRGAN_LICENSE, True, "2026-12-05", ("ilustração",)),
    )
}
