# Instalação (Windows 10/11 x64)

1. Execute `FREE MAGIC_<versão>_x64-setup.exe`. O instalador ainda não é assinado: o SmartScreen pode
   mostrar "Editor desconhecido" → **Mais informações → Executar assim mesmo**.
2. Na primeira abertura, o app pede para **preparar o ambiente local**: baixa um Python 3.12 isolado e as
   bibliotecas do servidor (≈ 60 MB) para `%LOCALAPPDATA%\FreeMagic\runtime`. Nada é instalado no sistema.
3. Abra **AI Engine Manager**:
   - confira o hardware detectado;
   - instale o **runtime PyTorch** recomendado (CUDA 13.2 ≈ 2,1 GB para GPUs NVIDIA RTX 20+ com driver ≥ 580.88;
     CUDA 12.6 ≈ 2,6 GB para GPUs/drivers antigos; CPU ≈ 270 MB sem GPU NVIDIA);
   - baixe pelo menos um modelo Real-ESRGAN (5 a 67 MB cada).
4. Em **Image Upscaler**, abra uma imagem, escolha modelo/escala/formato e clique em **Ampliar**.
   O resultado vai para a Biblioteca e abre em comparação antes/depois.

## Onde ficam os arquivos

| Conteúdo | Local |
|---|---|
| Banco, logs, runtime Python e PyTorch | `%LOCALAPPDATA%\FreeMagic` |
| Modelos (padrão, configurável) | `%LOCALAPPDATA%\FreeMagic\models` |
| Biblioteca (padrão, configurável) | `%USERPROFILE%\Pictures\FREE MAGIC` |

## Desinstalar

Use "Adicionar ou remover programas". Para liberar o espaço do runtime e dos modelos, apague também
`%LOCALAPPDATA%\FreeMagic` (a biblioteca de imagens não é apagada).

## Problemas comuns

- **Antivírus que inspeciona HTTPS (ex.: Avast)**: o `uv` usa os certificados do Windows (`system-certs`).
- **"CUDA indisponível"**: atualize o driver NVIDIA ou instale a variante CUDA 12.6 / CPU.
- Log do servidor local: `%LOCALAPPDATA%\FreeMagic\logs\backend.log`.
