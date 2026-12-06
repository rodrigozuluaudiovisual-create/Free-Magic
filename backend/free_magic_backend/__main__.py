"""Ponto de entrada: `python -m free_magic_backend` (executado pelo shell desktop)."""

from __future__ import annotations

import logging
import os
import sys
import threading
import time

import uvicorn

from .app import create_app
from .config import Config, ConfigError

log = logging.getLogger("free_magic")


def wait_for_process_exit(pid: int) -> None:
    """Bloqueia até o processo `pid` terminar.

    Não usa a entrada padrão: no Windows, uma thread bloqueada lendo stdin impede o `multiprocessing`
    de iniciar os subprocessos de trabalho. Em vez disso aguarda o próprio processo pai.
    """
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        synchronize = 0x00100000
        infinite = 0xFFFFFFFF
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if not handle:  # o processo já não existe
            return
        try:
            kernel32.WaitForSingleObject(handle, infinite)
        finally:
            kernel32.CloseHandle(handle)
    else:
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            except PermissionError:
                pass  # existe, mas pertence a outro usuário (não deveria acontecer)
            if os.getppid() == 1:  # fomos adotados pelo init: o pai morreu
                return
            time.sleep(1.0)


def _watch_parent(pid: int, server: uvicorn.Server) -> None:
    """Encerra quando o app desktop sai (ou trava), sem deixar processos órfãos."""
    wait_for_process_exit(pid)
    log.info("processo pai %s encerrou; desligando", pid)
    server.should_exit = True
    # Se o desligamento gracioso não terminar a tempo, força a saída.
    threading.Timer(10.0, lambda: os._exit(0)).start()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        config = Config.from_env()
    except ConfigError as e:
        print(f"[free-magic-backend] configuração inválida: {e}", file=sys.stderr)
        return 2

    app = create_app(config)
    server = uvicorn.Server(uvicorn.Config(
        app,
        host=config.host,  # sempre 127.0.0.1: nunca exposto na rede
        port=config.port,
        log_level="warning",
        access_log=False,  # não registra URLs/cabeçalhos
        ws="websockets-sansio",
        lifespan="on",
    ))

    def request_shutdown() -> None:
        server.should_exit = True

    app.state.request_shutdown = request_shutdown
    if config.parent_pid:
        threading.Thread(target=_watch_parent, args=(config.parent_pid, server), daemon=True,
                         name="parent-watch").start()
    server.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
