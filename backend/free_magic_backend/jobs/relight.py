"""AI Relighting — IC-Light (modo FC) sobre Realistic Vision 5.1, executado no subprocesso da tarefa.

Fluxo (segue a implementação oficial, lllyasviel/IC-Light, Apache-2.0):
1. BiRefNet recorta o assunto; o fundo vira cinza neutro (recomendação do IC-Light para uso comercial).
2. A UNet do SD 1.5 recebe 4 canais extras (latente do assunto) e os pesos do IC-Light são somados aos
   originais. A direção da luz entra como um degradê inicial (img2img); o prompt descreve luz e ambiente.
3. Segunda passada em resolução 1,5x para refinar detalhes.
GPU NVIDIA (FP16). Totalmente offline: todos os pesos vêm de pastas verificadas por SHA-256.
"""

from __future__ import annotations

import math
import os
import secrets
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, model_validator

if TYPE_CHECKING:
    from .tasks import TaskContext

WORK_PIXELS = 512 * 640
A_PROMPT = "best quality"
N_PROMPT = "lowres, bad anatomy, bad hands, cropped, worst quality"


class RelightParams(BaseModel):
    model: str
    prompt: str = Field(min_length=1, max_length=1000, description="luz e ambiente, em inglês")
    direction: Literal["none", "left", "right", "top", "bottom"] = "left"
    negative_prompt: str = Field(default=N_PROMPT, max_length=1000)
    steps: int = Field(default=25, ge=5, le=60)
    guidance: float = Field(default=2.0, ge=1.0, le=10.0)
    highres_scale: float = Field(default=1.5, ge=1.0, le=2.0)
    seed: int = Field(default=-1, ge=-1, le=2**32 - 1)
    format: Literal["png", "jpeg"] = "png"
    quality: int = Field(default=95, ge=1, le=100)
    model_path: str | None = None
    required_paths: dict[str, str] | None = None
    max_pixels: int = 400_000_000

    @model_validator(mode="after")
    def _seed(self) -> RelightParams:
        if self.seed == -1:
            self.seed = secrets.randbelow(2**32)
        return self


def work_size(w: int, h: int, pixels: int = WORK_PIXELS) -> tuple[int, int]:
    """Mesma proporção, ~`pixels`, múltiplos de 64 (exigência do SD 1.5 com IC-Light)."""
    k = math.sqrt(pixels / (w * h))
    return max(256, round(w * k / 64) * 64), max(256, round(h * k / 64) * 64)


def light_gradient(direction: str, w: int, h: int) -> Any:
    import numpy as np

    if direction in ("left", "right"):
        g = np.linspace(255, 0, w) if direction == "left" else np.linspace(0, 255, w)
        img = np.tile(g, (h, 1))
    else:
        g = np.linspace(255, 0, h) if direction == "top" else np.linspace(0, 255, h)
        img = np.tile(g[:, None], (1, w))
    return np.stack((img,) * 3, axis=-1).astype(np.uint8)


def relight_image(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:  # noqa: PLR0915
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    import numpy as np
    import safetensors.torch as sf
    import torch
    from diffusers import (
        AutoencoderKL,
        DPMSolverMultistepScheduler,
        StableDiffusionImg2ImgPipeline,
        StableDiffusionPipeline,
        UNet2DConditionModel,
    )
    from diffusers.models.attention_processor import AttnProcessor2_0
    from PIL import Image, ImageOps, PngImagePlugin
    from transformers import CLIPTextModel, CLIPTokenizer

    from ..media import to_display_mode
    from .background import segment

    p = RelightParams(**params)
    req = p.required_paths or {}
    base, birefnet = req.get("realistic-vision-5.1"), req.get("birefnet-general")
    if not p.model_path or not base or not birefnet:
        raise RuntimeError("modelos não informados")
    if not torch.cuda.is_available():
        raise RuntimeError("o relighting requer uma GPU NVIDIA com CUDA")
    dev = torch.device("cuda")

    ctx.progress(0.01, "Lendo imagem")
    with Image.open(input_path) as src:
        src.load()
        im = ImageOps.exif_transpose(src)
    rgb = to_display_mode(im).convert("RGB")

    ctx.progress(0.04, "Recortando o assunto (BiRefNet)")
    alpha = np.asarray(segment(rgb, birefnet, dev), dtype=np.float32)[..., None] / 255.0
    fg_full = (127 + (np.asarray(rgb, dtype=np.float32) - 127) * alpha).clip(0, 255).astype(np.uint8)
    fg_img = Image.fromarray(fg_full)

    ctx.progress(0.12, "Carregando modelos")
    tokenizer = CLIPTokenizer.from_pretrained(base, subfolder="tokenizer", local_files_only=True)
    text_encoder = CLIPTextModel.from_pretrained(base, subfolder="text_encoder", use_safetensors=True,
                                                 local_files_only=True).to(dev, torch.float16)
    vae = AutoencoderKL.from_pretrained(base, subfolder="vae", use_safetensors=True, local_files_only=True)
    vae = vae.to(dev, torch.bfloat16)  # o IC-Light usa bf16 no VAE (fp16 estoura em imagens claras)
    unet = UNet2DConditionModel.from_pretrained(base, subfolder="unet", use_safetensors=True, local_files_only=True)
    with torch.no_grad():  # 4 canais extras de entrada: o latente do assunto
        conv = torch.nn.Conv2d(8, unet.conv_in.out_channels, unet.conv_in.kernel_size, unet.conv_in.stride,
                               unet.conv_in.padding)
        conv.weight.zero_()
        conv.weight[:, :4].copy_(unet.conv_in.weight)
        conv.bias = unet.conv_in.bias
        unet.conv_in = conv
        offset = sf.load_file(str(Path(p.model_path) / "iclight_sd15_fc.safetensors"))
        origin = unet.state_dict()
        unet.load_state_dict({k: origin[k] + offset[k] for k in origin}, strict=True)
        del offset, origin
    unet = unet.to(dev, torch.float16)
    unet.set_attn_processor(AttnProcessor2_0())
    vae.set_attn_processor(AttnProcessor2_0())

    original_forward = unet.forward

    def hooked_forward(sample: Any, timestep: Any, encoder_hidden_states: Any, **kwargs: Any) -> Any:
        c = kwargs["cross_attention_kwargs"]["concat_conds"].to(sample)
        c = torch.cat([c] * (sample.shape[0] // c.shape[0]), dim=0)
        kwargs["cross_attention_kwargs"] = {}
        return original_forward(torch.cat([sample, c], dim=1), timestep, encoder_hidden_states, **kwargs)

    unet.forward = hooked_forward
    scheduler = DPMSolverMultistepScheduler(num_train_timesteps=1000, beta_start=0.00085, beta_end=0.012,
                                            algorithm_type="sde-dpmsolver++", use_karras_sigmas=True, steps_offset=1)
    common = {"vae": vae, "text_encoder": text_encoder, "tokenizer": tokenizer, "unet": unet,
              "scheduler": scheduler, "safety_checker": None, "requires_safety_checker": False,
              "feature_extractor": None, "image_encoder": None}
    t2i = StableDiffusionPipeline(**common)
    i2i = StableDiffusionImg2ImgPipeline(**common)
    for pipe in (t2i, i2i):
        pipe.set_progress_bar_config(disable=True)

    def to_tensor(arr: Any) -> Any:
        t = torch.from_numpy(arr[None].astype(np.float32) / 127.0 - 1.0).movedim(-1, 1)
        return t.to(dev, vae.dtype)

    def encode(arr: Any) -> Any:
        return vae.encode(to_tensor(arr)).latent_dist.mode() * vae.config.scaling_factor

    def embed(text: str) -> Any:
        ids = tokenizer(text, padding="max_length", max_length=tokenizer.model_max_length, truncation=True,
                        return_tensors="pt").input_ids.to(dev)
        return text_encoder(ids).last_hidden_state

    stage = {"base": 0.2, "span": 0.4, "total": 1}

    def on_step(_pipe: Any, step: int, _t: Any, kw: dict[str, Any]) -> dict[str, Any]:
        ctx.progress(stage["base"] + stage["span"] * min(step + 1, stage["total"]) / stage["total"],
                     f"{stage['label']} · passo {min(step + 1, stage['total'])}/{stage['total']}")
        return kw

    w, h = work_size(*rgb.size)
    gen = torch.Generator(dev).manual_seed(p.seed)
    with torch.inference_mode():
        conds, unconds = embed(f"{p.prompt}, {A_PROMPT}"), embed(p.negative_prompt)
        fg = np.asarray(fg_img.resize((w, h), Image.Resampling.LANCZOS))
        concat = encode(fg)
        args = {"prompt_embeds": conds, "negative_prompt_embeds": unconds, "generator": gen, "output_type": "latent",
                "guidance_scale": p.guidance, "callback_on_step_end": on_step}
        if p.direction == "none":
            stage.update(label="Iluminando", total=p.steps)
            latents = t2i(width=w, height=h, num_inference_steps=p.steps,
                          cross_attention_kwargs={"concat_conds": concat}, **args).images
        else:
            denoise = 0.9
            steps = round(p.steps / denoise)
            stage.update(label="Iluminando", total=int(steps * denoise))
            latents = i2i(image=encode(light_gradient(p.direction, w, h)), strength=denoise,
                          num_inference_steps=steps, cross_attention_kwargs={"concat_conds": concat}, **args).images
        pixels = vae.decode(latents.to(vae.dtype) / vae.config.scaling_factor).sample

        # segunda passada (alta resolução): refina detalhes mantendo a iluminação
        hw, hh = round(w * p.highres_scale / 64) * 64, round(h * p.highres_scale / 64) * 64
        low = ((pixels.movedim(1, -1)[0].float() * 127.5 + 127.5).clamp(0, 255).byte().cpu().numpy())
        up = np.asarray(Image.fromarray(low).resize((hw, hh), Image.Resampling.LANCZOS))
        fg_hi = np.asarray(fg_img.resize((hw, hh), Image.Resampling.LANCZOS))
        denoise = 0.5
        steps = round(p.steps / denoise)
        stage.update(base=0.62, span=0.3, label="Refinando", total=int(steps * denoise))
        latents = i2i(image=encode(up), strength=denoise, num_inference_steps=steps,
                      cross_attention_kwargs={"concat_conds": encode(fg_hi)}, **args).images
        pixels = vae.decode(latents.to(vae.dtype) / vae.config.scaling_factor).sample
        out = Image.fromarray((pixels.movedim(1, -1)[0].float() * 127.5 + 127.5).clamp(0, 255).byte().cpu().numpy())
    del t2i, i2i  # o subprocesso termina em seguida e libera o restante
    torch.cuda.empty_cache()

    ctx.progress(0.95, "Gravando arquivo")
    if p.format == "png":
        info = PngImagePlugin.PngInfo()
        info.add_text("parameters", f"{p.prompt}\nNegative prompt: {p.negative_prompt}\nLight: {p.direction}, "
                                    f"Steps: {p.steps}, CFG: {p.guidance}, Seed: {p.seed}, Model: IC-Light FC")
        out.save(ctx.output_path, "PNG", pnginfo=info, compress_level=6)
    else:
        out.save(ctx.output_path, "JPEG", quality=p.quality, subsampling=0 if p.quality >= 90 else 2)
    ctx.progress(1.0, "Concluído")
    return {"seed": p.seed, "width": out.width, "height": out.height, "direction": p.direction}
