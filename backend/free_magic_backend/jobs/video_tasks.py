"""Video Studio — upscale quadro a quadro (Real-ESRGAN) e interpolação de quadros (RIFE v4.26).

Decodificação e codificação com PyAV (FFmpeg). A saída é sempre MP4 H.264 (yuv420p), que o WebView reproduz:
NVENC na GPU NVIDIA, libx264 no CPU. A faixa de áudio é copiada sem recodificar quando o MP4 a aceita
(senão é convertida para AAC). Quadros são processados em fluxo — o vídeo inteiro nunca fica na memória.
"""

from __future__ import annotations

import io
import os
import secrets
import zipfile
from collections.abc import Callable, Iterator
from fractions import Fraction
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, model_validator

if TYPE_CHECKING:
    from .tasks import TaskContext

#: limite de saída (4K UHD): acima disso o H.264 por NVENC não codifica e o arquivo fica impraticável
MAX_OUT_PIXELS = 3840 * 2160
MAX_OUT_FPS = 240
MP4_AUDIO = {"aac", "mp3", "opus", "ac3", "eac3", "alac", "flac"}
RIFE_MEMBER = "RIFEv4.26_0921/flownet.pkl"
#: diferença média (0–1) entre quadros consecutivos acima da qual há corte de cena: não interpola, repete
SCENE_CUT = 0.18
#: Wan 2.2 TI2V-5B: resolução nativa 1280×704 (paisagem) ou 704×1280 (retrato), 24 fps
WAN_SIZES = {"landscape": (1280, 704), "portrait": (704, 1280)}
WAN_FPS = 24
WAN_NEGATIVE = ("blurry, low quality, worst quality, jpeg artifacts, static, still frame, overexposed, "
                "deformed, disfigured, extra fingers, bad hands, bad anatomy, text, watermark, subtitles")


class VideoQuality(BaseModel):
    #: "high" ≈ visualmente sem perdas · "balanced" ≈ arquivo menor
    quality: Literal["high", "balanced"] = "high"
    device: Literal["auto", "cuda", "cpu"] = "auto"
    keep_audio: bool = True
    model_path: str | None = None
    max_pixels: int = 400_000_000


class VideoUpscaleParams(VideoQuality):
    model: Literal["realesr-general-x4v3", "realesrgan-x4plus", "realesrgan-x2plus", "realesrgan-x4plus-anime"]
    scale: Literal[2, 4] = 2


class VideoGenerateParams(BaseModel):
    model: Literal["wan2.2-ti2v-5b"] = "wan2.2-ti2v-5b"
    prompt: str = Field(min_length=1, max_length=2000)
    negative_prompt: str = Field(default=WAN_NEGATIVE, max_length=2000)
    #: "auto" segue a proporção da imagem de entrada (ou paisagem, sem imagem)
    orientation: Literal["auto", "landscape", "portrait"] = "auto"
    #: 4k+1 quadros a 24 fps: ~2 s, ~3,4 s, ~5 s
    frames: Literal[49, 81, 121] = 81
    steps: int = Field(default=40, ge=10, le=60)
    guidance: float = Field(default=5.0, ge=1.0, le=10.0)
    seed: int = Field(default=-1, ge=-1, le=2**32 - 1)
    quality: Literal["high", "balanced"] = "high"
    model_path: str | None = None
    max_pixels: int = 400_000_000

    @model_validator(mode="after")
    def _seed(self) -> VideoGenerateParams:
        if self.seed == -1:
            self.seed = secrets.randbelow(2**32)
        return self


class VideoInterpolateParams(VideoQuality):
    model: Literal["rife-4.26"] = "rife-4.26"
    multiplier: Literal[2, 3, 4] = 2


# --- codificação ----------------------------------------------------------------

class _Writer:
    """MP4 H.264 com cópia (ou conversão) da faixa de áudio da entrada."""

    def __init__(self, path: str, src: Any, width: int, height: int, rate: Fraction, quality: str, cuda: bool,
                 keep_audio: bool) -> None:
        import av

        self.out = av.open(path, mode="w", format="mp4", options={"movflags": "+faststart"})
        codec = "h264_nvenc" if cuda else "libx264"
        self.v = self.out.add_stream(codec, rate=rate)
        self.v.width, self.v.height, self.v.pix_fmt = width, height, "yuv420p"
        self.v.codec_context.time_base = 1 / rate
        hq = quality == "high"
        self.v.options = ({"preset": "p5", "rc": "vbr", "cq": "19" if hq else "25", "b": "0"} if cuda
                          else {"preset": "medium", "crf": "17" if hq else "23"})
        self.rate, self.n = rate, 0
        self.a_in = src.streams.audio[0] if keep_audio and src is not None and src.streams.audio else None
        self.a_out = None
        self.a_copy = False
        if self.a_in is not None:
            self.a_copy = self.a_in.codec_context.name in MP4_AUDIO
            if self.a_copy:
                self.a_out = self.out.add_stream_from_template(self.a_in)
            else:
                self.a_out = self.out.add_stream("aac", rate=self.a_in.codec_context.sample_rate or 48000)

    def frame(self, rgb: Any) -> None:
        import av

        f = av.VideoFrame.from_ndarray(rgb, format="rgb24")
        f.pts, f.time_base = self.n, self.v.codec_context.time_base
        self.n += 1
        for pkt in self.v.encode(f):
            self.out.mux(pkt)

    def audio(self, pkt: Any) -> None:
        if self.a_out is None or pkt.dts is None:
            return
        if self.a_copy:
            pkt.stream = self.a_out
            self.out.mux(pkt)
        else:
            for fr in pkt.decode():
                fr.pts = None
                for p in self.a_out.encode(fr):
                    self.out.mux(p)

    def close(self) -> None:
        for pkt in self.v.encode():
            self.out.mux(pkt)
        if self.a_out is not None and not self.a_copy:
            for p in self.a_out.encode():
                self.out.mux(p)
        self.out.close()


def _frames(src: Any, writer_ref: list[_Writer]) -> Iterator[Any]:
    """Quadros RGB (numpy HxWx3 uint8) da faixa de vídeo; pacotes de áudio vão direto ao gravador."""
    streams = [src.streams.video[0]] + ([src.streams.audio[0]] if src.streams.audio else [])
    for pkt in src.demux(*streams):
        if pkt.stream.type == "audio":
            if writer_ref:
                writer_ref[0].audio(pkt)
            continue
        for fr in pkt.decode():
            yield fr.to_ndarray(format="rgb24")


def _open(input_path: str) -> tuple[Any, int, int, Fraction, int]:
    import av

    src = av.open(input_path)
    s = src.streams.video[0]
    s.thread_type = "AUTO"
    rate = s.average_rate or s.guessed_rate or Fraction(30)
    total = s.frames
    if not total and s.duration and s.time_base:
        total = int(float(s.duration * s.time_base) * float(rate))
    return src, s.codec_context.width, s.codec_context.height, Fraction(rate).limit_denominator(1001), total or 0


def _device(pref: str) -> Any:
    import torch

    if pref == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA indisponível neste computador")
    return torch.device("cuda" if pref != "cpu" and torch.cuda.is_available() else "cpu")


def _progress(ctx: TaskContext, total: int, label: str) -> Callable[[int], None]:
    def report(i: int) -> None:
        if i % 4 == 0 or i == total:
            frac = min(i / total, 1.0) if total else 0.5
            ctx.progress(0.05 + 0.9 * frac, f"{label} · quadro {i}/{total or '?'}")
    return report


# --- upscale ----------------------------------------------------------------------

def upscale_video(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    import numpy as np
    import torch
    from spandrel import ImageModelDescriptor, ModelLoader

    from .upscale import OVERLAP

    p = VideoUpscaleParams(**params)
    if not p.model_path:
        raise RuntimeError("modelo não informado")
    dev = _device(p.device)
    ctx.progress(0.01, "Abrindo vídeo")
    src, w, h, rate, total = _open(input_path)
    ow, oh = w * p.scale // 2 * 2, h * p.scale // 2 * 2
    if ow * oh > MAX_OUT_PIXELS:
        src.close()
        raise RuntimeError(f"resultado de {ow}×{oh} excede 4K (3840×2160); use 2x ou um vídeo menor")

    ctx.progress(0.03, f"Carregando modelo em {'GPU' if dev.type == 'cuda' else 'CPU'}")
    desc = ModelLoader(device=dev).load_from_file(p.model_path)
    if not isinstance(desc, ImageModelDescriptor):
        raise RuntimeError("o arquivo não é um modelo de imagem compatível")
    desc.eval()
    half = dev.type == "cuda" and desc.supports_half
    if half:
        desc.half()
    native = desc.scale
    tile = 768 if dev.type == "cuda" else 256

    def run(rgb: Any) -> Any:
        t = torch.from_numpy(rgb).to(dev).permute(2, 0, 1)[None]
        t = (t.half() if half else t.float()) / 255.0
        _, _, hh, ww = t.shape
        out = torch.zeros((1, 3, hh * native, ww * native), device=dev, dtype=t.dtype)
        for y in range(0, hh, tile):  # blocos com sobreposição: só o centro de cada bloco é usado
            for x in range(0, ww, tile):
                y0, x0 = max(y - OVERLAP, 0), max(x - OVERLAP, 0)
                y1, x1 = min(y + tile + OVERLAP, hh), min(x + tile + OVERLAP, ww)
                r = desc(t[:, :, y0:y1, x0:x1])
                th, tw = (min(y + tile, hh) - y) * native, (min(x + tile, ww) - x) * native
                cy, cx = (y - y0) * native, (x - x0) * native
                out[:, :, y * native:y * native + th, x * native:x * native + tw] = r[:, :, cy:cy + th, cx:cx + tw]
        if out.shape[-2:] != (oh, ow):
            out = torch.nn.functional.interpolate(out.float(), size=(oh, ow), mode="bicubic", antialias=True,
                                                  align_corners=False)
        return (out[0].clamp(0, 1) * 255.0 + 0.5).byte().permute(1, 2, 0).contiguous().cpu().numpy()

    ref: list[_Writer] = []
    report = _progress(ctx, total, "Ampliando")
    n = 0
    try:
        writer = _Writer(str(ctx.output_path), src, ow, oh, rate, p.quality, dev.type == "cuda", p.keep_audio)
        ref.append(writer)
        with torch.inference_mode():
            for rgb in _frames(src, ref):
                writer.frame(run(np.ascontiguousarray(rgb)))
                n += 1
                report(n)
        ctx.progress(0.97, "Finalizando arquivo")
        writer.close()
    finally:
        src.close()
    ctx.progress(1.0, "Concluído")
    return {"width": ow, "height": oh, "frames": n, "fps": float(rate), "scale": p.scale, "device": dev.type}


# --- interpolação (RIFE) ------------------------------------------------------------

def load_rife(model_path: str, dev: Any) -> Any:
    """Carrega o IFNet a partir do .zip oficial verificado (o pickle é lido com weights_only=True)."""
    import torch

    from .rife_arch import IFNet

    with zipfile.ZipFile(model_path) as z:
        if z.getinfo(RIFE_MEMBER).file_size > 64 * 1024 * 1024:
            raise RuntimeError("arquivo de pesos inesperado")
        state = torch.load(io.BytesIO(z.read(RIFE_MEMBER)), map_location="cpu", weights_only=True)
    state = {k.removeprefix("module."): v for k, v in state.items()}
    state = {k: v for k, v in state.items() if not k.startswith(("teacher.", "caltime."))}  # só treino
    net = IFNet()
    net.load_state_dict(state, strict=True)
    return net.eval().to(dev)


def interpolate_video(input_path: str, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    import torch
    import torch.nn.functional as F  # noqa: N812

    p = VideoInterpolateParams(**params)
    if not p.model_path:
        raise RuntimeError("modelo não informado")
    dev = _device(p.device)
    ctx.progress(0.01, "Abrindo vídeo")
    src, w, h, rate, total = _open(input_path)
    out_rate = rate * p.multiplier
    if out_rate > MAX_OUT_FPS:
        src.close()
        raise RuntimeError(f"resultado de {float(out_rate):.0f} fps excede {MAX_OUT_FPS} fps; "
                           "use um multiplicador menor")
    ow, oh = w // 2 * 2, h // 2 * 2

    ctx.progress(0.03, f"Carregando RIFE em {'GPU' if dev.type == 'cuda' else 'CPU'}")
    net = load_rife(p.model_path, dev)
    half = dev.type == "cuda"
    if half:
        net.half()
    scale = 0.5 if w * h > 2560 * 1440 else 1.0  # 4K: fluxo estimado em meia resolução (recomendação oficial)
    pad = int(64 / scale)
    ph, pw = (oh - 1) // pad * pad + pad, (ow - 1) // pad * pad + pad

    def tensor(rgb: Any) -> Any:
        t = torch.from_numpy(rgb[:oh, :ow]).to(dev).permute(2, 0, 1)[None]
        t = (t.half() if half else t.float()) / 255.0
        return F.pad(t, (0, pw - ow, 0, ph - oh))

    def to_rgb(t: Any) -> Any:
        return (t[0, :, :oh, :ow].clamp(0, 1) * 255.0 + 0.5).byte().permute(1, 2, 0).contiguous().cpu().numpy()

    ref: list[_Writer] = []
    report = _progress(ctx, total, "Interpolando")
    n_in = cuts = 0
    prev = prev_rgb = None
    try:
        writer = _Writer(str(ctx.output_path), src, ow, oh, out_rate, p.quality, dev.type == "cuda", p.keep_audio)
        ref.append(writer)
        with torch.inference_mode():
            for rgb in _frames(src, ref):
                cur = tensor(rgb)
                if prev is not None:
                    small = F.interpolate(torch.cat((prev, cur)).float(), size=(32, 32), mode="area")
                    cut = (small[0] - small[1]).abs().mean().item() > SCENE_CUT
                    cuts += cut
                    for k in range(1, p.multiplier):
                        writer.frame(prev_rgb if cut else to_rgb(net(prev, cur, k / p.multiplier, scale)))
                writer.frame(rgb[:oh, :ow] if (oh, ow) != rgb.shape[:2] else rgb)
                prev, prev_rgb = cur, rgb[:oh, :ow]
                n_in += 1
                report(n_in)
        ctx.progress(0.97, "Finalizando arquivo")
        writer.close()
    finally:
        src.close()
    ctx.progress(1.0, "Concluído")
    return {"width": ow, "height": oh, "frames": writer.n, "fps": round(float(out_rate), 3),
            "multiplier": p.multiplier, "sceneCuts": int(cuts), "device": dev.type}


# --- geração (Wan 2.2 TI2V-5B) ------------------------------------------------------

def generate_video(input_path: str | None, params: dict[str, Any], ctx: TaskContext) -> dict[str, Any]:
    """Texto → vídeo (sem entrada) ou imagem → vídeo (a imagem vira o primeiro quadro)."""
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    import numpy as np
    import torch
    from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanPipeline
    from PIL import Image, ImageOps

    from ..media import to_display_mode

    p = VideoGenerateParams(**params)
    if not p.model_path:
        raise RuntimeError("modelo não informado")
    if not torch.cuda.is_available():
        raise RuntimeError("a geração de vídeo requer uma GPU NVIDIA com CUDA")

    image = None
    if input_path:
        ctx.progress(0.01, "Lendo imagem")
        with Image.open(input_path) as src:
            src.load()
            image = to_display_mode(ImageOps.exif_transpose(src)).convert("RGB")
    orient = p.orientation
    if orient == "auto":
        orient = "portrait" if image is not None and image.height > image.width else "landscape"
    w, h = WAN_SIZES[orient]
    if image is not None:  # recorta ao centro na proporção do vídeo, sem distorcer
        image = ImageOps.fit(image, (w, h), Image.Resampling.LANCZOS)

    big_gpu = torch.cuda.get_device_properties(0).total_memory >= 20 * 1024**3
    gen = torch.Generator("cpu").manual_seed(p.seed)
    cls = WanImageToVideoPipeline if image is not None else WanPipeline
    embeds: dict[str, Any] = {}
    if big_gpu:
        # GPUs de 20 GB+: o codificador de texto (UMT5-XXL, ~11 GB) roda primeiro e é liberado; depois só o
        # transformer e o VAE ficam na GPU. Mais rápido e usa bem menos RAM do que o offload automático.
        from transformers import AutoTokenizer, UMT5EncoderModel

        ctx.progress(0.03, "Codificando o texto (UMT5)")
        tok = AutoTokenizer.from_pretrained(p.model_path, subfolder="tokenizer", local_files_only=True)
        enc = UMT5EncoderModel.from_pretrained(p.model_path, subfolder="text_encoder", torch_dtype=torch.bfloat16,
                                               local_files_only=True).to("cuda")
        probe = cls(tokenizer=tok, text_encoder=enc, vae=None, scheduler=None, transformer=None)
        with torch.inference_mode():
            pe, ne = probe.encode_prompt(p.prompt, p.negative_prompt or None, do_classifier_free_guidance=True,
                                         device=torch.device("cuda"))
        embeds = {"prompt_embeds": pe, "negative_prompt_embeds": ne}
        del probe, enc, tok
        torch.cuda.empty_cache()

    ctx.progress(0.06, "Carregando modelo (Wan 2.2 TI2V 5B)")
    vae = AutoencoderKLWan.from_pretrained(p.model_path, subfolder="vae", torch_dtype=torch.float32,
                                           local_files_only=True)
    extra = {"text_encoder": None, "tokenizer": None} if big_gpu else {}
    pipe = cls.from_pretrained(p.model_path, vae=vae, torch_dtype=torch.bfloat16, local_files_only=True, **extra)
    pipe.set_progress_bar_config(disable=True)
    if big_gpu:
        pipe.to("cuda")
    else:  # ~21 GB em bf16: só o componente em uso fica na GPU
        pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    ctx.progress(0.08, "Modelo carregado")

    def on_step(_pipe: Any, step: int, _t: Any, kw: dict[str, Any]) -> dict[str, Any]:
        ctx.progress(0.08 + 0.8 * (step + 1) / p.steps, f"Gerando · passo {step + 1}/{p.steps}")
        return kw

    args: dict[str, Any] = {
        "height": h, "width": w, "num_frames": p.frames, "num_inference_steps": p.steps,
        "guidance_scale": p.guidance, "generator": gen, "output_type": "np", "callback_on_step_end": on_step,
        **(embeds or {"prompt": p.prompt, "negative_prompt": p.negative_prompt or None}),
    }
    if image is not None:
        args["image"] = image
    with torch.inference_mode():
        frames = pipe(**args).frames[0]  # (F, H, W, 3) float 0–1; inclui a decodificação pelo VAE
    del pipe, vae
    torch.cuda.empty_cache()

    ctx.progress(0.92, "Codificando MP4")
    writer = _Writer(str(ctx.output_path), None, w, h, Fraction(WAN_FPS), p.quality, True, False)
    for fr in frames:
        writer.frame(np.ascontiguousarray((np.clip(fr, 0, 1) * 255 + 0.5).astype(np.uint8)))
    writer.close()
    ctx.progress(1.0, "Concluído")
    return {"seed": p.seed, "width": w, "height": h, "frames": len(frames), "fps": WAN_FPS,
            "mode": "image-to-video" if image is not None else "text-to-video"}
