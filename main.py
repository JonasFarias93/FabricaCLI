"""
FabricaCLI — ponto de entrada.

Uso:
    python main.py
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent

# Garante que 'core' seja importável mesmo quando o programa é aberto
# a partir de outra pasta (ex.: atalho na área de trabalho).
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def main() -> int:
    from core.hub import Hub
    from core.interface_rich import InterfaceRich

    return Hub(RAIZ, InterfaceRich()).executar()


if __name__ == "__main__":
    raise SystemExit(main())
