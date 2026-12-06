"""Tarefa lenta usada apenas nos testes de cancelamento (importada dentro do subprocesso)."""

import time


def run(input_path, params, ctx):
    for i in range(300):
        ctx.progress(i / 300, f"passo {i}")
        time.sleep(0.1)
    ctx.output_path.write_bytes(b"")
    return {}


def fail(input_path, params, ctx):
    ctx.progress(0.5, "quase")
    raise RuntimeError("falha proposital")
