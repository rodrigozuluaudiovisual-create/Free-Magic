# installers

O instalador Windows (NSIS) é configurado em [src-tauri/tauri.conf.json](../src-tauri/tauri.conf.json) (`bundle`)
e gerado por [scripts/build-installer.ps1](../scripts/build-installer.ps1), que também cria o `.sha256` e assina
tudo quando há certificado — ver [docs/SIGNING.md](../docs/SIGNING.md). Saída: `src-tauri/target/release/bundle/nsis/`.

Os instaladores **não** embutem Python/PyTorch: o assistente de primeiro uso provisiona o ambiente de IA com o `uv`
(ver [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md#3-ambiente-python-sem-pré-requisitos)).
