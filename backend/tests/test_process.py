"""Testes de integração do processo real do backend (como o app desktop o executa)."""

import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from .conftest import image_bytes

BACKEND_DIR = Path(__file__).resolve().parent.parent


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_health(port: int, proc: subprocess.Popen, timeout=30) -> None:
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            raise AssertionError(f"backend saiu com código {proc.returncode}")
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise AssertionError("backend não respondeu")


@pytest.fixture
def parent():
    """Processo que faz o papel do app desktop."""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    yield p
    p.kill()


@pytest.fixture
def backend(tmp_path, parent):
    port, token = free_port(), secrets.token_hex(32)
    env = {**os.environ, "FREE_MAGIC_TOKEN": token, "FREE_MAGIC_PORT": str(port),
           "FREE_MAGIC_DATA_DIR": str(tmp_path / "d"), "FREE_MAGIC_LIBRARY_DIR": str(tmp_path / "l"),
           "FREE_MAGIC_PARENT_PID": str(parent.pid)}
    # stdin conectado a um pipe aberto, como no app desktop
    proc = subprocess.Popen([sys.executable, "-m", "free_magic_backend"], cwd=BACKEND_DIR, env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait_health(port, proc)
    yield proc, f"http://127.0.0.1:{port}", {"Authorization": f"Bearer {token}"}
    if proc.poll() is None:
        proc.kill()


def test_tarefa_conclui_no_processo_real(backend):
    """Regressão: no Windows, ler stdin numa thread travava os subprocessos de trabalho."""
    _, url, h = backend
    asset = httpx.post(f"{url}/library/import", headers=h, files={"file": ("a.png", image_bytes())}).json()["asset"]
    job = httpx.post(f"{url}/jobs", headers=h, json={"type": "export", "input_asset_id": asset["id"],
                                                     "params": {"format": "jpeg"}}).json()
    end = time.time() + 30
    while time.time() < end:
        job = httpx.get(f"{url}/jobs/{job['id']}", headers=h).json()
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.2)
    assert job["status"] == "completed", job


def test_encerra_quando_o_app_sai(backend, parent):
    proc, _, _ = backend
    parent.kill()
    proc.wait(timeout=15)


def test_desligamento_gracioso(backend):
    proc, url, h = backend
    assert httpx.post(f"{url}/system/shutdown").status_code == 401
    assert httpx.post(f"{url}/system/shutdown", headers=h).status_code == 202
    assert proc.wait(timeout=15) == 0
