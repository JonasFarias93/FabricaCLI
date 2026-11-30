"""ConfigManager para a configuração por máquina (config.local.json)."""

from core.config.plugin import ConfigManagerPlugin
from core.config_manager import Escopo


class ConfigManagerMaquina(ConfigManagerPlugin):
    """
    Gerencia o config.local.json: não versionado, pertence só a esta máquina.

    Como a máquina é a única dona do arquivo, a política de escrita é a mesma
    do escopo PLUGIN (reescrita completa). Muda só a identidade do escopo.
    Ver ADR-0002.
    """

    @property
    def escopo(self) -> Escopo:
        return Escopo.MAQUINA
