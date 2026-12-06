# src-tauri — shell desktop (Tauri 2 / Rust)

**Estado: Fase 3 (v0.3.0).** Requer Rust (rustup, toolchain stable) e, no Windows, Visual Studio Build Tools com C++.

## Comandos (a partir da raiz do repositório)

```bash
npm install                 # instala o Tauri CLI (raiz) — uma vez
npm --prefix frontend install
npm run dev                 # app desktop em modo desenvolvimento (Vite + cargo run)
npm run build:nsis          # instalador Windows .exe (NSIS) — usado nos testes da Fase 2
npm run build               # todos os alvos da plataforma atual (Windows: NSIS + MSI; macOS: .app + DMG)
npm run icons               # regenera os ícones a partir de frontend/public/favicon.svg
```

Testes e lint do Rust:

```bash
cd src-tauri
cargo test
cargo clippy --all-targets
```

## Estrutura

```
src-tauri/
  Cargo.toml            dependências: tauri 2, tauri-plugin-dialog, serde
  tauri.conf.json       janela, CSP, instaladores (NSIS, MSI, app, DMG)
  capabilities/         permissões da janela principal (apenas core:default)
  icons/                ícones gerados (ico, icns, png)
  src/main.rs           inicialização e registro de comandos
  src/platform.rs       get_platform_info: SO, arquitetura, versão, diretórios padrão
  src/files.rs          pick_images / read_picked_file: diálogo nativo + leitura segura
```

## Comandos expostos à interface

| Comando | Retorno | Observação |
|---|---|---|
| `get_platform_info` | `{ os, arch, appVersion, appDataDir, defaultLibraryDir }` | `os` vem de `std::env::consts::OS`, não do user agent |
| `pick_images { multiple }` | `[{ id, name, sizeBytes }]` | abre o diálogo nativo com filtro de imagens; vazio se cancelado |
| `read_picked_file { id }` | bytes (ArrayBuffer) | só lê arquivos escolhidos no diálogo; ID de uso único; limite de 512 MB |
| `pick_directory { title }` | caminho ou `null` | diálogo nativo de pasta (local da biblioteca) |
| `get_backend_connection` | `{ status, url, token, message, logFile }` | estado do backend; mudanças também pelo evento `backend://status` |

## Segurança

- A interface **não** tem permissão de sistema de arquivos (`capabilities/default.json` contém apenas `core:default`).
  Caminhos nunca saem da UI para o Rust: ela recebe apenas IDs de uso único dos arquivos que o usuário escolheu.
- CSP restrita: scripts somente do próprio app; conexões apenas IPC e `127.0.0.1` (backend local, Fase 3).
- `dragDropEnabled: false` faz o arrastar-e-soltar ser tratado pelo HTML5 (objetos `File`), sem expor caminhos.

## Diretórios

| | Windows | macOS |
|---|---|---|
| Dados do app | `%LOCALAPPDATA%\FreeMagic` | `~/Library/Application Support/FreeMagic` |
| Biblioteca (sugestão) | `%USERPROFILE%\Pictures\FREE MAGIC` | `~/Pictures/FREE MAGIC` |

A pasta da biblioteca é criada pelo backend na primeira execução e pode ser trocada na tela Biblioteca.

## Backend local (`src/backend.rs`)

1. Localiza o código do backend (`FREE_MAGIC_BACKEND_DIR`, ou `<repo>/backend` em desenvolvimento) e o `uv`
   (PATH, winget, Homebrew, `~/.local/bin`).
2. `uv sync`, escolhe uma porta livre em `127.0.0.1` e gera um token de 256 bits.
3. Inicia `python -m free_magic_backend` sem janela de console, com porta, token, pastas e o PID do app em
   variáveis de ambiente; saída em `<dados do app>/logs/backend.log`.
4. Aguarda `/health` e publica o estado para a interface.
5. Ao fechar: `POST /system/shutdown`, espera até 8 s e só então força o encerramento. Se o app travar, o backend
   percebe a saída do PID e se encerra sozinho.

O app é de **instância única** (`tauri-plugin-single-instance`).

Na versão instalada o backend ainda aparece como indisponível: o assistente que provisiona o Python chega na Fase 4.
