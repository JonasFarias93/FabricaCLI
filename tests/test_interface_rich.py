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

    def test_markdown_e_renderizado(self, ui):
        ui.mostrar_markdown("# Manual\n\n- item")

        assert "Manual" in saida(ui) and "item" in saida(ui)
