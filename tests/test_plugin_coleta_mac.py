"""
Testes do plugin oficial coleta_mac.

O plugin é carregado pelo PluginLoader real, a partir de plugins/, e o
/sys/class/net é simulado numa pasta temporária, com os cenários de campo.
"""

import csv
import sys
from pathlib import Path

import pytest

from core import utils
from core.plugin_loader import PluginLoader
from tests.test_hub import InterfaceFalsa

RAIZ_PROJETO = Path(__file__).resolve().parents[1]
CABO = "1"


@pytest.fixture(autouse=True)
def _isolar(tmp_path):
    utils.definir_caminho_dados(tmp_path / "dados")
    yield
    utils.limpar_caminho_dados()
    for nome in [n for n in sys.modules if n.startswith("fabrica_plugins")]:
        del sys.modules[nome]


@pytest.fixture
def sysfs(tmp_path, monkeypatch):
    base = tmp_path / "sys_class_net"
    base.mkdir()

    def criar(nome, mac, fisica=True, sem_fio=False, carrier=CABO, tipo="1"):
        pasta = base / nome
        pasta.mkdir()
        (pasta / "address").write_text(mac + "\n")
        (pasta / "type").write_text(tipo + "\n")
        if carrier is not None:
            (pasta / "carrier").write_text(carrier + "\n")
        if fisica:
            (pasta / "device").mkdir()
        if sem_fio:
            (pasta / "wireless").mkdir()
        return pasta

    criar.base = base
    return criar


@pytest.fixture
def plugin(sysfs, monkeypatch):
    carga = PluginLoader(RAIZ_PROJETO / "plugins").carregar()
    assert not [e for e in carga.erros if e.pasta == "coleta_mac"], carga.erros
    [coleta] = [p for p in carga.plugins + carga.incompativeis if p.nome_pasta == "coleta_mac"]
    monkeypatch.setattr(sys.modules["fabrica_plugins.coleta_mac.rede"], "BASE_SYSFS", sysfs.base)
    monkeypatch.setattr("socket.gethostname", lambda: "PDV-0123")
    return coleta


def executar(plugin, opcao, *respostas):
    ui = InterfaceFalsa(*respostas)
    plugin.definir_interface(ui)
    plugin.preparar_pastas()
    plugin.executar(opcao)
    return ui


def linhas_csv(plugin):
    with plugin.arquivo_csv.open(newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def rede_mod():
    return sys.modules["fabrica_plugins.coleta_mac.rede"]


COLETAR = "Coletar MAC desta máquina"
CONSULTAR = "Consultar MACs coletados"


# --- contrato ---------------------------------------------------------------------

class TestContrato:

    def test_carrega_e_declara_opcoes(self, plugin):
        assert plugin.nome == "Coleta de MAC"
        assert plugin.opcoes_execucao == [COLETAR, CONSULTAR]
        assert plugin.sistemas_suportados == ["linux"]
        assert plugin.obter_caminho_readme().is_file()

    def test_requirements_declara_qrcode(self):
        texto = (RAIZ_PROJETO / "plugins" / "coleta_mac" / "requirements.txt").read_text()
        assert "qrcode>=8" in texto

    def test_some_do_menu_no_windows(self, monkeypatch):
        monkeypatch.setattr("core.base_plugin.sistema_atual", lambda: "windows")
        carga = PluginLoader(RAIZ_PROJETO / "plugins").carregar()

        assert "coleta_mac" in [p.nome_pasta for p in carga.incompativeis]
        assert "coleta_mac" not in [p.nome_pasta for p in carga.plugins]


# --- detecção das placas (regra do NAC) ------------------------------------------------

class TestDeteccao:

    def test_ignora_wifi_ativo_virtuais_e_loopback(self, plugin, sysfs):
        sysfs("wlp3s0", "aa:aa:aa:aa:aa:aa", sem_fio=True)
        sysfs("enp2s0", "9c:6b:00:d3:9a:0e")
        sysfs("docker0", "02:42:00:00:00:01", fisica=False)
        sysfs("lo", "00:00:00:00:00:00", fisica=False, tipo="772")

        deteccao = rede_mod().detectar_placas(sysfs.base)

        assert [p.nome for p in deteccao.cabeadas] == ["enp2s0"]
        assert deteccao.cabeadas[0].mac == "9C:6B:00:D3:9A:0E"
        assert deteccao.sem_fio == ["wlp3s0"]

    def test_wifi_com_nome_alfabeticamente_primeiro_nao_e_escolhido(self, plugin, sysfs):
        """O script anterior pegava 'a primeira' interface: o Wi-Fi podia ganhar."""
        sysfs("eno1", "11:11:11:11:11:11")
        sysfs("aaa_wifi", "22:22:22:22:22:22", sem_fio=True)

        assert [p.nome for p in rede_mod().detectar_placas(sysfs.base).cabeadas] == ["eno1"]

    def test_phy80211_tambem_e_sem_fio(self, plugin, sysfs):
        pasta = sysfs("wlan0", "33:33:33:33:33:33")
        (pasta / "phy80211").mkdir()

        assert rede_mod().detectar_placas(sysfs.base).sem_fio == ["wlan0"]

    def test_cabo_desconectado_ou_interface_desligada(self, plugin, sysfs):
        sysfs("enp1s0", "44:44:44:44:44:44", carrier="0")
        sysfs("enp2s0", "55:55:55:55:55:55", carrier=None)  # desligada: carrier ilegível

        placas = rede_mod().detectar_placas(sysfs.base).cabeadas
        assert [(p.nome, p.cabo_conectado) for p in placas] == [("enp1s0", False), ("enp2s0", False)]

    def test_mac_nulo_e_tipo_nao_ethernet_sao_ignorados(self, plugin, sysfs):
        sysfs("enp1s0", "00:00:00:00:00:00")
        sysfs("ib0", "66:66:66:66:66:66", tipo="32")  # InfiniBand

        assert rede_mod().detectar_placas(sysfs.base).cabeadas == []

    def test_sysfs_inexistente(self, plugin, tmp_path):
        assert rede_mod().detectar_placas(tmp_path / "nao_existe").cabeadas == []


# --- [1] coletar ------------------------------------------------------------------------

class TestColetar:

    def test_uma_placa_coleta_direto_grava_csv_e_mostra_qr(self, plugin, sysfs):
        sysfs("enp2s0", "9c:6b:00:d3:9a:0e")

        ui = executar(plugin, COLETAR)

        cabecalho, linha = linhas_csv(plugin)
        assert cabecalho == ["hostname", "interface", "mac_address", "data_hora"]
        assert linha[:3] == ["PDV-0123", "enp2s0", "9C:6B:00:D3:9A:0E"]
        assert ui.menus == []  # sem perguntas
        titulos = [t for t, _ in ui.textos_exibidos]
        assert "Aponte o leitor de código de barras para a tela" in titulos
        assert ui.textos_exibidos[-1] == (None, "Conteúdo do QR: 9C6B00D39A0E")  # sem ':'
        assert any("Gravado em" in t for t in ui.textos("sucesso"))

    def test_qr_decodifica_para_o_mac_sem_dois_pontos(self, plugin, sysfs):
        sysfs("enp2s0", "9c:6b:00:d3:9a:0e")

        ui = executar(plugin, COLETAR)

        qr_ascii = dict(ui.textos_exibidos)["Aponte o leitor de código de barras para a tela"]
        assert "█" in qr_ascii and len(qr_ascii.splitlines()) > 10
        esperado = sys.modules["fabrica_plugins.coleta_mac.qr"].qr_ascii("9C6B00D39A0E")
        assert qr_ascii == esperado

    def test_wifi_ativo_e_ignorado_com_aviso(self, plugin, sysfs):
        sysfs("wlp3s0", "aa:aa:aa:aa:aa:aa", sem_fio=True)
        sysfs("enp2s0", "9c:6b:00:d3:9a:0e")

        ui = executar(plugin, COLETAR)

        assert linhas_csv(plugin)[1][2] == "9C:6B:00:D3:9A:0E"
        assert any("Wi-Fi ignorado (wlp3s0)" in t for t in ui.textos("aviso"))

    def test_so_wifi_nao_coleta(self, plugin, sysfs):
        sysfs("wlp3s0", "aa:aa:aa:aa:aa:aa", sem_fio=True)

        ui = executar(plugin, COLETAR)

        assert not plugin.arquivo_csv.exists()
        assert any("Só há Wi-Fi (wlp3s0)" in t and "NAC" in t for t in ui.textos("erro"))

    def test_nenhuma_placa(self, plugin, sysfs):
        ui = executar(plugin, COLETAR)

        assert not plugin.arquivo_csv.exists()
        assert any("Nenhuma placa de rede com fio" in t for t in ui.textos("erro"))

    def test_duas_placas_pergunta_indicando_o_cabo(self, plugin, sysfs):
        sysfs("enp1s0", "11:11:11:11:11:11", carrier="0")
        sysfs("enp2s0", "22:22:22:22:22:22")

        ui = executar(plugin, COLETAR, "2")

        assert ui.rotulos(0)[:2] == ["enp1s0 — 11:11:11:11:11:11  (sem cabo)",
                                    "enp2s0 — 22:22:22:22:22:22  (cabo conectado)"]
        assert linhas_csv(plugin)[1][1:3] == ["enp2s0", "22:22:22:22:22:22"]

    def test_cancelar_a_escolha_nao_grava(self, plugin, sysfs):
        sysfs("enp1s0", "11:11:11:11:11:11")
        sysfs("enp2s0", "22:22:22:22:22:22")

        ui = executar(plugin, COLETAR, "V")

        assert not plugin.arquivo_csv.exists()
        assert any("cancelada" in t for t in ui.textos("aviso"))

    def test_sem_cabo_coleta_com_aviso(self, plugin, sysfs):
        sysfs("enp2s0", "9c:6b:00:d3:9a:0e", carrier="0")

        ui = executar(plugin, COLETAR)

        assert len(linhas_csv(plugin)) == 2
        assert any("Cabo de rede não detectado" in t for t in ui.textos("aviso"))

    def test_coletar_de_novo_acrescenta_linha(self, plugin, sysfs):
        sysfs("enp2s0", "9c:6b:00:d3:9a:0e")

        executar(plugin, COLETAR)
        executar(plugin, COLETAR)

        linhas = linhas_csv(plugin)
        assert len(linhas) == 3 and linhas[0][0] == "hostname"  # cabeçalho uma vez só

    def test_csv_fica_na_pasta_de_dados(self, plugin, sysfs, tmp_path):
        sysfs("enp2s0", "9c:6b:00:d3:9a:0e")

        executar(plugin, COLETAR)

        assert plugin.arquivo_csv == (tmp_path / "dados").resolve() / "coleta_mac" / "saida" / "macs_coletados.csv"


# --- [2] consultar ----------------------------------------------------------------------

def gravar_coletas(plugin, quantidade):
    planilha = sys.modules["fabrica_plugins.coleta_mac.planilha"]
    plugin.preparar_pastas()
    for i in range(quantidade):
        planilha.registrar(plugin.arquivo_csv, planilha.Coleta(
            f"PDV-{i:02d}", "enp2s0", f"AA:BB:CC:DD:EE:{i:02X}", f"2026-11-{(i % 28) + 1:02d} 10:00:{i:02d}"))


class TestConsultar:

    def test_sem_coletas(self, plugin):
        ui = executar(plugin, CONSULTAR)

        assert any("Nenhuma coleta registrada" in t for t in ui.textos("info"))

    def test_lista_da_mais_recente_e_mostra_qr_de_novo(self, plugin):
        gravar_coletas(plugin, 3)

        ui = executar(plugin, CONSULTAR, "1", "V")

        rotulos = ui.rotulos(0)
        assert rotulos[0].startswith("03/11/2026 10:00:02  PDV-02  AA:BB:CC:DD:EE:02")
        assert rotulos[-1] == "Voltar"
        assert ui.textos_exibidos[-1] == (None, "Conteúdo do QR: AABBCCDDEE02")
        assert "Data/Hora : 03/11/2026 10:00:02" in ui.textos_exibidos[0][1]

    def test_paginacao(self, plugin):
        gravar_coletas(plugin, 23)  # 3 páginas de 10

        ui = executar(plugin, CONSULTAR, "P", "P", "A", "V")

        primeira, segunda, terceira, volta = (ui.menus[i] for i in range(4))
        assert "página 1 de 3" in primeira[2][0] and "23 coleta(s)" in primeira[2][0]
        assert dict(primeira[1]).keys() >= {"P", "V"} and "A" not in dict(primeira[1])
        assert {"P", "A"} <= dict(segunda[1]).keys()
        assert "P" not in dict(terceira[1]) and len([k for k, _ in terceira[1] if k.isdigit()]) == 3
        assert "página 2 de 3" in volta[2][0]

    def test_consulta_nao_altera_o_csv(self, plugin):
        gravar_coletas(plugin, 2)
        antes = plugin.arquivo_csv.read_bytes()

        executar(plugin, CONSULTAR, "1", "2", "V")

        assert plugin.arquivo_csv.read_bytes() == antes

    def test_linhas_incompletas_sao_ignoradas(self, plugin):
        plugin.preparar_pastas()
        plugin.arquivo_csv.write_text(
            "hostname,interface,mac_address,data_hora\n"
            "PDV-1,enp2s0,11:22:33:44:55:66,2026-11-30 10:00:00\n"
            "linha,quebrada\n", encoding="utf-8")

        ui = executar(plugin, CONSULTAR, "V")

        assert len([k for k, _ in ui.menus[0][1] if k.isdigit()]) == 1

    def test_le_csv_do_script_anterior(self, plugin):
        """CSV gerado pelo pdv-toolkit (mesmas colunas) continua legível."""
        plugin.preparar_pastas()
        plugin.arquivo_csv.write_text(
            "hostname,interface,mac_address,data_hora\r\n"
            "loja01-pdv02,enp1s0,9C:6B:00:D3:9A:0E,2026-10-01 08:30:00\r\n", encoding="utf-8")

        ui = executar(plugin, CONSULTAR, "V")

        assert ui.rotulos(0)[0] == "01/10/2026 08:30:00  loja01-pdv02  9C:6B:00:D3:9A:0E  (enp1s0)"


# --- pelo Hub, de ponta a ponta --------------------------------------------------------

def test_pelo_hub_coleta_e_consulta(tmp_path, sysfs, monkeypatch):
    import shutil
    from core.hub import Hub
    from tests.test_hub import UpdaterFalso

    raiz = tmp_path / "fabrica"
    shutil.copytree(RAIZ_PROJETO / "plugins" / "coleta_mac", raiz / "plugins" / "coleta_mac",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (raiz / "config.local.json").write_text('{"dados": {"caminho": "../dados"}}')
    sysfs("wlp3s0", "aa:aa:aa:aa:aa:aa", sem_fio=True)
    sysfs("enp2s0", "9c:6b:00:d3:9a:0e")
    monkeypatch.setattr("socket.gethostname", lambda: "PDV-0123")

    import core.plugin_loader as pl
    original = pl.PluginLoader.carregar

    def carregar_com_sysfs(self):
        resultado = original(self)
        monkeypatch.setattr(sys.modules["fabrica_plugins.coleta_mac.rede"], "BASE_SYSFS", sysfs.base)
        return resultado
    monkeypatch.setattr(pl.PluginLoader, "carregar", carregar_com_sysfs)

    # 1=plugin, 1=coletar, 2=consultar, 1=primeira coleta, V=sai da consulta, V=volta, S=sai
    ui = InterfaceFalsa("1", "1", "2", "1", "V", "V", "S")
    assert Hub(raiz, ui, UpdaterFalso()).executar() == 0

    csv_final = tmp_path / "dados" / "coleta_mac" / "saida" / "macs_coletados.csv"
    assert "PDV-0123,enp2s0,9C:6B:00:D3:9A:0E" in csv_final.read_text()
    assert ui.rotulos(1)[:2] == [COLETAR, CONSULTAR]
    assert [t for t in ui.textos_exibidos if t[1] == "Conteúdo do QR: 9C6B00D39A0E"].__len__() == 2


# --- dependência ausente (visto no clone rodando com o Python do sistema) ---------------

def test_sem_qrcode_nao_grava_e_mostra_mensagem_clara(tmp_path, sysfs, monkeypatch):
    import shutil
    from core.hub import Hub
    from tests.test_hub import UpdaterFalso

    raiz = tmp_path / "fabrica"
    shutil.copytree(RAIZ_PROJETO / "plugins" / "coleta_mac", raiz / "plugins" / "coleta_mac",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (raiz / "config.local.json").write_text('{"dados": {"caminho": "../dados"}}')
    sysfs("enp2s0", "9c:6b:00:d3:9a:0e")
    monkeypatch.setitem(sys.modules, "qrcode", None)  # import qrcode -> ImportError

    import core.plugin_loader as pl
    original = pl.PluginLoader.carregar

    def carregar_com_sysfs(self):
        resultado = original(self)
        monkeypatch.setattr(sys.modules["fabrica_plugins.coleta_mac.rede"], "BASE_SYSFS", sysfs.base)
        return resultado
    monkeypatch.setattr(pl.PluginLoader, "carregar", carregar_com_sysfs)

    ui = InterfaceFalsa("1", "1", "V", "S")
    Hub(raiz, ui, UpdaterFalso()).executar()

    assert not (tmp_path / "dados" / "coleta_mac" / "saida" / "macs_coletados.csv").exists()
    [mensagem] = ui.textos("erro")
    assert "qrcode" in mensagem and "nada foi gravado" in mensagem
    assert "Traceback" not in mensagem
