# ai-engine

Os motores ficam dentro do backend, para serem empacotados e travados no mesmo `uv.lock`:

- `backend/free_magic_backend/engines/` — detecção de hardware, catálogo de motores/modelos (URL, SHA-256,
  licenças), downloads verificados e instalação do runtime PyTorch.
- `backend/free_magic_backend/jobs/upscale.py` — Image Upscaler (Real-ESRGAN via spandrel).

Novos motores entram como um `ModelSpec`/`EngineSpec` em `engines/catalog.py` + um `TaskSpec` em `jobs/tasks.py`.
