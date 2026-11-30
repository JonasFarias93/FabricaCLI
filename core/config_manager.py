"""
Contrato do ConfigManager.

Define a interface obrigatória para gerenciamento de arquivos config.json,
seguindo a mesma filosofia do BasePlugin: contrato primeiro, implementação depois.
"""

from abc import ABC, abstractmethod
from enum import Enum
from pathlib import Path
from typing import Any


class Escopo(str, Enum):
    """Define o escopo de uma configuração e, consequentemente, sua política de escrita."""
    GLOBAL = "global"  # config.json da raiz — compartilhada, escrita = patch
    PLUGIN = "plugin"   # config.json do plugin — exclusiva, escrita = reescrita total
    MAQUINA = "maquina" # config.local.json — exclusiva da máquina, escrita = reescrita total


class ConfigError(Exception):
    """Erro base para problemas de configuração."""
    pass


class ConfigChaveAusenteError(ConfigError):
    """Lançada quando uma chave obrigatória não existe."""
    pass


class ConfigArquivoInvalidoError(ConfigError):
    """Lançada quando o config.json está malformado ou ilegível."""
    pass


class ConfigManager(ABC):
    """
    Contrato para gerenciamento de um arquivo de configuração (config.json).

    Cada instância gerencia UM arquivo e conhece seu próprio escopo:

    - GLOBAL: compartilhada por todo o sistema. Escrita nunca reescreve
              o arquivo inteiro — sempre aplica um patch com as chaves
              alteradas nesta sessão, preservando o resto do disco.

    - PLUGIN: pertence a um único plugin. Escrita é reescrita completa,
              já que o plugin é dono exclusivo desse arquivo.

    - MAQUINA: config.local.json, não versionado, exclusivo da máquina.
               Escrita é reescrita completa (ver ADR-0002).

    Um plugin nunca recebe acesso automático à config global. Verificações
    de infraestrutura (rede, segurança, sincronização) são responsabilidade
    do Hub, independente da config de qualquer plugin. Necessidades globais
    de um plugin são tratadas como caso especial, repassadas explicitamente
    pelo Hub — não resolvidas implicitamente pelo ConfigManager.
    """

    @property
    @abstractmethod
    def escopo(self) -> Escopo:
        pass

    @property
    @abstractmethod
    def caminho_arquivo(self) -> Path:
        pass

    @abstractmethod
    def carregar(self) -> None:
        """Lê o disco para memória. Arquivo ausente = config vazia (sem erro)."""
        pass

    @abstractmethod
    def obter(self, chave: str, padrao: Any = None) -> Any:
        pass

    @abstractmethod
    def obter_obrigatorio(self, chave: str) -> Any:
        pass

    @abstractmethod
    def existe(self, chave: str) -> bool:
        pass

    @abstractmethod
    def definir(self, chave: str, valor: Any, persistir: bool = True) -> None:
        pass

    @abstractmethod
    def salvar(self) -> None:
        """Comportamento depende do escopo — ver docstring da classe."""
        pass