# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Unreleased]

## [0.13.0] — 2026-12-06 — Qwen-Image no AI Image Generator

### Adicionado
- **Qwen-Image 2512** (Apache-2.0) no AI Image Generator: imagens fotorrealistas de até 1664 px, texto legível
  na imagem, texto → imagem e imagem → imagem. Escolha de modelo (Qwen-Image / SDXL) quando os dois estão instalados.
- **Modo rápido** (LoRA Lightning, 8 passos): ~40 s por imagem numa GPU de 20 GB, contra ~6 min na qualidade máxima.
- Transformer em GGUF Q5_K_M para caber em 20 GB de VRAM; o prompt é codificado antes, com o text encoder
  liberado da GPU em seguida. Com menos VRAM, partes do modelo ficam na RAM.
- Proporções nativas do Qwen-Image (1328×1328, 1664×928, …) e passos/CFG recomendados por modelo.
- Dependências do runtime de IA: `gguf` (MIT) e `peft` (Apache-2.0).

## [0.12.0] — 2026-12-06 — Fases 10 e 11: testes, instalador assinável e documentação final

### Adicionado
- **Instalador pronto para assinatura de código**: `scripts/build-installer.ps1` gera o instalador NSIS e o `.sha256`;
  com certificado configurado (`.pfx` ou certificado/token do Windows), app, desinstalador e instalador são assinados
  com SHA-256 e carimbo de tempo (`scripts/sign.ps1`). O certificado só chega por variáveis de ambiente ou segredos do CI.
- CI: assinatura opcional a partir dos segredos `SIGN_PFX_BASE64`/`SIGN_PFX_PASSWORD`; `REQUIRE_SIGNATURE` impede
  release sem assinatura; artefato com instalador + `.sha256`.
- Integração com o SignPath Foundation (assinatura gratuita para código aberto) no CI, inativa até a aprovação;
  `docs/CODE_SIGNING_POLICY.md`.
- Documentação final: `docs/SIGNING.md`; `docs/INSTALL.md` revisado (requisitos, atualização, desinstalação,
  solução de problemas).

### Fase 10

### Adicionado
- **CI no GitHub Actions** (`windows-latest`): frontend (oxlint, vitest, tipos + build), backend (ruff, pytest),
  desktop (`cargo test` e instalador NSIS de teste sem assinatura, publicado como artefato).
- `scripts/run-checks.ps1`: roda localmente as mesmas verificações do CI, com resumo final.
- `docs/MANUAL_TESTS.md`: roteiro de testes manuais (instalador, GPU e modelos — o que o CI não cobre).

## [0.11.0] — 2026-12-06 — Fase 9 (parte 2): geração de vídeo

### Adicionado
- **Video Studio · Gerar**: texto → vídeo e imagem → vídeo (a imagem vira o primeiro quadro) com
  Wan 2.2 TI2V 5B (Apache-2.0), em 720p (1280×704 ou 704×1280), 24 fps, 2 / 3,4 / 5 s; seed e passos.
- Modelo Wan 2.2 TI2V 5B (≈ 34 GB) no AI Engine Manager, revisão fixada e SHA-256 de cada arquivo.
  Roda com descarregamento para a RAM (offload), cabendo em GPUs de 16–24 GB.

## [0.10.0] — 2026-12-06 — Fase 9 (parte 1): Video Studio

### Adicionado
- **Video Studio** com player lado a lado (original × resultado, reprodução sincronizada):
  - **Interpolação de quadros** com RIFE v4.26 (MIT): 2x, 3x ou 4x o FPS; cortes de cena são detectados e
    não são interpolados.
  - **Upscale quadro a quadro** com os modelos Real-ESRGAN já instalados (2x/4x, até 4K).
  - Saída MP4 H.264 (NVENC na GPU NVIDIA, libx264 no CPU), com o áudio original copiado.
- Biblioteca aceita vídeos (MP4, MOV, MKV, WEBM, AVI; até 4 GB, 30 min e 7680 px), com miniatura e metadados.
- Modelo RIFE v4.26 (23 MB) no AI Engine Manager, do repositório oficial do autor no Hugging Face.

### Segurança
- O contêiner do vídeo é identificado pelo conteúdo e o arquivo é aberto pelo FFmpeg na importação.
- O player usa URLs de reprodução assinadas (HMAC), válidas por 6 h e para um único arquivo; o token da
  sessão nunca vai na URL. A CSP passa a permitir mídia somente de `127.0.0.1`.
- Os pesos do RIFE são lidos de dentro do .zip verificado com `torch.load(weights_only=True)`; nenhum código
  do pacote é executado (a arquitetura está em `jobs/rife_arch.py`).

## [0.9.0] — 2026-12-05 — Fase 8 (parte 3): edição por texto e AI Relighting

### Adicionado
- **AI Image Editor · Texto**: edita a imagem seguindo um comando em inglês ("make it winter", "turn the car
  red") com InstructPix2Pix (MIT). Resolução de trabalho 512/768/1024 px e controle de fidelidade à original.
- **AI Relighting** (módulo agora funcional): IC-Light FC sobre Realistic Vision 5.1. O assunto é recortado com
  BiRefNet, a direção da luz (esquerda, direita, cima, baixo ou livre) e o ambiente vêm do texto, e uma segunda
  passada em 1,5× refina os detalhes.
- Modelos podem depender de vários outros (o IC-Light exige Realistic Vision 5.1 e BiRefNet); os caminhos são
  sempre definidos pelo servidor.

## [0.8.0] — 2026-12-05 — Fase 8 (parte 2): inpainting e outpainting

### Adicionado
- **AI Image Editor · Inpainting**: pinte a área com pincel/borracha e descreva o que colocar — remove objetos
  (prompt vazio preenche com o entorno) ou substitui elementos. **Expandir (outpainting)**: aumenta a tela em
  qualquer borda e gera só a área nova.
- A geração roda em ~1 MP e é composta na resolução original só dentro da máscara, com borda suavizada:
  os pixels fora da área continuam idênticos ao original.
- Modelo SDXL Inpainting 0.1 (≈ 5,1 GB): baixa só a UNet de inpainting e reutiliza codificadores de texto,
  tokenizadores e VAE do SDXL base. O AI Engine Manager passa a tratar dependências entre modelos
  ("Instale antes: …").
- Seletor de ferramenta no Editor (Fundo · Inpainting · Expandir).
- Outpainting com faixa de transição (~4% da imagem) sobre o original e intensidade 0,99: a área nova continua
  luz e cores sem emenda visível.
- Comparativo antes/depois não distorce resultados com outra proporção (ex.: imagem expandida).

### Segurança
- A máscara enviada é validada (PNG/WebP em base64, tamanho máximo) e não é reenviada à interface nos eventos
  da fila; o caminho do modelo base é sempre definido pelo servidor.

## [0.7.0] — 2026-12-05 — Fase 8 (parte 1): remoção de fundo

### Adicionado
- **AI Image Editor · Remover fundo** com BiRefNet (MIT): fundo transparente (PNG/WebP), cor sólida ou só a
  máscara. Segmentação em 1024 px aplicada na resolução original, GPU NVIDIA (FP16) ou CPU. O comparativo
  antes/depois abre automaticamente ao concluir.
- Modelo BiRefNet (≈ 445 MB) no AI Engine Manager: código e pesos numa revisão fixa do repositório oficial,
  cada arquivo verificado por SHA-256; carregado só localmente, sem acesso à rede.
- Módulos parcialmente prontos mostram quais recursos já funcionam ("Em andamento").
- Runtime de IA passa a incluir timm, kornia e einops (atualização pede confirmação no app).

### Corrigido
- Comparativo antes/depois mostrava a imagem original por trás das áreas transparentes do resultado.
- Downloads do Hugging Face redirecionados para os CDNs `*.cdn.hf.co` / `*.xethub.hf.co` eram recusados.

## [0.6.0] — 2026-12-05 — Fase 7: AI Image Generator

### Adicionado
- **AI Image Generator** com Stable Diffusion XL 1.0 (Diffusers, FP16, GPU NVIDIA): texto → imagem e
  imagem → imagem, prompt negativo, 7 proporções nativas (~1 MP), passos, CFG, seed (aleatória registrada
  ou fixa), PNG com prompt/seed nos metadados ou JPEG. Resultado abre automaticamente e fica na Biblioteca;
  o histórico fica na Fila (reprocessar repete a mesma seed).
- Com menos de 12 GB de VRAM o modelo é carregado com offload para a RAM.
- Modelos multiarquivo (formato Diffusers) no AI Engine Manager: 18 arquivos do SDXL, revisão fixada no
  Hugging Face, cada um verificado por SHA-256; aviso da licença CreativeML Open RAIL++-M antes do download.
- Fila aceita tarefas sem arquivo de entrada e tarefas que exigem CUDA (recusadas com explicação na CPU).
- Runtime de IA passa a incluir diffusers, transformers e accelerate (atualização pede confirmação no app).

## [0.5.0] — 2026-12-05 — Fase 6: Image Enhancer

### Adicionado
- **Image Enhancer**: recupera detalhes e remove ruído/artefatos JPEG com os modelos Real-ESRGAN instalados.
  O modelo reconstrói a imagem, o resultado volta à resolução original (ou 2x) e é misturado com o original
  conforme a **intensidade** (0–100%). Roda na GPU (CUDA/FP16) ou CPU, preserva alfa e perfil ICC.
- Núcleo de inferência compartilhado entre Upscaler e Enhancer (`jobs/upscale.py`).
- Erros de download de modelos continuam visíveis no AI Engine Manager após a operação terminar.

### Testes
- Teste de integração real do Enhancer (1x a 50% e 2x a 100%) na GPU.

## [0.4.0] — 2026-12-05 — Fases 4 e 5: AI Engine Manager e Image Upscaler (somente Windows)

### Mudança de escopo
- O projeto passa a ser **somente Windows 10/11 x64**. Alvos macOS removidos do bundle e do `uv.lock`.

### Adicionado
- **Versão instalada funcional**: o instalador NSIS embute o código do backend e o `uv` (verificado por SHA-256).
  Na primeira execução um assistente pede confirmação e prepara Python 3.12 + bibliotecas (≈ 60 MB) em
  `%LOCALAPPDATA%\FreeMagic\runtime`, sem tocar no sistema. Atualizações que mudem o `uv.lock` pedem nova confirmação.
- **AI Engine Manager**: CPU, RAM, GPUs (nvidia-smi + registro do Windows, VRAM real), driver e compute capability,
  espaço em disco; recomendação automática da variante do PyTorch.
- **Runtime PyTorch** instalável pela interface, com confirmação e cancelamento: CUDA 13.2 (RTX 20+, driver ≥ 580.88),
  CUDA 12.6 (GPUs antigas/drivers antigos) ou CPU. Versões e hashes fixados no `uv.lock`.
- **Modelos**: registro com URL oficial, SHA-256, tamanho e licenças de código e pesos; download só após confirmação,
  só de hosts permitidos (inclusive redirecionamentos), retomável, verificado antes de ser aceito; remoção; pasta configurável.
  Modelos: Real-ESRGAN x4plus, x2plus, general-x4v3 e x4plus anime 6B (BSD-3-Clause).
- **Image Upscaler** real: 2x, 4x e 8x (passes encadeados), processamento em blocos, GPU CUDA com FP16 ou CPU,
  canal alfa preservado, saída PNG/JPEG/TIFF com perfil ICC, comparação antes/depois. Pesos carregados pelo spandrel
  com unpickler restrito.

### Testes
- Backend: 63 testes + teste de integração real (download do GitHub + upscale 2x/8x na RTX 3090).

## [0.3.0] — 2026-12-05 — Fase 3: backend local, biblioteca e fila

### Adicionado
- **Backend Python** (`backend/`, FastAPI + SQLite) iniciado e encerrado automaticamente pelo app desktop:
  porta aleatória em `127.0.0.1`, token de sessão de 256 bits, vigia do PID do app (sem processos órfãos),
  desligamento gracioso ao fechar.
- **Biblioteca interna**: originais e processados organizados em `originals/`, `processed/`, `projects/`, `workflows/`
  na pasta escolhida pelo usuário (padrão: Imagens/FREE MAGIC); deduplicação por SHA-256; miniaturas.
- Imagens abertas no visualizador são salvas automaticamente como originais (estado exibido no inspetor).
- **TIFF no visualizador**, inclusive 16 bits, via pré-visualização PNG gerada pelo backend.
- **Fila de processamento**: cada tarefa em subprocesso; progresso real por WebSocket; cancelar (na fila ou em
  execução), reprocessar, histórico com tempo decorrido e mensagens de erro; badge de pendências na barra lateral.
- Primeira tarefa real: **exportação/conversão** para PNG, JPEG (qualidade) e TIFF (LZW), preservando perfil ICC.
- Abrir resultado de uma tarefa em comparação antes/depois; "Comparar com o original" na biblioteca.
- Diálogo nativo de escolha de pasta (`pick_directory`) para trocar o local da biblioteca.
- App de **instância única** (abrir de novo foca a janela existente).
- Barra de status com o estado real do backend e da fila.

### Segurança
- Rotas autenticadas; `/health` sem dados; OpenAPI desativado; proteção contra DNS rebinding; CORS restrito.
- Uploads validados por magic bytes + Pillow, com limites de tamanho e de megapixels; nomes higienizados.
- A biblioteca não pode ser apontada para a pasta de instalação nem para a pasta de dados internos.

### Corrigido
- No Windows, uma thread lendo a entrada padrão travava os subprocessos de trabalho; o backend agora vigia o
  PID do app (teste de regressão com o processo real).

### Testes
- Backend: 45 testes (pytest). Rust: 6. Frontend: 12. Fluxo completo verificado no app desktop em Windows 10.

### Pendente
- Na versão instalada o backend aparece como "indisponível": o ambiente Python é provisionado pelo assistente
  da Fase 4. Nesta versão ele roda a partir do código-fonte com `uv` (desenvolvimento).
- Pausar tarefas: nenhum motor atual suporta; o botão não é exibido.
- Vídeos na biblioteca: Fase 9.

## [0.2.0] — 2026-12-05 — Fase 2: aplicativo desktop Tauri 2

### Adicionado
- Shell desktop Tauri 2 / Rust (`src-tauri/`): janela nativa 1440×900 (mínimo 1100×680), tema escuro, ícones do app.
- Comando `get_platform_info`: sistema operacional, arquitetura, versão e diretórios padrão (dados do app e biblioteca)
  obtidos pelo Rust; exibidos na barra de status.
- Diálogo nativo de abrir imagens (`pick_images`) com leitura feita pelo Rust (`read_picked_file`): IDs de uso único,
  limite de 512 MB, a interface não recebe permissão de sistema de arquivos.
- Seleção de duas imagens no diálogo abre direto a comparação antes/depois.
- Content Security Policy restrita (scripts só do app; conexões só IPC e `127.0.0.1`).
- Configuração de instaladores: NSIS (`.exe`, pt-BR/en, instalação por usuário ou para todos), MSI, `.app` e DMG.
- `package.json` na raiz com scripts `dev`, `build`, `build:nsis`, `icons`.
- Testes em Rust para o registro de arquivos de uso único.

### Verificado
- Windows 10 x64: `tauri dev` e build de release abrem a janela, diálogo nativo e visualizador funcionam;
  instalador NSIS gerado (1,26 MB). App de release: 3,4 MB.

### Não verificado / pendente
- macOS (.app/DMG): configuração pronta, mas exige build em um Mac (Fase 10).
- MSI não foi gerado nos testes (requer download do WiX pelo bundler); NSIS é o alvo testado.
- Instaladores sem assinatura digital (alerta do SmartScreen) — tratado na Fase 11.

## [0.1.0] — 2026-12-05 — Fase 1: arquitetura e identidade visual

### Adicionado
- Estrutura modular do repositório (`frontend/`, `src-tauri/`, `backend/`, `ai-engine/`, `models/`, `workflows/`,
  `storage/`, `docs/`, `scripts/`, `installers/`, `tests/`).
- Documento de arquitetura, roadmap, guias de instalação e desenvolvimento, levantamento de licenças de modelos.
- Frontend React 19 + TypeScript + Vite + Tailwind CSS v4 + componentes no padrão shadcn/ui + ícones Lucide.
- Identidade visual FREE MAGIC (dark mode grafite/preto com acentos violeta, logotipo, animações suaves,
  respeito a `prefers-reduced-motion`).
- Layout profissional: barra superior, barra lateral de módulos, área central, inspetor e barra de status.
- **Visualizador de imagens funcional**: zoom no cursor, pan, ajustar à tela, 100%, tela cheia,
  comparação antes/depois com divisor vertical, coordenadas de pixel, resolução, megapixels, tamanho e formato.
- Identificação de formato de imagem por *magic bytes* (PNG, JPEG, WEBP, TIFF, BMP, GIF).
- Scripts de verificação de ambiente de desenvolvimento (`scripts/check-env.ps1`, `scripts/check-env.sh`).
- Testes unitários (Vitest) para a matemática do visualizador e detecção de formatos.

### Não implementado (identificado na UI)
- Todos os módulos de IA, biblioteca, fila e AI Engine Manager — previstos nas Fases 3 a 9.
- Pré-visualização de TIFF (WebView não decodifica TIFF nativamente; conversão ficará no backend, Fase 3).
- Aplicativo desktop Tauri (Fase 2): por enquanto a interface roda apenas no servidor de desenvolvimento.
