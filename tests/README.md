# tests

| Pasta | Conteúdo | Fase |
|---|---|---|
| (frontend) | Testes unitários ficam junto ao código: `frontend/src/**/*.test.ts` — `npm test` | 1 ✅ |
| `backend/` | `pytest` da API, fila, segurança (caminhos, uploads) | 3 |
| (desktop) | Testes Rust em `src-tauri/src/**` — `cargo test` | 10 ✅ |
| manual | Instalador, GPU e modelos: [docs/MANUAL_TESTS.md](../docs/MANUAL_TESTS.md) | 10 ✅ |

Tudo de uma vez: `powershell -ExecutionPolicy Bypass -File scripts/run-checks.ps1`.
O CI ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) roda as mesmas verificações em `windows-latest`
a cada push e pull request, e publica um instalador NSIS de teste (sem assinatura) como artefato.
