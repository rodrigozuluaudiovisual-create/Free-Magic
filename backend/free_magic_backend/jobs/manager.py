"""Fila de processamento.

- Uma tarefa por vez (os motores de IA disputam a mesma GPU; paralelismo virá por dispositivo na Fase 4).
- Cada tarefa roda em subprocesso `spawn` (igual em Windows e macOS).
- Progresso, conclusão e erros são persistidos no SQLite e transmitidos por WebSocket.
"""

from __future__ import annotations

import asyncio
import json
import logging
import multiprocessing as mp
import queue as queue_mod
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..db import Database, now_iso
from ..engines.catalog import MODELS
from ..library import Library, new_id
from ..security import safe_stem
from . import worker
from .tasks import TASKS

log = logging.getLogger("free_magic.jobs")

Broadcast = Callable[[dict[str, Any]], Awaitable[None]]
TERMINAL = ("completed", "failed", "cancelled")


class JobError(ValueError):
    pass


class JobNotFound(LookupError):
    pass


def _elapsed_seconds(job: dict[str, Any]) -> float | None:
    if not job.get("started_at"):
        return None
    start = datetime.fromisoformat(job["started_at"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(job["finished_at"].replace("Z", "+00:00")) if job.get("finished_at") else None
    if end is None:
        end = datetime.now(UTC)
    return round((end - start).total_seconds(), 2)


def public_job(job: dict[str, Any]) -> dict[str, Any]:
    out = dict(job)
    params = json.loads(job["params"]) if isinstance(job["params"], str) else dict(job["params"])
    # máscaras (base64) ficam no banco; a interface só precisa saber que existem
    if isinstance(params.get("mask"), str):
        params["mask"] = f"<máscara {len(params['mask']) // 1024} KB>"
    out["params"] = params
    out["elapsed_seconds"] = _elapsed_seconds(job)
    spec = TASKS.get(job["type"])
    out["label"] = spec.label if spec else job["type"]
    out["pausable"] = bool(spec and spec.pausable)
    return out


class JobManager:
    def __init__(self, db: Database, library: Library, broadcast: Broadcast,
                 model_path: Callable[[str], Path | None] | None = None,
                 runtime_ready: Callable[[], bool] | None = None, cuda_ready: Callable[[], bool] | None = None):
        self.db = db
        self.model_path = model_path or (lambda _m: None)
        self.runtime_ready = runtime_ready or (lambda: False)
        self.cuda_ready = cuda_ready or (lambda: False)
        self.library = library
        self.broadcast = broadcast
        self._wake = asyncio.Event()
        self._runner: asyncio.Task[None] | None = None
        self._current: tuple[str, mp.process.BaseProcess] | None = None
        self._cancel_requested: set[str] = set()
        self._ctx = mp.get_context("spawn")

    # --- ciclo de vida -------------------------------------------------------
    async def start(self) -> None:
        # Tarefas que estavam em execução quando o app foi fechado não podem ser retomadas.
        self.db.execute(
            "UPDATE jobs SET status='failed', error=?, finished_at=? WHERE status='running'",
            ("Interrompida: o aplicativo foi encerrado durante o processamento.", now_iso()),
        )
        self._runner = asyncio.create_task(self._loop(), name="job-runner")

    async def stop(self) -> None:
        if self._current:
            _, proc = self._current
            proc.terminate()
            proc.join(timeout=5)
        if self._runner:
            self._runner.cancel()
            try:
                await self._runner
            except asyncio.CancelledError:
                pass

    # --- operações -----------------------------------------------------------
    def get(self, job_id: str) -> dict[str, Any]:
        job = self.db.query_one("SELECT * FROM jobs WHERE id = ?", (job_id,))
        if not job:
            raise JobNotFound(job_id)
        return job

    def list(self, limit: int = 200) -> list[dict[str, Any]]:
        return self.db.query("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,))

    async def submit(self, job_type: str, input_asset_id: str | None, params: dict[str, Any],
                     retry_of: str | None = None) -> dict[str, Any]:
        spec = TASKS.get(job_type)
        if not spec:
            raise JobError(f"tipo de tarefa desconhecido: {job_type}")
        try:
            # Campos internos (caminho do modelo, limites) nunca vêm da interface
            internal = ("model_path", "base_model_path", "required_paths", "max_pixels")
            params = {k: v for k, v in params.items() if k not in internal}
            validated = spec.params_model(**params)
        except ValidationError as e:
            raise JobError(f"parâmetros inválidos: {e.errors(include_url=False)}") from e
        asset = self.library.get(input_asset_id) if input_asset_id else None
        if (spec.needs_input or input_asset_id) and not asset:
            raise JobError("arquivo de entrada não encontrado na biblioteca")
        if asset and asset["kind"] != spec.input_kind:
            raise JobError(f"esta tarefa requer {'um vídeo' if spec.input_kind == 'video' else 'uma imagem'}")
        if spec.needs_model:
            if spec.needs_cuda and not self.cuda_ready():
                raise JobError("este módulo requer uma GPU NVIDIA com o runtime CUDA instalado")
            if not self.runtime_ready():
                raise JobError("o runtime PyTorch não está instalado (AI Engine Manager)")
            if not self.model_path(spec.model(validated) or ""):
                raise JobError("o modelo escolhido não está instalado (AI Engine Manager)")

        job_id = new_id()
        self.db.execute(
            "INSERT INTO jobs(id, type, input_asset_id, file_name, model, params, status, progress, retry_of,"
            " created_at) VALUES(?,?,?,?,?,?, 'queued', 0, ?, ?)",
            (job_id, job_type, input_asset_id, asset["name"] if asset else spec.title(validated), spec.model(validated),
             validated.model_dump_json(), retry_of, now_iso()),
        )
        job = self.get(job_id)
        await self._emit(job)
        self._wake.set()
        return job

    async def cancel(self, job_id: str) -> dict[str, Any]:
        job = self.get(job_id)
        if job["status"] == "queued":
            self.db.execute(
                "UPDATE jobs SET status='cancelled', finished_at=?, message=? WHERE id=? AND status='queued'",
                (now_iso(), "Cancelada antes de iniciar", job_id),
            )
        elif job["status"] == "running":
            self._cancel_requested.add(job_id)
            if self._current and self._current[0] == job_id:
                self._current[1].terminate()
        else:
            raise JobError("a tarefa já terminou")
        job = self.get(job_id)
        await self._emit(job)
        return job

    async def retry(self, job_id: str) -> dict[str, Any]:
        job = self.get(job_id)
        if job["status"] not in ("failed", "cancelled", "completed"):
            raise JobError("só é possível reprocessar tarefas finalizadas")
        return await self.submit(job["type"], job["input_asset_id"], json.loads(job["params"]), retry_of=job_id)

    # --- execução ------------------------------------------------------------
    async def _emit(self, job: dict[str, Any]) -> None:
        try:
            await self.broadcast({"type": "job", "job": public_job(job)})
        except Exception:  # um cliente desconectado não pode afetar a fila
            log.exception("falha ao transmitir evento")

    def _next_queued(self) -> dict[str, Any] | None:
        return self.db.query_one("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1")

    async def _loop(self) -> None:
        while True:
            job = self._next_queued()
            if job is None:
                self._wake.clear()
                await self._wake.wait()
                continue
            try:
                await self._run(job)
            except Exception as e:  # nunca deixa o laço morrer
                log.exception("erro inesperado na tarefa %s", job["id"])
                self._finish(job["id"], "failed", error=f"erro interno: {e}")
                await self._emit(self.get(job["id"]))

    def _finish(self, job_id: str, status: str, *, error: str | None = None, message: str | None = None,
                output_asset_id: str | None = None) -> None:
        self.db.execute(
            "UPDATE jobs SET status=?, error=?, message=COALESCE(?, message), output_asset_id=?, finished_at=?,"
            " progress=CASE WHEN ?='completed' THEN 1 ELSE progress END WHERE id=?",
            (status, error, message, output_asset_id, now_iso(), status, job_id),
        )

    async def _run(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        spec = TASKS[job["type"]]
        params = json.loads(job["params"])
        asset = self.library.get(job["input_asset_id"])
        if job["input_asset_id"] and (not asset or not Path(asset["path"]).is_file()):
            self._finish(job_id, "failed", error="arquivo de entrada não encontrado")
            await self._emit(self.get(job_id))
            return

        validated = spec.params_model(**params)
        ext = spec.output_ext(validated)
        stem = safe_stem(asset["name"]) if asset else "geracao"
        display_name = f"{stem}_{spec.suffix(validated)}.{ext}"
        if spec.needs_model:
            model_file = self.model_path(spec.model(validated) or "")
            if not model_file:
                self._finish(job_id, "failed", error="o modelo não está mais instalado")
                await self._emit(self.get(job_id))
                return
            params = {**params, "model_path": str(model_file), "max_pixels": self.library.config.max_image_pixels}
            req = MODELS[m].requires if (m := spec.model(validated) or "") in MODELS else ()
            if req:  # ex.: UNet de inpainting usa os codificadores e o VAE do SDXL base
                base = self.model_path(req[0])
                if not base:
                    self._finish(job_id, "failed", error="o modelo base necessário não está instalado")
                    await self._emit(self.get(job_id))
                    return
                params["base_model_path"] = str(base)
                params["required_paths"] = {r: str(self.model_path(r)) for r in req}
        output = self.library.dated_dir("processed", spec.output_kind) / f"{job_id[:8]}_{display_name}"

        self.db.execute("UPDATE jobs SET status='running', started_at=?, progress=0, message=? WHERE id=?",
                        (now_iso(), "Iniciando", job_id))
        await self._emit(self.get(job_id))

        q = self._ctx.Queue()
        proc = self._ctx.Process(
            target=worker.run, args=(spec.entrypoint, asset["path"] if asset else "", params, str(output), q),
            name=f"free-magic-job-{job_id[:8]}", daemon=True,
        )
        proc.start()
        self._current = (job_id, proc)
        outcome: tuple[Any, ...] | None = None
        last_emit = 0.0
        loop = asyncio.get_running_loop()
        try:
            while outcome is None:
                try:
                    msg = q.get_nowait()
                except queue_mod.Empty:
                    if not proc.is_alive():
                        # Drena mensagens que chegaram entre a última leitura e o fim do processo
                        try:
                            msg = await loop.run_in_executor(None, lambda: q.get(timeout=0.5))
                        except queue_mod.Empty:
                            break
                    else:
                        await asyncio.sleep(0.05)
                        continue
                if msg[0] == "progress":
                    _, fraction, text = msg
                    self.db.execute("UPDATE jobs SET progress=?, message=COALESCE(?, message) WHERE id=?",
                                    (fraction, text, job_id))
                    if loop.time() - last_emit > 0.1 or fraction >= 1:
                        last_emit = loop.time()
                        await self._emit(self.get(job_id))
                else:
                    outcome = msg
        finally:
            proc.join(timeout=5)
            if proc.is_alive():
                proc.kill()
            self._current = None
            q.close()

        partial = output.with_name(output.name + ".part")
        if job_id in self._cancel_requested:
            self._cancel_requested.discard(job_id)
            partial.unlink(missing_ok=True)
            output.unlink(missing_ok=True)
            self._finish(job_id, "cancelled", message="Cancelada pelo usuário")
        elif outcome and outcome[0] == "done":
            try:
                out_asset = self.library.register_output(
                    output, parent_id=asset["id"] if asset else None, job_id=job_id, display_name=display_name)
                self._finish(job_id, "completed", message="Concluído", output_asset_id=out_asset["id"])
            except Exception as e:
                self._finish(job_id, "failed", error=f"resultado inválido: {e}")
        elif outcome and outcome[0] == "error":
            log.error("tarefa %s falhou:\n%s", job_id, outcome[2])
            self._finish(job_id, "failed", error=outcome[1])
        else:
            partial.unlink(missing_ok=True)
            self._finish(job_id, "failed",
                         error=f"o processo de trabalho terminou inesperadamente (código {proc.exitcode})")
        await self._emit(self.get(job_id))
