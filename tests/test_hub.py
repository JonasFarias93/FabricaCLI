"""
Testes do Hub com uma interface simulada (InterfaceFalsa).

As respostas do "usuário" ficam numa fila. Se o Hub pedir uma resposta
que o teste não previu, o teste falha, em vez de travar em loop.
"""

import json
import textwrap
from pathlib import Path

import pytest

from core import utils
from core.hub import ARQUIVO_CONFIG_MAQUINA, Hub
from core.updater import (
    AtualizacaoError,
    InfoInstalacao,
    ResultadoAtualizacao,
    StatusAtualizacao,
)


class InterfaceFalsa:

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.menus: list[tuple[str, list[tuple[str, str]], list[str]]] = []
        self.mensagens: list[tuple[str, str]] = []
        self.markdowns: list[str] = []
        self.resultados = []
        self.erros_exibidos = []
        self.diagnosticos = []
        self.textos_exibidos = []
        self.caixas = []
        self.aberturas = []
        self.identidade_nos_menus = []
        self.sobres = []
        self.esperas = []
        self.perguntas_dados: list[Path] = []
        self.confirmacoes: list[str] = []

    def _proxima(self, contexto: str):
        if not self.respostas:
            raise AssertionError(f"Resposta não prevista pelo teste para: {contexto}")
        return self.respostas.pop(0)

    def perguntar_caminho_dados(self, padrao):
        self.perguntas_dados.append(padrao)
        return self._proxima("caminho de dados")

    def escolher(self, titulo, opcoes, cabecalho=None, *, com_identidade=False, versao=None):
        self.menus.append((titulo, opcoes, cabecalho or []))
        self.identidade_nos_menus.append(com_identidade)
        escolha = self._proxima(f"menu '{titulo}'")
        assert escolha in [c for c, _ in opcoes], f"'{escolha}' não está no menu '{titulo}': {opcoes}"
        return escolha

    def mensagem(self, texto, tipo="info"):
        self.mensagens.append((tipo, texto))

    def confirmar(self, pergunta):
        self.confirmacoes.append(pergunta)
        return self._proxima(f"confirmação '{pergunta[:30]}'")

    def mostrar_markdown(self, texto):
        self.markdowns.append(texto)

    def mostrar_resultado_atualizacao(self, resultado):
        self.resultados.append(resultado)

    def mostrar_erros_plugins(self, erros):
        self.erros_exibidos.append(erros)

    def mostrar_diagnostico(self, itens):
        self.diagnosticos.append(itens)

    def mostrar_texto(self, texto, titulo=None):
        self.textos_exibidos.append((titulo, texto))

    def mostrar_abertura(self, versao):
        self.aberturas.append(versao)

    def mostrar_sobre(self, versao):
        self.sobres.append(versao)

    def aguardando(self, texto):
        from contextlib import nullcontext
        self.esperas.append(texto)
        return nullcontext()

    def saida_plugin(self, titulo):
        from contextlib import contextmanager

        @contextmanager
        def _caixa():
            self.caixas.append(titulo)
            yield
        return _caixa()

    def pausar(self):
        pass

    # utilitários de asserção
    def textos(self, tipo: str) -> list[str]:
        return [t for k, t in self.mensagens if k == tipo]

    def rotulos(self, indice_menu: int) -> list[str]:
        return [r for _, r in self.menus[indice_menu][1]]


class UpdaterFalso:

    ref_remota = "origin/main"
    executavel_git = "git"

    def __init__(self, status=None, resultado=None, erro=None, ao_atualizar=None):
        self.status = status or StatusAtualizacao(online=True, commit_local="a", commit_remoto="a",
                                                  versao_local="v0.01", versao_remota="v0.01")
        self.resultado = resultado or ResultadoAtualizacao("a", "a")
        self.erro = erro
        self.ao_atualizar = ao_atualizar
        self.chamadas_atualizar = 0

    def verificar(self):
        return self.status

    def descrever(self):
        if self.chamadas_atualizar and not self.erro:
            commit, versao = self.resultado.commit_depois, self.resultado.versao_depois
        else:
            commit, versao = self.status.commit_local, self.status.versao_local
        return InfoInstalacao(Path("/fabrica"), "origin/main", "main", (commit or "") + "0000000",
                              versao=versao, url_remoto="https://github.com/x/FabricaCLI.git")

    def atualizar(self):
        self.chamadas_atualizar += 1
        if self.erro:
            raise self.erro
        if self.ao_atualizar:
            self.ao_atualizar()
        return self.resultado


PLUGIN = """
from core.base_plugin import BasePlugin

class Plugin(BasePlugin):
    nome = "{nome}"
    descricao = "Descrição {nome}"
    versao = "1.0"
{extra}
    def executar(self, opcao=None):
{corpo}
"""


@pytest.fixture(autouse=True)
def _isolar_caminho_dados():
    utils.limpar_caminho_dados()
    yield
    utils.limpar_caminho_dados()


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    raiz = tmp_path / "fabrica"
    (raiz / "plugins").mkdir(parents=True)
    return raiz


@pytest.fixture
def plugin(raiz: Path):
    def _criar(pasta, nome=None, corpo="registro.append(opcao)", extra="", readme=None):
        diretorio = raiz / "plugins" / pasta
        diretorio.mkdir(parents=True, exist_ok=True)
        codigo = "registro = []\n" + PLUGIN.format(
            nome=nome or pasta, extra=textwrap.indent(textwrap.dedent(extra), "    "),
            corpo=textwrap.indent(textwrap.dedent(corpo), "        "),
        )
        (diretorio / "main.py").write_text(codigo, encoding="utf-8")
        if readme:
            (diretorio / "README.md").write_text(readme, encoding="utf-8")
        return diretorio
    return _criar


@pytest.fixture
def ja_configurado(raiz: Path, tmp_path: Path) -> Path:
    """Simula uma máquina que já passou pela primeira execução."""
    dados = tmp_path / "dados_salvos"
    (raiz / ARQUIVO_CONFIG_MAQUINA).write_text(json.dumps({"dados": {"caminho": str(dados)}}))
    return dados


def registro_do_plugin(pasta: str) -> list:
    import sys
    return sys.modules[f"fabrica_plugins.{pasta}.main"].registro


# --- primeira execução --------------------------------------------------------------

class TestPrimeiraExecucao:

    def test_enter_usa_pasta_padrao_ao_lado_do_repositorio(self, raiz):
        ui = InterfaceFalsa("", "S")

        assert Hub(raiz, ui, UpdaterFalso()).executar() == 0

        esperado = (raiz.parent / "dados").resolve()
        assert ui.perguntas_dados == [raiz.parent / "dados"]
        assert esperado.is_dir()
        salvo = json.loads((raiz / ARQUIVO_CONFIG_MAQUINA).read_text(encoding="utf-8"))
        assert salvo == {"dados": {"caminho": "../dados"}}  # relativo: sobrevive a outro ponto de montagem
        assert utils.caminho_dados() == esperado

    def test_caminho_absoluto_informado(self, raiz, tmp_path):
        destino = tmp_path / "meus" / "dados"
        ui = InterfaceFalsa(f'"{destino}"', "S")  # aspas, como ao colar caminho do Windows

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert destino.is_dir()
        assert utils.caminho_dados() == destino.resolve()

    def test_pendrive_montado_em_outro_lugar_acha_a_mesma_pasta_de_dados(self, tmp_path):
        """Simula o pendrive em /mnt numa máquina e em /media/... na outra."""
        import shutil
        montagem_1 = tmp_path / "mnt" / "pendrive"
        (montagem_1 / "fabrica" / "plugins").mkdir(parents=True)
        Hub(montagem_1 / "fabrica", InterfaceFalsa("", "S"), UpdaterFalso()).executar()
        (montagem_1 / "dados" / "coleta.csv").write_text("linha 1")

        montagem_2 = tmp_path / "media" / "tecnico" / "PENDRIVE"
        montagem_2.parent.mkdir(parents=True)
        shutil.copytree(montagem_1, montagem_2)
        utils.limpar_caminho_dados()
        ui = InterfaceFalsa("S")
        Hub(montagem_2 / "fabrica", ui, UpdaterFalso()).executar()

        assert ui.perguntas_dados == []  # não pergunta de novo
        assert utils.caminho_dados() == (montagem_2 / "dados").resolve()
        assert (utils.caminho_dados() / "coleta.csv").read_text() == "linha 1"

    def test_pasta_fora_da_area_da_instalacao_fica_absoluta(self, raiz, tmp_path):
        import tempfile
        fora = Path(tempfile.mkdtemp(prefix="dados_fora_"))
        ui = InterfaceFalsa(str(fora), "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        salvo = json.loads((raiz / ARQUIVO_CONFIG_MAQUINA).read_text(encoding="utf-8"))
        assert salvo["dados"]["caminho"] == str(fora.resolve())

    def test_caminho_relativo_salvo_e_lido_a_partir_da_instalacao(self, raiz, tmp_path, monkeypatch):
        (raiz / ARQUIVO_CONFIG_MAQUINA).write_text(json.dumps({"dados": {"caminho": "../meus_dados"}}))
        outra = tmp_path / "outra_pasta"
        outra.mkdir()
        monkeypatch.chdir(outra)  # programa aberto de outra pasta (ex.: atalho)

        Hub(raiz, InterfaceFalsa("S"), UpdaterFalso()).executar()

        assert utils.caminho_dados() == (raiz.parent / "meus_dados").resolve()

    def test_caminho_relativo_e_resolvido_a_partir_da_raiz(self, raiz):
        ui = InterfaceFalsa("trabalho", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert utils.caminho_dados() == (raiz / "trabalho").resolve()

    def test_caminho_invalido_pergunta_de_novo(self, raiz, tmp_path):
        arquivo = tmp_path / "um_arquivo"
        arquivo.write_text("x")
        ui = InterfaceFalsa(str(arquivo / "dados"), "", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert len(ui.perguntas_dados) == 2
        assert any("Não foi possível usar" in t for t in ui.textos("erro"))

    def test_maquina_ja_configurada_nao_pergunta(self, raiz, ja_configurado):
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert ui.perguntas_dados == []
        assert utils.caminho_dados() == ja_configurado.resolve()
        assert ja_configurado.is_dir()  # recriada se tiver sido apagada

    def test_config_local_invalida_encerra_com_erro(self, raiz):
        (raiz / ARQUIVO_CONFIG_MAQUINA).write_text("{ quebrado")
        ui = InterfaceFalsa()

        assert Hub(raiz, ui, UpdaterFalso()).executar() == 1
        assert any("Configuração inválida" in t for t in ui.textos("erro"))

    def test_updater_padrao_usa_remoto_e_branch_do_config_global(self, raiz, ja_configurado):
        (raiz / "config.json").write_text(json.dumps({"atualizacao": {"remoto": "upstream", "branch": "dev"}}))
        hub = Hub(raiz, InterfaceFalsa())

        hub.inicializar()  # raiz não é repositório Git: verificar() não lança

        assert (hub.updater.remoto, hub.updater.branch) == ("upstream", "dev")
        assert hub.status.erro

    def test_config_local_sobrepoe_branch_do_config_global(self, raiz, tmp_path):
        (raiz / "config.json").write_text(json.dumps({"atualizacao": {"remoto": "origin", "branch": "main"}}))
        (raiz / ARQUIVO_CONFIG_MAQUINA).write_text(json.dumps({
            "dados": {"caminho": str(tmp_path / "d")}, "atualizacao": {"branch": "dev"},
        }))
        hub = Hub(raiz, InterfaceFalsa())

        hub.inicializar()

        assert (hub.updater.remoto, hub.updater.branch) == ("origin", "dev")


# --- menu principal ---------------------------------------------------------------------

class TestMenuPrincipal:

    def test_lista_plugins_e_acoes_fixas(self, raiz, ja_configurado, plugin):
        plugin("b_plugin", "Bravo")
        plugin("a_plugin", "Alfa")
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert ui.rotulos(0) == [
            "Alfa — Descrição Alfa", "Bravo — Descrição Bravo", "Atualizar Sistema", "Diagnóstico",
            "Sobre o FabricaCLI", "Sair",
        ]

    def test_avisa_atualizacao_disponivel(self, raiz, ja_configurado):
        ui = InterfaceFalsa("S")
        status = StatusAtualizacao(online=True, disponivel=True, commit_local="a", commit_remoto="b")

        Hub(raiz, ui, UpdaterFalso(status=status)).executar()

        _, opcoes, cabecalho = ui.menus[0]
        assert "🔔" in dict(opcoes)["A"]
        assert any("Atualização disponível" in linha for linha in cabecalho)

    @pytest.mark.parametrize("status, trecho", [
        (StatusAtualizacao(online=False), "Modo offline"),
        (StatusAtualizacao(online=True, erro="fetch falhou"), "detalhes em [D] Diagnóstico"),
    ])
    def test_cabecalho_mostra_offline_ou_erro(self, raiz, ja_configurado, status, trecho):
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso(status=status)).executar()

        assert any(trecho in linha for linha in ui.menus[0][2])

    def test_titulo_mostra_versao_e_cabecalho_nao_mostra_commit(self, raiz, ja_configurado):
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        titulo, _, cabecalho = ui.menus[0]
        assert titulo == "FabricaCLI v0.01"
        assert not any("a000000" in linha or "commit" in linha or "origin/" in linha for linha in cabecalho)

    def test_instalacao_sem_version_mostra_sem_versao(self, raiz, ja_configurado):
        status = StatusAtualizacao(online=True, commit_local="a", commit_remoto="a")
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso(status=status)).executar()

        assert ui.menus[0][0] == "FabricaCLI sem versão"

    @pytest.mark.parametrize("local, remota, esperado", [
        ("v0.01", "v0.02", "v0.01 → v0.02"),
        (None, "v0.01", "sem versão → v0.01"),
        ("v0.01", "v0.01", "nova revisão de v0.01"),
        ("v0.01", None, "nova revisão de v0.01"),
    ])
    def test_aviso_de_atualizacao_mostra_versoes(self, raiz, ja_configurado, local, remota, esperado):
        status = StatusAtualizacao(online=True, disponivel=True, commit_local="a", commit_remoto="b",
                                   versao_local=local, versao_remota=remota)
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso(status=status)).executar()

        _, opcoes, cabecalho = ui.menus[0]
        assert cabecalho[0] == f"🔔 Atualização disponível: {esperado} — use [A] Atualizar Sistema"
        assert dict(opcoes)["A"] == f"Atualizar Sistema  🔔 {esperado} disponível"

    def test_erro_tecnico_fica_so_no_diagnostico(self, raiz, ja_configurado):
        status = StatusAtualizacao(online=True, erro="'git fetch' falhou: Permission denied (publickey)")
        ui = InterfaceFalsa("D", "S")

        Hub(raiz, ui, UpdaterFalso(status=status)).executar()

        assert not any("publickey" in linha for linha in ui.menus[0][2])
        assert "publickey" in dict(ui.diagnosticos[0])["Verificação"]

    def test_sem_plugins_orienta_o_usuario(self, raiz, ja_configurado):
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert any("Nenhum plugin" in linha for linha in ui.menus[0][2])

    def test_plugins_com_erro_aparecem_e_podem_ser_consultados(self, raiz, ja_configurado, plugin):
        (raiz / "plugins" / "quebrado").mkdir()
        (raiz / "plugins" / "quebrado" / "main.py").write_text("def x(:\n")
        plugin("bom", "Bom")
        ui = InterfaceFalsa("E", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert "Plugins com erro (1)" in ui.rotulos(0)
        assert [e.pasta for e in ui.erros_exibidos[0]] == ["quebrado"]

    def test_plugin_incompativel_e_ocultado_com_aviso(self, raiz, ja_configurado, plugin, monkeypatch):
        monkeypatch.setattr("core.base_plugin.sistema_atual", lambda: "linux")
        plugin("so_win", "Só Windows", extra="sistemas_suportados = ['windows']\n")
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert not any("Só Windows" in r for r in ui.rotulos(0))
        assert any("oculto" in linha for linha in ui.menus[0][2])

    def test_ctrl_c_no_menu_sai_normalmente(self, raiz, ja_configurado):
        class Interrompe(InterfaceFalsa):
            def escolher(self, *a, **k):
                raise KeyboardInterrupt

        assert Hub(raiz, Interrompe(), UpdaterFalso()).executar() == 0


# --- menu do plugin -----------------------------------------------------------------------

class TestMenuPlugin:

    def test_executar_simples_prepara_pastas_e_volta(self, raiz, ja_configurado, plugin):
        plugin("simples")
        ui = InterfaceFalsa("1", "1", "V", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert registro_do_plugin("simples") == [None]
        assert (ja_configurado / "simples" / "entrada").is_dir()
        assert (ja_configurado / "simples" / "saida").is_dir()
        assert any("concluído" in t for t in ui.textos("sucesso"))

    def test_menu_mostra_pastas_de_trabalho_depois_de_criadas(self, raiz, ja_configurado, plugin):
        plugin("arquivos")
        ui = InterfaceFalsa("1", "1", "V", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        cabecalho_antes, cabecalho_depois = ui.menus[1][2], ui.menus[2][2]
        assert not any(linha.startswith("Entrada:") for linha in cabecalho_antes)
        assert any(linha.startswith("Entrada:") for linha in cabecalho_depois)

    def test_sub_menu_de_opcoes_repassa_a_escolha(self, raiz, ja_configurado, plugin):
        plugin("coletor_mac", extra="opcoes_execucao = ['MAC de rede', 'MAC de impressora']\n")
        ui = InterfaceFalsa("1", "2", "V", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert ui.rotulos(1)[:2] == ["MAC de rede", "MAC de impressora"]
        assert registro_do_plugin("coletor_mac") == ["MAC de impressora"]

    def test_manual_so_aparece_com_readme(self, raiz, ja_configurado, plugin):
        plugin("com_manual", readme="# Manual\nUse assim.")
        plugin("sem_manual")
        ui = InterfaceFalsa("1", "M", "V", "2", "V", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert "Ver manual" in ui.rotulos(1)
        assert ui.markdowns == ["# Manual\nUse assim."]
        assert "Ver manual" not in ui.rotulos(4)

    @pytest.mark.parametrize("corpo, trecho", [
        ("raise ValueError('planilha inválida')", "ValueError: planilha inválida"),
        ("import sys; sys.exit(3)", "SystemExit"),
    ])
    def test_falha_do_plugin_nao_derruba_o_hub(self, raiz, ja_configurado, plugin, corpo, trecho):
        plugin("instavel", corpo=corpo)
        ui = InterfaceFalsa("1", "1", "V", "S")

        assert Hub(raiz, ui, UpdaterFalso()).executar() == 0
        assert any(trecho in t and "Traceback" in t for t in ui.textos("erro"))

    def test_execucao_do_plugin_abre_caixa_de_saida(self, raiz, ja_configurado, plugin):
        plugin("simples", "Simples")
        ui = InterfaceFalsa("1", "1", "V", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert ui.caixas == ["Simples"]

    def test_plugin_conversa_pela_interface_do_hub(self, raiz, ja_configurado, plugin):
        plugin("interativo", corpo="""
            escolha = self.ui.escolher("Qual?", [("1", "Um"), ("2", "Dois")])
            self.ui.mostrar_texto("QR AQUI", titulo="Código")
            self.ui.mensagem(f"escolheu {escolha}", "sucesso")
        """)
        ui = InterfaceFalsa("1", "1", "2", "V", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert ui.menus[2][0] == "Qual?"
        assert ui.textos_exibidos == [("Código", "QR AQUI")]
        assert "escolheu 2" in ui.textos("sucesso")

    def test_falha_conhecida_mostra_so_a_mensagem(self, raiz, ja_configurado, plugin):
        plugin("previsto", "Previsto", corpo="""
            from core.base_plugin import FalhaConhecida
            raise FalhaConhecida("planilha sem a coluna 'loja'")
        """)
        ui = InterfaceFalsa("1", "1", "V", "S")

        assert Hub(raiz, ui, UpdaterFalso()).executar() == 0
        assert ui.textos("erro") == ["Previsto: planilha sem a coluna 'loja'"]

    def test_ctrl_c_durante_plugin_volta_ao_menu(self, raiz, ja_configurado, plugin):
        plugin("longo", corpo="raise KeyboardInterrupt")
        ui = InterfaceFalsa("1", "1", "V", "S")

        assert Hub(raiz, ui, UpdaterFalso()).executar() == 0
        assert any("interrompida" in t for t in ui.textos("aviso"))


# --- atualizar sistema ------------------------------------------------------------------------

class TestAtualizarSistema:

    def test_cancelar_nao_atualiza(self, raiz, ja_configurado):
        updater = UpdaterFalso()
        ui = InterfaceFalsa("A", False, "S")

        Hub(raiz, ui, updater).executar()

        assert updater.chamadas_atualizar == 0

    def test_atualiza_exibe_resultado_recarrega_plugins_e_limpa_aviso(self, raiz, ja_configurado, plugin):
        status = StatusAtualizacao(online=True, disponivel=True, commit_local="a", commit_remoto="b")
        resultado = ResultadoAtualizacao("a", "b", commits=["b feat: novo plugin"],
                                         plugins_novos=["novo"], arquivos_alterados=["plugins/novo/main.py"],
                                         versao_antes="v0.01", versao_depois="v0.02")
        updater = UpdaterFalso(status=status, resultado=resultado,
                               ao_atualizar=lambda: plugin("novo", "Novo"))
        ui = InterfaceFalsa("A", True, "S")

        Hub(raiz, ui, updater).executar()

        assert ui.resultados == [resultado]
        assert ui.menus[1][0] == "FabricaCLI v0.02"  # versão atualizada após o reset
        assert "Novo — Descrição Novo" in ui.rotulos(1)
        assert "🔔" not in dict(ui.menus[1][1])["A"]

    def test_falha_de_git_e_exibida_e_hub_continua(self, raiz, ja_configurado):
        updater = UpdaterFalso(erro=AtualizacaoError("'git fetch' falhou: sem rede"))
        ui = InterfaceFalsa("A", True, "S")

        assert Hub(raiz, ui, updater).executar() == 0
        assert any("Nada foi alterado" in t and "sem rede" in t for t in ui.textos("erro"))

    @pytest.mark.parametrize("sair_agora, menus_esperados", [(True, 1), (False, 2)])
    def test_mudanca_no_nucleo_oferece_reinicio(self, raiz, ja_configurado, sair_agora, menus_esperados):
        resultado = ResultadoAtualizacao("a", "b", arquivos_alterados=["core/hub.py"])
        respostas = ["A", True, sair_agora] + ([] if sair_agora else ["S"])
        ui = InterfaceFalsa(*respostas)

        assert Hub(raiz, ui, UpdaterFalso(resultado=resultado)).executar() == 0
        assert any("Reinicie" in t for t in ui.textos("aviso"))
        assert len(ui.menus) == menus_esperados


# --- diagnóstico e log (ADR-0004) -------------------------------------------------------------

def _log(raiz):
    arquivo = raiz / "logs" / "atualizacoes.log"
    return [json.loads(l) for l in arquivo.read_text(encoding="utf-8").splitlines()] if arquivo.exists() else []


class TestDiagnosticoELog:

    def test_diagnostico_mostra_informacoes_tecnicas(self, raiz, ja_configurado):
        ui = InterfaceFalsa("D", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        itens = dict(ui.diagnosticos[0])
        assert itens["Versão"] == "v0.01"
        assert itens["Commit"] == "a0000000"
        assert itens["Atualiza de"] == "origin/main"
        assert itens["Repositório"] == "https://github.com/x/FabricaCLI.git"
        assert itens["Instalação"] == str(raiz.resolve())
        assert itens["Pasta de dados"] == str(ja_configurado.resolve())
        assert itens["Verificação"] == "em dia"
        assert itens["Log"].endswith("atualizacoes.log")

    def test_atualizacao_gera_log_com_versoes_e_commits(self, raiz, ja_configurado):
        resultado = ResultadoAtualizacao("a" * 40, "b" * 40, commits=["bbbbbbb feat: x"],
                                         versao_antes="v0.01", versao_depois="v0.02")
        ui = InterfaceFalsa("A", True, "D", "S")

        Hub(raiz, ui, UpdaterFalso(resultado=resultado)).executar()

        [entrada] = _log(raiz)
        assert entrada["evento"] == "atualizacao"
        assert (entrada["versao_antes"], entrada["versao_depois"]) == ("v0.01", "v0.02")
        assert (entrada["commit_antes"], entrada["commit_depois"]) == ("a" * 40, "b" * 40)
        assert entrada["ref"] == "origin/main"
        historico = [v for r, v in ui.diagnosticos[0] if r.startswith("Atualização ")]
        assert historico == ["v0.01 → v0.02 (aaaaaaa → bbbbbbb)"]

    def test_atualizacao_sem_mudanca_nao_entra_no_historico(self, raiz, ja_configurado):
        resultado = ResultadoAtualizacao("a" * 40, "a" * 40, versao_antes="v0.01", versao_depois="v0.01")
        ui = InterfaceFalsa("A", True, "S")

        Hub(raiz, ui, UpdaterFalso(resultado=resultado)).executar()

        assert ui.resultados == [resultado]  # o usuário ainda vê "já estava atualizado"
        assert _log(raiz) == []

    def test_falha_parcial_nao_diz_que_nada_mudou(self, raiz, ja_configurado):
        ui = InterfaceFalsa("A", True, "S")

        Hub(raiz, ui, UpdaterFalso(erro=AtualizacaoError("reset falhou", parcial=True))).executar()

        [mensagem] = ui.textos("erro")
        assert "Nada foi alterado" not in mensagem
        assert "interrompida durante a aplicação" in mensagem and "[A]" in mensagem
        assert _log(raiz)[0]["parcial"] is True

    def test_falha_de_atualizacao_tambem_vai_para_o_log(self, raiz, ja_configurado):
        ui = InterfaceFalsa("A", True, "S")

        Hub(raiz, ui, UpdaterFalso(erro=AtualizacaoError("sem rede"))).executar()

        [entrada] = _log(raiz)
        assert entrada["evento"] == "falha_atualizacao"
        assert "sem rede" in entrada["erro"]


# --- identidade visual -------------------------------------------------------------------

class TestIdentidade:

    def test_abertura_antes_de_tudo_com_a_versao(self, raiz, ja_configurado):
        (raiz / "VERSION").write_text("v0.02\n")
        ui = InterfaceFalsa("S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert ui.aberturas == ["v0.02"]
        assert ui.esperas == ["Verificando atualizações…"]

    def test_abertura_tambem_na_primeira_execucao(self, raiz):
        ui = InterfaceFalsa("", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert len(ui.aberturas) == 1 and len(ui.perguntas_dados) == 1

    def test_identidade_sempre_no_menu_principal_e_nunca_nos_plugins(self, raiz, ja_configurado, plugin):
        plugin("p", "P")
        ui = InterfaceFalsa("1", "V", "D", "S")  # entra no plugin, volta, diagnóstico, sai

        Hub(raiz, ui, UpdaterFalso()).executar()

        titulos = [m[0] for m in ui.menus]
        assert titulos == ["FabricaCLI v0.01", "P", "FabricaCLI v0.01", "FabricaCLI v0.01"]
        assert ui.identidade_nos_menus == [True, False, True, True]

    def test_sobre(self, raiz, ja_configurado):
        ui = InterfaceFalsa("?", "S")

        Hub(raiz, ui, UpdaterFalso()).executar()

        assert ui.sobres == ["v0.01"]
