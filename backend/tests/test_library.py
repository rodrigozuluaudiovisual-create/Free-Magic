from pathlib import Path

from PIL import Image

from .conftest import image_bytes, upload


def test_importa_png(client, config):
    r = upload(client, image_bytes())
    assert r.status_code == 200, r.text
    asset = r.json()["asset"]
    assert (asset["format"], asset["width"], asset["height"], asset["role"]) == ("PNG", 64, 48, "original")
    path = Path(asset["path"])
    assert path.is_file()
    assert (config.default_library_dir / "originals" / "images") in path.parents


def test_estrutura_da_biblioteca(client, config):
    for sub in ("originals/images", "originals/videos", "processed/images", "processed/videos", "projects", "workflows"):
        assert (config.default_library_dir / sub).is_dir()


def test_duplicata_nao_e_copiada(client):
    data = image_bytes()
    a = upload(client, data).json()
    b = upload(client, data, "outro-nome.png").json()
    assert b["duplicate"] is True and b["asset"]["id"] == a["asset"]["id"]


def test_extensao_corrigida_pelo_conteudo(client):
    asset = upload(client, image_bytes("JPEG"), "na-verdade-jpeg.png").json()["asset"]
    assert asset["format"] == "JPEG" and asset["name"].endswith(".jpg")


def test_rejeita_nao_imagem(client):
    r = upload(client, b"<html><script>alert(1)</script></html>", "falso.png")
    assert r.status_code == 415


def test_rejeita_imagem_corrompida(client):
    data = image_bytes()[:40]
    assert upload(client, data).status_code == 415


def test_rejeita_arquivo_grande(client, config, monkeypatch):
    monkeypatch.setattr(type(config), "max_upload_bytes", property(lambda self: 1000), raising=False)
    r = upload(client, image_bytes(size=(400, 400), mode="RGB", color=(1, 2, 3)) + b"\0" * 5000)
    assert r.status_code == 413


def test_nome_malicioso_fica_dentro_da_biblioteca(client, config):
    asset = upload(client, image_bytes(), "../../../../fora.png").json()["asset"]
    assert Path(asset["path"]).resolve().is_relative_to(config.default_library_dir.resolve())


def test_listagem_e_arquivos(client):
    asset = upload(client, image_bytes()).json()["asset"]
    assert [a["id"] for a in client.get("/library/assets").json()] == [asset["id"]]
    assert client.get(f"/library/assets/{asset['id']}/file").content[:4] == b"\x89PNG"
    thumb = client.get(f"/library/assets/{asset['id']}/thumbnail")
    assert thumb.status_code == 200 and thumb.content[:3] == b"\xff\xd8\xff"
    assert client.get("/library/assets/naoexiste").status_code == 404


def test_preview_tiff_16_bits_vira_png(client):
    asset = upload(client, image_bytes("TIFF", mode="I;16"), "scan.tif").json()["asset"]
    assert asset["format"] == "TIFF"
    r = client.get(f"/library/assets/{asset['id']}/preview")
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"


def test_trocar_pasta_da_biblioteca(client, tmp_path):
    nova = tmp_path / "Minha Biblioteca"
    r = client.put("/settings/library-dir", json={"path": str(nova)})
    assert r.status_code == 200, r.text
    assert (nova / "originals" / "images").is_dir()
    asset = upload(client, image_bytes(color=(9, 9, 9))).json()["asset"]
    assert Path(asset["path"]).resolve().is_relative_to(nova.resolve())
    assert client.get("/system/info").json()["libraryDir"] == str(nova.resolve())


def test_pasta_da_biblioteca_invalida(client, config, tmp_path):
    assert client.put("/settings/library-dir", json={"path": "relativa/pasta"}).status_code == 400
    assert client.put("/settings/library-dir", json={"path": str(tmp_path / "install" / "lib")}).status_code == 400
    assert client.put("/settings/library-dir", json={"path": str(config.data_dir / "x")}).status_code == 400


def test_limite_de_megapixels(client, config, monkeypatch):
    monkeypatch.setattr(type(config), "max_image_pixels", property(lambda self: 1000), raising=False)
    big = image_bytes(size=(200, 200))
    assert upload(client, big).status_code == 415
    Image.MAX_IMAGE_PIXELS = 400_000_000
