import pytest
from PIL import Image

from free_magic_backend.jobs.tasks import TASKS, ExportParams, TaskSpec

from .conftest import image_bytes, upload, wait_job


@pytest.fixture
def asset(client):
    return upload(client, image_bytes(mode="RGBA", color=(200, 10, 10, 128))).json()["asset"]


@pytest.fixture
def test_tasks():
    TASKS["test-slow"] = TaskSpec("Teste lento", "tests.slow_task:run", ExportParams, lambda p: "bin")
    TASKS["test-fail"] = TaskSpec("Teste falha", "tests.slow_task:fail", ExportParams, lambda p: "bin")
    yield
    TASKS.pop("test-slow", None)
    TASKS.pop("test-fail", None)


def test_exportar_para_jpeg(client, asset):
    r = client.post("/jobs", json={"type": "export", "input_asset_id": asset["id"],
                                   "params": {"format": "jpeg", "quality": 90}})
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["status"] == "queued" and job["file_name"] == asset["name"] and job["label"] == "Exportação"
    done = wait_job(client, job["id"])
    assert done["status"] == "completed", done
    assert done["progress"] == 1 and done["elapsed_seconds"] is not None
    out = client.get(f"/library/assets/{done['output_asset_id']}").json()
    assert (out["role"], out["format"], out["parent_id"]) == ("processed", "JPEG", asset["id"])
    with Image.open(out["path"]) as im:
        assert im.format == "JPEG" and im.size == (64, 48) and im.mode == "RGB"


@pytest.mark.parametrize("fmt,pil", [("png", "PNG"), ("tiff", "TIFF")])
def test_exportar_formatos(client, asset, fmt, pil):
    job = client.post("/jobs", json={"type": "export", "input_asset_id": asset["id"], "params": {"format": fmt}}).json()
    done = wait_job(client, job["id"])
    assert done["status"] == "completed", done
    with Image.open(client.get(f"/library/assets/{done['output_asset_id']}").json()["path"]) as im:
        assert im.format == pil


def test_parametros_invalidos(client, asset):
    bad = [
        {"type": "export", "input_asset_id": asset["id"], "params": {"format": "exe"}},
        {"type": "export", "input_asset_id": asset["id"], "params": {"format": "jpeg", "quality": 500}},
        {"type": "rm -rf /", "input_asset_id": asset["id"], "params": {}},
        {"type": "export", "input_asset_id": "naoexiste", "params": {"format": "png"}},
    ]
    for body in bad:
        assert client.post("/jobs", json=body).status_code == 400, body


def test_cancelar_em_execucao_e_reprocessar(client, asset, test_tasks):
    job = client.post("/jobs", json={"type": "test-slow", "input_asset_id": asset["id"], "params": {"format": "png"}}).json()
    running = wait_job(client, job["id"], ("running",))
    assert running["status"] == "running"
    # espera progresso real chegar do subprocesso
    for _ in range(100):
        if client.get(f"/jobs/{job['id']}").json()["progress"] > 0:
            break
        __import__("time").sleep(0.1)
    assert client.post(f"/jobs/{job['id']}/cancel").status_code == 200
    cancelled = wait_job(client, job["id"], timeout=15)
    assert cancelled["status"] == "cancelled"
    assert client.post(f"/jobs/{job['id']}/cancel").status_code == 409

    retry = client.post(f"/jobs/{job['id']}/retry")
    assert retry.status_code == 201 and retry.json()["retry_of"] == job["id"]
    client.post(f"/jobs/{retry.json()['id']}/cancel")
    wait_job(client, retry.json()["id"], timeout=15)


def test_cancelar_na_fila(client, asset, test_tasks):
    first = client.post("/jobs", json={"type": "test-slow", "input_asset_id": asset["id"], "params": {"format": "png"}}).json()
    second = client.post("/jobs", json={"type": "export", "input_asset_id": asset["id"], "params": {"format": "png"}}).json()
    r = client.post(f"/jobs/{second['id']}/cancel").json()
    assert r["status"] == "cancelled"
    client.post(f"/jobs/{first['id']}/cancel")
    wait_job(client, first["id"], timeout=15)


def test_erro_da_tarefa_e_registrado(client, asset, test_tasks):
    job = client.post("/jobs", json={"type": "test-fail", "input_asset_id": asset["id"], "params": {"format": "png"}}).json()
    done = wait_job(client, job["id"])
    assert done["status"] == "failed" and "falha proposital" in done["error"]


def test_historico(client, asset):
    ids = [client.post("/jobs", json={"type": "export", "input_asset_id": asset["id"],
                                      "params": {"format": "png"}}).json()["id"] for _ in range(2)]
    for i in ids:
        wait_job(client, i)
    listed = [j["id"] for j in client.get("/jobs").json()]
    assert set(ids) <= set(listed)


def test_websocket_exige_token(anon):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect) as e, anon.websocket_connect("/ws/jobs") as ws:
        ws.receive_text()
    assert e.value.code == 4401


def test_websocket_recebe_eventos(client, asset):
    from .conftest import TOKEN
    with client.websocket_connect("/ws/jobs", subprotocols=["freemagic", TOKEN]) as ws:
        assert ws.receive_json()["type"] == "hello"
        job = client.post("/jobs", json={"type": "export", "input_asset_id": asset["id"],
                                         "params": {"format": "png"}}).json()
        statuses = set()
        for _ in range(50):
            ev = ws.receive_json()
            if ev["job"]["id"] == job["id"]:
                statuses.add(ev["job"]["status"])
                if ev["job"]["status"] == "completed":
                    break
        assert {"queued", "running", "completed"} <= statuses
