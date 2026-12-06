"""Aplicação FastAPI: rotas REST, WebSocket de progresso e ciclo de vida."""

from __future__ import annotations

import asyncio
import json
import logging
import platform
import sys
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, Query, UploadFile, WebSocket, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.websockets import WebSocketDisconnect

from . import __version__
from .config import Config
from .db import Database
from .engines.manager import EngineError, EngineManager
from .jobs.manager import JobError, JobManager, JobNotFound, public_job
from .jobs.tasks import TASKS
from .library import Library, LibraryError, UploadTooLarge, public_asset
from .security import WS_SUBPROTOCOL, media_signature, media_signature_ok, require_token, websocket_token_ok

log = logging.getLogger("free_magic")


class LibraryDirIn(BaseModel):
    path: str


class RuntimeIn(BaseModel):
    variant: Literal["cu132", "cu126", "cpu", "none"]


class DownloadIn(BaseModel):
    confirm: bool = False


class JobIn(BaseModel):
    type: str
    input_asset_id: str | None = None
    params: dict[str, Any] = {}


class Hub:
    """Clientes WebSocket conectados (normalmente apenas a janela do app)."""

    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()

    async def broadcast(self, event: dict[str, Any]) -> None:
        data = json.dumps(event)
        for ws in list(self.clients):
            try:
                await ws.send_text(data)
            except Exception:
                self.clients.discard(ws)


def create_app(config: Config) -> FastAPI:
    config.ensure_dirs()
    db = Database(config.db_path)
    library = Library(db, config)
    hub = Hub()
    engines = EngineManager(db, config, hub.broadcast, lambda: library.root)
    jobs = JobManager(db, library, hub.broadcast, model_path=engines.model_path,
                      runtime_ready=lambda: engines.runtime()["ready"],
                      cuda_ready=lambda: engines.runtime()["device"] == "cuda")
    engines.jobs_busy = lambda: bool(db.query_one("SELECT 1 FROM jobs WHERE status IN ('queued','running')"))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        library.ensure_layout()
        await jobs.start()
        await engines.start()
        log.info("FREE MAGIC backend %s em http://%s:%s", __version__, config.host, config.port)
        yield
        await engines.stop()
        await jobs.stop()
        db.close()

    app = FastAPI(title="FREE MAGIC backend", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)  # sem páginas públicas de documentação
    app.state.config = config
    app.state.db = db
    app.state.library = library
    app.state.jobs = jobs
    app.state.hub = hub
    app.state.engines = engines

    # Bloqueia DNS rebinding: só aceita requisições endereçadas ao loopback.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.allowed_origins),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def limit_body_size(request, call_next):
        # Recusa uploads grandes antes de recebê-los (o limite fino é verificado também durante a gravação).
        length = request.headers.get("content-length")
        limit = max(config.max_upload_bytes, config.max_video_upload_bytes)
        if length and length.isdigit() and int(length) > limit + 1024 * 1024:
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail": "arquivo excede o limite de tamanho"}, status.HTTP_413_CONTENT_TOO_LARGE)
        return await call_next(request)

    @app.get("/health")
    def health() -> dict[str, str]:
        # Sem autenticação e sem dados: usado apenas para saber se o servidor está de pé.
        return {"status": "ok", "app": "free-magic", "version": __version__}

    api = APIRouter(dependencies=[Depends(require_token)])

    # --- sistema / configurações ----------------------------------------------
    @api.get("/system/info")
    def system_info() -> dict[str, Any]:
        return {
            "version": __version__,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "machine": platform.machine(),
            "dataDir": str(config.data_dir),
            "libraryDir": str(library.root),
            "maxUploadBytes": config.max_upload_bytes,
            "maxVideoUploadBytes": config.max_video_upload_bytes,
            "jobTypes": {k: {"label": v.label, "pausable": v.pausable} for k, v in TASKS.items()},
        }

    @api.post("/system/shutdown", status_code=status.HTTP_202_ACCEPTED)
    def shutdown() -> dict[str, str]:
        # Usado pelo app desktop ao fechar: desligamento gracioso (encerra tarefas e fecha o banco).
        request = getattr(app.state, "request_shutdown", None)
        if request is None:
            raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "desligamento remoto indisponível")
        request()
        return {"status": "shutting-down"}

    @api.put("/settings/library-dir")
    def set_library_dir(body: LibraryDirIn) -> dict[str, str]:
        try:
            return {"libraryDir": str(library.set_root(body.path))}
        except LibraryError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e

    # --- AI Engine Manager ---------------------------------------------------------
    def _engine_errors(fn):
        async def wrapper(*args, **kwargs):
            try:
                return await fn(*args, **kwargs)
            except EngineError as e:
                raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
        return wrapper

    @api.get("/engines/hardware")
    def get_hardware(refresh: bool = False) -> dict[str, Any]:
        return engines.hardware(refresh)

    @api.get("/engines/runtime")
    def get_runtime(refresh: bool = False) -> dict[str, Any]:
        return engines.runtime(refresh)

    @api.post("/engines/runtime", status_code=status.HTTP_202_ACCEPTED)
    async def install_runtime(body: RuntimeIn) -> dict[str, Any]:
        from .engines.manager import public_op
        return public_op(await _engine_errors(engines.request_runtime)(body.variant))

    @api.get("/engines")
    def list_engines() -> list[dict[str, Any]]:
        return engines.engines()

    @api.get("/models")
    def list_models() -> dict[str, Any]:
        return {"modelsDir": str(engines.models_dir), "models": engines.models()}

    @api.post("/models/{model_id}/download", status_code=status.HTTP_202_ACCEPTED)
    async def download_model(model_id: str, body: DownloadIn) -> dict[str, Any]:
        from .engines.manager import public_op
        if not body.confirm:  # a interface só envia após o usuário ver tamanho, origem e licenças
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "download requer confirmação do usuário")
        return public_op(await _engine_errors(engines.request_model)(model_id))

    @api.delete("/models/{model_id}")
    def delete_model(model_id: str) -> dict[str, str]:
        try:
            engines.delete_model(model_id)
        except EngineError as e:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(e)) from e
        return {"status": "deleted"}

    @api.put("/settings/models-dir")
    def set_models_dir(body: LibraryDirIn) -> dict[str, str]:
        try:
            return {"modelsDir": str(engines.set_models_dir(body.path))}
        except EngineError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e

    @api.get("/operations")
    def list_operations() -> list[dict[str, Any]]:
        return engines.operations()

    @api.post("/operations/{op_id}/cancel")
    async def cancel_operation(op_id: str) -> dict[str, Any]:
        from .engines.manager import public_op
        return public_op(await _engine_errors(engines.cancel)(op_id))

    # --- biblioteca --------------------------------------------------------------
    @api.post("/library/import")
    def import_file(file: UploadFile = File(...)) -> dict[str, Any]:  # noqa: B008
        try:
            asset, duplicate = library.import_stream(file.file, file.filename or "imagem")
        except UploadTooLarge as e:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, str(e)) from e
        except LibraryError as e:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(e)) from e
        return {"asset": public_asset(asset), "duplicate": duplicate}

    @api.get("/library/assets")
    def list_assets(role: Literal["original", "processed"] | None = None,
                    kind: Literal["image", "video"] | None = None,
                    limit: int = Query(500, ge=1, le=5000)) -> list[dict[str, Any]]:
        return [public_asset(a) for a in library.list(role, kind, limit)]

    def _asset_or_404(asset_id: str) -> dict[str, Any]:
        asset = library.get(asset_id)
        if not asset:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "arquivo não encontrado na biblioteca")
        return asset

    @api.get("/library/assets/{asset_id}")
    def get_asset(asset_id: str) -> dict[str, Any]:
        return public_asset(_asset_or_404(asset_id))

    def _serve(fn, asset_id: str, media_type: str | None = None) -> FileResponse:
        asset = _asset_or_404(asset_id)
        try:
            path = fn(asset)
        except FileNotFoundError as e:
            raise HTTPException(status.HTTP_410_GONE, str(e)) from e
        except LibraryError as e:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(e)) from e
        return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})

    @api.get("/library/assets/{asset_id}/file")
    def asset_file(asset_id: str) -> FileResponse:
        return _serve(library.file_path, asset_id)

    @api.get("/library/assets/{asset_id}/thumbnail")
    def asset_thumbnail(asset_id: str) -> FileResponse:
        return _serve(library.thumbnail, asset_id, "image/jpeg")

    @api.get("/library/assets/{asset_id}/video-info")
    def asset_video_info(asset_id: str) -> dict[str, Any]:
        asset = _asset_or_404(asset_id)
        try:
            return library.video_info(asset)
        except FileNotFoundError as e:
            raise HTTPException(status.HTTP_410_GONE, str(e)) from e
        except LibraryError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e

    @api.post("/library/assets/{asset_id}/media-url")
    def asset_media_url(asset_id: str) -> dict[str, str]:
        """URL assinada para o player de vídeo (a tag <video> não envia o cabeçalho Authorization)."""
        import time

        asset = _asset_or_404(asset_id)
        if asset["kind"] != "video":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "o arquivo não é um vídeo")
        expires = int(time.time()) + 6 * 3600
        sig = media_signature(config.token, asset_id, expires)
        return {"url": f"/media/{asset_id}?exp={expires}&sig={sig}"}

    @api.get("/library/assets/{asset_id}/preview")
    def asset_preview(asset_id: str) -> FileResponse:
        return _serve(library.preview, asset_id)

    # --- fila ------------------------------------------------------------------
    def _job_errors(fn):
        async def wrapper(*args, **kwargs):
            try:
                return public_job(await fn(*args, **kwargs))
            except JobNotFound as e:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "tarefa não encontrada") from e
            except JobError as e:
                raise HTTPException(status.HTTP_409_CONFLICT if "terminou" in str(e) or "finalizadas" in str(e)
                                    else status.HTTP_400_BAD_REQUEST, str(e)) from e
        return wrapper

    @api.post("/jobs", status_code=status.HTTP_201_CREATED)
    async def create_job(body: JobIn) -> dict[str, Any]:
        return await _job_errors(jobs.submit)(body.type, body.input_asset_id, body.params)

    @api.get("/jobs")
    def list_jobs(limit: int = Query(200, ge=1, le=2000)) -> list[dict[str, Any]]:
        return [public_job(j) for j in jobs.list(limit)]

    @api.get("/jobs/{job_id}")
    async def get_job(job_id: str) -> dict[str, Any]:
        async def _get(i):
            return jobs.get(i)
        return await _job_errors(_get)(job_id)

    @api.post("/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str) -> dict[str, Any]:
        return await _job_errors(jobs.cancel)(job_id)

    @api.post("/jobs/{job_id}/retry", status_code=status.HTTP_201_CREATED)
    async def retry_job(job_id: str) -> dict[str, Any]:
        return await _job_errors(jobs.retry)(job_id)

    app.include_router(api)

    @app.get("/media/{asset_id}")
    def media(asset_id: str, exp: int = Query(...), sig: str = Query(..., max_length=128)) -> FileResponse:
        """Reprodução de vídeo com suporte a Range; autorizada por URL assinada, de curta duração."""
        if not media_signature_ok(config.token, asset_id, exp, sig):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "link de reprodução inválido ou expirado")
        asset = library.get(asset_id)
        if not asset or asset["kind"] != "video":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "vídeo não encontrado")
        try:
            path = library.preview(asset)
        except FileNotFoundError as e:
            raise HTTPException(status.HTTP_410_GONE, str(e)) from e
        except LibraryError as e:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(e)) from e
        media_type = "video/webm" if asset["format"] == "WEBM" else "video/mp4"
        return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})

    # --- WebSocket ---------------------------------------------------------------
    @app.websocket("/ws/jobs")
    async def ws_jobs(ws: WebSocket) -> None:
        if not websocket_token_ok(ws):
            await ws.close(code=4401)  # 4401: não autorizado
            return
        await ws.accept(subprotocol=WS_SUBPROTOCOL)
        hub.clients.add(ws)
        try:
            await ws.send_text(json.dumps({"type": "hello", "version": __version__}))
            while True:  # o cliente não envia comandos; apenas mantém a conexão
                await ws.receive_text()
        except (WebSocketDisconnect, asyncio.CancelledError):
            pass
        finally:
            hub.clients.discard(ws)

    return app
