# Assinatura de código (Windows)

O instalador do FREE MAGIC está **pronto para ser assinado**, mas o projeto ainda não tem certificado. Sem assinatura,
o Windows SmartScreen mostra “Editor desconhecido” e alguns antivírus (ex.: Avast CyberCapture) isolam o app na
primeira execução. Com assinatura, o app, o desinstalador e o instalador passam a mostrar o editor verificado.

## Como funciona

| Peça | Papel |
|---|---|
| [`scripts/build-installer.ps1`](../scripts/build-installer.ps1) | Gera o instalador NSIS e o `.sha256`. Se houver certificado configurado, passa ao Tauri um `signCommand` que assina cada executável. `-RequireSignature` faz o build falhar sem certificado. |
| [`scripts/sign.ps1`](../scripts/sign.ps1) | Assina um arquivo com `signtool` (SHA-256 + carimbo de tempo RFC 3161, 3 tentativas). |
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Job `desktop`: assina quando os segredos existem; publica o instalador e o `.sha256` como artefato. |

**O certificado nunca entra no repositório.** Ele chega só por variáveis de ambiente (local) ou segredos do GitHub (CI).
O `.gitignore` já bloqueia `*.pfx`/`*.p12`/`*.pem`.

## Opções de certificado

| Opção | Custo aproximado | Observação |
|---|---|---|
| [SignPath Foundation](https://signpath.org/) | grátis para open source | Exige repositório público e aprovação; a assinatura roda no serviço deles (adaptar o passo do CI). |
| Azure Trusted Signing | ~US$ 10/mês | Verificação de identidade; usa `signtool` com o plugin da Microsoft (adaptar `sign.ps1`). |
| Certificado OV/EV de uma autoridade (DigiCert, Sectigo…) | US$ 200–400/ano | Desde 2023 vem em token USB/HSM: use `FREE_MAGIC_SIGN_THUMBPRINT`. |

## Caminho escolhido: SignPath Foundation (grátis para código aberto)

O workflow já tem o passo **Assinar com SignPath**, inativo até a aprovação. Para ativar:

1. Publicar o repositório no GitHub como **público** (licença MIT, já no repositório).
2. Ter ao menos uma versão publicada (tag `v*` com o instalador do CI como release).
3. Pedir a entrada no programa em <https://signpath.org/> (formulário “Apply”), informando o repositório.
   A [política de assinatura](CODE_SIGNING_POLICY.md) exigida já está pronta e linkada no README.
4. Após a aprovação, no SignPath: criar o projeto (`free-magic`), a política `release-signing` e a configuração de
   artefato apontando para o `.exe` dentro do zip do artefato `free-magic-nsis`; conectar o *trusted build system*
   GitHub.com.
5. No GitHub (Settings → Secrets and variables → Actions):
   - segredo `SIGNPATH_API_TOKEN`;
   - variáveis `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`, `SIGNPATH_SIGNING_POLICY_SLUG`.
6. A cada tag `v*`, o CI envia o instalador, um mantenedor aprova no SignPath e o artefato
   `free-magic-nsis-signed` sai assinado. O editor exibido no Windows é **“SignPath Foundation”**.

Limite atual: o SignPath assina o instalador (o que o SmartScreen confere). O `free-magic.exe` dentro dele continua
sem assinatura nesse caminho; os scripts locais abaixo assinam tudo quando há certificado próprio.

## Assinar localmente

```powershell
# com arquivo .pfx
$env:FREE_MAGIC_SIGN_PFX = 'C:\caminho\certificado.pfx'
$env:FREE_MAGIC_SIGN_PFX_PASSWORD = '<senha>'
# ou com certificado/token já instalado no Windows
$env:FREE_MAGIC_SIGN_THUMBPRINT = '<impressão digital SHA-1>'

powershell -ExecutionPolicy Bypass -File scripts/build-installer.ps1 -RequireSignature
```

Opcionais: `FREE_MAGIC_TIMESTAMP_URL` (padrão `http://timestamp.digicert.com`) e `SIGNTOOL` (padrão: Windows SDK).
Requer o Windows SDK (vem com o Visual Studio Build Tools).

## Assinar no CI (GitHub Actions)

1. Em **Settings → Secrets and variables → Actions → Secrets**, crie:
   - `SIGN_PFX_BASE64` — o `.pfx` em base64: `[Convert]::ToBase64String([IO.File]::ReadAllBytes('cert.pfx')) | Set-Clipboard`
   - `SIGN_PFX_PASSWORD` — a senha do `.pfx`.
2. (Recomendado) Em **Variables**, crie `REQUIRE_SIGNATURE = true` para que um build sem certificado falhe.
3. O artefato `free-magic-nsis` traz o instalador assinado e o `.sha256`.

O `.pfx` é gravado só na pasta temporária do runner e apagado ao fim do job, mesmo em caso de erro.

## Conferir

```powershell
Get-AuthenticodeSignature '.\FREE MAGIC_<versão>_x64-setup.exe' | Format-List Status, SignerCertificate, TimeStamperCertificate
```

`Status = Valid` com o nome do editor esperado. O caminho foi testado (v0.12.0) com um certificado autoassinado
temporário: o Tauri chamou `sign.ps1` para o app, os plugins NSIS, o desinstalador e o instalador, e o instalador
saiu assinado com carimbo de tempo (status `UnknownError`, esperado para certificado não confiável).
