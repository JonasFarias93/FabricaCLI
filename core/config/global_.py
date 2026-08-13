"""ConfigManager para a configuração global (raiz do sistema)."""

import json
from pathlib import Path
from typing import Any

from core.config.base import _ConfigManagerBase
from core.config_manager import ConfigArquivoInvalidoError, Escopo


class ConfigManagerGlobal(_ConfigManagerBase):
    """
    Gerencia o config.json global, compartilhado por todo o sistema.
    salvar() nunca reescreve o arquivo inteiro: relê o disco, aplica
    como patch só as chaves alteradas nesta sessão, e preserva o resto.
    """

    def __init__(self, caminho_arquivo: Path) -> None:
        super().__init__()
        self._caminho_arquivo = caminho_arquivo

    @property
    def escopo(self) -> Escopo:
        return Escopo.GLOBAL

    @property
    def caminho_arquivo(self) -> Path:
        return self._caminho_arquivo

    def salvar(self) -> None:
        dados_em_disco = self._ler_disco_atual()

        for chave in self._chaves_alteradas:
            valor, _ = self._navegar(chave)
            self._aplicar_patch(dados_em_disco, chave, valor)

        conteudo = json.dumps(dados_em_disco, ensure_ascii=False, indent=2)
        self.caminho_arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.caminho_arquivo.write_text(conteudo, encoding="utf-8")

        self._dados = dados_em_disco
        self._chaves_alteradas.clear()

    # --- utilitários internos ------------------------------------------

    def _ler_disco_atual(self) -> dict[str, Any]:
        if not self.caminho_arquivo.exists():
            return {}
        try:
            conteudo = self.caminho_arquivo.read_text(encoding="utf-8")
            return json.loads(conteudo) if conteudo.strip() else {}
        except json.JSONDecodeError as erro:
            raise ConfigArquivoInvalidoError(
                f"Config inválida em '{self.caminho_arquivo}': {erro}"
            ) from erro

    @staticmethod
    def _aplicar_patch(dados: dict[str, Any], chave: str, valor: Any) -> None:
        partes = chave.split(".")
        atual = dados
        for parte in partes[:-1]:
            if parte not in atual or not isinstance(atual[parte], dict):
                atual[parte] = {}
            atual = atual[parte]
        atual[partes[-1]] = valor 