# FREE MAGIC

**Open Source AI Creative Studio** — aplicativo desktop para aprimoramento, reconstrução, geração e edição
de imagens e vídeos com IA, rodando **localmente** no seu computador. Sem assinaturas, sem créditos, sem nuvem obrigatória.

> **Estado atual: v0.13.0 — somente Windows 10/11 x64.** Todas as fases do roadmap concluídas; o instalador ainda não tem certificado de assinatura ([detalhes](docs/SIGNING.md)).
> Funcionais: Image Upscaler e Image Enhancer (Real-ESRGAN, GPU NVIDIA ou CPU), AI Image Generator (Qwen-Image 2512 e SDXL, GPU NVIDIA), AI Image Editor (remoção de fundo com BiRefNet; inpainting e outpainting com SDXL; edição por texto com InstructPix2Pix), AI Relighting (IC-Light), Video Studio (interpolação RIFE, upscale de vídeo e geração com Wan 2.2), AI Engine Manager, Biblioteca, Fila. Os demais módulos estão planejados e aparecem como tal no app.
> veja o [roadmap](docs/ROADMAP.md).

## Plataformas

| Sistema | Suporte |
|---|---|
| Windows 10 / 11 (x64) | único alvo; GPU NVIDIA (CUDA) recomendada, CPU suportada |

## Módulos

| Módulo | Fase | Estado |
|---|---|---|
| Visualizador profissional (zoom, pan, antes/depois, tela cheia) | 1 | ✅ funcional |
| App desktop (janela nativa, diálogo de arquivos, instalador NSIS) | 2 | ✅ funcional |
| Image Upscaler 2x/4x/8x (Real-ESRGAN) | 5 | ✅ funcional — SwinIR pendente |
| Image Enhancer (detalhes, ruído, intensidade) | 6 | ✅ funcional — rostos pendente |
| AI Image Generator (Qwen-Image 2512 ou Stable Diffusion XL, texto/imagem → imagem) | 7 | ✅ funcional — SDXL: GPU NVIDIA 8 GB+; Qwen-Image: recomendado 20 GB |
| AI Image Editor — remoção de fundo (BiRefNet) | 8 | ✅ funcional — GPU NVIDIA ou CPU |
| AI Image Editor — inpainting e outpainting (SDXL Inpainting) | 8 | ✅ funcional — requer GPU NVIDIA 8 GB+ |
| AI Image Editor — edição por comandos de texto (InstructPix2Pix) | 8 | ✅ funcional — requer GPU NVIDIA 8 GB+ |
| AI Relighting (IC-Light) | 8 | ✅ funcional — requer GPU NVIDIA 8 GB+ |
| Video Studio — interpolação de quadros (RIFE) e upscale de vídeo (Real-ESRGAN) | 9 | ✅ funcional — GPU NVIDIA ou CPU |
| Video Studio — geração de vídeo (texto/imagem → vídeo, Wan 2.2) | 9 | ✅ funcional — requer GPU NVIDIA 16 GB+ e ~34 GB em disco |
| Biblioteca · Fila de processamento · exportação PNG/JPEG/TIFF | 3 | ✅ funcional |
| AI Engine Manager (hardware, runtime PyTorch, modelos) | 4 | ✅ funcional |
| Testes: CI GitHub Actions + roteiro manual | 10 | ✅ |
| Instalador NSIS assinável + documentação final | 11 | ✅ — falta o certificado |

## Tecnologia

React + TypeScript + Vite + Tailwind CSS + shadcn/ui · Tauri 2 (Rust) · Python + FastAPI · SQLite ·
PyTorch · Diffusers · Real-ESRGAN · SwinIR · RIFE · FFmpeg · ComfyUI (opcional).

Detalhes em [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Começando (desenvolvimento)

```bash
npm install                    # Tauri CLI
npm --prefix frontend install
(cd backend && uv sync)        # ambiente Python do backend (requer uv)
npm run dev                    # abre o app desktop (requer Rust)
powershell -File scripts/fetch-uv.ps1   # uma vez: uv verificado para o instalador
powershell -File scripts/build-installer.ps1   # instalador NSIS + .sha256 (assinado se houver certificado)
powershell -File scripts/run-checks.ps1       # mesmas verificações do CI
npm --prefix frontend test     # testes unitários da interface
```

Só a interface, no navegador: `npm --prefix frontend run dev` → http://127.0.0.1:1420.

Verificação do ambiente: `scripts/check-env.ps1`.
Guia completo: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). Instalação para usuários: [docs/INSTALL.md](docs/INSTALL.md).

## Estrutura

```
frontend/     Interface React (Vite)
src-tauri/    Shell desktop Tauri 2 / Rust
backend/      API local FastAPI + SQLite + fila
ai-engine/    Adaptadores de motores de IA            (Fase 4+)
models/       Registro de modelos (pesos não versionados)
workflows/    Workflows (ComfyUI / pipelines)
storage/      Dados de desenvolvimento (não versionados)
docs/         Documentação técnica
scripts/      Scripts de verificação e build
installers/   Notas sobre o instalador NSIS
tests/        Índice dos testes (unitários, CI, roteiro manual)
```

## Princípios

- **Nada é simulado.** Nenhum botão sem função, nenhum resultado de IA falso.
- **Local e privado.** O backend escuta apenas em `127.0.0.1`; seus arquivos não saem do computador.
- **Licenças verificadas.** Código e pesos de cada modelo são avaliados separadamente — ver [docs/MODEL_LICENSES.md](docs/MODEL_LICENSES.md).

## Assinatura de código

Assinatura gratuita fornecida por [SignPath.io](https://about.signpath.io/), certificado da [SignPath Foundation](https://signpath.org/) (em processo de adesão) — ver a [política de assinatura](docs/CODE_SIGNING_POLICY.md).

## Licença

Código-fonte sob a [licença MIT](LICENSE). Modelos de IA têm licenças próprias, exibidas no app antes de qualquer download.

Contribuições são bem-vindas — leia o [CONTRIBUTING.md](CONTRIBUTING.md).
