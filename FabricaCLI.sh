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

# Pendrive/HD em FAT32 ou exFAT: o FAT não guarda permissão de execução, e a
# montagem automática (udisks, opção "showexec") deixa o python3 sem o bit x.
# Nesse caso o Python é iniciado pelo carregador do sistema (ld-linux), que só
# precisa ler o arquivo, do mesmo jeito que o bash lê o .sh. Assim não é preciso
# remontar nada. O carregador fica em FABRICA_CARREGADOR para o Python usar o
# mesmo caminho ao chamar a si mesmo (ex.: pip na atualização).
CARREGADOR=""
unset FABRICA_CARREGADOR
if [ ! -x "$PYTHON" ]; then
    for candidato in ${FABRICA_CARREGADOR_CANDIDATOS:-/lib64/ld-linux-x86-64.so.2 /lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 /usr/lib64/ld-linux-x86-64.so.2 /usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2}; do
        if [ -x "$candidato" ] && "$candidato" "$PYTHON" -c "" >/dev/null 2>&1; then
            CARREGADOR="$candidato"
            break
        fi
    done
    if [ -z "$CARREGADOR" ]; then
        echo "[FabricaCLI] O Python embutido existe, mas não pode ser executado." >&2
        echo "O pendrive foi montado com 'noexec'. Monte de novo permitindo execução:" >&2
        echo "    DEV=\$(findmnt -no SOURCE -T \"$RAIZ\")" >&2
        echo "    PONTO=\$(findmnt -no TARGET -T \"$RAIZ\")" >&2
        echo "    sudo umount \"\$PONTO\" && sudo mkdir -p /mnt/pen && sudo mount -o exec,fmask=0022,dmask=0022 \"\$DEV\" /mnt/pen" >&2
        echo "Depois rode o FabricaCLI.sh a partir de /mnt/pen. Veja docs/distribuicao.md" >&2
        exit 1
    fi
    export FABRICA_CARREGADOR="$CARREGADOR"
fi

if ! command -v git >/dev/null 2>&1; then
    echo "[FabricaCLI] Aviso: Git não encontrado. O programa funciona, mas não verifica" >&2
    echo "nem aplica atualizações. Instale com o gerenciador da distribuição (ex.: sudo apt install git)." >&2
fi

export PYTHONUTF8=1
if [ -n "$CARREGADOR" ]; then
    exec "$CARREGADOR" "$PYTHON" "$RAIZ/main.py" "$@"
fi
exec "$PYTHON" "$RAIZ/main.py" "$@"
