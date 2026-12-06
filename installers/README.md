# installers

Recursos e configuração dos instaladores (Fase 11): ícones, banners NSIS, fundo do DMG, scripts de assinatura/notarização.

- `windows/` — NSIS (`.exe`) e WiX (`.msi`) gerados pelo `tauri build`.
- `macos/` — `.app` e `.dmg` (aarch64 e x86_64), entitlements e notarização.

Os instaladores **não** embutem Python/PyTorch: o assistente de primeiro uso provisiona o ambiente de IA com o `uv`
(ver [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md#3-ambiente-python-sem-pré-requisitos)).
