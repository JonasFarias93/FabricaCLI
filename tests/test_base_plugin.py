"""
Testes do contrato BasePlugin (v2).

Os plugins de teste são escritos como módulos reais em uma pasta temporária
e importados via importlib. Assim, ``pasta_plugin``/``nome_pasta`` são
derivados do ``__file__`` do módulo, exatamente como em produção.
"""

import importlib.util
import sys
import textwrap
from pathlib import Path

import pytest

from core import utils
from core.base_plugin import BasePlugin
from core.base_plugin import InterfaceNaoDefinidaError
from core.utils import CaminhoDadosNaoDefinidoError


@pytest.fixture(autouse=True)
def _isolar_caminho_dados():
    utils.limpar_caminho_dados()
    yield
    utils.limpar_caminho_dados()


@pytest.fixture
def pasta_dados(tmp_path: Path) -> Path:
    dados = tmp_path / "dados"
    utils.definir_caminho_dados(dados)
    return dados


@pytest.fixture
def criar_plugin(tmp_path: Path):
    """Cria plugins/<pasta>/main.py com o corpo de classe dado e devolve uma instância."""
    contador = {"n": 0}

    def _criar(pasta: str = "meu_plugin", corpo: str = "") -> BasePlugin:
        contador["n"] += 1
        diretorio = tmp_path / "plugins" / pasta
        diretorio.mkdir(parents=True, exist_ok=True)
        arquivo = diretorio / "main.py"
        arquivo.write_text(
            "from core.base_plugin import BasePlugin\n\n"
            "class Plugin(BasePlugin):\n"
            "    nome = 'Meu Plugin'\n"
            "    descricao = 'Plugin de teste'\n"
            "    versao = '1.0.0'\n\n"
            "    def executar(self, opcao=None):\n"
            "        self.executado_com = opcao\n"
            + textwrap.indent(textwrap.dedent(corpo), "    "),
            encoding="utf-8",
        )
        nome_modulo = f"_plugin_teste_{contador['n']}"
        spec = importlib.util.spec_from_file_location(nome_modulo, arquivo)
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[nome_modulo] = modulo
        spec.loader.exec_module(modulo)
        return modulo.Plugin()

    yield _criar


# --- contrato -----------------------------------------------------------------

class TestContrato:

    def test_plugin_sem_metodos_obrigatorios_nao_instancia(self):
        class Incompleto(BasePlugin):
            nome = "x"

        with pytest.raises(TypeError):
            Incompleto()

    def test_plugin_completo_instancia_e_executa(self, criar_plugin):
        plugin = criar_plugin()
        plugin.executar()

        assert plugin.nome == "Meu Plugin"
        assert plugin.executado_com is None

    def test_padroes_opcionais_vazios_por_padrao(self, criar_plugin):
        plugin = criar_plugin()

        assert plugin.opcoes_execucao == []
        assert plugin.extensoes_aceitas == []
        assert plugin.sistemas_suportados == ["windows", "linux"]


# --- identidade no disco --------------------------------------------------------

class TestLocalizacao:

    def test_nome_pasta_e_o_nome_do_diretorio_do_plugin(self, criar_plugin):
        plugin = criar_plugin(pasta="leitor_pdfs_x")

        assert plugin.nome_pasta == "leitor_pdfs_x"

    def test_readme_fica_ao_lado_do_main(self, criar_plugin, tmp_path):
        plugin = criar_plugin(pasta="leitor_pdfs_x")

        esperado = (tmp_path / "plugins" / "leitor_pdfs_x" / "README.md").resolve()
        assert plugin.obter_caminho_readme() == esperado


# --- Padrão 1: entrada → saída ------------------------------------------------------

class TestPastasDeTrabalho:

    def test_pastas_ficam_sob_caminho_dados(self, criar_plugin, pasta_dados):
        plugin = criar_plugin(pasta="leitor_pdfs_x")

        assert plugin.pasta_entrada == pasta_dados.resolve() / "leitor_pdfs_x" / "entrada"
        assert plugin.pasta_saida == pasta_dados.resolve() / "leitor_pdfs_x" / "saida"

    def test_sem_caminho_dados_definido_lanca_erro_claro(self, criar_plugin):
        plugin = criar_plugin()

        with pytest.raises(CaminhoDadosNaoDefinidoError):
            _ = plugin.pasta_entrada

    def test_preparar_pastas_cria_entrada_e_saida(self, criar_plugin, pasta_dados):
        plugin = criar_plugin()
        plugin.preparar_pastas()

        assert plugin.pasta_entrada.is_dir()
        assert plugin.pasta_saida.is_dir()

    def test_listar_sem_pasta_de_entrada_retorna_vazio(self, criar_plugin, pasta_dados):
        plugin = criar_plugin()

        assert plugin.listar_arquivos_entrada() == []

    def test_listar_sem_filtro_retorna_todos_os_arquivos_ordenados(self, criar_plugin, pasta_dados):
        plugin = criar_plugin()
        plugin.preparar_pastas()
        for nome in ["b.txt", "a.pdf"]:
            (plugin.pasta_entrada / nome).write_text("x")
        (plugin.pasta_entrada / "subpasta").mkdir()

        nomes = [f.name for f in plugin.listar_arquivos_entrada()]
        assert nomes == ["a.pdf", "b.txt"]  # subpastas são ignoradas

    def test_listar_filtra_por_extensao_sem_diferenciar_maiusculas(self, criar_plugin, pasta_dados):
        plugin = criar_plugin(corpo="""
            @property
            def extensoes_aceitas(self):
                return ["PDF", ".xml"]
        """)
        plugin.preparar_pastas()
        for nome in ["nota.PDF", "dados.xml", "ignorar.txt"]:
            (plugin.pasta_entrada / nome).write_text("x")

        nomes = [f.name for f in plugin.listar_arquivos_entrada()]
        assert nomes == ["dados.xml", "nota.PDF"]


# --- Padrão 2: opções de execução -------------------------------------------------------

class TestOpcoesExecucao:

    def test_plugin_recebe_opcao_escolhida(self, criar_plugin):
        plugin = criar_plugin(corpo="""
            @property
            def opcoes_execucao(self):
                return ["MAC de rede", "MAC de impressora"]
        """)
        plugin.executar(plugin.opcoes_execucao[1])

        assert plugin.executado_com == "MAC de impressora"


# --- compatibilidade de sistema -----------------------------------------------------------

class TestSistemasSuportados:

    @pytest.mark.parametrize("sistema, esperado", [("linux", True), ("windows", True), ("darwin", False)])
    def test_suporta_sistema_atual(self, criar_plugin, monkeypatch, sistema, esperado):
        monkeypatch.setattr("core.base_plugin.sistema_atual", lambda: sistema)
        plugin = criar_plugin()

        assert plugin.suporta_sistema_atual() is esperado


# --- interface com o usuário (ADR-0005) ---------------------------------------------

class TestInterface:

    def test_sem_interface_lanca_erro_claro(self, criar_plugin):
        plugin = criar_plugin()

        with pytest.raises(InterfaceNaoDefinidaError):
            _ = plugin.ui

    def test_definir_interface(self, criar_plugin):
        plugin = criar_plugin()
        ui = object()

        plugin.definir_interface(ui)

        assert plugin.ui is ui

    def test_interface_e_por_instancia(self, criar_plugin):
        a, b = criar_plugin(pasta="a"), criar_plugin(pasta="b")
        a.definir_interface("ui de a")

        with pytest.raises(InterfaceNaoDefinidaError):
            _ = b.ui


class TestComandoPython:

    def test_sem_carregador_usa_o_python_direto(self, monkeypatch):
        import sys
        monkeypatch.delenv("FABRICA_CARREGADOR", raising=False)
        assert utils.comando_python() == [sys.executable]

    def test_carregador_ignorado_se_o_python_pode_ser_executado(self, monkeypatch, tmp_path):
        import sys
        carregador = tmp_path / "ld"
        carregador.write_text("")
        monkeypatch.setenv("FABRICA_CARREGADOR", str(carregador))
        assert utils.comando_python() == [sys.executable]

    def test_python_sem_permissao_usa_o_carregador(self, monkeypatch, tmp_path):
        python = tmp_path / "python3"
        python.write_text("")
        python.chmod(0o644)
        carregador = tmp_path / "ld"
        carregador.write_text("")
        monkeypatch.setattr("sys.executable", str(python))
        monkeypatch.setenv("FABRICA_CARREGADOR", str(carregador))
        assert utils.comando_python() == [str(carregador), str(python)]
