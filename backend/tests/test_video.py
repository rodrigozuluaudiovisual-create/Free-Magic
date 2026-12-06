"""Video Studio: importação/validação de vídeos, reprodução por URL assinada e regras das tarefas."""

import io

import pytest
from PIL import Image

from free_magic_backend.video import sniff_video
from tests.conftest import image_bytes, upload

av = pytest.importorskip("av")


def video_bytes(frames=12, size=(64, 48), fps=12) -> bytes:
    buf = io.BytesIO()
    with av.open(buf, "w", format="mp4") as o:
        v = o.add_stream("libx264", rate=fps)
        v.width, v.height, v.pix_fmt = *size, "yuv420p"
        for i in range(frames):
            img = Image.new("RGB", size, (i * 20 % 255,) * 3)  # sem numpy: só dependências base
            for p in v.encode(av.VideoFrame.from_image(img)):
                o.mux(p)
        for p in v.encode():
            o.mux(p)
    return buf.getvalue()


def test_sniff_video():
    assert sniff_video(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8) == "MP4"
    assert sniff_video(b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 8) == "MOV"
    assert sniff_video(b"\x1a\x45\xdf\xa3" + b"\x00" * 20 + b"webm") == "WEBM"
    assert sniff_video(b"RIFF\x00\x00\x00\x00AVI LIST") == "AVI"
    assert sniff_video(image_bytes()[:64]) is None


def test_import_video_info_thumbnail_and_signed_media(client, anon):
    r = upload(client, video_bytes(), "clipe.mp4")
    assert r.status_code == 200, r.text
    a = r.json()["asset"]
    assert a["kind"] == "video" and a["format"] == "MP4" and (a["width"], a["height"]) == (64, 48)
    info = client.get(f"/library/assets/{a['id']}/video-info").json()
    assert info["fps"] == 12 and info["frames"] == 12 and info["hasAudio"] is False
    assert client.get(f"/library/assets/{a['id']}/thumbnail").headers["content-type"] == "image/jpeg"

    url = client.post(f"/library/assets/{a['id']}/media-url").json()["url"]
    r = anon.get(url, headers={"Range": "bytes=0-99"})  # sem token: autorizado só pela assinatura
    assert r.status_code == 206 and len(r.content) == 100
    assert anon.get(url.replace("sig=", "sig=0")).status_code in (403, 422)
    other = upload(client, video_bytes(frames=6), "outro.mp4").json()["asset"]
    assert anon.get(url.replace(a["id"], other["id"])).status_code == 403  # assinatura vale só p/ um arquivo


def test_corrupt_video_rejected(client):
    data = video_bytes()
    r = upload(client, data[:200], "quebrado.mp4")
    assert r.status_code == 415 and "vídeo" in r.json()["detail"]


def test_video_tasks_validate_input_kind_and_model(client, monkeypatch):
    engines = client.app.state.engines
    monkeypatch.setattr(engines, "runtime", lambda refresh=False: {"ready": True, "device": "cuda"})
    img = upload(client, image_bytes()).json()["asset"]
    vid = upload(client, video_bytes(), "v.mp4").json()["asset"]
    r = client.post("/jobs", json={"type": "video_interpolate", "input_asset_id": img["id"], "params": {}})
    assert r.status_code == 400 and "vídeo" in r.json()["detail"]
    r = client.post("/jobs", json={"type": "upscale", "input_asset_id": vid["id"],
                                   "params": {"model": "realesrgan-x4plus", "scale": 2}})
    assert r.status_code == 400 and "imagem" in r.json()["detail"]
    r = client.post("/jobs", json={"type": "video_upscale", "input_asset_id": vid["id"],
                                   "params": {"model": "rife-4.26", "scale": 2}})
    assert r.status_code == 400  # modelo de outro tipo
    r = client.post("/jobs", json={"type": "video_interpolate", "input_asset_id": vid["id"],
                                   "params": {"multiplier": 2, "model_path": "C:/evil.zip"}})
    assert r.status_code == 400 and "modelo" in r.json()["detail"]  # RIFE não instalado; caminho ignorado


def test_video_generate_validation(client, monkeypatch):
    from free_magic_backend.jobs.video_tasks import VideoGenerateParams

    p = VideoGenerateParams(prompt="a cat")
    assert p.frames == 81 and 0 <= p.seed < 2**32 and (p.frames - 1) % 4 == 0
    with pytest.raises(ValueError):
        VideoGenerateParams(prompt="a cat", frames=60)
    engines = client.app.state.engines
    monkeypatch.setattr(engines, "runtime", lambda refresh=False: {"ready": True, "device": "cuda"})
    vid = upload(client, video_bytes(), "v.mp4").json()["asset"]
    r = client.post("/jobs", json={"type": "video_generate", "input_asset_id": vid["id"], "params": {"prompt": "x"}})
    assert r.status_code == 400 and "imagem" in r.json()["detail"]
    r = client.post("/jobs", json={"type": "video_generate", "input_asset_id": None, "params": {"prompt": "x"}})
    assert r.status_code == 400 and "modelo" in r.json()["detail"]  # Wan não instalado
