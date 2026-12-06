import io
import secrets
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from free_magic_backend.app import create_app
from free_magic_backend.config import Config

TOKEN = secrets.token_hex(32)


@pytest.fixture
def config(tmp_path: Path) -> Config:
    return Config(
        token=TOKEN,
        port=45678,
        data_dir=tmp_path / "data",
        default_library_dir=tmp_path / "library",
        forbidden_dirs=((tmp_path / "install").resolve(),),
    )


@pytest.fixture
def client(config):
    with TestClient(create_app(config), headers={"Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture
def anon(config):
    with TestClient(create_app(config)) as c:
        yield c


def image_bytes(fmt="PNG", size=(64, 48), mode="RGB", color=(120, 60, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, color if mode != "I;16" else 30000).save(buf, fmt)
    return buf.getvalue()


def upload(client, data: bytes, name="foto.png"):
    return client.post("/library/import", files={"file": (name, data, "application/octet-stream")})


def wait_job(client, job_id, statuses=("completed", "failed", "cancelled"), timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] in statuses:
            return job
        time.sleep(0.1)
    raise AssertionError(f"tarefa {job_id} não chegou a {statuses}: {job}")
