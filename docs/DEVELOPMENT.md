# Guia do desenvolvedor

## Pré-requisitos

| Ferramenta | Versão | Necessária a partir de | Windows | macOS |
|---|---|---|---|---|
| Node.js | ≥ 20 (testado 26) | Fase 1 | instalador oficial ou `winget install OpenJS.NodeJS` | `brew install node` |
| Git | qualquer recente | Fase 1 | `winget install Git.Git` | Xcode CLT |
| Rust (rustup, toolchain stable) | ≥ 1.80 | Fase 2 | `winget install Rustlang.Rustup` | `curl https://sh.rustup.rs -sSf \| sh` |
| Compilador C/C++ | — | Fase 2 | Visual Studio Build Tools 2022 (“Desenvolvimento para desktop com C++”) | `xcode-select --install` |
| WebView | — | Fase 2 | WebView2 (já incluso no Windows 10/11 atualizados) | WKWebView (nativo) |
| Python | 3.11 ou 3.12 | Fase 3 (desenvolvimento) | python.org | `brew install python@3.12` |
| uv | recente | Fase 3 | `winget install astral-sh.uv` | `brew install uv` |
| FFmpeg | ≥ 6 | Fase 9 (dev) | `winget install Gyan.FFmpeg` | `brew install ffmpeg` |

> Usuários finais **não** instalam nada disso: o instalador e o assistente de configuração cuidam do necessário.

Verifique o ambiente:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check-env.ps1
```

```bash
bash scripts/check-env.sh
```

## App desktop (Tauri)

```bash
npm install                    # na raiz: Tauri CLI
npm --prefix frontend install
(cd backend && uv sync)        # backend Python
npm run dev                    # Vite + cargo run; abre a janela nativa e inicia o backend
npm run build:nsis             # instalador de teste em src-tauri/target/release/bundle/nsis/
powershell -ExecutionPolicy Bypass -File scripts/build-installer.ps1   # instalador + .sha256, assinado se houver certificado (docs/SIGNING.md)
```

A primeira compilação do Rust leva alguns minutos (~5 min em release). Detalhes em [src-tauri/README.md](../src-tauri/README.md).

No código da interface, use `IS_DESKTOP` (`src/lib/desktop.ts`) para escolher entre o recurso nativo e a alternativa web
(ex.: diálogo nativo × `<input type="file">`), para que a UI continue utilizável no navegador durante o desenvolvimento.

Logs do backend: `%LOCALAPPDATA%\FreeMagic\logs\backend.log` (Windows) ou
`~/Library/Application Support/FreeMagic/logs/backend.log` (macOS). O caminho aparece ao passar o mouse sobre o
estado do backend na barra de status.

## Testes

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run-checks.ps1   # mesmas verificações do CI
```

Antes de cada versão, siga também o [roteiro manual](MANUAL_TESTS.md) (instalador, GPU e modelos).

## Backend

Ver [backend/README.md](../backend/README.md): `uv run pytest`, `uv run ruff check .`, execução manual e API.

## Frontend

```bash
cd frontend
npm install
npm run dev        # servidor em http://127.0.0.1:1420 (porta usada pelo Tauri)
npm run lint       # oxlint
npm test           # vitest
npm run build      # typecheck + build de produção em frontend/dist
```

### Organização

```
frontend/src/
  components/
    brand/       logotipo e wordmark
    layout/      TopBar, Sidebar, StatusBar
    ui/          componentes base (padrão shadcn/ui)
    viewer/      ImageViewer (zoom, pan, comparação)
    workspace/   espaços de trabalho dos módulos
  lib/
    modules.ts   fonte única dos módulos e do seu estado de implementação
    viewport.ts  matemática de zoom/pan (testada)
    media.ts     leitura de imagens locais, detecção de formato
    utils.ts     cn(), formatBytes(), detectPlatform()
```

### Adicionando componentes shadcn/ui

Os componentes ficam em `src/components/ui` como código-fonte do projeto. Ao trazer um componente do shadcn/ui,
adapte as classes aos tokens de `src/index.css` (`bg-panel`, `bg-elevated`, `border-line`, `text-muted`, `accent`…).

### Marcando um módulo como disponível

Altere `status: 'available'` em `src/lib/modules.ts` **somente** quando o módulo estiver funcional e testado.
Isso remove os avisos de “Planejado” da interface.

## Testes

- Unitários do frontend: `frontend/src/**/*.test.ts` (Vitest).
- Integração/multiplataforma: `tests/` (a partir das Fases 3 e 10).

## Convenções

Ver [CONTRIBUTING.md](../CONTRIBUTING.md).
