# Gera o instalador NSIS do FREE MAGIC e o arquivo .sha256 ao lado dele.
# Com certificado configurado (ver scripts/sign.ps1 e docs/SIGNING.md), o Tauri assina o app, o desinstalador e o
# instalador; sem certificado, gera um instalador de teste SEM assinatura (ou falha, com -RequireSignature).
# Uso: powershell -ExecutionPolicy Bypass -File scripts/build-installer.ps1 [-RequireSignature]
param([switch]$RequireSignature)

$ErrorActionPreference = 'Stop'
$Root = Resolve-Path (Join-Path $PSScriptRoot '..')
$signing = [bool]($env:FREE_MAGIC_SIGN_PFX -or $env:FREE_MAGIC_SIGN_THUMBPRINT)

if (-not (Test-Path (Join-Path $Root 'src-tauri\binaries\uv.exe'))) {
    throw 'uv.exe ausente: rode antes scripts/fetch-uv.ps1'
}
if ($RequireSignature -and -not $signing) {
    throw 'Assinatura exigida, mas nenhum certificado configurado (FREE_MAGIC_SIGN_PFX ou FREE_MAGIC_SIGN_THUMBPRINT).'
}

$buildArgs = @('tauri', 'build', '--bundles', 'nsis')
if ($signing) {
    # Configuração extra só para este build (caminho absoluto: a pasta do projeto pode ter espaços).
    $conf = @{ bundle = @{ windows = @{ signCommand = @{
        cmd  = 'powershell'
        args = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $PSScriptRoot 'sign.ps1'), '%1')
    } } } }
    $confFile = Join-Path ([IO.Path]::GetTempPath()) 'free-magic-signing.conf.json'
    # UTF-8 sem BOM: o leitor JSON do Tauri não aceita BOM.
    [IO.File]::WriteAllText($confFile, ($conf | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
    $buildArgs += @('--config', $confFile)
    Write-Host 'Build ASSINADO.' -ForegroundColor Green
} else {
    Write-Host 'Nenhum certificado configurado: instalador de teste SEM assinatura.' -ForegroundColor Yellow
}

Push-Location $Root
try {
    & npx @buildArgs
    if ($LASTEXITCODE -ne 0) { throw "tauri build falhou ($LASTEXITCODE)" }
} finally {
    Pop-Location
    if ($confFile) { Remove-Item $confFile -ErrorAction SilentlyContinue }
}

$version = (Get-Content (Join-Path $Root 'package.json') -Raw | ConvertFrom-Json).version
$setup = Get-ChildItem (Join-Path $Root 'src-tauri\target\release\bundle\nsis') -Filter "*_${version}_x64-setup.exe" |
    Select-Object -First 1
if (-not $setup) { throw "instalador da versão $version não encontrado" }

$hash = (Get-FileHash $setup.FullName -Algorithm SHA256).Hash.ToLower()
"$hash  $($setup.Name)" | Set-Content -Encoding ascii "$($setup.FullName).sha256"

$sig = Get-AuthenticodeSignature $setup.FullName
Write-Host "`nInstalador: $($setup.FullName)"
Write-Host "SHA-256:    $hash"
Write-Host "Assinatura: $($sig.Status)$(if ($sig.SignerCertificate) { ' — ' + $sig.SignerCertificate.Subject })"
if ($signing -and -not $sig.SignerCertificate) { throw 'o instalador deveria estar assinado e não está' }
