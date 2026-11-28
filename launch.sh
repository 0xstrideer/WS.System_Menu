#!/usr/bin/env sh
# Launcher Linux/macOS.  Uso: ./launch.sh [caminho/para/menu.toml]
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
CONFIG=${1:-"$DIR/config/menu.toml"}

PY=""
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PY=$candidate
        break
    fi
done

if [ -z "$PY" ]; then
    echo "[x] Python 3 não encontrado." >&2
    echo "    Debian/Ubuntu/Kali: sudo apt install python3" >&2
    echo "    Arch:               sudo pacman -S python" >&2
    exit 1
fi

if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    echo "[x] Python 3.10+ necessário (encontrado: $("$PY" -V 2>&1))." >&2
    echo "    Arquivos .toml exigem 3.11+; no 3.10 use a configuração em .json." >&2
    exit 1
fi

# PYTHONPATH aponta para a raiz do projeto para "python -m menu_core" achar o pacote
# sem mudar o diretório atual (caminhos relativos do usuário continuam valendo).
PYTHONPATH="$DIR${PYTHONPATH:+:$PYTHONPATH}" exec "$PY" -m menu_core "$CONFIG"
