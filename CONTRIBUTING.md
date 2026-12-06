# Contribuindo com a FREE MAGIC

Obrigado pelo interesse! Este guia resume como colaborar.

## Regras do projeto (obrigatórias)

1. **Nenhum botão sem funcionalidade.** Recursos planejados aparecem como texto de roteiro, não como controles.
2. **Nada de resultados simulados.** Proibido usar imagens estáticas ou atrasos artificiais para fingir processamento.
3. **Funcionalidade incompleta deve ser identificada** na UI (`status` em `frontend/src/lib/modules.ts`) e no CHANGELOG.
4. **Teste antes de enviar.** Cada módulo precisa de testes automatizados e de verificação manual em Windows e/ou macOS.
5. **Justifique dependências novas** no PR (licença, tamanho, plataformas suportadas). Dependências comerciais obrigatórias não são aceitas.
6. **Compatibilidade Windows + macOS.** Use `pathlib`/`path` em vez de concatenar caminhos; nunca presuma `/` ou `\`.
7. **Segurança:** nada de `shell=True`, nada de executar texto vindo de prompts, nada de segredos no código.

## Fluxo

1. Abra uma *issue* descrevendo o problema ou a proposta.
2. Crie um branch a partir de `main`: `feat/<assunto>`, `fix/<assunto>` ou `docs/<assunto>`.
3. Commits no padrão [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`).
4. Antes do PR rode:
   ```bash
   cd frontend && npm run lint && npm test && npm run build
   ```
   (a partir da Fase 3 também `pytest` em `backend/`; a partir da Fase 2, `cargo clippy` em `src-tauri/`).
5. Atualize o `CHANGELOG.md` na seção *Unreleased*.

## Adicionando um modelo de IA

Todo modelo novo precisa de uma entrada no registro (`models/registry.json`, Fase 4) com:
URL de origem, SHA-256, tamanho, **licença do código**, **licença dos pesos**, plataformas e VRAM mínima.
Modelos com licença não comercial só podem ser oferecidos como download opcional e com aviso explícito.
Veja [docs/MODEL_LICENSES.md](docs/MODEL_LICENSES.md).

## Estilo de código

- TypeScript estrito; componentes em `PascalCase.tsx`; lógica pura em `src/lib` com testes `*.test.ts`.
- Python: `ruff` + `mypy` (Fase 3). Rust: `rustfmt` + `clippy` (Fase 2).
- Comentários e documentação em português; identificadores em inglês.
