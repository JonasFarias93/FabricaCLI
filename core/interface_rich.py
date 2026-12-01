"""
Interface de terminal com Rich (menu de texto).

Implementa o protocolo ``core.interface.Interface``. Fica isolada do Hub para que a
migração futura para Textual troque apenas esta camada. Também exibe os
README.md dos plugins (papel do antigo ``markdown_viewer``).
"""

import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from rich.align import Align
from rich.console import Console, Group, RenderableType
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from core import identidade
from core.plugin_loader import ErroPlugin
from core.updater import ResultadoAtualizacao
from core.versao import exibir

COR_MENU = "cyan"
COR_IDENTIDADE = "bright_cyan"
COR_SAIDA_PLUGIN = "green"

ESTILOS = {
    "info": ("cyan", "ℹ"),
    "sucesso": ("green", "✔"),
    "aviso": ("yellow", "⚠"),
    "erro": ("red", "✖"),
}


def descartar_digitacao_antecipada() -> None:
    """Descarta o que foi digitado e ainda não lido do terminal. Sem terminal, não faz nada."""
    try:
        if not sys.stdin.isatty():
            return
        if sys.platform == "win32":
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        else:
            import termios
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
    except Exception:  # noqa: BLE001 — melhor esforço: nunca impede a pergunta
        pass


class InterfaceRich:

    def __init__(self, console: Console | None = None, limpar_tela: bool = True) -> None:
        self.console = console or Console()
        self.limpar_tela = limpar_tela
        # Caixa de saída do plugin em andamento (título e conteúdo acumulado), ou None.
        self._saida_titulo: str | None = None
        self._saida_itens: list[RenderableType] = []

    # --- identidade visual -------------------------------------------------------------

    def _logo(self) -> RenderableType:
        # Moldura (2) + espaçamento interno (2): o logo só cabe com folga de 4 colunas.
        if self.console.width >= identidade.LARGURA_LOGO + 4:
            return Align.center(Text(identidade.LOGO, style=f"bold {COR_IDENTIDADE}", no_wrap=True))
        return Align.center(Text("F A B R I C A   C L I", style=f"bold {COR_IDENTIDADE}"))

    @staticmethod
    def _linha_versao(versao: str | None) -> str:
        return f"{identidade.DESCRICAO} | Versão {versao}" if versao else identidade.DESCRICAO

    @staticmethod
    def _centro(texto: str, estilo: str = "white") -> RenderableType:
        return Align.center(Text(texto, style=estilo))

    def _painel_identidade(self, conteudo: list[RenderableType], padding=(0, 1)) -> Panel:
        return Panel(Group(*conteudo), title=f"[bold {COR_IDENTIDADE}]FABRICACLI[/]",
                     border_style=COR_IDENTIDADE, padding=padding)

    def _painel_abertura(self, versao: str | None) -> Panel:
        return self._painel_identidade([
            self._logo(),
            Text(""),
            self._centro(identidade.NOME_COMPLETO, "bold white"),
            self._centro(self._linha_versao(versao), "dim"),
            Text(""),
            self._centro(identidade.ORGANIZACAO_CURTA, "bold white"),
            self._centro(identidade.ASSINATURA, "bold green"),
        ])

    def _painel_identidade_compacta(self, versao: str | None) -> Panel:
        return self._painel_identidade([
            Align.center(Text("F A B R I C A   C L I", style=f"bold {COR_IDENTIDADE}")),
            self._centro(identidade.NOME_COMPLETO + (f" | {versao}" if versao else ""), "dim"),
        ])

    def _altura(self, renderizavel: RenderableType) -> int:
        return len(self.console.render_lines(renderizavel, self.console.options, pad=False))

    def _identidade_que_cabe(self, versao: str | None, altura_menu: int) -> Panel | None:
        """Logo completo se couber com o menu; senão a faixa compacta; senão nada."""
        disponivel = self.console.height - 1  # linha do "Escolha:"
        for painel in (self._painel_abertura(versao), self._painel_identidade_compacta(versao)):
            if self._altura(painel) + altura_menu <= disponivel:
                return painel
        return None

    def mostrar_abertura(self, versao: str | None) -> None:
        if self.limpar_tela:
            self.console.clear()
        self.console.print(self._painel_abertura(versao))

    def _blocos_sobre(self, versao: str | None) -> list[RenderableType]:
        """Blocos da tela "Sobre"; a paginação nunca corta um bloco no meio."""
        def secao(titulo: str, paragrafos: tuple[str, ...]) -> RenderableType:
            partes: list[RenderableType] = [Text(titulo, style=f"bold {COR_IDENTIDADE}")]
            for paragrafo in paragrafos:
                partes += [Text(paragrafo), Text("")]
            return Group(*partes)

        desenvolvimento = Group(
            Text("Desenvolvimento", style=f"bold {COR_IDENTIDADE}"),
            Text.assemble(("Desenvolvedor: ", "bold"), identidade.DESENVOLVEDOR),
            Text.assemble(("GitHub:   ", "bold"), (identidade.GITHUB[0], f"link {identidade.GITHUB[1]}")),
            Text.assemble(("LinkedIn: ", "bold"), (identidade.LINKEDIN[0], f"link {identidade.LINKEDIN[1]}")),
            Text(""),
        )
        cabecalho = Group(
            self._logo(),
            Text(""),
            self._centro(identidade.NOME_COMPLETO, "bold white"),
            self._centro(identidade.SUBTITULO, "italic"),
            self._centro(self._linha_versao(versao), "dim"),
            Text(""),
        )
        encerramento = Group(
            self._centro(identidade.ASSINATURA, "bold green"),
            *[self._centro(linha, f"bold {COR_IDENTIDADE}") for linha in identidade.LEMA],
            Text(""),
            self._centro(identidade.MENSAGEM_FINAL, "italic dim"),
        )
        return [cabecalho, *(secao(t, p) for t, p in identidade.SOBRE), desenvolvimento, encerramento]

    def _paginar(self, blocos: list[RenderableType], altura_maxima: int) -> list[list[RenderableType]]:
        largura = max(20, self.console.width - 4)  # moldura + espaçamento interno
        opcoes = self.console.options.update(width=largura)
        paginas: list[list[RenderableType]] = [[]]
        usado = 0
        for bloco in blocos:
            altura = len(self.console.render_lines(bloco, opcoes, pad=False))
            if paginas[-1] and usado + altura > altura_maxima:
                paginas.append([])
                usado = 0
            paginas[-1].append(bloco)
            usado += altura
        return paginas

    def mostrar_sobre(self, versao: str | None) -> None:
        # Moldura (2 linhas) + linha do "Pressione Enter" + folga.
        paginas = self._paginar(self._blocos_sobre(versao), max(10, self.console.height - 4))
        for numero, pagina in enumerate(paginas, 1):
            if self.limpar_tela:
                self.console.clear()
            titulo = "Sobre o FabricaCLI"
            if len(paginas) > 1:
                titulo += f" — página {numero} de {len(paginas)}"
            self.console.print(Panel(Group(*pagina), title=f"[bold {COR_IDENTIDADE}]{titulo}[/]",
                                     border_style=COR_IDENTIDADE, padding=(0, 1)))
            if numero < len(paginas):
                self._ler("[dim]Pressione Enter para a próxima página...[/]")

    @contextmanager
    def aguardando(self, texto: str) -> Iterator[None]:
        with self.console.status(f"[dim]{texto}[/]", spinner="dots"):
            yield

    # --- caixa de saída do plugin ----------------------------------------------------

    @contextmanager
    def saida_plugin(self, titulo: str) -> Iterator[None]:
        """
        Agrupa numa caixa tudo o que o plugin mostrar (textos, QR, mensagens). A caixa é
        desenhada antes de cada pergunta (escolher, confirmar, pausar) e ao terminar;
        o que o Hub mostra depois ("concluído", "Pressione Enter") fica fora dela.
        """
        self._saida_titulo, self._saida_itens = titulo, []
        try:
            yield
        finally:
            self._descarregar_saida()
            self._saida_titulo = None

    def _na_saida(self, item: RenderableType) -> bool:
        if self._saida_titulo is None:
            return False
        self._saida_itens.append(item)
        return True

    def _descarregar_saida(self) -> None:
        if self._saida_titulo is None or not self._saida_itens:
            return
        self.console.print(Panel(Group(*self._saida_itens), title=f"[bold]{self._saida_titulo}[/]",
                                 border_style=COR_SAIDA_PLUGIN, padding=(0, 1)))
        self._saida_itens = []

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
                 cabecalho: list[str] | None = None, *,
                 com_identidade: bool = False, versao: str | None = None) -> str:
        self._descarregar_saida()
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
        menu = Panel(conteudo, title=f"[bold]{titulo}[/]", border_style=COR_MENU)
        if com_identidade:
            painel = self._identidade_que_cabe(versao, self._altura(menu))
            if painel is not None:
                self.console.print(painel)
        self.console.print(menu)

        validas = {chave.upper(): chave for chave, _ in opcoes}
        while True:
            resposta = self._ler("[bold]Escolha:[/] ").strip().upper()
            if resposta in validas:
                return validas[resposta]
            self.console.print(f"[red]Opção inválida:[/] '{resposta}'.")

    def mensagem(self, texto: str, tipo: str = "info") -> None:
        cor, icone = ESTILOS.get(tipo, ESTILOS["info"])
        if self._na_saida(Text.assemble((f"{icone} ", cor), texto)):
            return
        self.console.print(f"[{cor}]{icone}[/] ", end="")
        self.console.print(texto, markup=False, highlight=False)

    def confirmar(self, pergunta: str) -> bool:
        # Teclas digitadas antes da pergunta aparecer (ex.: um Enter ou um 's' a mais)
        # não podem responder sozinhas uma confirmação. Encontrado na validação da v0.01.
        self._descarregar_saida()
        descartar_digitacao_antecipada()
        while True:
            resposta = self._ler(f"{pergunta} [bold](s/n)[/] ").strip().lower()
            if resposta in ("s", "sim"):
                return True
            if resposta in ("n", "nao", "não"):
                return False
            self.console.print("[yellow]Responda s (sim) ou n (não).[/]")

    def mostrar_texto(self, texto: str, titulo: str | None = None) -> None:
        # Sem quebra de linha: um QR code em ASCII não pode ser reformatado.
        if self._saida_titulo is not None:
            if titulo:
                self._na_saida(Rule(f"[bold]{titulo}[/]", style=COR_SAIDA_PLUGIN))
            self._na_saida(Text(texto, no_wrap=True, overflow="ignore"))
            return
        if titulo:
            self.console.rule(f"[bold]{titulo}[/]")
        self.console.print(Text(texto), no_wrap=True, crop=False, soft_wrap=True)

    def mostrar_markdown(self, texto: str) -> None:
        self._descarregar_saida()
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
        self._descarregar_saida()
        self._ler("[dim]Pressione Enter para continuar...[/]")
