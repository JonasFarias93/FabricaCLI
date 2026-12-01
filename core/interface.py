"""
Contratos de interface com o usuário (ADR-0005).

- ``InterfacePlugin``: o que um **plugin** pode usar para conversar com o usuário
  (escolher, perguntar, mostrar mensagens e texto). Assim todos os plugins têm a
  mesma aparência e continuam testáveis com uma interface simulada.
- ``Interface``: o conjunto completo, usado pelo **Hub** (inclui atualização,
  diagnóstico e erros de plugins).

A implementação de produção é ``core.interface_rich.InterfaceRich``. A troca
futura para Textual (especificação v2, seção 5) só precisa cumprir estes contratos.
"""

from __future__ import annotations

from pathlib import Path
from contextlib import AbstractContextManager
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:  # evita import circular: plugin_loader -> base_plugin -> interface
    from core.plugin_loader import ErroPlugin
    from core.updater import ResultadoAtualizacao


class InterfacePlugin(Protocol):
    """Recursos de tela disponíveis para os plugins (via ``self.ui``)."""

    def escolher(self, titulo: str, opcoes: list[tuple[str, str]],
                 cabecalho: list[str] | None = None, *,
                 com_identidade: bool = False, versao: str | None = None) -> str:
        """
        Mostra um menu e devolve a chave escolhida (ex.: '1', 'V').
        com_identidade: mostra a identidade visual acima do menu (usado pelo menu principal).
        """
        ...

    def mensagem(self, texto: str, tipo: str = "info") -> None:
        """tipo: 'info', 'sucesso', 'aviso' ou 'erro'."""
        ...

    def confirmar(self, pergunta: str) -> bool: ...

    def mostrar_texto(self, texto: str, titulo: str | None = None) -> None:
        """Texto exatamente como está, sem quebra nem formatação (ex.: QR code em ASCII)."""
        ...

    def mostrar_markdown(self, texto: str) -> None: ...

    def pausar(self) -> None: ...


class Interface(InterfacePlugin, Protocol):
    """Interface completa do Hub."""

    def perguntar_caminho_dados(self, padrao: Path) -> str: ...
    def mostrar_resultado_atualizacao(self, resultado: ResultadoAtualizacao) -> None: ...
    def mostrar_erros_plugins(self, erros: list[ErroPlugin]) -> None: ...
    def mostrar_diagnostico(self, itens: list[tuple[str, str]]) -> None: ...

    def mostrar_abertura(self, versao: str | None) -> None:
        """Identidade visual compacta, exibida ao abrir o programa."""
        ...

    def mostrar_sobre(self, versao: str | None) -> None:
        """Tela "Sobre o FabricaCLI", com a identidade completa."""
        ...

    def aguardando(self, texto: str) -> AbstractContextManager[None]:
        """Indicador de espera (ex.: "Verificando atualizações…")."""
        ...

    def saida_plugin(self, titulo: str) -> AbstractContextManager[None]:
        """Agrupa a saída do plugin numa caixa própria, durante a execução."""
        ...
