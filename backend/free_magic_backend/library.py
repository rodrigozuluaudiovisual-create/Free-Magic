"""Biblioteca interna: organiza originais, processados, projetos e workflows na pasta escolhida pelo usuário.

Estrutura dentro da raiz da biblioteca:

    originals/images/AAAA-MM/   originals/videos/AAAA-MM/
    processed/images/AAAA-MM/   processed/videos/AAAA-MM/
    projects/                   workflows/
"""

from __future__ import annotations

import hashlib
import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from .config import Config
from .db import Database, now_iso
from .media import BROWSER_FORMATS, EXTENSIONS, InvalidImage, inspect_image, make_preview, make_thumbnail
from .security import is_within, safe_stem
from .video import (
    BROWSER_VIDEO_FORMATS,
    VIDEO_EXTENSIONS,
    InvalidVideo,
    inspect_video,
    sniff_video,
    video_thumbnail,
)

LIBRARY_SUBDIRS = (
    "originals/images",
    "originals/videos",
    "processed/images",
    "processed/videos",
    "projects",
    "workflows",
)
CHUNK = 1024 * 1024


class LibraryError(ValueError):
    pass


class UploadTooLarge(LibraryError):
    pass


def new_id() -> str:
    return uuid.uuid4().hex


class Library:
    def __init__(self, db: Database, config: Config):
        self.db = db
        self.config = config

    # --- raiz da biblioteca -------------------------------------------------
    @property
    def root(self) -> Path:
        stored = self.db.get_setting("library_dir")
        return Path(stored) if stored else self.config.default_library_dir

    def ensure_layout(self, root: Path | None = None) -> None:
        root = root or self.root
        for sub in LIBRARY_SUBDIRS:
            (root / sub).mkdir(parents=True, exist_ok=True)

    def validate_root(self, path_str: str) -> Path:
        path = Path(path_str).expanduser()
        if not path.is_absolute():
            raise LibraryError("o caminho da biblioteca deve ser absoluto")
        path = path.resolve()
        for forbidden in self.config.forbidden_dirs:
            if is_within(path, forbidden) or is_within(forbidden, path):
                raise LibraryError("a biblioteca não pode ficar na pasta de instalação do aplicativo")
        if is_within(path, self.config.data_dir):
            raise LibraryError("a biblioteca não pode ficar dentro da pasta de dados internos do aplicativo")
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / f".free-magic-write-test-{uuid.uuid4().hex[:8]}"
            probe.write_bytes(b"ok")
            probe.unlink()
        except OSError as e:
            raise LibraryError(f"sem permissão de escrita em {path}: {e.strerror or e}") from e
        return path

    def set_root(self, path_str: str) -> Path:
        path = self.validate_root(path_str)
        self.ensure_layout(path)
        self.db.set_setting("library_dir", str(path))
        return path

    def dated_dir(self, role: str, kind: str) -> Path:
        d = self.root / role / f"{kind}s" / datetime.now().strftime("%Y-%m")
        d.mkdir(parents=True, exist_ok=True)
        return d

    # --- importação --------------------------------------------------------
    def import_stream(self, stream: BinaryIO, filename: str) -> tuple[dict[str, Any], bool]:
        """Importa uma imagem ou vídeo enviado pela interface. Retorna (asset, já_existia)."""
        self.config.tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.config.tmp_dir / f"upload-{uuid.uuid4().hex}"
        digest = hashlib.sha256()
        size = 0
        limit = self.config.max_upload_bytes
        try:
            with tmp.open("wb") as out:
                while chunk := stream.read(CHUNK):
                    if size == 0 and sniff_video(chunk[:64]):
                        limit = self.config.max_video_upload_bytes
                    size += len(chunk)
                    if size > limit:
                        limit_mb = limit // (1024 * 1024)
                        raise UploadTooLarge(f"arquivo excede o limite de {limit_mb} MB")
                    digest.update(chunk)
                    out.write(chunk)
            if size == 0:
                raise LibraryError("arquivo vazio")

            with tmp.open("rb") as f:
                kind = "video" if sniff_video(f.read(64)) else "image"
            info = inspect_video(tmp) if kind == "video" else inspect_image(tmp, self.config.max_image_pixels)
            sha = digest.hexdigest()

            existing = self.db.query_one(
                "SELECT * FROM assets WHERE sha256 = ? AND role = 'original' ORDER BY created_at LIMIT 1", (sha,)
            )
            if existing and Path(existing["path"]).is_file():
                return existing, True

            self.ensure_layout()
            asset_id = new_id()
            ext = (VIDEO_EXTENSIONS if kind == "video" else EXTENSIONS)[info.format]
            name = f"{safe_stem(filename)}.{ext}"
            dest = self.dated_dir("originals", kind) / f"{asset_id[:8]}_{name}"
            shutil.move(str(tmp), dest)
            asset = self._insert_asset(asset_id, kind, "original", dest, name, info.format, info.width,
                                       info.height, size, sha)
            return asset, False
        except (InvalidImage, InvalidVideo) as e:
            raise LibraryError(str(e)) from e
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    def register_output(self, path: Path, *, parent_id: str | None, job_id: str, display_name: str) -> dict[str, Any]:
        """Registra na biblioteca um arquivo gerado por uma tarefa da fila."""
        with path.open("rb") as f:
            kind = "video" if sniff_video(f.read(64)) else "image"
        info = inspect_video(path) if kind == "video" else inspect_image(path, self.config.max_image_pixels)
        digest = hashlib.sha256()
        with path.open("rb") as f:
            while chunk := f.read(CHUNK):
                digest.update(chunk)
        return self._insert_asset(new_id(), kind, "processed", path, display_name, info.format, info.width,
                                  info.height, path.stat().st_size, digest.hexdigest(), parent_id, job_id)

    def _insert_asset(self, asset_id, kind, role, path: Path, name, fmt, width, height, size, sha,
                      parent_id=None, job_id=None) -> dict[str, Any]:
        self.db.execute(
            "INSERT INTO assets(id, kind, role, path, name, format, width, height, size_bytes, sha256, parent_id,"
            " job_id, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (asset_id, kind, role, str(path), name, fmt, width, height, size, sha, parent_id, job_id, now_iso()),
        )
        return self.get(asset_id)  # type: ignore[return-value]

    # --- consulta ----------------------------------------------------------
    def get(self, asset_id: str) -> dict[str, Any] | None:
        return self.db.query_one("SELECT * FROM assets WHERE id = ?", (asset_id,))

    def list(self, role: str | None = None, kind: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM assets WHERE 1=1", []
        if role:
            sql += " AND role = ?"
            args.append(role)
        if kind:
            sql += " AND kind = ?"
            args.append(kind)
        sql += " ORDER BY created_at DESC LIMIT ?"
        args.append(limit)
        return self.db.query(sql, args)

    def file_path(self, asset: dict[str, Any]) -> Path:
        path = Path(asset["path"])
        if not path.is_file():
            raise FileNotFoundError(f"arquivo não encontrado: {asset['name']}")
        return path

    def video_info(self, asset: dict[str, Any]) -> dict[str, Any]:
        if asset["kind"] != "video":
            raise LibraryError("o arquivo não é um vídeo")
        return inspect_video(self.file_path(asset)).public()

    def thumbnail(self, asset: dict[str, Any]) -> Path:
        dst = self.config.cache_dir / "thumbs" / f"{asset['id']}.jpg"
        if not dst.exists():
            if asset["kind"] == "video":
                video_thumbnail(self.file_path(asset), dst)
            else:
                make_thumbnail(self.file_path(asset), dst)
        return dst

    def preview(self, asset: dict[str, Any]) -> Path:
        """Arquivo exibível pelo WebView: o próprio original ou um PNG gerado (TIFF)."""
        if asset["kind"] == "video":
            if asset["format"] not in BROWSER_VIDEO_FORMATS:
                raise LibraryError("este contêiner não é reproduzido na interface; processe-o para gerar um MP4")
            return self.file_path(asset)
        if asset["format"] in BROWSER_FORMATS:
            return self.file_path(asset)
        dst = self.config.cache_dir / "previews" / f"{asset['id']}.png"
        if not dst.exists():
            make_preview(self.file_path(asset), dst)
        return dst


def public_asset(asset: dict[str, Any]) -> dict[str, Any]:
    """Representação enviada à interface (inclui o caminho: a UI mostra onde o arquivo foi salvo)."""
    out = dict(asset)
    out["exists"] = os.path.isfile(asset["path"])
    return out
