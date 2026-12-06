# FREE MAGIC — Arquitetura

> Open Source AI Creative Studio. Aplicativo desktop instalável para **Windows 10/11 x64** (escopo atual;
> o suporte a macOS foi retirado em 2026-12-05).

## 1. Visão geral

```
┌──────────────────────────────────────────────────────────────────────┐
│  FREE MAGIC.app / FREE MAGIC.exe  (Tauri 2 — processo Rust)          │
│                                                                      │
│  ┌─────────────────────────────┐    comandos Tauri (IPC)             │
│  │ WebView (React + TS + Vite) │ ◄──────────────────────► Rust core  │
│  │  UI, visualizador, fila     │   diálogos nativos, caminhos,       │
│  └──────────────┬──────────────┘   ciclo de vida do backend, token   │
│                 │ HTTP + WebSocket em 127.0.0.1:<porta aleatória>    │
│                 │ Authorization: Bearer <token por sessão>           │
└─────────────────┼────────────────────────────────────────────────────┘
                  ▼
┌──────────────────────────────────────────────────────────────────────┐
│  Backend Python (FastAPI + Uvicorn) — processo filho (sidecar)       │
│   • API REST + WebSocket de progresso                                │
│   • SQLite (biblioteca, fila, histórico, modelos instalados)         │
│   • Job Queue  ──►  Worker em subprocesso (cancelamento = encerrar)  │
│   • AI Engine Manager (detecção de hardware, registro de modelos)    │
└─────────────────┬────────────────────────────────────────────────────┘
                  ▼
┌──────────────────────────────────────────────────────────────────────┐
│  ai-engine/ — adaptadores independentes (um por motor)               │
│   realesrgan · swinir · diffusers · comfyui · rife · ffmpeg · lama … │
│   Cada adaptador declara plataformas, dispositivos, VRAM e licenças. │
└──────────────────────────────────────────────────────────────────────┘
```

### Por que três camadas?

| Camada | Responsabilidade | Motivo técnico |
|---|---|---|
| Tauri 2 (Rust) | Janela nativa, instaladores, diálogos, iniciar/encerrar o backend | Binário pequeno (~10 MB), usa WebView do sistema (WebView2 / WKWebView), gera MSI/NSIS/DMG nativamente |
| React/TS | Toda a interface | Ecossistema de componentes (shadcn/ui, Lucide), tipagem forte |
| Python/FastAPI | IA e mídia | PyTorch, Diffusers, Real-ESRGAN, SwinIR e RIFE são ecossistemas Python; não há equivalente maduro em Rust |

## 2. Componentes

### 2.1 Frontend (`frontend/`)
- React 19 + TypeScript + Vite + Tailwind CSS v4.
- Componentes no padrão shadcn/ui (código copiado para `src/components/ui`, sem dependência de runtime proprietária) + Radix UI.
- Ícones: `lucide-react`.
- Estado: React state/context; cliente de API tipado em `src/lib/api` (Fase 3).
- Nenhuma lógica de IA roda no navegador.

### 2.2 Shell desktop (`src-tauri/`) — Fase 2
- Tauri 2. Plugins oficiais: `dialog`, `fs` (escopo restrito), `shell` (apenas sidecar declarado), `process`.
- Ao iniciar: escolhe porta livre, gera token aleatório (32 bytes), inicia o backend com
  `FREE_MAGIC_PORT` e `FREE_MAGIC_TOKEN` em variáveis de ambiente, e entrega porta/token à UI via comando Tauri.
- Ao fechar: encerra o backend e seus workers.
- **Implementado (v0.2.0):** `get_platform_info`, `pick_images`, `read_picked_file` — a UI recebe apenas IDs
  de uso único dos arquivos escolhidos no diálogo nativo; nenhuma permissão de sistema de arquivos é concedida ao WebView.
- CSP restrita: `connect-src` apenas `http://127.0.0.1:*` e `ws://127.0.0.1:*`.

### 2.3 Backend (`backend/`) — Fase 3
- FastAPI + Uvicorn, ligado **somente** a `127.0.0.1`.
- Autenticação por token de sessão em todas as rotas e no WebSocket.
- SQLite via `sqlite3`/SQLAlchemy Core, arquivo em `<dados do app>/free-magic.db`.
- **Fila de jobs**: tabela `jobs` (id, arquivo, tipo, modelo, progresso, status, tempos, erro).
  Cada job roda em **subprocesso** worker: a API nunca bloqueia, o cancelamento é confiável
  (encerra o processo e libera VRAM) e uma falha de driver não derruba a aplicação.
- Eventos de progresso → WebSocket `/ws/jobs`.
- **Implementado (v0.3.0)** — detalhes em [backend/README.md](../backend/README.md). O encerramento usa
  `POST /system/shutdown` e, como garantia, o backend vigia o PID do app (`FREE_MAGIC_PARENT_PID`).
  A entrada padrão **não** é usada para isso: no Windows uma leitura bloqueante de stdin trava o `multiprocessing`.

### 2.4 AI Engine Manager (`ai-engine/`) — Fase 4
Interface comum para todos os motores:

```python
class EngineAdapter(Protocol):
    id: str                      # "realesrgan", "swinir", "diffusers-sdxl", ...
    capabilities: set[str]       # {"upscale"}, {"txt2img","img2img"}, ...
    def compatibility(self, hw: HardwareInfo) -> Compatibility: ...   # suportado? em qual device? VRAM mínima?
    def required_files(self) -> list[ModelFile]: ...                  # URL, sha256, tamanho, licença
    def is_installed(self) -> bool: ...
    def load(self, device: Device) -> None: ...
    def run(self, job: JobSpec, progress: ProgressFn, cancel: CancelToken) -> JobResult: ...
    def unload(self) -> None: ...
```

- Detecção: NVIDIA CUDA (`torch.cuda`, `nvidia-smi`), Apple Silicon MPS (`torch.backends.mps`),
  CPU (núcleos, instruções), RAM e VRAM livres, espaço em disco.
- Nenhum modelo é baixado sem autorização explícita; a UI mostra tamanho, licença do código
  e licença dos pesos antes do download. Downloads são verificados por SHA-256.
- Registro de modelos versionado em `models/registry.json`.

## 3. Ambiente Python sem pré-requisitos (implementado na v0.4.0)

O app **não presume** Python, CUDA ou PyTorch instalados. Estratégia proposta:

1. O instalador inclui apenas o app Tauri + o binário **`uv`** (Astral, MIT/Apache-2.0) como sidecar.
2. No primeiro uso, o **Assistente de Configuração** (com consentimento) usa o `uv` para:
   - baixar um Python isolado (python-build-standalone) para `<dados do app>/runtime/`;
   - instalar o backend e a variante correta do PyTorch:
     - Windows + NVIDIA → wheels CUDA (`download.pytorch.org/whl/cu12x`);
     - Windows sem NVIDIA → wheels CPU;
     - macOS arm64 → wheels padrão (incluem MPS);
     - macOS Intel → ver §5.
3. Nada é instalado em pastas do sistema; desinstalar remove o app, e o usuário decide se remove modelos/dados.

Alternativa descartada: empacotar Python+PyTorch com PyInstaller. Geraria instaladores de 2–4 GB,
exigiria builds separados CUDA/CPU e quebraria a atualização de modelos de forma independente.

## 4. Diretórios do usuário

| Conteúdo | Padrão Windows | Padrão macOS | Configurável |
|---|---|---|---|
| Dados do app (DB, config, runtime Python) | `%LOCALAPPDATA%\FreeMagic` | `~/Library/Application Support/FreeMagic` | não |
| Biblioteca (originais, processados, projetos) | `%USERPROFILE%\Pictures\FREE MAGIC` | `~/Pictures/FREE MAGIC` | **sim** |
| Modelos | `%LOCALAPPDATA%\FreeMagic\models` | `~/Library/Application Support/FreeMagic/models` | **sim** (disco externo, etc.) |
| Cache / temporários | `%TEMP%\FreeMagic` | `~/Library/Caches/FreeMagic` | não |

Projetos **nunca** são gravados na pasta de instalação. A pasta `storage/` do repositório serve apenas ao desenvolvimento.

## 5. Matriz de compatibilidade (planejada)

| Motor | Win + NVIDIA | Win CPU | Mac Apple Silicon | Mac Intel |
|---|---|---|---|---|
| Real-ESRGAN (PyTorch) | CUDA | lento | MPS | CPU (PyTorch ≤ 2.2) |
| SwinIR | CUDA | muito lento | MPS | CPU (limitado) |
| Diffusers (SD 1.5 / SDXL) | CUDA | inviável na prática | MPS | não suportado |
| RIFE | CUDA | lento | MPS | CPU |
| FFmpeg | ✔ | ✔ | ✔ | ✔ |
| ComfyUI (opcional) | CUDA | CPU | MPS | limitado |
| Vídeo generativo (Wan / LTX) | CUDA ≥ 12 GB VRAM | ✖ | experimental | ✖ |

“Não suportado” aparece como **desabilitado com explicação** na UI, nunca como botão que falha em silêncio.

## 6. Segurança

- Backend somente em `127.0.0.1`, porta aleatória, token por sessão; CORS limitado à origem do Tauri.
- Validação de uploads: tipo real por *magic bytes* (não pela extensão), tamanho máximo configurável,
  limites de resolução para evitar *decompression bombs* (`PIL.Image.MAX_IMAGE_PIXELS`).
- Acesso a arquivos restrito às raízes escolhidas pelo usuário (biblioteca, modelos); caminhos são normalizados
  e rejeitados se escaparem da raiz.
- Prompts são tratados como texto: nunca interpolados em comandos. FFmpeg e demais processos são chamados
  com lista de argumentos (`subprocess.run([...])`, sem `shell=True`).
- Downloads apenas de origens na lista permitida do registro, com verificação SHA-256.
- Nenhuma chave secreta no código. Tokens opcionais (ex.: Hugging Face para modelos com aceite de licença)
  ficam no cofre do sistema (Windows Credential Manager / macOS Keychain).

## 7. Fluxo de um job (exemplo: upscale 4x)

1. UI envia `POST /jobs {type:"upscale", input_id, params:{scale:4, model:"realesrgan-x4plus"}}`.
2. Backend valida, grava em `jobs` (status `queued`) e responde com o id.
3. Scheduler entrega ao worker quando o dispositivo estiver livre; worker carrega o adaptador.
4. Adaptador processa por *tiles* (controle de VRAM) e emite progresso → WebSocket.
5. Resultado salvo em `<biblioteca>/processed/`, registrado no SQLite, UI abre o comparador antes/depois.
