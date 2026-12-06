# Roadmap

> **Escopo atual: somente Windows 10/11 x64** (decisão de 2026-12-05). Itens de macOS ficam fora do projeto.

Cada fase só começa depois que a anterior estiver **implementada, testada e documentada**.

| Fase | Entrega | Critério de conclusão | Estado |
|---|---|---|---|
| 1 | Arquitetura, estrutura, identidade visual | Build + testes do frontend; visualizador funcional; docs | ✅ concluída (v0.1.0) |
| 2 | App desktop Tauri 2 | `tauri dev` abre a janela no Windows; `tauri build` gera instalador NSIS de teste; diálogos nativos de arquivo | ✅ concluída (v0.2.0) — macOS pendente de teste em hardware |
| 3 | Backend FastAPI + comunicação local | Sidecar iniciado/encerrado pelo Tauri; token de sessão; SQLite; fila com WebSocket; biblioteca; testes `pytest` | ✅ concluída (v0.3.0) — em modo desenvolvimento |
| 4 | Detecção de hardware e gerenciamento de modelos | CUDA/MPS/CPU, RAM/VRAM/disco; registro de modelos; download autorizado com SHA-256; assistente do runtime Python via `uv` (backend também na versão instalada) | ✅ concluída (v0.4.0) |
| 5 | Image Upscaler | Real-ESRGAN (2x/4x, 8x por encadeamento) + SwinIR; tiles; exportação PNG/JPG/TIFF; comparação | ✅ concluída (v0.4.0) — Real-ESRGAN; SwinIR pendente |
| 6 | Image Enhancer | Restauração/nitidez com controle de intensidade; retratos com modelo de licença compatível | ✅ concluída (v0.5.0) — detalhe/ruído com intensidade; restauração de rostos pendente |
| 7 | Image Generator | txt2img/img2img via Diffusers; negativos, proporção, resolução, seed; histórico | ✅ concluída (v0.6.0) — SDXL; ComfyUI não integrado |
| 8 | Relighting + Image Editor | Relighting (IC-Light ou equivalente); remoção de fundo, inpainting/outpainting, edição por texto | ✅ concluída — remoção de fundo (v0.7.0), inpainting/outpainting (v0.8.0), edição por texto e relighting (v0.9.0) |
| 9 | Video Studio | FFmpeg (decodificar/codificar MP4), RIFE (interpolação/FPS), upscale quadro a quadro, geração de vídeo onde houver hardware | ✅ concluída — RIFE, upscale de vídeo e MP4 (v0.10.0); geração de vídeo com Wan 2.2 (v0.11.0) |
| 10 | Testes | CI GitHub Actions (windows-latest) + roteiro manual | ✅ concluída — CI (frontend, backend, Rust, NSIS), `scripts/run-checks.ps1`, `docs/MANUAL_TESTS.md` |
| 11 | Instaladores e documentação final | Instalador NSIS assinável | ✅ concluída (v0.12.0) — build assinável local e no CI; falta só o certificado ([SIGNING.md](SIGNING.md)) |

## Dependências entre fases

```
1 ─► 2 ─► 3 ─► 4 ─► 5 ─► 6 ─► 7 ─► 8 ─► 9
                     └──────────────────────► 10 ─► 11
```

## Riscos acompanhados

- **Espaço em disco**: modelos generativos ocupam de 2 a 30 GB cada. O diretório de modelos é configurável desde a Fase 4.
- **macOS Intel**: PyTorch deixou de publicar *wheels* x86_64 para macOS após a versão 2.2; motores modernos podem ficar indisponíveis.
- **Assinatura de código**: instaladores sem assinatura geram alertas (SmartScreen / Gatekeeper). Certificados são custo do mantenedor, não do usuário.
