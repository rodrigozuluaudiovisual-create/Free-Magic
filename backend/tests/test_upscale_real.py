"""Teste de integração real: baixa um modelo oficial (5 MB) e faz upscale com o PyTorch instalado.

Executado só com FREE_MAGIC_NET_TESTS=1 e com a variante do runtime instalada (`uv sync --extra cu132|cpu`).
"""

import importlib.util
import os
import time

import pytest
from PIL import Image

from tests.conftest import image_bytes, upload, wait_job

pytestmark = pytest.mark.skipif(
    os.environ.get("FREE_MAGIC_NET_TESTS") != "1" or importlib.util.find_spec("torch") is None,
    reason="requer rede e o runtime PyTorch (FREE_MAGIC_NET_TESTS=1)",
)


def test_download_and_upscale(client):
    op = client.post("/models/realesr-general-x4v3/download", json={"confirm": True}).json()
    end = time.time() + 120
    while time.time() < end:
        op = next(o for o in client.get("/operations").json() if o["id"] == op["id"])
        if op["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.2)
    assert op["status"] == "completed", op

    asset = upload(client, image_bytes(size=(300, 200), mode="RGBA", color=(200, 80, 40, 128))).json()["asset"]
    for scale in (2, 8):
        job = client.post("/jobs", json={"type": "upscale", "input_asset_id": asset["id"],
                                         "params": {"model": "realesr-general-x4v3", "scale": scale,
                                                    "tile": 128}}).json()
        job = wait_job(client, job["id"], timeout=300)
        assert job["status"] == "completed", job
        out = client.get(f"/library/assets/{job['output_asset_id']}").json()
        assert (out["width"], out["height"]) == (300 * scale, 200 * scale)
        with Image.open(client.app.state.library.get(out["id"])["path"]) as im:
            assert im.mode == "RGBA"


def test_enhance_real(client):
    if not client.app.state.engines.model_path("realesr-general-x4v3"):
        op = client.post("/models/realesr-general-x4v3/download", json={"confirm": True}).json()
        end = time.time() + 120
        while time.time() < end and op["status"] not in ("completed", "failed"):
            time.sleep(0.2)
            op = next(o for o in client.get("/operations").json() if o["id"] == op["id"])
    asset = upload(client, image_bytes(size=(320, 240))).json()["asset"]
    for scale, strength in ((1, 0.5), (2, 1.0)):
        job = client.post("/jobs", json={"type": "enhance", "input_asset_id": asset["id"],
                                         "params": {"model": "realesr-general-x4v3", "scale": scale,
                                                    "strength": strength}}).json()
        job = wait_job(client, job["id"], timeout=300)
        assert job["status"] == "completed", job
        out = client.get(f"/library/assets/{job['output_asset_id']}").json()
        assert (out["width"], out["height"]) == (320 * scale, 240 * scale)
