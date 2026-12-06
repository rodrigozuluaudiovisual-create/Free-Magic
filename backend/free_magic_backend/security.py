"""Autenticação por token de sessão e utilitários de validação de caminhos/nomes."""

from __future__ import annotations

import hmac
import re
import unicodedata
from pathlib import Path

from fastapi import HTTPException, Request, WebSocket, status

WS_SUBPROTOCOL = "freemagic"


def token_matches(expected: str, provided: str | None) -> bool:
    if not provided:
        return False
    return hmac.compare_digest(expected.encode(), provided.encode())


def require_token(request: Request) -> None:
    """Dependência FastAPI: exige `Authorization: Bearer <token>`."""
    expected: str = request.app.state.config.token
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not token_matches(expected, value.strip()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token inválido", headers={"WWW-Authenticate": "Bearer"})


def media_signature(token: str, asset_id: str, expires: int) -> str:
    """Assinatura HMAC de uma URL de reprodução: vale só para um arquivo e até `expires` (epoch)."""
    import hashlib

    return hmac.new(token.encode(), f"media:{asset_id}:{expires}".encode(), hashlib.sha256).hexdigest()


def media_signature_ok(token: str, asset_id: str, expires: int, signature: str) -> bool:
    import time

    if expires < time.time():
        return False
    return hmac.compare_digest(media_signature(token, asset_id, expires), signature)


def websocket_token_ok(ws: WebSocket) -> bool:
    """WebSockets de navegador não enviam cabeçalhos customizados: o token vai como subprotocolo
    (`new WebSocket(url, ["freemagic", token])`). Nunca na URL, para não aparecer em logs."""
    expected: str = ws.app.state.config.token
    offered = [p.strip() for p in ws.headers.get("sec-websocket-protocol", "").split(",") if p.strip()]
    return WS_SUBPROTOCOL in offered and any(token_matches(expected, p) for p in offered if p != WS_SUBPROTOCOL)


_UNSAFE = re.compile(r"[^\w.\- ]+", re.UNICODE)
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_stem(filename: str, max_len: int = 80) -> str:
    """Nome de arquivo seguro em Windows e macOS: sem diretórios, sem caracteres reservados."""
    name = Path(filename.replace("\\", "/")).name  # remove qualquer componente de diretório
    stem = Path(name).stem
    stem = unicodedata.normalize("NFC", stem)
    stem = _UNSAFE.sub("_", stem).strip(" ._")
    if not stem or stem.upper() in _WINDOWS_RESERVED:
        stem = "arquivo"
    return stem[:max_len]


def is_within(path: Path, root: Path) -> bool:
    """True se `path` (resolvido) está dentro de `root` (resolvido)."""
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False
