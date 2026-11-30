"""
Interface de terminal com Rich (menu de texto).

Implementa o protocolo ``core.hub.Interface``. Fica isolada do Hub para que a
migração futura para Textual troque apenas esta camada. Também exibe os
README.md dos plugins (papel do antigo ``markdown_viewer``).
"""

from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from core.plugin_loader import ErroPlugin
from core.updater import ResultadoAtualizacao
from core.versao import exibir

ESTILOS = {
    "info": ("cyan", "ℹ"),
    "sucesso": ("green", "✔"),
    "aviso": ("yellow", "⚠"),
    "erro": ("red", "✖"),
}


class InterfaceRich:

    def __init__(self, console: Console | None = None, limpar_tela: bool = True) -> None:
        self.console = console or Console()
        self.limpar_tela = limpar_tela

    def _ler(self, prompt: str) -> str:
        return self.console.input(prompt)

    # --- protocolo Interface -------------------------------------------------------

    def perguntar_caminho_dados(self, padrao: Path) -> str:
        self.console.print(Panel(
            "Primeira execução nesta máquina.\n\n"
            "Escolha onde guardar a pasta [bold]dados/[/], com as entradas e saídas dos plugins.\n"
            "Ela fica [bold]fora[/] do repositório e não é afetada pelas atualizações.",
            title="Configuração inicial", border_style="cyan",
        ))
        return self._ler(f"Caminho da pasta de dados [dim](Enter = {padrao})[/]: ")

    def escolher(self, titulo: str, opcoes: list[tuple[str, str]],
                 cabecalho: list[str] | None = None) -> str:
        if self.limpar_tela:
            self.console.clear()

        tabela = Table.grid(padding=(0, 2))
        for chave, rotulo in opcoes:
            tabela.add_row(f"[bold cyan][{chave}][/]", rotulo)

        conteudo = Table.grid()
        for linha in cabecalho or []:
            conteudo.add_row(f"[dim]{linha}[/]")
        if cabecalho:
            conteudo.add_row("")
        conteudo.add_row(tabela)
        self.console.print(Panel(conteudo, title=f"[bold]{titulo}[/]", border_style="cyan"))

        validas = {chave.upper(): chave for chave, _ in opcoes}
        while True:
            resposta = self._ler("[bold]Escolha:[/] ").strip().upper()
            if resposta in validas:
                return validas[resposta]
            self.console.print(f"[red]Opção inválida:[/] '{resposta}'.")

    def mensagem(self, texto: str, tipo: str = "info") -> None:
        cor, icone = ESTILOS.get(tipo, ESTILOS["info"])
        self.console.print(f"[{cor}]{icone}[/] ", end="")
        self.console.print(texto, markup=False, highlight=False)

    def confirmar(self, pergunta: str) -> bool:
        while True:
            resposta = self._ler(f"{pergunta} [bold](s/n)[/] ").strip().lower()
            if resposta in ("s", "sim"):
                return True
            if resposta in ("n", "nao", "não"):
                return False

    def mostrar_markdown(self, texto: str) -> None:
        if self.limpar_tela:
            self.console.clear()
        self.console.print(Markdown(texto))

    def mostrar_resultado_atualizacao(self, resultado: ResultadoAtualizacao) -> None:
        if not resultado.houve_mudanca:
            self.mensagem("O FabricaCLI já estava atualizado.", "sucesso")
            return

        antes, depois = exibir(resultado.versao_antes), exibir(resultado.versao_depois)
        if resultado.versao_antes and resultado.versao_antes == resultado.versao_depois:
            versoes = f"{depois} (nova revisão)"
        else:
            versoes = f"{antes} → {depois}"
        partes = [f"[bold]Atualização concluída: {versoes}[/]", ""]
        partes.append(f"[bold]Mudanças ({len(resultado.mensagens)}):[/]")
        partes += [f"  • {m}" for m in resultado.mensagens]
        if resultado.plugins_novos:
            partes += ["", "[bold green]Plugins novos:[/]"] + [f"  + {p}" for p in resultado.plugins_novos]
        if resultado.plugins_removidos:
            partes += ["", "[bold red]Plugins removidos:[/]"] + [f"  - {p}" for p in resultado.plugins_removidos]
        if resultado.dependencias:
            situacao = "[green]instaladas[/]" if resultado.pip_ok else "[red]⚠️ falha na instalação[/]"
            partes += ["", f"[bold]Dependências ({situacao}):[/] " + ", ".join(resultado.dependencias)]

        self.console.print(Panel("\n".join(partes), title="Atualizar Sistema", border_style="green"))
        if not resultado.pip_ok:
            self.console.print(Panel(Text(resultado.pip_saida), title="Saída do pip", border_style="red"))

    def mostrar_erros_plugins(self, erros: list[ErroPlugin]) -> None:
        if self.limpar_tela:
            self.console.clear()
        tabela = Table(title="Plugins com erro", show_lines=True)
        tabela.add_column("Pasta", style="bold")
        tabela.add_column("Problema")
        for erro in erros:
            tabela.add_row(erro.pasta, erro.mensagem)
        self.console.print(tabela)
        for erro in erros:
            if erro.detalhes:
                self.console.rule(f"[dim]{erro.pasta}[/]")
                self.console.print(erro.detalhes, style="dim", markup=False, highlight=False)

    def mostrar_diagnostico(self, itens: list[tuple[str, str]]) -> None:
        if self.limpar_tela:
            self.console.clear()
        tabela = Table(title="Diagnóstico do FabricaCLI", show_header=False, show_lines=False)
        tabela.add_column(style="bold cyan", no_wrap=True)
        tabela.add_column(overflow="fold")
        for rotulo, valor in itens:
            tabela.add_row(rotulo, Text(valor))
        self.console.print(tabela)

    def pausar(self) -> None:
        self._ler("[dim]Pressione Enter para continuar...[/]")
