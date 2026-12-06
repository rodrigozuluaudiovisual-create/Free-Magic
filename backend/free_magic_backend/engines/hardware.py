"""Detecção de hardware no Windows: CPU, memória, GPUs, aceleração disponível e espaço em disco.

O PyTorch **não** é importado no processo da API (ocupa centenas de MB de RAM): quando instalado, ele é
consultado em um subprocesso curto (`torch_probe`).
"""

from __future__ import annotations

import csv
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import psutil

NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: sem janela de console
GPU_CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
VENDORS = {"10DE": "NVIDIA", "1002": "AMD", "8086": "Intel"}

# Requisitos das variantes CUDA do PyTorch no Windows (notas de versão da NVIDIA / PyTorch)
CUDA13_MIN_DRIVER = (580, 88)
CUDA13_MIN_CC = (7, 5)
CUDA12_MIN_DRIVER = (528, 33)
CUDA12_MIN_CC = (5, 0)


def run_quiet(args: list[str], timeout: float = 15, **kw: Any) -> subprocess.CompletedProcess[str] | None:
    """Executa um programa (lista de argumentos, nunca shell) sem abrir janela; None se falhar."""
    try:
        return subprocess.run(  # noqa: S603
            args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=NO_WINDOW, stdin=subprocess.DEVNULL, check=False, **kw,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _version_tuple(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.strip().split("."))
    except ValueError:
        return (0,)


def cpu_name() -> str:
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    return platform.processor() or platform.machine()


def nvidia_smi_path() -> str | None:
    found = shutil.which("nvidia-smi")
    if found:
        return found
    candidate = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
    return str(candidate) if candidate.is_file() else None


def nvidia_gpus() -> list[dict[str, Any]]:
    exe = nvidia_smi_path()
    if not exe:
        return []
    fields = ["name", "memory.total", "memory.free", "driver_version", "compute_cap"]
    res = run_quiet([exe, f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits"])
    if res is None or res.returncode != 0:  # drivers antigos não conhecem compute_cap
        fields = fields[:-1]
        res = run_quiet([exe, f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits"])
    if res is None or res.returncode != 0:
        return []
    gpus = []
    for row in csv.reader(res.stdout.strip().splitlines()):
        values = dict(zip(fields, (c.strip() for c in row), strict=False))
        def mib(key: str, values: dict[str, str] = values) -> int | None:
            v = values.get(key, "")
            return int(float(v)) * 1024 * 1024 if v.replace(".", "", 1).isdigit() else None
        gpus.append({
            "vendor": "NVIDIA",
            "name": values.get("name", "NVIDIA GPU"),
            "vramTotal": mib("memory.total"),
            "vramFree": mib("memory.free"),
            "driver": values.get("driver_version"),
            "computeCapability": values.get("compute_cap") or None,
        })
    return gpus


def registry_gpus() -> list[dict[str, Any]]:
    """GPUs de qualquer fabricante, pelo registro do Windows (VRAM real em qwMemorySize)."""
    if os.name != "nt":
        return []
    import winreg

    gpus = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, GPU_CLASS_KEY)
    except OSError:
        return []
    with root:
        for i in range(64):
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            if not sub.isdigit():
                continue
            try:
                with winreg.OpenKey(root, sub) as k:
                    def val(name: str, key=k) -> Any:
                        try:
                            return winreg.QueryValueEx(key, name)[0]
                        except OSError:
                            return None
                    name = val("DriverDesc")
                    if not name or "Basic" in name or "Remote" in name or "Virtual" in name:
                        continue
                    mem = val("HardwareInformation.qwMemorySize")
                    if mem is None:
                        raw = val("HardwareInformation.MemorySize")
                        mem = int.from_bytes(raw[:4], "little") if isinstance(raw, bytes) else raw
                    dev_id = str(val("MatchingDeviceId") or "").upper()
                    vendor = next((v for code, v in VENDORS.items() if f"VEN_{code}" in dev_id), "Outro")
                    gpus.append({"vendor": vendor, "name": str(name), "vramTotal": int(mem) if mem else None,
                                 "vramFree": None, "driver": val("DriverVersion"), "computeCapability": None})
            except OSError:
                continue
    return gpus


def disk(path: Path) -> dict[str, Any]:
    probe = path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        u = shutil.disk_usage(probe)
        return {"path": str(path), "total": u.total, "free": u.free}
    except OSError:
        return {"path": str(path), "total": None, "free": None}


def recommend(gpus: list[dict[str, Any]]) -> dict[str, Any]:
    """Escolhe a variante do PyTorch para este computador."""
    nvidia = [g for g in gpus if g["vendor"] == "NVIDIA"]
    if not nvidia:
        others = ", ".join(g["name"] for g in gpus) or "nenhuma GPU dedicada"
        return {"variant": "cpu", "device": "cpu",
                "reason": f"Sem GPU NVIDIA ({others}). Os motores rodam no processador, mais devagar."}
    g = max(nvidia, key=lambda x: x.get("vramTotal") or 0)
    driver = _version_tuple(g.get("driver") or "0")
    cc = _version_tuple(g["computeCapability"]) if g.get("computeCapability") else None
    if driver >= CUDA13_MIN_DRIVER and (cc is None or cc >= CUDA13_MIN_CC):
        return {"variant": "cu132", "device": "cuda", "reason": f"{g['name']} com driver {g['driver']}: CUDA 13.2."}
    if driver >= CUDA12_MIN_DRIVER and (cc is None or cc >= CUDA12_MIN_CC):
        why = "GPU anterior à série RTX 20" if cc and cc < CUDA13_MIN_CC else "driver anterior ao 580.88"
        return {"variant": "cu126", "device": "cuda", "reason": f"{g['name']}: {why} → CUDA 12.6."}
    return {"variant": "cpu", "device": "cpu",
            "reason": f"{g['name']} com driver {g.get('driver')}: atualize o driver NVIDIA (≥ 528.33) para usar a GPU."}


def detect(paths: dict[str, Path]) -> dict[str, Any]:
    vm = psutil.virtual_memory()
    nv = nvidia_gpus()
    others = [g for g in registry_gpus() if not (nv and g["vendor"] == "NVIDIA")]
    gpus = nv + others
    return {
        "os": f"{platform.system()} {platform.release()}",
        "osVersion": platform.version(),
        "arch": platform.machine(),
        "python": sys.version.split()[0],
        "cpu": {"name": cpu_name(), "physicalCores": psutil.cpu_count(logical=False),
                "logicalCores": psutil.cpu_count(logical=True)},
        "ram": {"total": vm.total, "available": vm.available},
        "gpus": gpus,
        "recommendation": recommend(gpus),
        "disks": {k: disk(p) for k, p in paths.items()},
    }


def probe_torch(backend_dir: Path, timeout: float = 120) -> dict[str, Any] | None:
    """Consulta o PyTorch instalado em um subprocesso. None se não estiver instalado."""
    import importlib.util

    if importlib.util.find_spec("torch") is None:
        return None
    env = {**os.environ, "PYTHONPATH": str(backend_dir)}
    res = run_quiet([sys.executable, "-m", "free_magic_backend.engines.torch_probe"], timeout=timeout,
                    cwd=str(backend_dir), env=env)
    if res is None:
        return {"error": "a verificação do PyTorch não respondeu"}
    try:
        return json.loads(res.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        return {"error": (res.stderr or res.stdout).strip()[-400:] or "falha ao importar o PyTorch"}
