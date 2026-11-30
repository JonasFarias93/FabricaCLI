"""
Contrato de Plugin (v2).

Todo plugin do FabricaCLI herda de ``BasePlugin``. O contrato define:

- identidade obrigatória: ``nome``, ``descricao``, ``versao`` e ``executar()``;
- Padrão 1 (entrada → saída): pastas de trabalho FORA do Git, filtro por extensão;
- Padrão 2 (opções): ``opcoes_execucao``, com sub-menu desenhado pelo núcleo;
- interface com o usuário: ``self.ui`` (ADR-0005), entregue pelo Hub antes de
  ``executar()``, para menus, perguntas e mensagens com a aparência do FabricaCLI.

Um plugin pode usar os dois padrões, apenas um ou nenhum.
Ver especificação técnica v2, seção 3.
"""

import sys
from abc import ABC, abstractmethod
from pathlib import Path

from core.interface import InterfacePlugin
from core.utils import caminho_dados, sistema_atual


class FalhaConhecida(Exception):
    """
    Falha prevista pelo plugin (ex.: dependência ausente, arquivo de entrada inválido).
    O Hub mostra só a mensagem, sem traceback: ela deve dizer ao técnico o que fazer.
    """


class InterfaceNaoDefinidaError(RuntimeError):
    """O plugin usou self.ui antes de o Hub entregar a interface."""


class BasePlugin(ABC):

    # --- Identidade (obrigatório) -----------------------------------------

    @property
    @abstractmethod
    def nome(self) -> str: ...

    @property
    @abstractmethod
    def descricao(self) -> str: ...

    @property
    @abstractmethod
    def versao(self) -> str: ...

    @property
    def sistemas_suportados(self) -> list[str]:
        return ["windows", "linux"]

    def suporta_sistema_atual(self) -> bool:
        return sistema_atual() in [s.lower() for s in self.sistemas_suportados]

    # --- Localização do próprio plugin --------------------------------------

    @property
    def pasta_plugin(self) -> Path:
        """Pasta onde está o código do plugin (ex.: plugins/leitor_pdfs_x/)."""
        modulo = sys.modules[self.__class__.__module__]
        return Path(modulo.__file__).resolve().parent

    @property
    def nome_pasta(self) -> str:
        """Identificador estável do plugin no disco: o nome da sua pasta."""
        return self.pasta_plugin.name

    def obter_caminho_readme(self) -> Path:
        return self.pasta_plugin / "README.md"

    # --- Padrão 1: plugin de arquivo (entrada → saída) -----------------------

    @property
    def pasta_entrada(self) -> Path:
        """Pasta de entrada, FORA do repositório Git."""
        return caminho_dados() / self.nome_pasta / "entrada"

    @property
    def pasta_saida(self) -> Path:
        """Pasta de saída, FORA do repositório Git."""
        return caminho_dados() / self.nome_pasta / "saida"

    @property
    def extensoes_aceitas(self) -> list[str]:
        """Extensões processadas pelo plugin (ex.: ['.pdf']). Vazio = qualquer uma."""
        return []

    def preparar_pastas(self) -> None:
        """Cria as pastas de entrada e saída, caso ainda não existam."""
        self.pasta_entrada.mkdir(parents=True, exist_ok=True)
        self.pasta_saida.mkdir(parents=True, exist_ok=True)

    def listar_arquivos_entrada(self) -> list[Path]:
        """Arquivos da pasta de entrada filtrados por ``extensoes_aceitas``, em ordem alfabética."""
        if not self.pasta_entrada.is_dir():
            return []

        aceitas = {self._normalizar_extensao(e) for e in self.extensoes_aceitas}
        return sorted(
            f for f in self.pasta_entrada.iterdir()
            if f.is_file() and (not aceitas or f.suffix.lower() in aceitas)
        )

    # --- Padrão 2: plugin com opções antes de executar ------------------------

    @property
    def opcoes_execucao(self) -> list[str]:
        """Se não estiver vazio, o núcleo mostra um sub-menu antes de chamar executar()."""
        return []

    # --- Interface com o usuário (ADR-0005) ------------------------------------

    _ui: InterfacePlugin | None = None

    @property
    def ui(self) -> InterfacePlugin:
        """Interface do FabricaCLI: escolher, mensagem, confirmar, mostrar_texto, pausar..."""
        if self._ui is None:
            raise InterfaceNaoDefinidaError(
                "A interface ainda não foi entregue ao plugin. O Hub chama "
                "definir_interface() antes de executar()."
            )
        return self._ui

    def definir_interface(self, ui: InterfacePlugin) -> None:
        self._ui = ui

    # --- Execução (obrigatório) ------------------------------------------------

    @abstractmethod
    def executar(self, opcao: str | None = None) -> None: ...

    # --- utilitário interno ------------------------------------------------------

    @staticmethod
    def _normalizar_extensao(extensao: str) -> str:
        extensao = extensao.strip().lower()
        return extensao if extensao.startswith(".") else f".{extensao}"
