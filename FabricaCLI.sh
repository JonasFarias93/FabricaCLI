#!/bin/sh
# FabricaCLI - inicializador portátil para Linux (ADR-0003).
# Usa SEMPRE o Python embutido desta pasta. Não recorre ao Python do sistema.

RAIZ="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$RAIZ/python/bin/python3"

if [ ! -f "$PYTHON" ]; then
    echo "[FabricaCLI] Python embutido não encontrado em \"$RAIZ/python/\"." >&2
    echo "Esta pasta não veio do pacote de instalação. Veja docs/distribuicao.md" >&2
    exit 1
fi

if [ ! -x "$PYTHON" ]; then
    echo "[FabricaCLI] O Python embutido existe, mas não pode ser executado." >&2
    echo "O pendrive provavelmente foi montado com 'noexec'. Monte de novo permitindo execução:" >&2
    echo "    sudo mount -o remount,exec \"\$(df --output=target \"$RAIZ\" | tail -1)\"" >&2
    exit 1
fi

if ! command -v git >/dev/null 2>&1; then
    echo "[FabricaCLI] Aviso: Git não encontrado. O programa funciona, mas não verifica" >&2
    echo "nem aplica atualizações. Instale com o gerenciador da distribuição (ex.: sudo apt install git)." >&2
fi

export PYTHONUTF8=1
exec "$PYTHON" "$RAIZ/main.py" "$@"
