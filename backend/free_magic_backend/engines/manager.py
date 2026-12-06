"""AI Engine Manager: hardware, runtime PyTorch, modelos e operações de instalação.

Operações (download de modelo, instalação do runtime) rodam uma por vez em uma thread, com progresso
transmitido pelo WebSocket (`{"type": "operation", ...}`) e cancelamento a qualquer momento.

- Modelos: download só de hosts permitidos (inclusive após redirecionamentos), retomável (`.part`),
  verificado por tamanho e SHA-256 antes de ser aceito.
- Runtime: `uv sync --frozen --extra <variante>` — versões e hashes fixados no `uv.lock`.
  A variante instalada fica em `<dados>/runtime.json`, lido também pelo app desktop ao sincronizar.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import psutil

from .. import __version__
from ..config import Config
from ..db import Database, now_iso
from ..security import is_within
from . import hardware
from .catalog import ALLOWED_HOST_SUFFIXES, ALLOWED_HOSTS, ENGINES, MODELS, RUNTIME_VARIANTS, ModelSpec

log = logging.getLogger("free_magic.engines")
CHUNK = 1024 * 1024
BACKEND_DIR = Path(__file__).resolve().parents[2]

Broadcast = Callable[[dict[str, Any]], Awaitable[None]]


class EngineError(ValueError):
    pass


class Cancelled(Exception):
    pass


class _AllowlistRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_url(url: str) -> None:
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not (host in ALLOWED_HOSTS or host.endswith(ALLOWED_HOST_SUFFIXES)):
        raise EngineError(f"origem de download não permitida: {u.scheme}://{u.hostname}")


_opener = urllib.request.build_opener(_AllowlistRedirect)


def public_op(op: dict[str, Any]) -> dict[str, Any]:
    return {k: op[k] for k in ("id", "kind", "target", "label", "status", "bytes_done", "bytes_total",
                                "message", "error", "created_at", "started_at", "finished_at")}


class EngineManager:
    def __init__(self, db: Database, config: Config, broadcast: Broadcast, library_root: Callable[[], Path]):
        self.db = db
        self.config = config
        self.broadcast = broadcast
        self.library_root = library_root
        self._hw: dict[str, Any] | None = None
        self._torch: dict[str, Any] | None | bool = False  # False = ainda não consultado
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._cancel: set[str] = set()
        self._proc: subprocess.Popen | None = None
        self.jobs_busy: Callable[[], bool] = lambda: False

    # --- ciclo de vida --------------------------------------------------------
    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self.db.execute("UPDATE operations SET status='failed', error='interrompida (o app foi fechado)',"
                        " finished_at=? WHERE status IN ('queued','running')", (now_iso(),))
        self._task = asyncio.create_task(self._run_loop(), name="engine-operations")

    async def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
        for op in self.db.query("SELECT id FROM operations WHERE status='running'"):
            self._cancel.add(op["id"])
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                log.debug("laço de operações encerrado")

    # --- pastas -------------------------------------------------------------
    @property
    def models_dir(self) -> Path:
        saved = self.db.get_setting("models_dir")
        return Path(saved) if saved else self.config.data_dir / "models"

    def set_models_dir(self, path_str: str) -> Path:
        path = Path(path_str).expanduser()
        if not path.is_absolute():
            raise EngineError("o caminho deve ser absoluto")
        path = path.resolve()
        for forbidden in self.config.forbidden_dirs:
            if is_within(path, forbidden) or is_within(forbidden, path):
                raise EngineError("os modelos não podem ficar na pasta de instalação do aplicativo")
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / f".free-magic-write-test-{uuid.uuid4().hex[:8]}"
            probe.write_bytes(b"ok")
            probe.unlink()
        except OSError as e:
            raise EngineError(f"sem permissão de escrita em {path}: {e.strerror or e}") from e
        self.db.set_setting("models_dir", str(path))
        return path

    # --- hardware e runtime -------------------------------------------------
    def hardware(self, refresh: bool = False) -> dict[str, Any]:
        if self._hw is None or refresh:
            self._hw = hardware.detect({"library": self.library_root(), "models": self.models_dir,
                                        "data": self.config.data_dir})
        return self._hw

    @property
    def runtime_state_path(self) -> Path:
        return self.config.data_dir / "runtime.json"

    def installed_variant(self) -> str | None:
        try:
            v = json.loads(self.runtime_state_path.read_text("utf-8")).get("torch_variant")
            return v if v in RUNTIME_VARIANTS else None
        except (OSError, ValueError):
            return None

    def torch_info(self, refresh: bool = False) -> dict[str, Any] | None:
        if self._torch is False or refresh:
            self._torch = hardware.probe_torch(BACKEND_DIR)
        return self._torch  # type: ignore[return-value]

    def uv_path(self) -> str | None:
        p = os.environ.get("FREE_MAGIC_UV")
        return p if p and Path(p).is_file() else shutil.which("uv")

    def runtime(self, refresh: bool = False) -> dict[str, Any]:
        torch = self.torch_info(refresh)
        rec = self.hardware()["recommendation"]
        ready = bool(torch and "error" not in torch)
        device = None
        if ready:
            device = "cuda" if torch.get("cudaAvailable") else "cpu"
        return {
            "installedVariant": self.installed_variant(),
            "torch": torch,
            "ready": ready,
            "device": device,
            "recommended": rec,
            "uvAvailable": self.uv_path() is not None,
            "variants": [{"id": v.id, "label": v.label, "device": v.device, "downloadBytes": v.download_bytes,
                          "note": v.note, "recommended": v.id == rec["variant"]} for v in RUNTIME_VARIANTS.values()],
        }

    # --- modelos -------------------------------------------------------------
    def _installed_row(self, model_id: str) -> dict[str, Any] | None:
        return self.db.query_one("SELECT * FROM installed_models WHERE model_id=?", (model_id,))

    def model_path(self, model_id: str) -> Path | None:
        """Caminho do arquivo principal se o modelo está instalado e íntegro (tamanho confere)."""
        spec = MODELS.get(model_id)
        row = self._installed_row(model_id)
        if not spec or not row or not all(self.model_path(r) for r in spec.requires):
            return None
        base = Path(row["dir"])
        for f in spec.files:
            p = base / f.filename
            if not p.is_file() or p.stat().st_size != f.size:
                return None
        return base if spec.kind == "folder" else base / spec.files[0].filename

    def models(self) -> list[dict[str, Any]]:
        active = {o["target"]: o for o in self.db.query(
            "SELECT * FROM operations WHERE kind='model_download' AND status IN ('queued','running')")}
        out = []
        for m in MODELS.values():
            path = self.model_path(m.id)
            row = self._installed_row(m.id)
            missing = [MODELS[r].name for r in m.requires if not self.model_path(r)]
            out.append({
                "id": m.id, "engine": m.engine, "engineName": ENGINES[m.engine].name, "name": m.name,
                "description": m.description, "version": m.version, "scale": m.scale, "size": m.size,
                "codeLicense": m.code_license, "weightsLicense": m.weights_license, "licenseUrl": m.license_url,
                "commercialUse": m.commercial_use, "verifiedAt": m.verified_at, "tags": list(m.tags),
                "source": urlparse(m.files[0].url).hostname,
                "installed": path is not None,
                "broken": row is not None and path is None and not missing,
                "requires": list(m.requires), "requiresMissing": missing,
                "path": str(path if m.kind == "folder" else path.parent) if path else None,
                "kind": m.kind, "licenseNote": m.license_note, "minVramGb": m.min_vram_gb,
                "operation": public_op(active[m.id]) if m.id in active else None,
            })
        return out

    def delete_model(self, model_id: str) -> None:
        spec = MODELS.get(model_id)
        row = self._installed_row(model_id)
        if not spec or not row:
            raise EngineError("modelo não instalado")
        base = Path(row["dir"])
        for f in spec.files:
            (base / f.filename).unlink(missing_ok=True)
        for d in sorted({(base / f.filename).parent for f in spec.files}, key=lambda p: len(p.parts), reverse=True):
            try:
                d.rmdir()
            except OSError:
                log.debug("pasta não vazia: %s", d)
        self.db.execute("DELETE FROM installed_models WHERE model_id=?", (model_id,))

    def engines(self) -> list[dict[str, Any]]:
        rt = self.runtime()
        out = []
        for e in ENGINES.values():
            installed = [m.id for m in MODELS.values() if m.engine == e.id and self.model_path(m.id)]
            if not rt["ready"]:
                state, note = "needs_runtime", "Instale o runtime PyTorch."
            elif e.id == "diffusers" and rt["device"] != "cuda":
                state, note = "unsupported", "Requer GPU NVIDIA com o runtime CUDA (no processador seria impraticável)."
            elif not installed:
                state, note = "needs_model", "Baixe pelo menos um modelo."
            else:
                state = "ready"
                note = "GPU NVIDIA (CUDA)" if rt["device"] == "cuda" else "Processador (lento)"
            out.append({"id": e.id, "name": e.name, "description": e.description, "module": e.module,
                        "codeLicense": e.code_license, "homepage": e.homepage, "state": state, "note": note,
                        "installedModels": installed})
        return out

    # --- operações --------------------------------------------------------------
    def operations(self, limit: int = 50) -> list[dict[str, Any]]:
        return [public_op(o) for o in self.db.query(
            "SELECT * FROM operations ORDER BY created_at DESC LIMIT ?", (limit,))]

    def _get_op(self, op_id: str) -> dict[str, Any]:
        op = self.db.query_one("SELECT * FROM operations WHERE id=?", (op_id,))
        if not op:
            raise EngineError("operação não encontrada")
        return op

    def _active(self, kind: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM operations WHERE status IN ('queued','running')"
        return self.db.query(sql + (" AND kind=?" if kind else ""), (kind,) if kind else ())

    async def _new_op(self, kind: str, target: str, label: str, total: int | None) -> dict[str, Any]:
        op_id = uuid.uuid4().hex
        self.db.execute("INSERT INTO operations(id, kind, target, label, status, bytes_done, bytes_total,"
                        " created_at) VALUES(?,?,?,?, 'queued', 0, ?, ?)",
                        (op_id, kind, target, label, total, now_iso()))
        op = self._get_op(op_id)
        await self._emit(op)
        self._wake.set()
        return op

    async def request_model(self, model_id: str) -> dict[str, Any]:
        spec = MODELS.get(model_id)
        if not spec:
            raise EngineError("modelo desconhecido")
        if self.model_path(model_id):
            raise EngineError("o modelo já está instalado")
        if missing := [MODELS[r].name for r in spec.requires if not self.model_path(r)]:
            raise EngineError("instale antes: " + ", ".join(missing))
        if any(o["target"] == model_id for o in self._active("model_download")):
            raise EngineError("o download deste modelo já está em andamento")
        free = hardware.disk(self.models_dir)["free"]
        if free is not None and free < spec.size + 200 * 1024 * 1024:
            raise EngineError("espaço insuficiente no disco da pasta de modelos")
        return await self._new_op("model_download", model_id, spec.name, spec.size)

    async def request_runtime(self, variant: str) -> dict[str, Any]:
        if variant != "none" and variant not in RUNTIME_VARIANTS:
            raise EngineError("variante desconhecida")
        if not self.uv_path():
            raise EngineError("o instalador de pacotes (uv) não foi encontrado")
        if self._active("runtime_install"):
            raise EngineError("já existe uma instalação do runtime em andamento")
        if self.jobs_busy():
            raise EngineError("aguarde as tarefas da fila terminarem antes de alterar o runtime")
        if variant == "none":
            return await self._new_op("runtime_install", "none", "Remover runtime PyTorch", None)
        v = RUNTIME_VARIANTS[variant]
        return await self._new_op("runtime_install", variant, v.label, v.download_bytes)

    async def cancel(self, op_id: str) -> dict[str, Any]:
        op = self._get_op(op_id)
        if op["status"] == "queued":
            self.db.execute("UPDATE operations SET status='cancelled', finished_at=? WHERE id=?", (now_iso(), op_id))
        elif op["status"] == "running":
            self._cancel.add(op_id)
            if op["kind"] == "runtime_install" and self._proc and self._proc.poll() is None:
                self._proc.terminate()
        else:
            raise EngineError("a operação já terminou")
        op = self._get_op(op_id)
        await self._emit(op)
        return op

    async def _emit(self, op: dict[str, Any]) -> None:
        try:
            await self.broadcast({"type": "operation", "operation": public_op(op)})
        except Exception:
            log.exception("falha ao transmitir operação")

    def _emit_threadsafe(self, op_id: str) -> None:
        if self._loop:
            asyncio.run_coroutine_threadsafe(self._emit(self._get_op(op_id)), self._loop)

    def _update(self, op_id: str, **fields: Any) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE operations SET {cols} WHERE id=?", (*fields.values(), op_id))  # noqa: S608

    async def _run_loop(self) -> None:
        while True:
            op = self.db.query_one("SELECT * FROM operations WHERE status='queued' ORDER BY created_at LIMIT 1")
            if op is None:
                self._wake.clear()
                await self._wake.wait()
                continue
            self._update(op["id"], status="running", started_at=now_iso(), message="Iniciando")
            await self._emit(self._get_op(op["id"]))
            try:
                if op["kind"] == "model_download":
                    await asyncio.to_thread(self._download_model, op["id"], MODELS[op["target"]])
                else:
                    await asyncio.to_thread(self._install_runtime, op["id"], op["target"])
                self._update(op["id"], status="completed", finished_at=now_iso(), message="Concluído")
            except Cancelled:
                self._update(op["id"], status="cancelled", finished_at=now_iso(), message="Cancelada pelo usuário")
            except Exception as e:
                log.exception("operação %s falhou", op["id"])
                self._update(op["id"], status="failed", finished_at=now_iso(), error=str(e))
            finally:
                self._cancel.discard(op["id"])
            await self._emit(self._get_op(op["id"]))

    # --- download de modelos (thread) ------------------------------------------
    def _download_model(self, op_id: str, spec: ModelSpec) -> None:
        target_dir = self.models_dir / spec.engine / spec.id
        target_dir.mkdir(parents=True, exist_ok=True)
        done_before = 0
        for f in spec.files:
            final = target_dir / f.filename
            final.parent.mkdir(parents=True, exist_ok=True)
            if final.is_file() and final.stat().st_size == f.size and _sha256(final) == f.sha256:
                done_before += f.size
                continue
            self._fetch(op_id, f.url, final, f.size, f.sha256, done_before, spec.size)
            done_before += f.size
        self.db.execute(
            "INSERT INTO installed_models(model_id, version, dir, files, size_bytes, installed_at) VALUES(?,?,?,?,?,?)"
            " ON CONFLICT(model_id) DO UPDATE SET version=excluded.version, dir=excluded.dir, files=excluded.files,"
            " size_bytes=excluded.size_bytes, installed_at=excluded.installed_at",
            (spec.id, spec.version, str(target_dir),
             json.dumps([{"name": f.filename, "sha256": f.sha256, "size": f.size} for f in spec.files]),
             spec.size, now_iso()),
        )

    def _fetch(self, op_id: str, url: str, final: Path, size: int, sha256: str, offset: int, total: int) -> None:
        check_url(url)
        part = final.with_name(final.name + ".part")
        digest = hashlib.sha256()
        have = part.stat().st_size if part.is_file() else 0
        if have > size:
            part.unlink()
            have = 0
        if have:
            with part.open("rb") as fh:
                while chunk := fh.read(CHUNK):
                    digest.update(chunk)
        headers = {"User-Agent": f"FREE-MAGIC/{__version__}"}
        if have:
            headers["Range"] = f"bytes={have}-"
        req = urllib.request.Request(url, headers=headers)  # noqa: S310 — URL validada pela lista permitida
        try:
            resp = _opener.open(req, timeout=60)
        except urllib.error.HTTPError as e:
            if e.code == 416 and have == size:
                resp = None
            else:
                raise EngineError(f"falha no download (HTTP {e.code})") from e
        except urllib.error.URLError as e:
            raise EngineError(f"sem conexão com {urlparse(url).hostname}: {e.reason}") from e
        if resp is not None:
            with resp:
                if have and resp.status != 206:  # servidor ignorou o Range: recomeça
                    have = 0
                    digest = hashlib.sha256()
                mode = "ab" if have else "wb"
                last = 0.0
                with part.open(mode) as out:
                    while True:
                        if op_id in self._cancel:
                            raise Cancelled
                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        out.write(chunk)
                        digest.update(chunk)
                        have += len(chunk)
                        if have > size:
                            raise EngineError("o arquivo recebido é maior que o esperado")
                        now = time.monotonic()
                        if now - last > 0.25:
                            last = now
                            self._update(op_id, bytes_done=offset + have, message=f"Baixando {final.name}")
                            self._emit_threadsafe(op_id)
        if have != size:
            raise EngineError(f"download incompleto ({have} de {size} bytes); tente novamente para retomar")
        self._update(op_id, bytes_done=offset + have, message="Verificando SHA-256")
        self._emit_threadsafe(op_id)
        if digest.hexdigest() != sha256:
            part.unlink(missing_ok=True)
            raise EngineError("checksum SHA-256 não confere; o arquivo foi descartado")
        part.replace(final)

    # --- runtime (thread) ------------------------------------------------------------
    def _install_runtime(self, op_id: str, variant: str) -> None:
        uv = self.uv_path()
        if not uv:
            raise EngineError("uv não encontrado")
        args = [uv, "sync", "--frozen", "--project", str(BACKEND_DIR)]
        if os.environ.get("FREE_MAGIC_RUNTIME_MODE") == "bundled":
            args.append("--no-dev")
        if variant != "none":
            args += ["--extra", variant]
        total = RUNTIME_VARIANTS[variant].download_bytes if variant != "none" else None
        net0 = psutil.net_io_counters().bytes_recv
        self._proc = subprocess.Popen(  # noqa: S603 — argumentos fixos, nenhum vindo de texto do usuário
            args, cwd=str(BACKEND_DIR), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", creationflags=hardware.NO_WINDOW,
            env={**os.environ, "NO_COLOR": "1"},
        )
        lines: list[str] = []
        stop = threading.Event()

        def report() -> None:  # progresso estimado pelo tráfego de rede recebido
            while not stop.wait(0.5):
                received = psutil.net_io_counters().bytes_recv - net0
                if total:
                    self._update(op_id, bytes_done=min(received, int(total * 0.99)))
                    self._emit_threadsafe(op_id)

        reporter = threading.Thread(target=report, daemon=True)
        reporter.start()
        try:
            assert self._proc.stdout is not None
            for line in self._proc.stdout:
                line = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
                if line:
                    lines.append(line)
                    self._update(op_id, message=line[:200])
                    self._emit_threadsafe(op_id)
            code = self._proc.wait()
        finally:
            stop.set()
            reporter.join(timeout=2)
        if op_id in self._cancel:
            raise Cancelled
        if code != 0:
            raise EngineError("uv sync falhou: " + " | ".join(lines[-4:]))
        state = {"torch_variant": None if variant == "none" else variant}
        self.runtime_state_path.write_text(json.dumps(state), "utf-8")
        if total:
            self._update(op_id, bytes_done=total)
        self._torch = False  # consulta de novo na próxima leitura


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()
