# tests

| Pasta | Conteúdo | Fase |
|---|---|---|
| (frontend) | Testes unitários ficam junto ao código: `frontend/src/**/*.test.ts` — `npm test` | 1 ✅ |
| `backend/` | `pytest` da API, fila, segurança (caminhos, uploads) | 3 |
| `e2e/` | Testes ponta a ponta do app desktop (WebDriver do Tauri) | 10 |
| `frontend/` | Testes de componentes/integração da UI | 10 |

A matriz de CI planejada cobre `windows-latest`, `macos-14` (Apple Silicon) e `macos-13` (Intel).
