"""
Testes do PluginLoader.

Cada teste monta uma pasta plugins/ temporária com arquivos reais. O ponto
crítico é a resiliência: nenhum plugin quebrado pode impedir que os outros
carreguem ou derrubar o Hub.
"""

import sys
import textwrap
from pathlib import Path

import pytest

from core.plugin_loader import PACOTE_RAIZ, PluginLoader

PLUGIN_VALIDO = """
from core.base_plugin import BasePlugin

class {classe}(BasePlugin):
    nome = "{nome}"
    descricao = "Plugin de teste"
    versao = "{versao}"

    def executar(self, opcao=None):
        return "ok"
"""


@pytest.fixture
def pasta_plugins(tmp_path: Path) -> Path:
    pasta = tmp_path / "plugins"
    pasta.mkdir()
    return pasta


@pytest.fixture
def criar(pasta_plugins: Path):
    """Escreve arquivos de um plugin: criar('pasta', {'main.py': '...'})."""
    def _criar(pasta: str, arquivos: dict[str, str]) -> Path:
        diretorio = pasta_plugins / pasta
        diretorio.mkdir(parents=True, exist_ok=True)
        for nome, conteudo in arquivos.items():
            (diretorio / nome).write_text(textwrap.dedent(conteudo), encoding="utf-8")
        return diretorio
    return _criar


def valido(nome="Plugin", classe="Plugin", versao="1.0.0") -> str:
    return PLUGIN_VALIDO.format(nome=nome, classe=classe, versao=versao)


@pytest.fixture(autouse=True)
def _limpar_modulos():
    yield
    for nome in [n for n in sys.modules if n.startswith(PACOTE_RAIZ)]:
        del sys.modules[nome]


@pytest.fixture
def forcar_sistema(monkeypatch):
    def _forcar(sistema: str):
        monkeypatch.setattr("core.base_plugin.sistema_atual", lambda: sistema)
    return _forcar


# --- descoberta -----------------------------------------------------------------

class TestDescoberta:

    def test_pasta_plugins_inexistente_retorna_vazio(self, tmp_path):
        resultado = PluginLoader(tmp_path / "nao_existe").carregar()

        assert resultado.plugins == []
        assert resultado.erros == []

    def test_ignora_pastas_sem_main_ocultas_e_privadas(self, criar, pasta_plugins):
        criar("sem_main", {"README.md": "# nada"})
        criar("_privado", {"main.py": valido()})
        criar(".oculto", {"main.py": valido()})
        criar("__pycache__", {"main.py": valido()})
        (pasta_plugins / "arquivo_solto.py").write_text("x = 1")

        assert PluginLoader(pasta_plugins).descobrir() == []

    def test_descobre_em_ordem_alfabetica(self, criar, pasta_plugins):
        criar("zeta", {"main.py": valido("Zeta")})
        criar("alfa", {"main.py": valido("Alfa")})

        resultado = PluginLoader(pasta_plugins).carregar()

        assert [p.nome for p in resultado.plugins] == ["Alfa", "Zeta"]


# --- carga válida -----------------------------------------------------------------

class TestCargaValida:

    def test_carrega_plugin_valido_pronto_para_executar(self, criar, pasta_plugins):
        criar("leitor_pdfs_x", {"main.py": valido("Leitor PDFs")})

        resultado = PluginLoader(pasta_plugins).carregar()

        assert len(resultado.plugins) == 1
        plugin = resultado.plugins[0]
        assert plugin.nome == "Leitor PDFs"
        assert plugin.nome_pasta == "leitor_pdfs_x"
        assert plugin.executar() == "ok"

    def test_classe_importada_de_outro_modulo_nao_conta(self, criar, pasta_plugins):
        # main.py importa BasePlugin e uma base abstrata auxiliar; só a classe
        # concreta definida no próprio main.py deve ser considerada.
        criar("com_base", {
            "base_comum.py": """
                from core.base_plugin import BasePlugin
                class Auxiliar(BasePlugin):
                    nome = "Auxiliar"
                    descricao = "x"
                    versao = "0"
                    def executar(self, opcao=None): ...
            """,
            "main.py": """
                from core.base_plugin import BasePlugin
                from .base_comum import Auxiliar

                class Plugin(BasePlugin):
                    nome = "Real"
                    descricao = "x"
                    versao = "1"
                    def executar(self, opcao=None): ...
            """,
        })

        resultado = PluginLoader(pasta_plugins).carregar()

        assert [p.nome for p in resultado.plugins] == ["Real"]
        assert resultado.erros == []

    def test_imports_relativos_funcionam_sem_init(self, criar, pasta_plugins):
        criar("com_helper", {
            "helpers.py": "def saudacao():\n    return 'olá'\n",
            "main.py": """
                from core.base_plugin import BasePlugin
                from .helpers import saudacao

                class Plugin(BasePlugin):
                    nome = "Com Helper"
                    descricao = "x"
                    versao = "1"
                    def executar(self, opcao=None):
                        return saudacao()
            """,
        })

        resultado = PluginLoader(pasta_plugins).carregar()

        assert resultado.erros == []
        assert resultado.plugins[0].executar() == "olá"

    def test_plugin_com_init_py_carrega(self, criar, pasta_plugins):
        criar("com_init", {"__init__.py": "VERSAO_PACOTE = 2\n", "main.py": valido("Com Init")})

        resultado = PluginLoader(pasta_plugins).carregar()

        assert [p.nome for p in resultado.plugins] == ["Com Init"]

    def test_readme_aponta_para_pasta_do_plugin(self, criar, pasta_plugins):
        diretorio = criar("doc", {"main.py": valido(), "README.md": "# Doc"})

        plugin = PluginLoader(pasta_plugins).carregar().plugins[0]

        assert plugin.obter_caminho_readme() == (diretorio / "README.md").resolve()

    def test_nao_gera_pycache_na_pasta_do_plugin(self, criar, pasta_plugins):
        diretorio = criar("limpo", {"main.py": valido()})

        PluginLoader(pasta_plugins).carregar()

        assert not (diretorio / "__pycache__").exists()


# --- resiliência --------------------------------------------------------------------

class TestResiliencia:

    @pytest.mark.parametrize("conteudo, trecho_erro", [
        ("def quebrado(:\n", "SyntaxError"),
        ("raise RuntimeError('falhou ao importar')\n", "falhou ao importar"),
        ("import modulo_que_nao_existe_xyz\n", "ModuleNotFoundError"),
        ("import sys\nsys.exit(1)\n", "SystemExit"),
        ("x = 1\n", "nenhuma classe"),
    ])
    def test_plugin_quebrado_vira_erro_e_nao_afeta_os_demais(
        self, criar, pasta_plugins, conteudo, trecho_erro
    ):
        criar("a_quebrado", {"main.py": conteudo})
        criar("b_bom", {"main.py": valido("Bom")})

        resultado = PluginLoader(pasta_plugins).carregar()

        assert [p.nome for p in resultado.plugins] == ["Bom"]
        assert len(resultado.erros) == 1
        assert resultado.erros[0].pasta == "a_quebrado"
        assert trecho_erro in resultado.erros[0].mensagem

    def test_plugin_abstrato_incompleto_vira_erro(self, criar, pasta_plugins):
        criar("incompleto", {"main.py": """
            from core.base_plugin import BasePlugin
            class Plugin(BasePlugin):
                nome = "Sem executar"
        """})

        resultado = PluginLoader(pasta_plugins).carregar()

        assert resultado.plugins == []
        assert "nenhuma classe" in resultado.erros[0].mensagem

    def test_mais_de_uma_classe_vira_erro(self, criar, pasta_plugins):
        criar("duplo", {"main.py": valido(classe="Um") + valido(classe="Dois")})

        resultado = PluginLoader(pasta_plugins).carregar()

        assert resultado.plugins == []
        assert "Dois, Um" in resultado.erros[0].mensagem

    def test_erro_no_construtor_vira_erro_com_detalhes(self, criar, pasta_plugins):
        criar("construtor", {"main.py": valido() + """
    def __init__(self):
        raise ValueError("config ausente")
"""})

        resultado = PluginLoader(pasta_plugins).carregar()

        erro = resultado.erros[0]
        assert "ValueError: config ausente" in erro.mensagem
        assert "Traceback" in erro.detalhes

    def test_modulo_com_falha_nao_fica_em_sys_modules(self, criar, pasta_plugins):
        criar("falha", {"main.py": "raise RuntimeError('x')\n"})

        PluginLoader(pasta_plugins).carregar()

        assert f"{PACOTE_RAIZ}.falha.main" not in sys.modules


# --- compatibilidade de sistema -----------------------------------------------------

class TestCompatibilidade:

    def test_plugin_incompativel_fica_fora_do_menu(self, criar, pasta_plugins, forcar_sistema):
        forcar_sistema("linux")
        criar("so_windows", {"main.py": valido("Só Windows") + """
    @property
    def sistemas_suportados(self):
        return ["windows"]
"""})
        criar("geral", {"main.py": valido("Geral")})

        resultado = PluginLoader(pasta_plugins).carregar()

        assert [p.nome for p in resultado.plugins] == ["Geral"]
        assert [p.nome for p in resultado.incompativeis] == ["Só Windows"]
        assert resultado.erros == []


# --- recarga (fluxo "Atualizar Sistema") ----------------------------------------------

class TestRecarga:

    def test_recarregar_reflete_plugins_novos_alterados_e_removidos(self, criar, pasta_plugins):
        criar("fica", {"main.py": valido("Fica", versao="1.0.0")})
        removido = criar("sai", {"main.py": valido("Sai")})
        loader = PluginLoader(pasta_plugins)

        antes = loader.carregar()
        assert [p.nome for p in antes.plugins] == ["Fica", "Sai"]

        # simula o resultado de um 'reset --hard': mesmo arquivo, conteúdo novo
        criar("fica", {"main.py": valido("Fica", versao="2.0.0")})
        for arquivo in removido.iterdir():
            arquivo.unlink()
        removido.rmdir()
        criar("novo", {"main.py": valido("Novo")})

        depois = loader.recarregar()

        assert [(p.nome, p.versao) for p in depois.plugins] == [("Fica", "2.0.0"), ("Novo", "1.0.0")]
        assert not any(n.startswith(f"{PACOTE_RAIZ}.sai") for n in sys.modules)

    def test_recarregar_atualiza_modulos_auxiliares(self, criar, pasta_plugins):
        main = """
            from core.base_plugin import BasePlugin
            from .helpers import VALOR
            class Plugin(BasePlugin):
                nome = "P"
                descricao = "x"
                versao = "1"
                def executar(self, opcao=None):
                    return VALOR
        """
        criar("aux", {"main.py": main, "helpers.py": "VALOR = 'antigo'\n"})
        loader = PluginLoader(pasta_plugins)
        assert loader.carregar().plugins[0].executar() == "antigo"

        criar("aux", {"helpers.py": "VALOR = 'novo'\n"})

        assert loader.recarregar().plugins[0].executar() == "novo"

    def test_plugin_corrigido_volta_a_carregar(self, criar, pasta_plugins):
        criar("instavel", {"main.py": "def quebrado(:\n"})
        loader = PluginLoader(pasta_plugins)
        assert loader.carregar().erros

        criar("instavel", {"main.py": valido("Consertado")})
        resultado = loader.recarregar()

        assert resultado.erros == []
        assert [p.nome for p in resultado.plugins] == ["Consertado"]
