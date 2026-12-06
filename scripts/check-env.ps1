# FREE MAGIC — verificação do ambiente de desenvolvimento (Windows)
# Uso: powershell -ExecutionPolicy Bypass -File scripts/check-env.ps1
# Apenas lê informações; não instala nada.

$ErrorActionPreference = 'SilentlyContinue'
$fail = 0

function Test-Tool([string]$Name, [string]$Cmd, [string]$VersionArg, [int]$Phase, [string]$Hint) {
    $c = Get-Command $Cmd -ErrorAction SilentlyContinue
    if ($c) {
        $v = (& $Cmd $VersionArg 2>&1 | Select-Object -First 1)
        Write-Host ("  [OK]   {0,-10} {1}" -f $Name, $v) -ForegroundColor Green
    } else {
        Write-Host ("  [--]   {0,-10} ausente (necessario na Fase {1}) -> {2}" -f $Name, $Phase, $Hint) -ForegroundColor Yellow
        if ($Phase -le 1) { $script:fail = 1 }
    }
}

Write-Host "`nFREE MAGIC - verificacao do ambiente`n" -ForegroundColor Magenta
Write-Host "Ferramentas:"
Test-Tool 'Node.js' 'node'   '--version' 1 'winget install OpenJS.NodeJS.LTS'
Test-Tool 'npm'     'npm'    '--version' 1 'incluido no Node.js'
Test-Tool 'Git'     'git'    '--version' 1 'winget install Git.Git'
Test-Tool 'Rust'    'rustc'  '--version' 2 'winget install Rustlang.Rustup'
Test-Tool 'Cargo'   'cargo'  '--version' 2 'incluido no rustup'
Test-Tool 'Python'  'python' '--version' 3 'winget install Python.Python.3.12'
Test-Tool 'uv'      'uv'     '--version' 3 'winget install astral-sh.uv'
Test-Tool 'FFmpeg'  'ffmpeg' '-version'  9 'winget install Gyan.FFmpeg'

Write-Host "`nCompilador C++ (MSVC, Fase 2):"
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = if (Test-Path $vswhere) { & $vswhere -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property displayName | Select-Object -First 1 }
if ($vs) { Write-Host "  [OK]   $vs" -ForegroundColor Green } else { Write-Host "  [--]   Visual Studio Build Tools com C++ nao encontrado" -ForegroundColor Yellow }

Write-Host "`nWebView2 (Fase 2):"
$wv = (Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}').pv
if ($wv) { Write-Host "  [OK]   $wv" -ForegroundColor Green } else { Write-Host "  [--]   nao encontrado (o instalador do app o incluira)" -ForegroundColor Yellow }

Write-Host "`nHardware:"
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$ram = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
Write-Host ("  CPU    {0} ({1} threads)" -f $cpu.Name.Trim(), $cpu.NumberOfLogicalProcessors)
Write-Host ("  RAM    {0:N1} GB" -f $ram)
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader | ForEach-Object { Write-Host "  GPU    $_ (CUDA disponivel)" -ForegroundColor Green }
} else {
    Get-CimInstance Win32_VideoController | ForEach-Object { Write-Host "  GPU    $($_.Name) (sem CUDA: modulos de IA rodarao em CPU quando suportado)" -ForegroundColor Yellow }
}
$here = (Get-Location).Drive
$free = (Get-PSDrive $here.Name).Free / 1GB
$color = if ($free -lt 30) { 'Yellow' } else { 'Green' }
Write-Host ("  Disco  {0:N1} GB livres em {1}:  (modelos de IA ocupam de 2 a 30 GB cada)" -f $free, $here.Name) -ForegroundColor $color

Write-Host ""
exit $fail
