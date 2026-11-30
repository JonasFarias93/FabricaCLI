"""
Utilitários compartilhados do núcleo.

O caminho da pasta de dados de trabalho (``dados/``) fica FORA do
repositório Git e é escolhido por máquina (config.local.json — ver
especificação v2, seção 4, e ADR-0001).

Quem resolve esse caminho é o Hub, durante a inicialização, e não os
plugins. Ele registra o valor com ``definir_caminho_dados()``. Os plugins
só o consultam, por meio de ``caminho_dados()``. Assim o BasePlugin não
depende de como a configuração por máquina é lida.
"""

import platform
from pathlib import Path


class CaminhoDadosNaoDefinidoError(RuntimeError):
    """Lançada quando um plugin consulta a pasta de dados antes de o Hub defini-la."""


_caminho_dados: Path | None = None


def definir_caminho_dados(caminho: Path | str) -> None:
    """Registra a pasta raiz de dados de trabalho. Chamado pelo Hub na inicialização."""
    global _caminho_dados
    _caminho_dados = Path(caminho).expanduser().resolve()


def caminho_dados() -> Path:
    """Retorna a pasta raiz de dados de trabalho registrada pelo Hub."""
    if _caminho_dados is None:
        raise CaminhoDadosNaoDefinidoError(
            "A pasta de dados ainda não foi definida. O Hub deve chamar "
            "definir_caminho_dados() antes de executar qualquer plugin."
        )
    return _caminho_dados


def limpar_caminho_dados() -> None:
    """Remove o caminho registrado. Uso previsto: testes."""
    global _caminho_dados
    _caminho_dados = None


def sistema_atual() -> str:
    """Nome normalizado do sistema operacional: 'windows', 'linux', 'darwin'..."""
    return platform.system().lower()
