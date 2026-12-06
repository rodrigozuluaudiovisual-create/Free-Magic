# scripts

| Script | Uso |
|---|---|
| `check-env.ps1` | Verifica ferramentas e hardware no Windows: `powershell -ExecutionPolicy Bypass -File scripts/check-env.ps1` |
| `run-checks.ps1` | Roda as verificações do CI localmente (lint, testes, build, `cargo test`); `-SkipRust`, `-Installer` |
| `fetch-uv.ps1` | Baixa o `uv` empacotado no instalador (versão fixa, SHA-256 conferido) |
| `check-env.sh` | Idem para macOS/Linux: `bash scripts/check-env.sh` |

`check-env` apenas lê informações; `run-checks` só gera arquivos nas pastas de build do projeto.
