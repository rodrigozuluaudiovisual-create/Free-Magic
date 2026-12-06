# Assina um arquivo (exe/dll) com Authenticode. Chamado pelo Tauri para o app, o instalador e o desinstalador
# quando o build é feito com scripts/build-installer.ps1 e um certificado está configurado.
#
# O certificado NUNCA fica no código. Configure UMA das opções por variáveis de ambiente (ou segredos do CI):
#   FREE_MAGIC_SIGN_PFX + FREE_MAGIC_SIGN_PFX_PASSWORD   arquivo .pfx e sua senha
#   FREE_MAGIC_SIGN_THUMBPRINT                          certificado já instalado no repositório do Windows
#                                                       (inclui tokens USB / HSM do fornecedor)
# Opcionais:
#   FREE_MAGIC_TIMESTAMP_URL   servidor de carimbo de tempo RFC 3161 (padrão: DigiCert)
#   SIGNTOOL                   caminho do signtool.exe (padrão: Windows SDK mais recente)
param([Parameter(Mandatory = $true)][string]$File)

$ErrorActionPreference = 'Stop'

function Find-SignTool {
    if ($env:SIGNTOOL) { return $env:SIGNTOOL }
    $kits = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
    $tool = Get-ChildItem $kits -Filter signtool.exe -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.Directory.Name -eq 'x64' } | Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $tool) { throw 'signtool.exe não encontrado: instale o Windows SDK ou defina SIGNTOOL.' }
    return $tool.FullName
}

if (-not (Test-Path -LiteralPath $File)) { throw "arquivo não encontrado: $File" }
$timestamp = if ($env:FREE_MAGIC_TIMESTAMP_URL) { $env:FREE_MAGIC_TIMESTAMP_URL } else { 'http://timestamp.digicert.com' }
$sign = @('sign', '/fd', 'SHA256', '/tr', $timestamp, '/td', 'SHA256', '/d', 'FREE MAGIC')

if ($env:FREE_MAGIC_SIGN_PFX) {
    if (-not (Test-Path -LiteralPath $env:FREE_MAGIC_SIGN_PFX)) { throw 'FREE_MAGIC_SIGN_PFX aponta para um arquivo inexistente.' }
    $sign += @('/f', $env:FREE_MAGIC_SIGN_PFX)
    if ($env:FREE_MAGIC_SIGN_PFX_PASSWORD) { $sign += @('/p', $env:FREE_MAGIC_SIGN_PFX_PASSWORD) }
} elseif ($env:FREE_MAGIC_SIGN_THUMBPRINT) {
    $sign += @('/sha1', $env:FREE_MAGIC_SIGN_THUMBPRINT)
} else {
    throw 'Nenhum certificado configurado (FREE_MAGIC_SIGN_PFX ou FREE_MAGIC_SIGN_THUMBPRINT).'
}

$tool = Find-SignTool
# Repete por instabilidade eventual do servidor de carimbo de tempo.
for ($try = 1; $try -le 3; $try++) {
    & $tool @sign $File | Out-Host
    if ($LASTEXITCODE -eq 0) { break }
    if ($try -eq 3) { throw "signtool falhou ($LASTEXITCODE) ao assinar $File" }
    Start-Sleep -Seconds (5 * $try)
}
Write-Host "Assinado: $File"
