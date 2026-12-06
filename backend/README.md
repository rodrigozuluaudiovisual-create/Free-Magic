# backend — API local (Python / FastAPI)

**Estado: v0.4.0 (somente Windows).** Iniciado e encerrado automaticamente pelo app desktop.

## Executar e testar

```bash
cd backend
uv sync                 # cria .venv e instala dependências (usa os certificados do sistema)
uv run pytest           # 45 testes: segurança, biblioteca, fila, processo real
uv run ruff check .
```

Executar manualmente (útil para depurar a interface no navegador):

```bash
FREE_MAGIC_TOKEN=<64 hex> FREE_MAGIC_PORT=47800 \
FREE_MAGIC_DATA_DIR=/caminho/dados FREE_MAGIC_LIBRARY_DIR=/caminho/biblioteca \
uv run python -m free_magic_backend
```

E em `frontend/.env.local`: `VITE_FREE_MAGIC_BACKEND_URL=http://127.0.0.1:47800` e `VITE_FREE_MAGIC_TOKEN=<o mesmo token>`.

## Estrutura

```
free_magic_backend/
  __main__.py      entrada; vigia o PID do app; desligamento gracioso
  config.py        configuração via variáveis de ambiente (ver docstring)
  app.py           rotas REST, WebSocket, middlewares de segurança
  security.py      token de sessão, subprotocolo do WebSocket, nomes de arquivo seguros
  db.py            SQLite (WAL): settings, assets, jobs
  media.py         validação de imagens (magic bytes + Pillow), miniaturas, pré-visualização
  library.py       biblioteca: importação, deduplicação por SHA-256, pasta escolhida pelo usuário
  jobs/
    manager.py     fila: uma tarefa por vez, subprocesso por tarefa, progresso, cancelar, reprocessar
    worker.py      código que roda no subprocesso
    tasks.py       registro de tipos de tarefa (hoje: export; motores de IA entram aqui nas Fases 5+)
tests/
```

## API

Todas as rotas, exceto `/health`, exigem `Authorization: Bearer <token>`.

| Método | Rota | Descrição |
|---|---|---|
| GET | `/health` | sem autenticação; só indica que o servidor está de pé |
| GET | `/system/info` | versões, pastas, tipos de tarefa |
| POST | `/system/shutdown` | desligamento gracioso (usado pelo app ao fechar) |
| PUT | `/settings/library-dir` | troca a pasta da biblioteca (`{"path": "..."}`) |
| POST | `/library/import` | upload multipart de uma imagem → original na biblioteca |
| GET | `/library/assets[?role=original\|processed]` | lista |
| GET | `/library/assets/{id}` · `/file` · `/thumbnail` · `/preview` | metadados, arquivo, miniatura JPEG, versão exibível (TIFF → PNG) |
| POST | `/jobs` | cria tarefa `{type, input_asset_id, params}` |
| GET | `/jobs` · `/jobs/{id}` | histórico / detalhe |
| POST | `/jobs/{id}/cancel` · `/jobs/{id}/retry` | cancelar / reprocessar |
| GET | `/engines/hardware[?refresh=true]` | CPU, RAM, GPUs, discos, variante recomendada |
| GET/POST | `/engines/runtime` | estado do PyTorch / instalar `{variant: cu132\|cu126\|cpu\|none}` |
| GET | `/engines` | motores e prontidão |
| GET | `/models` | catálogo com estado de instalação |
| POST | `/models/{id}/download` | `{"confirm": true}` obrigatório |
| DELETE | `/models/{id}` | apaga os arquivos do modelo |
| PUT | `/settings/models-dir` | pasta dos modelos |
| GET | `/operations` · POST `/operations/{id}/cancel` | downloads e instalações |
| WS | `/ws/jobs` | eventos `{"type":"job","job":{...}}`; token como subprotocolo `["freemagic", token]` |

### Tipos de tarefa

| Tipo | Parâmetros | Pausa |
|---|---|---|
| `export` | `format`: png · jpeg · tiff; `quality` 1–100 (JPEG) | não suportada |
| `upscale` | `model`, `scale` 2·4·8, `format`, `quality`, `tile` (0 = auto), `device` auto·cuda·cpu | não suportada |

Runtime de IA: `uv sync --extra cu132` (ou `cu126`, `cpu`). Teste real com rede e GPU:
`FREE_MAGIC_NET_TESTS=1 uv run pytest tests/test_upscale_real.py`.

**Pausa:** nenhum motor atual oferece pontos de retomada, então a interface não mostra o botão Pausar.
Uma tarefa declara `pausable=True` em `tasks.py` quando o motor suportar.

## Segurança

- Escuta só em `127.0.0.1`; `TrustedHostMiddleware` bloqueia DNS rebinding; CORS só para as origens do app.
- Token de 256 bits por sessão, comparado em tempo constante; documentação OpenAPI desativada.
- Uploads: limite de tamanho (512 MB, verificado no `Content-Length` e durante a gravação), formato pelos
  magic bytes, validação completa pelo Pillow, limite de 400 megapixels contra decompression bombs.
- Nomes de arquivo higienizados (sem diretórios, sem nomes reservados do Windows); arquivos sempre
  gravados dentro da biblioteca.
- A biblioteca não pode ficar na pasta de instalação nem na pasta de dados internos.
- Tarefas validadas por esquema (Pydantic); só tipos registrados; nenhum comando de shell.
