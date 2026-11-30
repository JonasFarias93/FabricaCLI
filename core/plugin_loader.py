"""
Descoberta e carregamento automático de plugins.

Regras (especificação v2, seção 3):

- Cada subpasta de ``plugins/`` que contém um ``main.py`` é candidata a plugin.
  Pastas que começam com ``_`` ou ``.`` (ex.: ``__pycache__``) são ignoradas.
- O ``main.py`` deve definir **exatamente uma** classe concreta que herde de
  ``BasePlugin``.
- Um plugin com problema (erro de sintaxe, exceção na importação ou na
  instanciação, nenhuma classe válida) **nunca derruba o sistema**. Ele é
  registrado em ``ResultadoCarga.erros`` e os demais continuam carregando.
- Plugins que não declaram suporte ao sistema atual vão para
  ``ResultadoCarga.incompativeis`` e não aparecem no menu.
- ``carregar()`` sempre descarta os módulos importados na carga anterior, então
  chamá-lo de novo após uma atualização equivale a recarregar os plugins sem
  reiniciar o programa.

Cada plugin é importado como pacote próprio (``fabrica_plugins.<pasta>``), de
modo que imports relativos dentro dele (``from .utils import x``) funcionam.
"""

import importlib.util
import inspect
import sys
import traceback
import types
from dataclasses import dataclass, field
from pathlib import Path

from core.base_plugin import BasePlugin

PACOTE_RAIZ = "fabrica_plugins"


@dataclass(frozen=True)
class ErroPlugin:
    pasta: str
    mensagem: str
    detalhes: str = ""


@dataclass
class ResultadoCarga:
    plugins: list[BasePlugin] = field(default_factory=list)
    erros: list[ErroPlugin] = field(default_factory=list)
    incompativeis: list[BasePlugin] = field(default_factory=list)


class PluginInvalidoError(Exception):
    """Plugin encontrado, mas fora do contrato (ex.: nenhuma ou várias classes)."""


class PluginLoader:

    def __init__(self, pasta_plugins: Path) -> None:
        self.pasta_plugins = Path(pasta_plugins)

    # --- API pública ----------------------------------------------------------

    def descobrir(self) -> list[Path]:
        """Pastas candidatas a plugin, em ordem alfabética."""
        if not self.pasta_plugins.is_dir():
            return []
        return sorted(
            p for p in self.pasta_plugins.iterdir()
            if p.is_dir()
            and not p.name.startswith(("_", "."))
            and (p / "main.py").is_file()
        )

    def carregar(self) -> ResultadoCarga:
        self._descartar_modulos()
        resultado = ResultadoCarga()

        for pasta in self.descobrir():
            try:
                plugin = self._carregar_plugin(pasta)
            except PluginInvalidoError as erro:
                resultado.erros.append(ErroPlugin(pasta.name, str(erro)))
                continue
            except (Exception, SystemExit) as erro:  # noqa: BLE001 — um plugin quebrado não pode derrubar o Hub
                resultado.erros.append(ErroPlugin(
                    pasta.name,
                    f"{type(erro).__name__}: {erro}",
                    traceback.format_exc(),
                ))
                continue

            if plugin.suporta_sistema_atual():
                resultado.plugins.append(plugin)
            else:
                resultado.incompativeis.append(plugin)

        return resultado

    # Alias semântico para o fluxo "Atualizar Sistema".
    recarregar = carregar

    # --- internos ---------------------------------------------------------------

    def _carregar_plugin(self, pasta: Path) -> BasePlugin:
        nome_pacote = f"{PACOTE_RAIZ}.{pasta.name}"
        self._registrar_pacote(nome_pacote, pasta)

        modulo = self._importar(f"{nome_pacote}.main", pasta / "main.py")

        classes = [
            obj for _, obj in inspect.getmembers(modulo, inspect.isclass)
            if issubclass(obj, BasePlugin)
            and obj is not BasePlugin
            and obj.__module__ == modulo.__name__
            and not inspect.isabstract(obj)
        ]
        if not classes:
            raise PluginInvalidoError(
                "main.py não define nenhuma classe concreta que herde de BasePlugin."
            )
        if len(classes) > 1:
            nomes = ", ".join(sorted(c.__name__ for c in classes))
            raise PluginInvalidoError(
                f"main.py define mais de uma classe de plugin ({nomes}); defina apenas uma."
            )

        return classes[0]()

    def _registrar_pacote(self, nome: str, pasta: Path) -> None:
        if PACOTE_RAIZ not in sys.modules:
            raiz = types.ModuleType(PACOTE_RAIZ)
            raiz.__path__ = []
            sys.modules[PACOTE_RAIZ] = raiz

        init = pasta / "__init__.py"
        if init.is_file():
            self._importar(nome, init, pacote=pasta)
        else:
            pacote = types.ModuleType(nome)
            pacote.__path__ = [str(pasta)]
            pacote.__file__ = None
            sys.modules[nome] = pacote

    @staticmethod
    def _importar(nome: str, arquivo: Path, pacote: Path | None = None) -> types.ModuleType:
        spec = importlib.util.spec_from_file_location(
            nome, arquivo,
            submodule_search_locations=[str(pacote)] if pacote else None,
        )
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[nome] = modulo

        # Sem .pyc: após um 'reset --hard' o arquivo pode mudar no mesmo segundo
        # com o mesmo tamanho, e um bytecode antigo seria reaproveitado.
        anterior = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec.loader.exec_module(modulo)
        except BaseException:
            sys.modules.pop(nome, None)
            raise
        finally:
            sys.dont_write_bytecode = anterior
        return modulo

    @staticmethod
    def _descartar_modulos() -> None:
        for nome in [n for n in sys.modules if n == PACOTE_RAIZ or n.startswith(PACOTE_RAIZ + ".")]:
            del sys.modules[nome]
        importlib.invalidate_caches()
