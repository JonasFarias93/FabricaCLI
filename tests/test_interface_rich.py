"""Testes da InterfaceRich: saída gravada em memória e entrada simulada."""

import io
from pathlib import Path

import pytest
from rich.console import Console

from core.interface_rich import InterfaceRich
from core.plugin_loader import ErroPlugin
from core.updater import ResultadoAtualizacao


@pytest.fixture
def ui(monkeypatch):
    console = Console(file=io.StringIO(), width=100, force_terminal=False, color_system=None)
    interface = InterfaceRich(console=console, limpar_tela=False)
    entradas: list[str] = []
    interface.entradas = entradas
    monkeypatch.setattr(interface, "_ler", lambda prompt: entradas.pop(0))
    return interface


def saida(ui: InterfaceRich) -> str:
    return ui.console.file.getvalue()


class TestEntrada:

    def test_escolher_aceita_minuscula_e_reprova_invalida(self, ui):
        ui.entradas += ["x", "9", "s"]

        escolha = ui.escolher("Menu", [("1", "Plugin"), ("S", "Sair")], ["cabeçalho"])

        assert escolha == "S"
        texto = saida(ui)
        assert "[1]" in texto and "Plugin" in texto and "cabeçalho" in texto
        assert texto.count("Opção inválida") == 2

    @pytest.mark.parametrize("respostas, esperado", [
        (["s"], True), (["SIM"], True), (["n"], False), (["talvez", "não"], False),
    ])
    def test_confirmar(self, ui, respostas, esperado):
        ui.entradas += respostas

        assert ui.confirmar("Continuar?") is esperado

    def test_resposta_invalida_avisa_em_linha_nova(self, ui):
        ui.entradas += ["", "s"]  # Enter digitado antes da pergunta (caso da validação v0.01)

        assert ui.confirmar("Continuar?") is True
        assert saida(ui).count("Responda s (sim) ou n (não).") == 1

    def test_confirmar_descarta_digitacao_antecipada(self, ui, monkeypatch):
        chamadas = []
        monkeypatch.setattr("core.interface_rich.descartar_digitacao_antecipada", lambda: chamadas.append(1))
        ui.entradas.append("n")

        ui.confirmar("Continuar?")

        assert chamadas == [1]

    def test_descarte_sem_terminal_nao_falha(self):
        from core.interface_rich import descartar_digitacao_antecipada
        descartar_digitacao_antecipada()  # stdin do pytest não é terminal

    def test_perguntar_caminho_dados_mostra_padrao(self, ui):
        ui.entradas.append("")

        assert ui.perguntar_caminho_dados(Path("/srv/dados")) == ""
        assert "Primeira execução" in saida(ui)


class TestSaida:

    def test_mensagem_nao_interpreta_markup(self, ui):
        ui.mensagem("caminho C:\\dados\\[bold]x[/bold]", "erro")

        assert "[bold]x[/bold]" in saida(ui)

    def test_resultado_atualizacao_completo(self, ui):
        ui.mostrar_resultado_atualizacao(ResultadoAtualizacao(
            "aaaaaaa111", "bbbbbbb222",
            commits=["bbbbbbb feat: coletor"], versao_antes="v0.01", versao_depois="v0.02",
            plugins_novos=["coletor_mac"], plugins_removidos=["antigo"],
            dependencias=["rich>=13"], pip_ok=False, pip_saida="ERROR: conflito [x]",
        ))

        texto = saida(ui)
        assert "aaaaaaa" not in texto and "bbbbbbb" not in texto  # commit fora da interface
        for trecho in ["Atualização concluída: v0.01 → v0.02", "• feat: coletor", "+ coletor_mac",
                       "- antigo", "rich>=13", "falha", "ERROR: conflito [x]"]:
            assert trecho in texto

    def test_mesma_versao_aparece_como_nova_revisao(self, ui):
        ui.mostrar_resultado_atualizacao(ResultadoAtualizacao(
            "a1", "b2", commits=["b2 fix: x"], versao_antes="v0.01", versao_depois="v0.01"))

        assert "Atualização concluída: v0.01 (nova revisão)" in saida(ui)

    def test_diagnostico_exibe_itens_sem_interpretar_markup(self, ui):
        ui.mostrar_diagnostico([("Commit", "abc123"), ("Erro", "falhou [bold]x[/bold]")])

        texto = saida(ui)
        assert "Diagnóstico" in texto and "abc123" in texto and "[bold]x[/bold]" in texto

    def test_resultado_sem_mudanca(self, ui):
        ui.mostrar_resultado_atualizacao(ResultadoAtualizacao("a", "a"))

        assert "já estava atualizado" in saida(ui)

    def test_erros_de_plugins_com_detalhes(self, ui):
        ui.mostrar_erros_plugins([ErroPlugin("quebrado", "SyntaxError: x", "Traceback (most recent call last)")])

        texto = saida(ui)
        assert "quebrado" in texto and "SyntaxError" in texto and "Traceback" in texto

    def test_mostrar_texto_nao_quebra_nem_formata(self, ui):
        linha_longa = "█▀▄" * 50  # 150 colunas, num console de 100
        ui.mostrar_texto(f"{linha_longa}\n[bold]x[/bold]", titulo="QR")

        texto = saida(ui)
        assert linha_longa in texto  # inteira, numa linha só
        assert "[bold]x[/bold]" in texto and "QR" in texto

    def test_saida_do_plugin_fica_numa_caixa_e_pausar_fora(self, ui):
        ui.entradas.append("")
        with ui.saida_plugin("Coleta de MAC"):
            ui.mostrar_texto("MAC : 00:15:5D:57:9C:29", titulo="Coleta de MAC")
            ui.mensagem("Gravado em: /dados/macs.csv", "sucesso")
        ui.mensagem("'Coleta de MAC' concluído.", "sucesso")

        linhas = saida(ui).splitlines()
        topo = next(i for i, l in enumerate(linhas) if l.startswith("╭") and "Coleta de MAC" in l)
        base = next(i for i, l in enumerate(linhas) if l.startswith("╰") and i > topo)
        dentro = "\n".join(linhas[topo:base + 1])
        assert "MAC : 00:15:5D:57:9C:29" in dentro and "Gravado em" in dentro
        assert any("concluído" in l for l in linhas[base + 1:])  # Hub: fora da caixa

    def test_caixa_e_desenhada_antes_de_cada_pergunta(self, ui):
        ui.entradas += ["1", ""]
        with ui.saida_plugin("Plugin"):
            ui.mostrar_texto("primeira parte")
            ui.escolher("Menu do plugin", [("1", "Um")])
            ui.mostrar_texto("segunda parte")
            ui.pausar()

        texto = saida(ui)
        assert texto.index("primeira parte") < texto.index("Menu do plugin") < texto.index("segunda parte")
        assert texto.count("╭") == 3  # caixa 1, menu, caixa 2

    def test_caixa_e_desenhada_mesmo_com_erro(self, ui):
        with pytest.raises(ValueError):
            with ui.saida_plugin("Plugin"):
                ui.mostrar_texto("antes do erro")
                raise ValueError("falhou")

        assert "antes do erro" in saida(ui) and "╰" in saida(ui)

    def test_qr_dentro_da_caixa_nao_quebra(self, ui):
        qr = "\n".join(["█▀▄" * 30] * 3)  # 90 colunas num console de 100 (caixa tem bordas)
        with ui.saida_plugin("QR"):
            ui.mostrar_texto(qr)

        assert all("█▀▄" * 30 in l for l in saida(ui).splitlines() if "█" in l)

    def test_sem_conteudo_nao_desenha_caixa_vazia(self, ui):
        with ui.saida_plugin("Nada"):
            pass

        assert "╭" not in saida(ui)

    def test_fora_da_caixa_continua_como_antes(self, ui):
        ui.mostrar_texto("solto", titulo="T")
        ui.mensagem("aviso solto", "aviso")

        assert "╭" not in saida(ui) and "solto" in saida(ui) and "aviso solto" in saida(ui)

    def test_markdown_e_renderizado(self, ui):
        ui.mostrar_markdown("# Manual\n\n- item")

        assert "Manual" in saida(ui) and "item" in saida(ui)


# --- identidade visual -------------------------------------------------------------------

def _ui_largura(monkeypatch, largura):
    console = Console(file=io.StringIO(), width=largura, force_terminal=False, color_system=None)
    interface = InterfaceRich(console=console, limpar_tela=True)
    limpezas = []
    monkeypatch.setattr(console, "clear", lambda *a, **k: limpezas.append(1))
    entradas = []
    monkeypatch.setattr(interface, "_ler", lambda prompt: entradas.pop(0))
    return interface, limpezas, entradas


class TestIdentidadeVisual:

    def test_logo_alinhado(self):
        from core import identidade
        linhas = identidade.LOGO.splitlines()
        assert len(linhas) == 6
        assert {len(l) for l in linhas} == {identidade.LARGURA_LOGO}

    def test_abertura_em_80_colunas_cabe_sem_quebrar(self, monkeypatch):
        from core import identidade
        ui, _, _ = _ui_largura(monkeypatch, 80)

        ui.mostrar_abertura("v0.01")

        texto = ui.console.file.getvalue()
        primeira_linha_logo = identidade.LOGO.splitlines()[0].rstrip()
        assert primeira_linha_logo in texto
        assert all(len(l) <= 80 for l in texto.splitlines())
        for trecho in ["CENTRAL DE FERRAMENTAS OPERACIONAIS", "Versão v0.01",
                       "Fábrica de Farmácias · RD Saúde", "TECNOLOGIA A SERVIÇO DA OPERAÇÃO"]:
            assert trecho in texto
        assert len(texto.splitlines()) <= 16  # compacta: sobra espaço para o menu

    def test_terminal_estreito_usa_nome_em_texto(self, monkeypatch):
        ui, _, _ = _ui_largura(monkeypatch, 60)

        ui.mostrar_abertura("v0.01")

        texto = ui.console.file.getvalue()
        assert "F A B R I C A   C L I" in texto and "███" not in texto
        assert all(len(l) <= 60 for l in texto.splitlines())

    @staticmethod
    def _menu(ui, plugins, altura, com_identidade=True):
        ui.console.height = altura
        ui.console.file.truncate(0)
        ui.console.file.seek(0)
        opcoes = [(str(i), f"Plugin {i}") for i in range(1, plugins + 1)] + [("S", "Sair")]
        ui.escolher("FabricaCLI v0.01", opcoes, com_identidade=com_identidade, versao="v0.01")
        return ui.console.file.getvalue()

    def test_menu_principal_com_logo_quando_cabe(self, monkeypatch):
        ui, _, entradas = _ui_largura(monkeypatch, 80)
        entradas.append("S")

        texto = self._menu(ui, plugins=2, altura=24)

        assert "██████╗" in texto and "TECNOLOGIA A SERVIÇO DA OPERAÇÃO" in texto
        assert texto.index("██████╗") < texto.index("Plugin 1")
        assert len(texto.splitlines()) <= 23

    def test_muitos_plugins_usam_a_faixa_compacta(self, monkeypatch):
        ui, _, entradas = _ui_largura(monkeypatch, 80)
        entradas.append("S")

        texto = self._menu(ui, plugins=8, altura=24)

        assert "██████╗" not in texto
        assert "F A B R I C A   C L I" in texto and "CENTRAL DE FERRAMENTAS OPERACIONAIS | v0.01" in texto
        assert len(texto.splitlines()) <= 23

    def test_tela_minima_mostra_so_o_menu(self, monkeypatch):
        ui, _, entradas = _ui_largura(monkeypatch, 80)
        entradas.append("S")

        texto = self._menu(ui, plugins=18, altura=24)  # menu de 21 linhas: nem a faixa cabe

        assert "FABRICACLI" not in texto.split("FabricaCLI v0.01")[0]
        assert "Plugin 18" in texto

    def test_menus_de_plugin_sem_identidade(self, monkeypatch):
        ui, _, entradas = _ui_largura(monkeypatch, 80)
        entradas.append("S")

        texto = self._menu(ui, plugins=1, altura=40, com_identidade=False)

        assert "███" not in texto and "F A B R I C A" not in texto

    def test_toda_volta_ao_menu_mostra_a_identidade(self, monkeypatch):
        ui, limpezas, entradas = _ui_largura(monkeypatch, 80)
        entradas += ["S", "S"]
        ui.console.height = 30

        ui.escolher("M", [("S", "Sair")], com_identidade=True, versao="v0.01")
        ui.escolher("M", [("S", "Sair")], com_identidade=True, versao="v0.01")

        assert ui.console.file.getvalue().count("TECNOLOGIA A SERVIÇO DA OPERAÇÃO") == 2
        assert len(limpezas) == 2

    def test_sobre_tem_o_texto_completo(self, monkeypatch):
        ui, _, entradas = _ui_largura(monkeypatch, 80)
        ui.console.height = 200  # tela grande: uma página só
        ui.mostrar_sobre("v0.01")

        texto = " ".join(ui.console.file.getvalue().split())  # ignora quebras de linha
        for trecho in ["Tecnologia a serviço da operação.", "Sobre o projeto", "Como funciona",
                       "Nosso propósito", "Reconhecimento", "Desenvolvimento",
                       "núcleo central (Core)", "Desenvolvedor: Jonas Farias Gregorio Filho",
                       "github.com/JonasFarias93/FabricaCLI", "linkedin.com/in/jonas-farias",
                       "TECNOLOGIA A SERVIÇO DA OPERAÇÃO", "para quem faz a operação acontecer.",
                       "Desejamos a todos um excelente trabalho!"]:
            assert trecho in texto, trecho
        assert "página" not in texto

    def test_sobre_pagina_em_tela_de_pdv_sem_cortar(self, monkeypatch):
        ui, limpezas, entradas = _ui_largura(monkeypatch, 80)
        ui.console.height = 24
        entradas += [""] * 10

        ui.mostrar_sobre("v0.01")

        paginas = ui.console.file.getvalue().split("╭")[1:]
        total = len(paginas)
        assert total >= 2
        for numero, pagina in enumerate(paginas, 1):
            assert f"página {numero} de {total}" in pagina
            assert len(pagina.splitlines()) <= 23  # cabe na tela com o "Pressione Enter"
        assert len(entradas) == 10 - (total - 1)  # Enter entre as páginas
        assert "Desejamos a todos" in paginas[-1]

    def test_versao_ausente(self, monkeypatch):
        ui, _, _ = _ui_largura(monkeypatch, 80)

        ui.mostrar_abertura(None)

        texto = ui.console.file.getvalue()
        assert "Plataforma de Automação" in texto and "Versão" not in texto
