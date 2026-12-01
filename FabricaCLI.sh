#!/bin/sh
# FabricaCLI - inicializador portátil para Linux (ADR-0003).
# Usa SEMPRE o Python embutido desta pasta. Não recorre ao Python do sistema.

RAIZ="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$RAIZ/python/bin/python3"

if [ ! -f "$PYTHON" ]; then
    echo "[FabricaCLI] Python embutido não encontrado em \"$RAIZ/python/\"." >&2
    if [ -f "$RAIZ/python/python.exe" ]; then
        echo "Esta pasta é o pacote para WINDOWS (tem python/python.exe). No Linux, use o pacote Linux:" >&2
        echo "    FabricaCLI-<commit>-linux.tar.gz  (gerado com: python scripts/montar_pacote.py --plataforma linux)" >&2
    elif [ -d "$RAIZ/.git" ] && [ ! -d "$RAIZ/python" ]; then
        echo "Esta pasta é um clone do repositório (desenvolvimento), que não leva o Python embutido." >&2
        echo "Para desenvolver: conda activate fabricacli && python main.py" >&2
        echo "Para instalar: use o pacote FabricaCLI-<commit>-linux.tar.gz (veja docs/distribuicao.md)." >&2
    else
        echo "A pasta python/ está incompleta. Extraia o pacote FabricaCLI-<commit>-linux.tar.gz de novo." >&2
        echo "Veja docs/distribuicao.md" >&2
    fi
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
