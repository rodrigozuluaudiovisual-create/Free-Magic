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
    "qwen": EngineSpec(
        "qwen", "Qwen-Image", "Geração texto → imagem e imagem → imagem fotorrealista, com texto legível na imagem.",
        "generator", "https://github.com/QwenLM/Qwen-Image", "Apache-2.0"),
    "sd15": EngineSpec(
        "sd15", "Diffusers (Stable Diffusion 1.5)",
        "Edição por comandos de texto (InstructPix2Pix) e relighting (IC-Light).",
        "editor", "https://github.com/huggingface/diffusers", "Apache-2.0"),
    "birefnet": EngineSpec(
        "birefnet", "BiRefNet", "Segmentação de alta resolução para remover o fundo de imagens.",
        "editor", "https://github.com/ZhengPeng7/BiRefNet", "MIT"),
    "rife": EngineSpec(
        "rife", "RIFE (Practical-RIFE)", "Interpolação de quadros por fluxo óptico em tempo real.",
        "video", "https://github.com/hzwer/Practical-RIFE", "MIT"),
    "wan": EngineSpec(
        "wan", "Diffusers (Wan 2.2)", "Geração de vídeo a partir de texto ou de uma imagem.",
        "video", "https://github.com/huggingface/diffusers", "Apache-2.0"),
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

_IP2P_REV = "31519b5cb02a7fd89b906d88731cd4d6a7bbf88d"
_IP2P = f"https://huggingface.co/timbrooks/instruct-pix2pix/resolve/{_IP2P_REV}"
_IP2P_FILES = (
    ("model_index.json", "4ccaf9b31f00937caf1c61578c497b53d63131a830fc08f812b2b55d86c9855e", 616),
    ("scheduler/scheduler_config.json", "81fe3f35ef35556fed140f94a61fbefcb3982cbd771686014c9be00435c3bbcc", 569),
    ("text_encoder/config.json", "c90121fab17b226c98ae813c1778add7edbdcbdcf7ceaff7aa197fdf8c8a6b3a", 617),
    ("text_encoder/model.fp16.safetensors",
     "77795e2023adcf39bc29a884661950380bd093cf0750a966d473d1718dc9ef4e", 246144864),
    ("tokenizer/merges.txt", "9fd691f7c8039210e0fced15865466c65820d09b63988b0174bfe25de299051a", 524619),
    ("tokenizer/special_tokens_map.json", "c4864a9376a8401918425bed71fc14fc0e81f9b59ec45c1cf96cccb2df508eac", 472),
    ("tokenizer/tokenizer_config.json", "00439066fcba73de57644cf41e4e3b9f2dbb09d7f3fc2005898ba52399045882", 806),
    ("tokenizer/vocab.json", "e089ad92ba36837a0d31433e555c8f45fe601ab5c221d4f607ded32d9f7a4349", 1059962),
    ("unet/config.json", "f6c4ea486da4d813c389de1fc405fcb64139ca18f0729733dc177dad17854347", 1021),
    ("unet/diffusion_pytorch_model.fp16.safetensors",
     "0d6bbc0a95dd125196d327a660b43d24c56f433eb30d2776f1327fb86bd38f78", 1719148344),
    ("vae/config.json", "46621c584ebe6666853057a58a4a60047f18f8b83a16cf4603e8359a91e485f6", 553),
    ("vae/diffusion_pytorch_model.fp16.safetensors",
     "4fbcf0ebe55a0984f5a5e00d8c4521d52359af7229bb4d81890039d2aa16dd7c", 167335342),
)

_RV_REV = "19e3643d7d963c156d01537188ec08f0b79a514a"
_RV = f"https://huggingface.co/stablediffusionapi/realistic-vision-v51/resolve/{_RV_REV}"
_RV_FILES = (
    ("model_index.json", "1f51e3fda67b540853ca29696dd163948ef44173af5522a0f77cbef877ecd6f1", 629),
    ("scheduler/scheduler_config.json", "293564f05fabdc53b2b31cd5dc9c5048592311be1a4145ff415eeeb2b0f55f00", 379),
    ("text_encoder/config.json", "5f0da673a5ddb4dcd74f304aa76da744c8b3d9dbada5bc5adfa711e7b4d80ddb", 560),
    ("text_encoder/model.safetensors", "9706025d0e3053a3cdcc7e6cfa495c5ad951267a29ad08644aadb684ae217e7e", 246144152),
    ("tokenizer/merges.txt", "9fd691f7c8039210e0fced15865466c65820d09b63988b0174bfe25de299051a", 524619),
    ("tokenizer/special_tokens_map.json", "6a757fc443f84ad1def3b893aac3858178f2a1513e3cf97b35ff131b5d88edd5", 586),
    ("tokenizer/tokenizer_config.json", "7eb36a76a02551ce8583dbee08d062e672997a5fe1db82ebc642d88c7e79cc96", 704),
    ("tokenizer/vocab.json", "e089ad92ba36837a0d31433e555c8f45fe601ab5c221d4f607ded32d9f7a4349", 1059962),
    ("unet/config.json", "e25cdfe978891263164028c81c0ea9ab97e44182af6ba444f0d0cd2248e8e151", 1784),
    ("unet/diffusion_pytorch_model.safetensors",
     "c150f632d0c2338a50224504fa238f716cf50fb680897b0330563d2ff7bbf0e7", 1719125304),
    ("vae/config.json", "21b149c56cc3fd87620e9b97449ac0199af0001294afe563beb09ada7b6bf72b", 606),
    ("vae/diffusion_pytorch_model.safetensors",
     "3e4c08995484ee61270175e9e7a072b66a6e4eeb5f0c266667fe1f45b90daf9a", 167335342),
)
_ICLIGHT_REV = "9cad1878695f546a7fb9eaca14e2a89131ba5ffe"

_RAIL_NOTE = ("Uso comercial permitido, com restrições de uso (sem conteúdo ilegal, enganoso ou que viole direitos "
              "de terceiros). Leia a licença antes de usar.")

# Qwen-Image-2512 (Apache-2.0): componentes oficiais da Alibaba (sem o transformer em BF16, ~41 GB) +
# transformer quantizado em GGUF Q5_K_M (Unsloth, Apache-2.0; cabe em 20 GB de VRAM com perda pequena) +
# LoRA Lightning de 8 passos (lightx2v, Apache-2.0) para o modo rápido.
_QWEN_REV = "25468b98e3276ca6700de15c6628e51b7de54a26"
_QWEN = f"https://huggingface.co/Qwen/Qwen-Image-2512/resolve/{_QWEN_REV}"
_QWEN_FILES = (
    ("model_index.json", "caf5f49ee3d897fff6a8e8d6353b084c8d1da3e40ba2f32e9bc554eb0ee4b4e9", 443),
    ("scheduler/scheduler_config.json", "7ee767e37bae4af31d4eb935e125bb20a2237eeecafd22af6610093865c6f587", 485),
    ("text_encoder/config.json", "4a49f14a1594fd988ab301e491ac522cd9b0e8fd1c9232b806c54568f348c1fb", 3146),
    ("text_encoder/generation_config.json", "50867494bddf9ddc8e289e6214be5a2263e68f16c127a3652c6eb9f17990e5d9", 244),
    ("text_encoder/model-00001-of-00004.safetensors",
     "d725335e4ea2399be706469e4b8807716a8fa64bd03468252e9f7acf2415fee4", 4968243304),
    ("text_encoder/model-00002-of-00004.safetensors",
     "b1830db6908dcc76df3a71492acbcf2b8cac130114cf1f3c2d9edae8de8c6de3", 4991495816),
    ("text_encoder/model-00003-of-00004.safetensors",
     "09c1807c6d00d7cab94f7db39d4c02ebb8537225ccde383861ac48db97945aa6", 4932751040),
    ("text_encoder/model-00004-of-00004.safetensors",
     "5dd068336d14d45ffb43cef374d286cc6ba9d8741b028f90a7d040d847961f4a", 1691924384),
    ("text_encoder/model.safetensors.index.json",
     "4be35310ddc165e46e88de4c3fec8c1210014b0b8717f4544d82cc740814ae0c", 57655),
    ("tokenizer/added_tokens.json", "58b54bbe36fc752f79a24a271ef66a0a0830054b4dfad94bde757d851968060b", 605),
    ("tokenizer/chat_template.jinja", "44d5f08f3f72b837eaad09f13a54c1f9f4eb58d75240334548b7fd52a5437fa5", 2427),
    ("tokenizer/merges.txt", "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5", 1671853),
    ("tokenizer/special_tokens_map.json", "76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd", 613),
    ("tokenizer/tokenizer_config.json", "0a04a9d7d4a62b28482bdfe726c122756de85714fb64166ace92ae75b8f57614", 4686),
    ("tokenizer/vocab.json", "87a257b04b17642a0688c98cd1df89c398bda4fee532d6f88b38a659ecb4ac8d", 3383407),
    ("transformer/config.json", "247c94f9b923a7d6b6035ca76d27b556bd0efd1a8c7672f31f037644fcce340e", 339),
    ("vae/config.json", "c448160dba5ce79c965cb075ee02e18d1c42eb6424f787e5869790d577b56a65", 730),
    ("vae/diffusion_pytorch_model.safetensors",
     "0c8bc8b758c649abef9ea407b95408389a3b2f610d0d10fcb054fe171d0a8344", 253806966),
)
QWEN_GGUF = "qwen-image-2512-Q5_K_M.gguf"
QWEN_LIGHTNING = "Qwen-Image-2512-Lightning-8steps-V1.0-bf16.safetensors"
_QWEN_EXTRA = (
    ModelFile("https://huggingface.co/unsloth/Qwen-Image-2512-GGUF/resolve/899597deea5b6e8593a021684b4571e06b59ebea/"
              + QWEN_GGUF, "2accd8aee680ae760bad9db5bf45a54ab336910a4716c77de515c24525b2213f", 15395441184),
    ModelFile("https://huggingface.co/lightx2v/Qwen-Image-2512-Lightning/resolve/"
              "4609161e308ce82018a42c2a0c9b107e865bb751/" + QWEN_LIGHTNING,
              "b48fb1a8edd939354579c1cf0b403c92f28879b32dddbaaa91b9d424bfc72081", 849608296),
)

_ESRGAN_LICENSE = "https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE"
_REL = "https://github.com/xinntao/Real-ESRGAN/releases/download"

_WAN_REV = "b8fff7315c768468a5333511427288870b2e9635"
_WAN = f"https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B-Diffusers/resolve/{_WAN_REV}"
_WAN_FILES = (
    ("model_index.json", "6a72faeb564b0e894aea8fc4ef27241106eb739e8584e869b61589a65473add7", 499),
    ("scheduler/scheduler_config.json", "571a3eed68bcd943a61b9fea8efa9e141472216ada59f928c8b5128ce24b32e0", 820),
    ("text_encoder/config.json", "a2bcb24699f6c009a2427432bdd483ef8b2b42a712abc9503759cdc77d171f07", 855),
    ("text_encoder/model-00001-of-00003.safetensors",
     "a8e861969c7433e707cc5a74065d795d36cca07ec96eb6763eb4083df7248f58", 4935812536),
    ("text_encoder/model-00002-of-00003.safetensors",
     "d57d948ece4837d850b7a859a4415121d57cacf8b9ee1d4db200c67f592902d7", 4983103192),
    ("text_encoder/model-00003-of-00003.safetensors",
     "0da9ee284e21d1406df708788db1d502d95d75f69faa25cd26151bf8829b7c5f", 1442935480),
    ("text_encoder/model.safetensors.index.json",
     "31c4c7bcce679eaa0dd4667462394ddb013dc2f748e0bffc893dc9146a320dab", 22476),
    ("tokenizer/special_tokens_map.json", "456b58fd240a06c743a7c2cf8008bec501240d68ebd1fc4018ea569505fea270", 7079),
    ("tokenizer/spiece.model", "e3909a67b780650b35cf529ac782ad2b6b26e6d1f849d3fbb6a872905f452458", 4548313),
    ("tokenizer/tokenizer.json", "20a46ac256746594ed7e1e3ef733b83fbc5a6f0922aa7480eda961743de080ef", 16837459),
    ("tokenizer/tokenizer_config.json", "1d8d2a216bf8e70ac15b7ddcea566c4dd0433c024b39a58ca5e4c66bd78defbd", 61758),
    ("transformer/config.json", "dc00d9866e72cf77db6b531aaa33be4dc7148fef9338442bd0ae9181f7075e9b", 495),
    ("transformer/diffusion_pytorch_model-00001-of-00005.safetensors",
     "511bec832a201caa410d09c5ce7dbbf8ad2708c345d82038f684fc74cce982be", 4978254344),
    ("transformer/diffusion_pytorch_model-00002-of-00005.safetensors",
     "7c42724912b1911429125dc50c0e9a49ccbada5a601b657d4ed2e15e7597c193", 4846784976),
    ("transformer/diffusion_pytorch_model-00003-of-00005.safetensors",
     "e9c3d0c76de786566382f8258101fea973ae37681c6e9fe0e5fe1fb93b806424", 4972658392),
    ("transformer/diffusion_pytorch_model-00004-of-00005.safetensors",
     "a331121771790939678db6f585553fd5184609f7d02593c699a4d241b0d834c5", 4846785080),
    ("transformer/diffusion_pytorch_model-00005-of-00005.safetensors",
     "78b655685c47efdb2349f36826bb101264e9f212a16325d584aeb5f53c88e719", 354751840),
    ("transformer/diffusion_pytorch_model.safetensors.index.json",
     "d6c1f72d86fbddef8fb5ef1c03f5b56b2bfdb6ae58032db98c6019fd1dae9021", 73297),
    ("vae/config.json", "d996c340fe9a7df5d7371f76a7d8d6956f6c98256080074d8434fa5eeac11360", 1701),
    ("vae/diffusion_pytorch_model.safetensors", "62cd18f19438e35b32ac63020e2852f566e9b02f46b6cdbd87972a356e3c6f4b",
     2818777808),
)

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
        ModelSpec("qwen-image-2512", "qwen", "Qwen-Image 2512",
                  "Gera imagens fotorrealistas de até 1664 px a partir de texto ou de uma imagem, com bom texto "
                  "na imagem. Modo rápido de 8 passos incluído. Recomendado: GPU NVIDIA com 20 GB de VRAM "
                  "(com menos, partes do modelo ficam na RAM e fica bem mais lento).",
                  f"rev {_QWEN_REV[:7]} · GGUF Q5_K_M", 1,
                  tuple(ModelFile(f"{_QWEN}/{p}", h, n, p) for p, h, n in _QWEN_FILES) + _QWEN_EXTRA,
                  "Apache-2.0", "Apache-2.0", "https://huggingface.co/Qwen/Qwen-Image-2512",
                  True, "2026-12-06", ("texto → imagem", "fotorrealista"), kind="folder", min_vram_gb=16),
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
        ModelSpec("instruct-pix2pix", "sd15", "InstructPix2Pix",
                  "Edita a imagem seguindo um comando em inglês (ex.: \"make it winter\", \"turn the sky pink\").",
                  f"rev {_IP2P_REV[:7]}", 1,
                  tuple(ModelFile(f"{_IP2P}/{p}", h, n, p) for p, h, n in _IP2P_FILES),
                  "Apache-2.0 (Diffusers)", "MIT", "https://huggingface.co/timbrooks/instruct-pix2pix",
                  True, "2026-12-05", ("edição por texto",), kind="folder", min_vram_gb=6),
        ModelSpec("realistic-vision-5.1", "sd15", "Realistic Vision 5.1 (SD 1.5)",
                  "Modelo base fotorrealista usado pelo IC-Light no relighting. FP16.",
                  f"rev {_RV_REV[:7]}", 1,
                  tuple(ModelFile(f"{_RV}/{p}", h, n, p) for p, h, n in _RV_FILES),
                  "Apache-2.0 (Diffusers)", "CreativeML Open RAIL-M",
                  "https://huggingface.co/stablediffusionapi/realistic-vision-v51",
                  True, "2026-12-05", ("base",), kind="folder", min_vram_gb=6, license_note=_RAIL_NOTE),
        ModelSpec("iclight-fc", "sd15", "IC-Light (relighting)",
                  "Reilumina pessoas e objetos: recorta o assunto (BiRefNet) e recria a luz e o ambiente pelo prompt "
                  "e pela direção escolhida.",
                  f"rev {_ICLIGHT_REV[:7]}", 1,
                  (ModelFile(f"https://huggingface.co/lllyasviel/ic-light/resolve/{_ICLIGHT_REV}/iclight_sd15_fc.safetensors",
                             "a033fbaaa2f3f7859fa6a4477ee63ebbf9c116bf3569d5811856d2807f3468cd", 1719148312),),
                  "Apache-2.0", "CreativeML Open RAIL-M", "https://github.com/lllyasviel/IC-Light",
                  True, "2026-12-05", ("relighting",), kind="folder", min_vram_gb=6,
                  requires=("realistic-vision-5.1", "birefnet-general"), license_note=_RAIL_NOTE),
        ModelSpec("birefnet-general", "birefnet", "BiRefNet (geral)",
                  "Remove o fundo de fotos, produtos e pessoas com bordas finas (cabelo, folhas). GPU ou CPU.",
                  f"rev {_BIREFNET_REV[:7]}", 1,
                  tuple(ModelFile(f"{_BIREFNET}/{p}", h, n, p) for p, h, n in _BIREFNET_FILES),
                  "MIT", "MIT", "https://huggingface.co/ZhengPeng7/BiRefNet/blob/main/README.md",
                  True, "2026-12-05", ("remoção de fundo",), kind="folder"),
        # Pacote oficial do autor (hzwer) no Hugging Face. O .zip é guardado como está (SHA-256 conferido) e
        # só o flownet.pkl é lido dele, com torch.load(weights_only=True): nenhum código do pacote é executado.
        ModelSpec("rife-4.26", "rife", "RIFE v4.26",
                  "Interpolação de quadros: dobra, triplica ou quadruplica o FPS com movimento suave. GPU ou CPU.",
                  "v4.26 (0921)", 1,
                  (ModelFile("https://huggingface.co/hzwer/RIFE/resolve/01fdc7e97404120c243c3ea7b427046e5dc7643e/"
                             "RIFEv4.26_0921.zip",
                             "1fa9b9cda3d9b8c3e301359e2595960902f97bf926c08598b0e9957a3f3f760e", 22869906),),
                  "MIT", "MIT", "https://github.com/hzwer/Practical-RIFE/blob/main/LICENSE",
                  True, "2026-12-06", ("vídeo", "interpolação")),
        ModelSpec("wan2.2-ti2v-5b", "wan", "Wan 2.2 TI2V 5B",
                  "Gera vídeos de até 5 s em 720p/24 fps a partir de texto ou de uma imagem. Requer GPU NVIDIA "
                  "com 16 GB+ de VRAM (usa a RAM do sistema para descarregar partes do modelo).",
                  f"rev {_WAN_REV[:7]}", 1,
                  tuple(ModelFile(f"{_WAN}/{p}", h, n, p) for p, h, n in _WAN_FILES),
                  "Apache-2.0", "Apache-2.0",
                  "https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B-Diffusers/blob/main/README.md",
                  True, "2026-12-06", ("vídeo", "geração"), kind="folder"),
    )
}
