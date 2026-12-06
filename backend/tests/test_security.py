import pytest

from free_magic_backend.config import Config, ConfigError
from free_magic_backend.security import is_within, safe_stem


def test_health_sem_token(anon):
    r = anon.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_rotas_exigem_token(anon):
    assert anon.get("/system/info").status_code == 401
    assert anon.get("/system/info", headers={"Authorization": "Bearer errado"}).status_code == 401
    assert anon.get("/jobs").status_code == 401
    assert anon.post("/library/import").status_code == 401


def test_token_correto(client):
    assert client.get("/system/info").status_code == 200


def test_host_externo_rejeitado(client):
    # Proteção contra DNS rebinding
    assert client.get("/health", headers={"Host": "evil.example.com"}).status_code == 400


def test_documentacao_publica_desativada(anon):
    assert anon.get("/docs").status_code == 404
    assert anon.get("/openapi.json").status_code == 404


def test_cors_apenas_origens_do_app(client):
    ok = client.options("/jobs", headers={"Origin": "tauri://localhost", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "tauri://localhost"
    bad = client.options("/jobs", headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


@pytest.mark.parametrize("raw,expected", [
    ("../../etc/passwd.png", "passwd"),
    ("C:\\Windows\\system32\\x.png", "x"),
    ("CON.png", "arquivo"),
    ("  ..  ", "arquivo"),
    ("foto <final>?.jpg", "foto _final"),
    ("ação & reação.png", "ação _ reação"),
])
def test_safe_stem(raw, expected):
    assert safe_stem(raw) == expected


def test_is_within(tmp_path):
    assert is_within(tmp_path / "a" / "b", tmp_path)
    assert not is_within(tmp_path / ".." / "fora", tmp_path)


def _env(tmp_path, **over):
    env = {"FREE_MAGIC_TOKEN": "x" * 40, "FREE_MAGIC_PORT": "45000",
           "FREE_MAGIC_DATA_DIR": str(tmp_path / "d"), "FREE_MAGIC_LIBRARY_DIR": str(tmp_path / "l")}
    env.update(over)
    return env


def test_config_valida(tmp_path):
    c = Config.from_env(_env(tmp_path))
    assert c.host == "127.0.0.1" and c.port == 45000


@pytest.mark.parametrize("over", [
    {"FREE_MAGIC_TOKEN": "curto"},
    {"FREE_MAGIC_TOKEN": ""},
    {"FREE_MAGIC_PORT": "80"},
    {"FREE_MAGIC_PORT": "abc"},
    {"FREE_MAGIC_DATA_DIR": "relativo"},
])
def test_config_invalida(tmp_path, over):
    with pytest.raises(ConfigError):
        Config.from_env(_env(tmp_path, **over))
