import hashlib
import io
import time

import pytest

from free_magic_backend.engines import catalog, hardware
from free_magic_backend.engines import manager as mgr
from tests.conftest import image_bytes, upload


def nv(driver, cc="8.6", vram=24 * 2**30):
    return [{"vendor": "NVIDIA", "name": "GPU", "driver": driver, "computeCapability": cc, "vramTotal": vram}]


@pytest.mark.parametrize(("gpus", "variant"), [
    (nv("621.24", "8.6"), "cu132"),
    (nv("580.88", "7.5"), "cu132"),
    (nv("566.36", "8.9"), "cu126"),       # driver antigo
    (nv("621.24", "6.1"), "cu126"),       # Pascal
    (nv("472.12", "7.5"), "cpu"),         # driver muito antigo
    ([{"vendor": "AMD", "name": "Radeon", "driver": "1", "computeCapability": None, "vramTotal": 1}], "cpu"),
    ([], "cpu"),
])
def test_recommendation(gpus, variant):
    assert hardware.recommend(gpus)["variant"] == variant


def test_detect_real_machine(tmp_path):
    hw = hardware.detect({"data": tmp_path})
    assert hw["ram"]["total"] > 0 and hw["cpu"]["logicalCores"] >= 1
    assert hw["disks"]["data"]["free"] > 0
    assert hw["recommendation"]["variant"] in catalog.RUNTIME_VARIANTS


def test_catalog_integrity():
    for m in catalog.MODELS.values():
        assert m.engine in catalog.ENGINES
        for f in m.files:
            assert len(f.sha256) == 64 and f.size > 0
            mgr.check_url(f.url)  # todas as URLs oficiais estão na lista permitida


@pytest.mark.parametrize("url", [
    "http://github.com/x.pth", "https://evil.example/x.pth", "file:///c:/x",
    "https://evilcdn.hf.co/x", "https://cdn.hf.co.evil.example/x", "http://us.aws.cdn.hf.co/x",
])
def test_url_allowlist(url):
    with pytest.raises(mgr.EngineError):
        mgr.check_url(url)


@pytest.mark.parametrize("url", ["https://us.aws.cdn.hf.co/xet/abc", "https://cas-bridge.xethub.hf.co/x"])
def test_url_allowlist_hf_cdn(url):
    mgr.check_url(url)  # redirecionamentos atuais do Hugging Face


class FakeResp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def fake_model(monkeypatch):
    data = b"pesos-de-teste" * 5000
    spec = catalog.ModelSpec(
        "teste-x4", "realesrgan", "Teste", "", "v1", 4,
        (catalog.ModelFile("https://github.com/o/r/releases/download/v1/teste.pth",
                           hashlib.sha256(data).hexdigest(), len(data)),),
        "MIT", "MIT", "https://github.com/o/r", True, "2026-12-05")
    monkeypatch.setitem(catalog.MODELS, spec.id, spec)
    monkeypatch.setattr(mgr, "MODELS", catalog.MODELS)
    served = {"data": data}

    class Opener:
        def open(self, req, timeout=None):
            return FakeResp(served["data"])

    monkeypatch.setattr(mgr, "_opener", Opener())
    return spec, served


def wait_op(client, op_id, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        op = next(o for o in client.get("/operations").json() if o["id"] == op_id)
        if op["status"] in ("completed", "failed", "cancelled"):
            return op
        time.sleep(0.05)
    raise AssertionError(op)


def test_download_requires_confirmation(client, fake_model):
    r = client.post("/models/teste-x4/download", json={})
    assert r.status_code == 400


def test_download_verifies_and_installs(client, fake_model):
    spec, _ = fake_model
    op = client.post("/models/teste-x4/download", json={"confirm": True}).json()
    done = wait_op(client, op["id"])
    assert done["status"] == "completed", done
    m = next(m for m in client.get("/models").json()["models"] if m["id"] == spec.id)
    assert m["installed"] and m["path"]
    # já instalado → recusa novo download
    assert client.post("/models/teste-x4/download", json={"confirm": True}).status_code == 409
    assert client.delete("/models/teste-x4").status_code == 200
    m = next(m for m in client.get("/models").json()["models"] if m["id"] == spec.id)
    assert not m["installed"]


def test_download_rejects_bad_checksum(client, fake_model):
    _, served = fake_model
    served["data"] = b"x" * len(served["data"])  # mesmo tamanho, conteúdo adulterado
    op = client.post("/models/teste-x4/download", json={"confirm": True}).json()
    done = wait_op(client, op["id"])
    assert done["status"] == "failed" and "SHA-256" in done["error"]
    m = next(m for m in client.get("/models").json()["models"] if m["id"] == "teste-x4")
    assert not m["installed"]


def test_models_dir_rules(client, tmp_path):
    assert client.put("/settings/models-dir", json={"path": "relativo"}).status_code == 400
    assert client.put("/settings/models-dir", json={"path": str(tmp_path / "install" / "m")}).status_code == 400
    r = client.put("/settings/models-dir", json={"path": str(tmp_path / "modelos")})
    assert r.status_code == 200
    assert client.get("/models").json()["modelsDir"] == str((tmp_path / "modelos").resolve())


def test_upscale_requires_runtime_and_model(client, monkeypatch, fake_model):
    asset = upload(client, image_bytes()).json()["asset"]
    r = client.post("/jobs", json={"type": "upscale", "input_asset_id": asset["id"], "params": {"model": "teste-x4"}})
    assert r.status_code == 400  # runtime e modelo ausentes
    # internos nunca vêm da interface
    engines = client.app.state.engines
    monkeypatch.setattr(engines, "runtime", lambda refresh=False: {"ready": True})
    r = client.post("/jobs", json={"type": "upscale", "input_asset_id": asset["id"],
                                   "params": {"model": "teste-x4", "model_path": "C:/evil.pth"}})
    assert r.status_code == 400 and "modelo" in r.json()["detail"]


def test_engine_routes(client):
    hw = client.get("/engines/hardware").json()
    assert "gpus" in hw and "recommendation" in hw
    rt = client.get("/engines/runtime").json()
    assert {v["id"] for v in rt["variants"]} == {"cu132", "cu126", "cpu"}
    assert client.get("/engines").json()[0]["id"] == "realesrgan"
    assert client.post("/engines/runtime", json={"variant": "rocm"}).status_code == 422


def test_generate_validation_and_requirements(client, monkeypatch):
    from free_magic_backend.jobs.generate import GenerateParams

    p = GenerateParams(model="sdxl-base-1.0", prompt="um gato")
    assert 0 <= p.seed < 2**32  # seed sorteada e registrada
    with pytest.raises(ValueError):
        GenerateParams(model="sdxl-base-1.0", prompt="x", width=1001)  # não é múltiplo de 8
    engines = client.app.state.engines
    # sem GPU CUDA → recusado com explicação
    monkeypatch.setattr(engines, "runtime", lambda refresh=False: {"ready": True, "device": "cpu"})
    r = client.post("/jobs", json={"type": "generate", "params": {"model": "sdxl-base-1.0", "prompt": "um gato"}})
    assert r.status_code == 400 and "GPU NVIDIA" in r.json()["detail"]
    # com CUDA mas sem o modelo → recusado
    monkeypatch.setattr(engines, "runtime", lambda refresh=False: {"ready": True, "device": "cuda"})
    r = client.post("/jobs", json={"type": "generate", "params": {"model": "sdxl-base-1.0", "prompt": "um gato"}})
    assert r.status_code == 400 and "modelo" in r.json()["detail"]
    # prompt vazio é inválido
    r = client.post("/jobs", json={"type": "generate", "params": {"model": "sdxl-base-1.0", "prompt": ""}})
    assert r.status_code == 400


def test_folder_model_paths(client, monkeypatch, tmp_path):
    spec = catalog.MODELS["sdxl-base-1.0"]
    assert spec.kind == "folder" and len({f.filename for f in spec.files}) == len(spec.files)
    assert all(f.url.endswith(f.filename) for f in spec.files)


def test_remove_bg_validation_and_requirements(client):
    from free_magic_backend.jobs.background import RemoveBgParams

    assert RemoveBgParams(model="birefnet-general", color="#AABBCC").color == "#aabbcc"
    with pytest.raises(ValueError):
        RemoveBgParams(model="birefnet-general", output="transparent", format="jpeg")  # JPEG sem alfa
    with pytest.raises(ValueError):
        RemoveBgParams(model="birefnet-general", output="color", color="red")
    RemoveBgParams(model="birefnet-general", output="color", format="jpeg")
    asset = upload(client, image_bytes()).json()["asset"]
    r = client.post("/jobs", json={"type": "remove_bg", "input_asset_id": asset["id"],
                                   "params": {"model": "birefnet-general"}})
    assert r.status_code == 400  # runtime/modelo ausentes
    spec = catalog.MODELS["birefnet-general"]
    assert spec.kind == "folder" and {"birefnet.py", "model.safetensors"} <= {f.filename for f in spec.files}


def _mask_b64(size=(64, 48), box=(10, 10, 30, 30)):
    import base64

    from PIL import Image, ImageDraw

    im = Image.new("L", size, 0)
    ImageDraw.Draw(im).rectangle(box, fill=255)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_inpaint_params_and_mask():
    from free_magic_backend.jobs.inpaint import InpaintParams, decode_mask, work_size

    p = InpaintParams(model="sdxl-inpaint-0.1", mask=_mask_b64())
    assert 0 <= p.seed < 2**32
    assert decode_mask(p.mask).getbbox() == (10, 10, 31, 31)
    with pytest.raises(ValueError):
        InpaintParams(model="sdxl-inpaint-0.1")  # inpaint sem máscara
    with pytest.raises(ValueError):
        InpaintParams(model="sdxl-inpaint-0.1", mode="outpaint")  # nenhuma borda
    o = InpaintParams(model="sdxl-inpaint-0.1", mode="outpaint", expand_right=256, mask=_mask_b64())
    assert o.mask is None
    with pytest.raises(ValueError):
        decode_mask("data:image/png;base64,bm90IGEgcG5n")  # não é PNG
    w, h = work_size(4000, 3000)
    assert w % 8 == 0 and h % 8 == 0 and 0.9e6 < w * h < 1.15e6


def test_inpaint_requires_base_model(client, monkeypatch):
    engines = client.app.state.engines
    m = next(m for m in client.get("/models").json()["models"] if m["id"] == "sdxl-inpaint-0.1")
    assert m["requires"] == ["sdxl-base-1.0"] and m["requiresMissing"]
    r = client.post("/models/sdxl-inpaint-0.1/download", json={"confirm": True})
    assert r.status_code in (400, 409) and "instale antes" in r.json()["detail"]
    monkeypatch.setattr(engines, "runtime", lambda refresh=False: {"ready": True, "device": "cuda"})
    asset = upload(client, image_bytes()).json()["asset"]
    r = client.post("/jobs", json={"type": "inpaint", "input_asset_id": asset["id"],
                                   "params": {"model": "sdxl-inpaint-0.1", "mask": _mask_b64(),
                                              "base_model_path": "C:/evil"}})
    assert r.status_code == 400 and "modelo" in r.json()["detail"]


def test_textedit_and_relight_params():
    from free_magic_backend.jobs.relight import RelightParams, light_gradient, work_size
    from free_magic_backend.jobs.textedit import TextEditParams, fit_long_side

    assert fit_long_side(4000, 3000, 768) == (768, 576)
    p = TextEditParams(model="instruct-pix2pix", instruction="make it winter")
    assert 0 <= p.seed < 2**32 and p.resolution == 768
    with pytest.raises(ValueError):
        TextEditParams(model="instruct-pix2pix", instruction="")
    w, h = work_size(1920, 1080)
    assert w % 64 == 0 and h % 64 == 0 and w > h
    with pytest.raises(ValueError):
        RelightParams(model="iclight-fc", prompt="sunset", direction="diagonal")
    pytest.importorskip("numpy")  # vem com o runtime de IA; o CI usa só as dependências base
    g = light_gradient("left", 64, 32)
    assert g.shape == (32, 64, 3) and g[0, 0, 0] == 255 and g[0, -1, 0] == 0
    assert light_gradient("bottom", 8, 16)[-1, 0, 0] == 255


def test_relight_requires_dependencies(client, monkeypatch):
    engines = client.app.state.engines
    m = next(m for m in client.get("/models").json()["models"] if m["id"] == "iclight-fc")
    assert set(m["requires"]) == {"realistic-vision-5.1", "birefnet-general"}
    monkeypatch.setattr(engines, "runtime", lambda refresh=False: {"ready": True, "device": "cuda"})
    asset = upload(client, image_bytes()).json()["asset"]
    for typ, params in (("relight", {"model": "iclight-fc", "prompt": "sunset light",
                                     "required_paths": {"birefnet-general": "C:/evil"}}),
                        ("text_edit", {"model": "instruct-pix2pix", "instruction": "make it winter"})):
        r = client.post("/jobs", json={"type": typ, "input_asset_id": asset["id"], "params": params})
        assert r.status_code == 400 and "modelo" in r.json()["detail"]


def test_qwen_image_catalog_and_params(client, monkeypatch):
    from free_magic_backend.engines.catalog import MODELS, QWEN_GGUF, QWEN_LIGHTNING
    from free_magic_backend.jobs.generate import GenerateParams

    m = MODELS["qwen-image-2512"]
    names = {f.filename for f in m.files}
    assert m.kind == "folder" and m.weights_license == "Apache-2.0" and m.commercial_use
    assert {QWEN_GGUF, QWEN_LIGHTNING, "model_index.json", "transformer/config.json"} <= names
    assert all(len(f.sha256) == 64 and f.size > 0 for f in m.files)
    assert not any(n.startswith("transformer/diffusion_pytorch_model") for n in names)  # BF16 de 41 GB fora
    assert GenerateParams(model="qwen-image-2512", prompt="x").fast is False
    engines = client.app.state.engines
    monkeypatch.setattr(engines, "runtime", lambda refresh=False: {"ready": True, "device": "cuda"})
    r = client.post("/jobs", json={"type": "generate", "input_asset_id": None,
                                   "params": {"model": "qwen-image-2512", "prompt": "x", "fast": True}})
    assert r.status_code == 400 and "modelo" in r.json()["detail"]  # não instalado
