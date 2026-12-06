#!/usr/bin/env bash
# FREE MAGIC — verificação do ambiente de desenvolvimento (macOS / Linux)
# Uso: bash scripts/check-env.sh      — apenas lê informações; não instala nada.
set -u
fail=0
ok()   { printf "  \033[32m[OK]\033[0m   %-10s %s\n" "$1" "$2"; }
miss() { printf "  \033[33m[--]\033[0m   %-10s ausente (necessario na Fase %s) -> %s\n" "$1" "$2" "$3"; [ "$2" -le 1 ] && fail=1; }
tool() { # nome comando arg fase dica
  if command -v "$2" >/dev/null 2>&1; then ok "$1" "$("$2" "$3" 2>&1 | head -1)"; else miss "$1" "$4" "$5"; fi
}

printf "\n\033[35mFREE MAGIC - verificacao do ambiente\033[0m\n\nFerramentas:\n"
tool Node.js node    --version 1 "brew install node"
tool npm     npm     --version 1 "incluido no Node.js"
tool Git     git     --version 1 "xcode-select --install"
tool Rust    rustc   --version 2 "https://rustup.rs"
tool Cargo   cargo   --version 2 "incluido no rustup"
tool Python  python3 --version 3 "brew install python@3.12"
tool uv      uv      --version 3 "brew install uv"
tool FFmpeg  ffmpeg  -version  9 "brew install ffmpeg"

printf "\nHardware:\n"
if [ "$(uname -s)" = "Darwin" ]; then
  arch=$(uname -m)
  printf "  CPU    %s (%s)\n" "$(sysctl -n machdep.cpu.brand_string)" "$arch"
  printf "  RAM    %s GB\n" "$(( $(sysctl -n hw.memsize) / 1073741824 ))"
  if [ "$arch" = "arm64" ]; then
    printf "  GPU    Apple Silicon - Metal/MPS disponivel\n"
  else
    printf "  GPU    Mac Intel - sem MPS em PyTorch recente; varios modulos rodarao em CPU ou ficarao indisponiveis\n"
  fi
  command -v xcode-select >/dev/null && xcode-select -p >/dev/null 2>&1 && ok "Xcode CLT" "$(xcode-select -p)" || miss "Xcode CLT" 2 "xcode-select --install"
else
  printf "  CPU    %s\n" "$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs)"
  command -v nvidia-smi >/dev/null && nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | sed 's/^/  GPU    /'
fi
printf "  Disco  %s livres no volume atual (modelos de IA ocupam de 2 a 30 GB cada)\n\n" "$(df -h . | awk 'NR==2{print $4}')"
exit $fail
