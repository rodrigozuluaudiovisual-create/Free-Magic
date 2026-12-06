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
#: CDNs regionais do Hugging Face (ex.: us.aws.cdn.hf.co, cas-bridge.xethub.hf.co), para onde huggingface.co
#: redireciona os arquivos grandes. O SHA-256 de cada arquivo continua sendo conferido.
ALLOWED_HOST_SUFFIXES = (".cdn.hf.co", ".xethub.hf.co")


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
    #: caminho relativo dentro da pasta do modelo (padrão: nome do arquivo na URL)
    path: str | None = None

    @property
    def filename(self) -> str:
        return self.path or self.url.rsplit("/", 1)[-1]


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
    #: "file": um peso único · "folder": pasta no formato Diffusers (vários arquivos)
    kind: Literal["file", "folder"] = "file"
    license_note: str = ""
    min_vram_gb: int = 0
    #: modelos que precisam estar instalados antes (componentes compartilhados)
    requires: tuple[str, ...] = ()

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
    "diffusers": EngineSpec(
        "diffusers", "Diffusers (Stable Diffusion XL)", "Geração texto → imagem e imagem → imagem.",
        "generator", "https://github.com/huggingface/diffusers", "Apache-2.0"),
    "birefnet": EngineSpec(
        "birefnet", "BiRefNet", "Segmentação de alta resolução para remover o fundo de imagens.",
        "editor", "https://github.com/ZhengPeng7/BiRefNet", "MIT"),
}

_SDXL_REV = "462165984030d82259a11f4367a4eed129e94a7b"
_SDXL = f"https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/{_SDXL_REV}"
_SDXL_FILES = (
    ("model_index.json", "6d7b93508390ab91ac5bfbe4aeb4dc2d83f7bb1b05fb069d714b5b0c75f70d44", 609),
    ("scheduler/scheduler_config.json", "af3e45a949aff8b8341ab8b811429ec03fee857a700a1d9477363e4fff9666e2", 479),
    ("text_encoder/config.json", "39b8b2e4b1949e36969caa425b6c81c68bace99198dd9078ce05d16ad401fe7f", 565),
    ("text_encoder/model.fp16.safetensors",
     "660c6f5b1abae9dc498ac2d21e1347d2abdb0cf6c0c0c8576cd796491d9a6cdd", 246144152),
    ("text_encoder_2/config.json", "a892d1c3a69a7e9247a24de2bc1d5891e3109a54696e53be20093af671072c34", 575),
    ("text_encoder_2/model.fp16.safetensors",
     "ec310df2af79c318e24d20511b601a591ca8cd4f1fce1d8dff822a356bcdb1f4", 1389382176),
    ("tokenizer/merges.txt", "9fd691f7c8039210e0fced15865466c65820d09b63988b0174bfe25de299051a", 524619),
    ("tokenizer/special_tokens_map.json", "c4864a9376a8401918425bed71fc14fc0e81f9b59ec45c1cf96cccb2df508eac", 472),
    ("tokenizer/tokenizer_config.json", "19d7b034cb0cc3ce9766c2231373ab8aa8991fc72e2c8f76558bfaae3de0d563", 737),
    ("tokenizer/vocab.json", "e089ad92ba36837a0d31433e555c8f45fe601ab5c221d4f607ded32d9f7a4349", 1059962),
    ("tokenizer_2/merges.txt", "9fd691f7c8039210e0fced15865466c65820d09b63988b0174bfe25de299051a", 524619),
    ("tokenizer_2/special_tokens_map.json", "f118ab3a983206e4f32583448de6bd6aae4ee21869135cef1f5848a753cdaab6", 460),
    ("tokenizer_2/tokenizer_config.json", "c9d23941f76a41cbd50eda9290f57be7828f0a7a677939e9ef181f7e12bd1bdf", 725),
    ("tokenizer_2/vocab.json", "e089ad92ba36837a0d31433e555c8f45fe601ab5c221d4f607ded32d9f7a4349", 1059962),
    ("unet/config.json", "30ebc70750223e59006f7f2b4e1e6c102570aa19a9c4ae3e1fbe7591332dbae6", 1680),
    ("unet/diffusion_pytorch_model.fp16.safetensors",
     "83e012a805b84c7ca28e5646747c90a243c65c8ba4f070e2d7ddc9d74661e139", 5135149760),
    ("vae/config.json", "0b331c8ac22ded5f9997a144a575c1d113d6169aff262c353f39015bd24a6264", 642),
    ("vae/diffusion_pytorch_model.fp16.safetensors",
     "bcb60880a46b63dea58e9bc591abe15f8350bde47b405f9c38f4be70c6161e68", 167335342),
)

_BIREFNET_REV = "e2bf8e4460fc8fa32bba5ea4d94b3233d367b0e4"
_BIREFNET = f"https://huggingface.co/ZhengPeng7/BiRefNet/resolve/{_BIREFNET_REV}"
_BIREFNET_FILES = (
    # código do modelo (carregado localmente, revisão fixa) + pesos
    ("config.json", "c97ea21569daf66b205491a4635147dd3bc42c7c168b89d7d75b53f67ef548ae", 405),
    ("BiRefNet_config.py", "e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52", 298),
    ("birefnet.py", "208771ae626f653d64128fbf2d6ac9f8e645c5cc5e286258a73ec3322bbfe5ef", 91896),
    ("model.safetensors", "9ab37426bf4de0567af6b5d21b16151357149139362e6e8992021b8ce356a154", 444473596),
)

_INPAINT_REV = "115134f363124c53c7d878647567d04daf26e41e"
_INPAINT = f"https://huggingface.co/diffusers/stable-diffusion-xl-1.0-inpainting-0.1/resolve/{_INPAINT_REV}"
_INPAINT_FILES = (
    # só a UNet de inpainting; codificadores de texto, tokenizadores e VAE vêm do SDXL base já instalado
    ("unet/config.json", "aaedf41fbcb29d2d8725241413b8525bd97005dea3f86d8056199469032537e9", 1932),
    ("unet/diffusion_pytorch_model.fp16.safetensors",
     "6470840731e98cc16713ddf3ac7ee458c9fdbcb881a98c6727cd4a938f227d3f", 5135178560),
)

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
        ModelSpec("sdxl-base-1.0", "diffusers", "Stable Diffusion XL 1.0 (base)",
                  "Gera imagens de 1024 px a partir de texto, ou transforma uma imagem existente (img2img). FP16.",
                  f"rev {_SDXL_REV[:7]}", 1,
                  tuple(ModelFile(f"{_SDXL}/{p}", h, n, p) for p, h, n in _SDXL_FILES),
                  "Apache-2.0 (Diffusers)", "CreativeML Open RAIL++-M",
                  "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md",
                  True, "2026-12-05", ("texto → imagem",), kind="folder", min_vram_gb=8,
                  license_note="Uso comercial permitido, com restrições de uso (sem conteúdo ilegal, enganoso "
                               "ou que viole direitos de terceiros). Leia a licença antes de usar."),
        ModelSpec("sdxl-inpaint-0.1", "diffusers", "SDXL Inpainting 0.1",
                  "Apaga, substitui ou completa áreas da imagem e expande as bordas (outpainting). "
                  "Usa os componentes do SDXL base.",
                  f"rev {_INPAINT_REV[:7]}", 1,
                  tuple(ModelFile(f"{_INPAINT}/{p}", h, n, p) for p, h, n in _INPAINT_FILES),
                  "Apache-2.0 (Diffusers)", "CreativeML Open RAIL++-M",
                  "https://huggingface.co/diffusers/stable-diffusion-xl-1.0-inpainting-0.1",
                  True, "2026-12-05", ("inpainting", "outpainting"), kind="folder", min_vram_gb=8,
                  requires=("sdxl-base-1.0",),
                  license_note="Uso comercial permitido, com restrições de uso (sem conteúdo ilegal, enganoso "
                               "ou que viole direitos de terceiros). Leia a licença antes de usar."),
        ModelSpec("birefnet-general", "birefnet", "BiRefNet (geral)",
                  "Remove o fundo de fotos, produtos e pessoas com bordas finas (cabelo, folhas). GPU ou CPU.",
                  f"rev {_BIREFNET_REV[:7]}", 1,
                  tuple(ModelFile(f"{_BIREFNET}/{p}", h, n, p) for p, h, n in _BIREFNET_FILES),
                  "MIT", "MIT", "https://huggingface.co/ZhengPeng7/BiRefNet/blob/main/README.md",
                  True, "2026-12-05", ("remoção de fundo",), kind="folder"),
    )
}
