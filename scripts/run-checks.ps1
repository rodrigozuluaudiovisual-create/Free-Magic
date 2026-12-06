# Roda localmente as mesmas verificações do CI (.github/workflows/ci.yml).
# Uso: powershell -ExecutionPolicy Bypass -File scripts/run-checks.ps1 [-SkipRust] [-Installer]
#   -SkipRust   pula `cargo test` (a primeira compilação leva alguns minutos)
#   -Installer  também gera o instalador NSIS de teste (sem assinatura)
# Não baixa modelos de IA nem PyTorch; não altera nada fora das pastas de build do projeto.
param([switch]$SkipRust, [switch]$Installer)

$ErrorActionPreference = 'Stop'
$Root = Resolve-Path (Join-Path $PSScriptRoot '..')
$results = [ordered]@{}

function Invoke-Check([string]$Name, [string]$Dir, [scriptblock]$Body) {
    Write-Host "`n=== $Name ===" -ForegroundColor Cyan
    Push-Location (Join-Path $Root $Dir)
    $t = [Diagnostics.Stopwatch]::StartNew()
    try {
        & $Body
        if ($LASTEXITCODE -ne 0) { throw "código de saída $LASTEXITCODE" }
        $results[$Name] = "OK ($([int]$t.Elapsed.TotalSeconds) s)"
    } catch {
        $results[$Name] = "FALHOU: $_"
    } finally {
        Pop-Location
    }
}

Invoke-Check 'Frontend: lint' 'frontend' { npm run lint }
Invoke-Check 'Frontend: testes' 'frontend' { npm test }
Invoke-Check 'Frontend: tipos + build' 'frontend' { npm run build }
Invoke-Check 'Backend: ruff' 'backend' { uv run --frozen ruff check . }
Invoke-Check 'Backend: pytest' 'backend' { uv run --frozen pytest -q }
if (-not $SkipRust) {
    Invoke-Check 'Desktop: cargo test' 'src-tauri' { cargo test --locked }
}
if ($Installer) {
    Invoke-Check 'Desktop: instalador NSIS' '.' { npm run build:nsis }
}

Write-Host "`n=== Resumo ===" -ForegroundColor Cyan
$failed = $false
foreach ($k in $results.Keys) {
    $ok = $results[$k].StartsWith('OK')
    if (-not $ok) { $failed = $true }
    Write-Host ("{0,-28} {1}" -f $k, $results[$k]) -ForegroundColor ($(if ($ok) { 'Green' } else { 'Red' }))
}
if ($failed) { exit 1 }
