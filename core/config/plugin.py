"""ConfigManager para configurações locais (por plugin)."""

import json
from pathlib import Path

from core.config.base import _ConfigManagerBase
from core.config_manager import Escopo


class ConfigManagerPlugin(_ConfigManagerBase):
    """
    Gerencia o config.json de um único plugin. O plugin é dono exclusivo
    desse arquivo, então salvar() sempre reescreve o conteúdo inteiro.
    """

    def __init__(self, caminho_arquivo: Path) -> None:
        super().__init__()
        self._caminho_arquivo = caminho_arquivo

    @property
    def escopo(self) -> Escopo:
        return Escopo.PLUGIN

    @property
    def caminho_arquivo(self) -> Path:
        return self._caminho_arquivo

    def salvar(self) -> None:
        conteudo = json.dumps(self._dados, ensure_ascii=False, indent=2)
        self.caminho_arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.caminho_arquivo.write_text(conteudo, encoding="utf-8")
        self._chaves_alteradas.clear()