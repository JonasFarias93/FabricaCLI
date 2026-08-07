"""
Lógica compartilhada entre ConfigManagerGlobal e ConfigManagerLocal.

Concentra tudo que NÃO depende do escopo: leitura do disco, navegação
de chaves aninhadas, obtenção de valores e rastreio de alterações.
A escrita em disco (salvar) e a identidade (escopo, caminho_arquivo)
ficam por conta de cada subclasse concreta.
"""

import json
from pathlib import Path
from typing import Any

from core.config_manager import (
    ConfigArquivoInvalidoError,
    ConfigChaveAusenteError,
    ConfigManager,
)


class _ConfigManagerBase(ConfigManager):
    """
    Implementação base, não instanciável diretamente (ainda é ABC,
    pois não implementa 'escopo', 'caminho_arquivo' nem 'salvar').
    """

    def __init__(self) -> None:
        self._dados: dict[str, Any] = {}
        self._chaves_alteradas: set[str] = set()

    # --- leitura ---------------------------------------------------

    def carregar(self) -> None:
        caminho = self.caminho_arquivo
        if not caminho.exists():
            self._dados = {}
            return

        try:
            conteudo = caminho.read_text(encoding="utf-8")
            self._dados = json.loads(conteudo) if conteudo.strip() else {}
        except json.JSONDecodeError as erro:
            raise ConfigArquivoInvalidoError(
                f"Config inválida em '{caminho}': {erro}"
            ) from erro

    def obter(self, chave: str, padrao: Any = None) -> Any:
        valor, encontrado = self._navegar(chave)
        return valor if encontrado else padrao

    def obter_obrigatorio(self, chave: str) -> Any:
        valor, encontrado = self._navegar(chave)
        if not encontrado:
            raise ConfigChaveAusenteError(
                f"Chave obrigatória ausente: '{chave}' (arquivo: {self.caminho_arquivo})"
            )
        return valor

    def existe(self, chave: str) -> bool:
        _, encontrado = self._navegar(chave)
        return encontrado

    # --- escrita em memória -----------------------------------------

    def definir(self, chave: str, valor: Any, persistir: bool = True) -> None:
        partes = chave.split(".")
        atual = self._dados
        for parte in partes[:-1]:
            if parte not in atual or not isinstance(atual[parte], dict):
                atual[parte] = {}
            atual = atual[parte]
        atual[partes[-1]] = valor

        self._chaves_alteradas.add(chave)

        if persistir:
            self.salvar()

    # --- utilitário interno ------------------------------------------

    def _navegar(self, chave: str) -> tuple[Any, bool]:
        """Percorre self._dados seguindo 'secao.subchave'. Retorna (valor, encontrado)."""
        atual: Any = self._dados
        for parte in chave.split("."):
            if not isinstance(atual, dict) or parte not in atual:
                return None, False
            atual = atual[parte]
        return atual, True