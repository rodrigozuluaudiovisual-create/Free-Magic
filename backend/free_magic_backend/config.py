"""Configuração do backend, lida de variáveis de ambiente definidas pelo shell desktop.

| Variável                      | Obrigatória | Descrição                                                    |
|-------------------------------|-------------|--------------------------------------------------------------|
| FREE_MAGIC_TOKEN              | sim         | token de sessão (>= 32 caracteres)                           |
| FREE_MAGIC_PORT               | sim         | porta em 127.0.0.1                                           |
| FREE_MAGIC_DATA_DIR           | sim         | dados internos (banco, cache, temporários)                   |
| FREE_MAGIC_LIBRARY_DIR        | sim         | biblioteca padrão (o usuário pode trocar depois)             |
| FREE_MAGIC_FORBIDDEN_DIRS     | não         | pastas proibidas p/ biblioteca (ex.: instalação), sep. os.pathsep |
| FREE_MAGIC_PARENT_PID         | não         | PID do app desktop: o backend encerra quando ele sair       |
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

MIB = 1024 * 1024

# Origens das janelas do Tauri (Windows usa http(s)://tauri.localhost, macOS tauri://localhost)
# e do servidor de desenvolvimento do Vite.
DEFAULT_ORIGINS = (
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://127.0.0.1:1420",
    "http://localhost:1420",
)


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    token: str
    port: int
    data_dir: Path
    default_library_dir: Path
    host: str = "127.0.0.1"
    max_upload_bytes: int = 512 * MIB
    #: vídeos têm limite próprio (o contêiner é identificado no primeiro bloco recebido)
    max_video_upload_bytes: int = 4096 * MIB
    # Limite contra "decompression bombs" (≈ 20 000 × 20 000 px)
    max_image_pixels: int = 400_000_000
    allowed_origins: tuple[str, ...] = DEFAULT_ORIGINS
    forbidden_dirs: tuple[Path, ...] = field(default_factory=tuple)
    parent_pid: int | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "free-magic.db"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Config:
        env = dict(os.environ if env is None else env)

        def required(name: str) -> str:
            value = env.get(name, "").strip()
            if not value:
                raise ConfigError(f"variável de ambiente {name} não definida")
            return value

        token = required("FREE_MAGIC_TOKEN")
        if len(token) < 32:
            raise ConfigError("FREE_MAGIC_TOKEN deve ter pelo menos 32 caracteres")
        try:
            port = int(required("FREE_MAGIC_PORT"))
        except ValueError as e:
            raise ConfigError("FREE_MAGIC_PORT inválida") from e
        if not 1024 <= port <= 65535:
            raise ConfigError("FREE_MAGIC_PORT fora do intervalo 1024–65535")

        data_dir = Path(required("FREE_MAGIC_DATA_DIR")).expanduser()
        library_dir = Path(required("FREE_MAGIC_LIBRARY_DIR")).expanduser()
        for p in (data_dir, library_dir):
            if not p.is_absolute():
                raise ConfigError(f"caminho deve ser absoluto: {p}")

        parent_pid = None
        if env.get("FREE_MAGIC_PARENT_PID"):
            try:
                parent_pid = int(env["FREE_MAGIC_PARENT_PID"])
            except ValueError as e:
                raise ConfigError("FREE_MAGIC_PARENT_PID inválido") from e

        forbidden = tuple(
            Path(p).expanduser().resolve() for p in env.get("FREE_MAGIC_FORBIDDEN_DIRS", "").split(os.pathsep) if p
        )
        return cls(
            token=token,
            port=port,
            data_dir=data_dir,
            default_library_dir=library_dir,
            forbidden_dirs=forbidden,
            parent_pid=parent_pid,
        )

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.cache_dir, self.tmp_dir):
            d.mkdir(parents=True, exist_ok=True)
