# Roteiro de testes manuais

O que o CI **não** cobre: o instalador de verdade, a GPU e os modelos de IA. Rode este roteiro no Windows 10/11 x64
antes de cada versão, com o instalador gerado (`npm run build:nsis` ou o artefato `free-magic-nsis-unsigned` do CI).

Marque cada item. Um item só passa se o resultado for **real** (arquivo gerado, aberto e conferido), nunca só a
barra de progresso. Anote versão, GPU/driver e tempo dos itens marcados com ⏱.

**Antes de começar:** `powershell -ExecutionPolicy Bypass -File scripts/run-checks.ps1` deve terminar sem falhas.

## 1. Instalação e inicialização

- [ ] O instalador abre (alerta do SmartScreen esperado enquanto não houver assinatura) e instala sem erro.
- [ ] Antivírus: se o app não abrir, verificar se foi isolado (ex.: Avast CyberCapture) e liberar.
- [ ] Propriedades de `C:\Program Files\FREE MAGIC\free-magic.exe` mostram a versão esperada.
- [ ] Primeira execução: o cartão “Preparar o ambiente local” baixa o runtime e a barra de status fica “Backend conectado”.
- [ ] Atualização sobre versão anterior: o ambiente é atualizado e modelos/biblioteca continuam lá.
- [ ] Segurança: `netstat -ano | findstr LISTENING` mostra o backend só em `127.0.0.1` (nunca `0.0.0.0`).
- [ ] Fechar o app encerra o processo do backend (Gerenciador de Tarefas).

## 2. AI Engine Manager

- [ ] Hardware detectado confere (CPU, RAM, GPU/VRAM, discos).
- [ ] Runtime recomendado corresponde à GPU; instalar/remover runtime funciona.
- [ ] “Trocar pasta” de modelos: novos downloads vão para a pasta escolhida; modelos antigos seguem utilizáveis.
- [ ] Baixar um modelo pequeno (ex.: Real-ESRGAN): pede confirmação, mostra progresso, termina “Instalado”.
- [ ] Cancelar um download no meio e baixar de novo: retoma de onde parou.
- [ ] Remover um modelo: some da lista e os arquivos são apagados.

## 3. Biblioteca

- [ ] Importar PNG, JPG, WEBP, TIFF e um vídeo MP4: aparecem com miniatura.
- [ ] Importar arquivo inválido (ex.: `.txt` renomeado para `.png`): recusado com mensagem clara.
- [ ] Filtros Todo / Originais / Processados funcionam.
- [ ] “Alterar pasta”: novos arquivos vão para a nova pasta; os antigos continuam abrindo.

## 4. Imagem

- [ ] Upscaler: 2x e 4x com Real-ESRGAN; comparação antes/depois; exportar PNG/JPG/TIFF. ⏱
- [ ] Enhancer: intensidade baixa e alta dão resultados visivelmente diferentes. ⏱
- [ ] Generator (SDXL): prompt + negativo, proporções, seed fixa repete a mesma imagem. ⏱
- [ ] Editor → Remover fundo: transparente, cor sólida e máscara.
- [ ] Editor → Inpainting e Outpainting: a área pintada muda, o resto fica igual. ⏱
- [ ] Editor → Texto (InstructPix2Pix): a instrução é aplicada. ⏱
- [ ] Relight (IC-Light): direção e prompt da luz mudam a iluminação. ⏱

## 5. Video Studio

- [ ] Abrir MP4 e MOV; informações (resolução, fps, duração, áudio) corretas.
- [ ] FPS (RIFE 2x): fps dobra, nº de quadros ~dobra, áudio preservado. ⏱
- [ ] Upscale de vídeo: resolução final correta, reprodução lado a lado sincronizada. ⏱
- [ ] Gerar (Wan 2.2) texto → vídeo, 2 s: MP4 1280×704, 49 quadros, 24 fps, conteúdo condiz com o prompt. ⏱
- [ ] Gerar com imagem inicial: o 1º quadro corresponde à imagem. ⏱
- [ ] Cancelar uma geração em andamento: a fila mostra “cancelada” e a GPU é liberada.

## 6. Fila e erros

- [ ] Várias tarefas em fila rodam uma por vez, com progresso real.
- [ ] Tarefa sem modelo instalado: botão leva ao AI Engine Manager (nada é simulado).
- [ ] Sem GPU NVIDIA (ou runtime CPU): recursos que exigem CUDA mostram aviso em vez de falhar.

## Registro

| Data | Versão | GPU / driver | Resultado | Observações |
|---|---|---|---|---|
| 2026-12-06 | 0.11.0 | RTX 3080 / 621.26 | seções 1, 2, 4 e 5 conferidas ao longo das fases 8–9 | Wan 2.2 2 s/19 passos ≈ 4–5 min |
