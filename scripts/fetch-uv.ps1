# Baixa o uv (Astral, MIT/Apache-2.0) usado pelo instalador para provisionar o Python do FREE MAGIC.
# Versão fixada e verificada por SHA-256 (arquivo .sha256 publicado na mesma release oficial).
$ErrorActionPreference = 'Stop'
$Version = '0.13.13'
$Asset = 'uv-x86_64-pc-windows-msvc.zip'
$Base = "https://github.com/astral-sh/uv/releases/download/$Version"
$Dest = Join-Path $PSScriptRoot '..\src-tauri\binaries'
New-Item -ItemType Directory -Force $Dest | Out-Null
$Tmp = Join-Path ([IO.Path]::GetTempPath()) "free-magic-uv-$Version"
New-Item -ItemType Directory -Force $Tmp | Out-Null
$Zip = Join-Path $Tmp $Asset
Invoke-WebRequest "$Base/$Asset" -OutFile $Zip -UseBasicParsing
$Expected = ((Invoke-RestMethod "$Base/$Asset.sha256") -split '\s+')[0].Trim()
$Actual = (Get-FileHash $Zip -Algorithm SHA256).Hash.ToLower()
if ($Actual -ne $Expected.ToLower()) { throw "uv SHA-256 mismatch: $Actual <> $Expected" }
Expand-Archive $Zip -DestinationPath $Tmp -Force
Copy-Item (Join-Path $Tmp 'uv.exe') (Join-Path $Dest 'uv.exe') -Force
Invoke-WebRequest "https://raw.githubusercontent.com/astral-sh/uv/$Version/LICENSE-MIT" -OutFile (Join-Path $Dest 'uv-LICENSE-MIT') -UseBasicParsing
Write-Host "uv $Version verified and copied to src-tauri\binaries"
