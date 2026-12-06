"""Executado em subprocesso: informa a versão do PyTorch e os dispositivos que ele realmente enxerga."""

import json

import torch

info = {
    "version": torch.__version__,
    "cudaBuild": torch.version.cuda,
    "cudaAvailable": torch.cuda.is_available(),
    "devices": [],
}
if info["cudaAvailable"]:
    for i in range(torch.cuda.device_count()):
        p = torch.cuda.get_device_properties(i)
        info["devices"].append({"name": p.name, "memory": p.total_memory, "capability": f"{p.major}.{p.minor}"})
print(json.dumps(info))
