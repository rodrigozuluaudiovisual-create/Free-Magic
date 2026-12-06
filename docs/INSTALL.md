# Instalação (Windows 10/11 x64)

## Requisitos

| | Mínimo | Recomendado |
|---|---|---|
| Sistema | Windows 10 ou 11, 64 bits | Windows 11 |
| RAM | 8 GB | 32 GB ou mais (geração de vídeo) |
| GPU | — (CPU funciona para upscale, enhance, remoção de fundo e vídeo) | NVIDIA RTX com 8 GB+ (imagem) ou 16 GB+ (geração de vídeo) |
| Disco | ~3 GB (app + runtime de IA) | 50 GB+ livres para modelos; prefira um disco com espaço |
| Internet | Só para baixar o runtime e os modelos, sempre com sua confirmação | |

## Instalar

1. Baixe `FREE MAGIC_<versão>_x64-setup.exe` e, se quiser, confira o arquivo `.sha256` publicado ao lado:
   ```powershell
   (Get-FileHash '.\FREE MAGIC_<versão>_x64-setup.exe' -Algorithm SHA256).Hash
   ```
2. Execute o instalador. Enquanto o projeto não tiver certificado ([docs/SIGNING.md](SIGNING.md)), o SmartScreen
   mostra “Editor desconhecido” → **Mais informações → Executar assim mesmo**.
3. Na primeira abertura, clique em **Preparar e iniciar**: o app baixa um Python 3.12 isolado e as bibliotecas do
   servidor local (≈ 60 MB) para `%LOCALAPPDATA%\FreeMagic\runtime`. Nada é instalado no sistema.
4. Abra o **AI Engine Manager**:
   - confira o hardware detectado;
   - instale o **runtime PyTorch** recomendado (CUDA 13.2 ≈ 2,1 GB para RTX 20+ com driver ≥ 580.88;
     CUDA 12.6 ≈ 2,6 GB para GPUs/drivers antigos; CPU ≈ 270 MB sem GPU NVIDIA);
   - se o disco C: tiver pouco espaço, use **Trocar pasta** antes de baixar modelos;
   - baixe os modelos dos módulos que for usar. Cada download mostra tamanho e licença e só começa com sua confirmação.

## Atualizar

Instale a versão nova por cima da antiga. Na primeira abertura o app pode pedir para atualizar o ambiente local
(só as bibliotecas que mudaram). Modelos, biblioteca e configurações são mantidos.

## Onde ficam os arquivos

| Conteúdo | Local |
|---|---|
| Programa | `C:\Program Files\FREE MAGIC` (ou `%LOCALAPPDATA%\FREE MAGIC` se instalado só para o usuário) |
| Banco, logs, runtime Python e PyTorch | `%LOCALAPPDATA%\FreeMagic` |
| Modelos (padrão; **Engine Manager → Trocar pasta**) | `%LOCALAPPDATA%\FreeMagic\models` |
| Biblioteca (padrão; **Biblioteca → Alterar pasta**) | `%USERPROFILE%\Pictures\FREE MAGIC` |

## Desinstalar

Use **Configurações → Aplicativos** (ou “Adicionar ou remover programas”). O desinstalador remove o programa; para
liberar o espaço do runtime e dos modelos, apague também `%LOCALAPPDATA%\FreeMagic` e a pasta de modelos que você
tiver escolhido. A biblioteca com suas imagens e vídeos **nunca** é apagada automaticamente.

## Problemas comuns

| Sintoma | Solução |
|---|---|
| O app não abre depois de instalar/atualizar | Antivírus isolou o executável (ex.: Avast CyberCapture). Adicione uma exceção para a pasta do programa. |
| “Preparar ambiente” falha por certificado/HTTPS | Antivírus que inspeciona HTTPS: o `uv` já usa os certificados do Windows; tente de novo ou desative a inspeção HTTPS temporariamente. |
| “CUDA indisponível” | Atualize o driver NVIDIA ou instale a variante CUDA 12.6 / CPU no Engine Manager. |
| Falta de memória da GPU | Reduza resolução/duração; feche outros programas que usam a GPU. |
| Download de modelo interrompido | Clique em **Baixar** de novo: ele retoma de onde parou e confere o SHA-256. |
| Disco cheio | Mude as pastas de modelos e da biblioteca para outro disco. |

Log do servidor local: `%LOCALAPPDATA%\FreeMagic\logs\backend.log` (o caminho aparece ao passar o mouse sobre o
estado do backend na barra de status). O servidor escuta somente em `127.0.0.1` e não é acessível pela rede.
