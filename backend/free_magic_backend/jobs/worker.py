"""Código executado dentro do subprocesso de cada tarefa.

Isolar a tarefa em um processo garante que:
- a API e a interface nunca travam durante processamento pesado;
- cancelar é confiável (o processo é encerrado e a memória/VRAM liberada);
- uma falha de driver ou de biblioteca nativa não derruba o backend.
"""

from __future__ import annotations

import importlib
import traceback
from pathlib import Path
from typing import Any


class _Ctx:
    def __init__(self, output_path: Path, queue: Any):
        self.output_path = output_path
        self._queue = queue

    def progress(self, fraction: float, message: str | None = None) -> None:
        self._queue.put(("progress", max(0.0, min(1.0, float(fraction))), message))


def run(entrypoint: str, input_path: str, params: dict[str, Any], output_path: str, queue: Any) -> None:
    """Alvo do multiprocessing. Escreve em `<saida>.part` e renomeia ao final (sem arquivos pela metade)."""
    final = Path(output_path)
    partial = final.with_name(final.name + ".part")
    try:
        module_name, func_name = entrypoint.split(":")
        func = getattr(importlib.import_module(module_name), func_name)
        ctx = _Ctx(partial, queue)
        result = func(input_path, params, ctx) or {}
        partial.replace(final)
        queue.put(("done", result))
    except Exception as e:
        partial.unlink(missing_ok=True)
        queue.put(("error", f"{type(e).__name__}: {e}", traceback.format_exc(limit=8)))
