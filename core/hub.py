"""
Hub: orquestra o FabricaCLI.

Responsabilidades:

- primeira execução: pergunta onde fica a pasta ``dados/`` e salva no
  ``config.local.json`` (escopo MAQUINA, ver ADR-0002);
- carrega os plugins e verifica se há atualização disponível;
- conduz os menus: principal, de cada plugin (com sub-menu de opções),
  manual, erros de plugins, "Atualizar Sistema" e Diagnóstico;
- apresenta a **versão** do FabricaCLI (ADR-0004). Commit, branch e remoto
  ficam no Diagnóstico e no log de atualizações (logs/atualizacoes.log).

O Hub não desenha nada diretamente: toda entrada e saída passa por uma
``Interface``. A implementação de produção é ``InterfaceRich``; os testes usam
uma interface simulada. A troca futura para Textual (especificação v2, seção 5)
fica restrita à camada de interface.
"""

import os
import platform
import shutil
import sys
import traceback
from pathlib import Path

from core.base_plugin import BasePlugin, FalhaConhecida
from core.config import ConfigManagerGlobal, ConfigManagerMaquina
from core.config_manager import ConfigError
from core.interface import Interface
from core.plugin_loader import ErroPlugin, PluginLoader, ResultadoCarga
from core.registro import RegistroAtualizacoes
from core.updater import (
    AtualizacaoError,
    ResultadoAtualizacao,
    StatusAtualizacao,
    Updater,
)
from core.utils import caminho_dados, definir_caminho_dados
from core.versao import exibir, ler_versao

ARQUIVO_CONFIG_GLOBAL = "config.json"
ARQUIVO_CONFIG_MAQUINA = "config.local.json"
CHAVE_CAMINHO_DADOS = "dados.caminho"

ARQUIVO_LOG_ATUALIZACOES = Path("logs") / "atualizacoes.log"

OPCAO_ATUALIZAR = "A"
OPCAO_DIAGNOSTICO = "D"
OPCAO_SOBRE = "?"
OPCAO_ERROS = "E"
OPCAO_SAIR = "S"
OPCAO_MANUAL = "M"
OPCAO_VOLTAR = "V"


class Hub:

    def __init__(self, raiz: Path, ui: Interface, updater: Updater | None = None) -> None:
        self.raiz = Path(raiz).resolve()
        self.ui = ui
        self.config = ConfigManagerGlobal(self.raiz / ARQUIVO_CONFIG_GLOBAL)
        self.config_maquina = ConfigManagerMaquina(self.raiz / ARQUIVO_CONFIG_MAQUINA)
        self.loader = PluginLoader(self.raiz / "plugins")
        self.updater = updater
        self.carga = ResultadoCarga()
        self.status = StatusAtualizacao(online=False)
        self.info = None
        self.registro = RegistroAtualizacoes(self.raiz / ARQUIVO_LOG_ATUALIZACOES)

    # --- ciclo de vida ------------------------------------------------------------

    def executar(self) -> int:
        """Ponto de entrada. Retorna o código de saída do processo."""
        self.ui.mostrar_abertura(ler_versao(self.raiz))
        try:
            self.inicializar()
        except ConfigError as erro:
            self.ui.mensagem(f"Configuração inválida: {erro}", "erro")
            return 1
        except KeyboardInterrupt:
            return 0

        try:
            while self.menu_principal():
                pass
        except KeyboardInterrupt:
            pass
        self.ui.mensagem("Até logo!")
        return 0

    def inicializar(self) -> None:
        self.config.carregar()
        self.config_maquina.carregar()
        self._configurar_pasta_dados()

        if self.updater is None:
            self.updater = Updater(
                self.raiz,
                remoto=self._config_atualizacao("remoto", "origin"),
                branch=self._config_atualizacao("branch", "main"),
            )

        self.carga = self.loader.carregar()
        with self.ui.aguardando("Verificando atualizações…"):
            self.status = self.updater.verificar()
        self.info = self.updater.descrever()

    def _config_atualizacao(self, chave: str, padrao: str) -> str:
        """config.local.json (por máquina) tem prioridade sobre o config.json versionado.

        Assim uma máquina de teste aponta para outra branch sem alterar um arquivo
        versionado, que seria revertido pelo 'reset --hard' da própria atualização.
        """
        nome = f"atualizacao.{chave}"
        return self.config_maquina.obter(nome) or self.config.obter(nome, padrao)

    # --- primeira execução ------------------------------------------------------------

    def _configurar_pasta_dados(self) -> None:
        salvo = self.config_maquina.obter(CHAVE_CAMINHO_DADOS)
        if salvo:
            caminho = self._caminho_salvo(salvo)
            if self._preparar_pasta(caminho, avisar=True):
                definir_caminho_dados(caminho)
                return

        padrao = self.raiz.parent / "dados"
        while True:
            resposta = self.ui.perguntar_caminho_dados(padrao).strip().strip('"')
            escolhido = self._resolver_caminho(resposta, padrao)
            if self._preparar_pasta(escolhido, avisar=True):
                break

        self.config_maquina.definir(CHAVE_CAMINHO_DADOS, self._caminho_para_salvar(escolhido))
        definir_caminho_dados(escolhido)
        self.ui.mensagem(f"Pasta de dados: {escolhido}", "sucesso")

    def _caminho_salvo(self, salvo: str) -> Path:
        """Caminho relativo no config.local.json é relativo à instalação (não à pasta atual)."""
        caminho = Path(salvo).expanduser()
        return (caminho if caminho.is_absolute() else self.raiz / caminho).resolve()

    def _caminho_para_salvar(self, caminho: Path) -> str:
        """
        Pasta de dados ao lado da instalação (ex.: no mesmo pendrive) é salva como caminho
        relativo ('../dados'): o pendrive pode ser montado em /mnt numa máquina e em
        /media/... em outra, e o caminho continua valendo. Fora disso, caminho absoluto.
        """
        try:
            caminho.relative_to(self.raiz.parent)
        except ValueError:
            return str(caminho)
        return Path(os.path.relpath(caminho, self.raiz)).as_posix()

    def _resolver_caminho(self, resposta: str, padrao: Path) -> Path:
        if not resposta:
            return padrao.resolve()
        caminho = Path(resposta).expanduser()
        return (caminho if caminho.is_absolute() else self.raiz / caminho).resolve()

    def _preparar_pasta(self, caminho: Path, avisar: bool) -> bool:
        try:
            caminho.mkdir(parents=True, exist_ok=True)
            return True
        except OSError as erro:
            if avisar:
                self.ui.mensagem(f"Não foi possível usar a pasta '{caminho}': {erro}", "erro")
            return False

    # --- menu principal -----------------------------------------------------------------

    def menu_principal(self) -> bool:
        """Mostra o menu principal e trata a escolha. Retorna False para sair."""
        plugins = self.carga.plugins
        opcoes = [(str(i), f"{p.nome} — {p.descricao}") for i, p in enumerate(plugins, 1)]

        rotulo_atualizar = "Atualizar Sistema"
        if self.status.disponivel:
            rotulo_atualizar += f"  🔔 {self._novidade()}"
        opcoes.append((OPCAO_ATUALIZAR, rotulo_atualizar))
        if self.carga.erros:
            opcoes.append((OPCAO_ERROS, f"Plugins com erro ({len(self.carga.erros)})"))
        opcoes.append((OPCAO_DIAGNOSTICO, "Diagnóstico"))
        opcoes.append((OPCAO_SOBRE, "Sobre o FabricaCLI"))
        opcoes.append((OPCAO_SAIR, "Sair"))

        escolha = self.ui.escolher(f"FabricaCLI {exibir(self.versao)}", opcoes,
                                   self._cabecalho_principal(),
                                   com_identidade=True, versao=self.versao)

        if escolha == OPCAO_SAIR:
            return False
        if escolha == OPCAO_ATUALIZAR:
            return self.atualizar_sistema()
        if escolha == OPCAO_ERROS:
            self.ui.mostrar_erros_plugins(self.carga.erros)
            self.ui.pausar()
            return True
        if escolha == OPCAO_SOBRE:
            self.ui.mostrar_sobre(self.versao)
            self.ui.pausar()
            return True
        if escolha == OPCAO_DIAGNOSTICO:
            self.ui.mostrar_diagnostico(self.diagnostico())
            self.ui.pausar()
            return True

        self.menu_plugin(plugins[int(escolha) - 1])
        return True

    @property
    def versao(self) -> str | None:
        """Versão oficial da instalação (ADR-0004)."""
        return self.info.versao if self.info else ler_versao(self.raiz)

    def _novidade(self) -> str:
        """Texto da atualização disponível: 'v0.01 → v0.02' ou 'nova revisão de v0.01'."""
        local, remota = self.status.versao_local, self.status.versao_remota
        if remota and remota != local:
            return f"{exibir(local)} → {remota} disponível"
        return f"nova revisão de {exibir(local)} disponível"

    def _cabecalho_principal(self) -> list[str]:
        linhas = []
        if self.status.disponivel:
            linhas.append(f"🔔 Atualização disponível: {self._novidade().removesuffix(' disponível')}"
                          " — use [A] Atualizar Sistema")
        elif self.status.erro:
            linhas.append("⚠️ Não foi possível verificar atualizações — detalhes em [D] Diagnóstico")
        elif not self.status.online:
            linhas.append("Modo offline — verificação de atualização ignorada")
        if not self.carga.plugins:
            linhas.append("Nenhum plugin disponível. Adicione plugins em plugins/.")
        if self.carga.incompativeis:
            linhas.append(f"{len(self.carga.incompativeis)} plugin(s) oculto(s): incompatível(is) com este sistema")
        return linhas

    # --- menu do plugin ---------------------------------------------------------------------

    def menu_plugin(self, plugin: BasePlugin) -> None:
        while True:
            if plugin.opcoes_execucao:
                opcoes = [(str(i), o) for i, o in enumerate(plugin.opcoes_execucao, 1)]
            else:
                opcoes = [("1", "Executar")]
            if plugin.obter_caminho_readme().is_file():
                opcoes.append((OPCAO_MANUAL, "Ver manual"))
            opcoes.append((OPCAO_VOLTAR, "Voltar"))

            cabecalho = [plugin.descricao, f"Versão {plugin.versao}"]
            if plugin.pasta_entrada.is_dir():
                cabecalho += [f"Entrada: {plugin.pasta_entrada}", f"Saída:   {plugin.pasta_saida}"]

            escolha = self.ui.escolher(plugin.nome, opcoes, cabecalho)

            if escolha == OPCAO_VOLTAR:
                return
            if escolha == OPCAO_MANUAL:
                self.ui.mostrar_markdown(plugin.obter_caminho_readme().read_text(encoding="utf-8"))
                self.ui.pausar()
                continue

            opcao = plugin.opcoes_execucao[int(escolha) - 1] if plugin.opcoes_execucao else None
            self.executar_plugin(plugin, opcao)

    def executar_plugin(self, plugin: BasePlugin, opcao: str | None = None) -> bool:
        """Executa um plugin isolando qualquer falha. Retorna True se concluiu sem erro."""
        try:
            plugin.definir_interface(self.ui)  # ADR-0005: o plugin conversa pela mesma interface
            plugin.preparar_pastas()
            # A saída do plugin fica numa caixa; "concluído" e "Pressione Enter" ficam fora.
            with self.ui.saida_plugin(plugin.nome):
                plugin.executar(opcao)
        except KeyboardInterrupt:
            self.ui.mensagem("Execução interrompida pelo usuário.", "aviso")
            self.ui.pausar()
            return False
        except FalhaConhecida as erro:  # prevista pelo plugin: mensagem clara, sem traceback
            self.ui.mensagem(f"{plugin.nome}: {erro}", "erro")
            self.ui.pausar()
            return False
        except (Exception, SystemExit) as erro:  # noqa: BLE001 — falha do plugin não derruba o Hub
            self.ui.mensagem(
                f"O plugin '{plugin.nome}' falhou: {type(erro).__name__}: {erro}\n\n"
                + traceback.format_exc(),
                "erro",
            )
            self.ui.pausar()
            return False

        self.ui.mensagem(f"'{plugin.nome}' concluído.", "sucesso")
        self.ui.pausar()
        return True

    # --- atualização -------------------------------------------------------------------------------

    def atualizar_sistema(self) -> bool:
        """Fluxo "Atualizar Sistema". Retorna False se o usuário optar por sair para reiniciar."""
        if not self.ui.confirmar(
            "O FabricaCLI será sincronizado com o repositório. Alterações locais em "
            "arquivos versionados serão descartadas (seus dados e o config.local.json "
            "são preservados). Continuar?"
        ):
            return True

        try:
            resultado = self.updater.atualizar()
        except AtualizacaoError as erro:
            parcial = getattr(erro, "parcial", False)
            self.registro.registrar("falha_atualizacao", versao=self.versao,
                                    ref=self.updater.ref_remota, erro=str(erro), parcial=parcial)
            if parcial:
                self.ui.mensagem(
                    "A atualização foi interrompida durante a aplicação, e alguns arquivos podem ter "
                    "mudado. Use [A] Atualizar Sistema de novo; se a falha continuar, veja o "
                    f"[D] Diagnóstico.\n{erro}", "erro")
            else:
                self.ui.mensagem(f"A atualização falhou. Nada foi alterado.\n{erro}", "erro")
            self.ui.pausar()
            return True

        if resultado.houve_mudanca:  # "já estava atualizado" não entra no histórico
            self._registrar_atualizacao(resultado)
        self.ui.mostrar_resultado_atualizacao(resultado)
        self.status = StatusAtualizacao(
            online=True, commit_local=resultado.commit_depois, commit_remoto=resultado.commit_depois,
            versao_local=resultado.versao_depois, versao_remota=resultado.versao_depois,
        )
        if resultado.houve_mudanca:
            self.carga = self.loader.recarregar()
        self.info = self.updater.descrever()

        if resultado.requer_reinicio:
            self.ui.mensagem(
                "Esta atualização alterou o núcleo do FabricaCLI. "
                "Reinicie o programa para aplicar todas as mudanças.",
                "aviso",
            )
            if self.ui.confirmar("Sair agora para reiniciar?"):
                return False

        self.ui.pausar()
        return True

    def _registrar_atualizacao(self, resultado: ResultadoAtualizacao) -> None:
        self.registro.registrar(
            "atualizacao",
            versao_antes=resultado.versao_antes, versao_depois=resultado.versao_depois,
            commit_antes=resultado.commit_antes, commit_depois=resultado.commit_depois,
            ref=self.updater.ref_remota, commits=resultado.commits,
            plugins_novos=resultado.plugins_novos, plugins_removidos=resultado.plugins_removidos,
            dependencias=resultado.dependencias, pip_ok=resultado.pip_ok,
        )

    # --- diagnóstico ---------------------------------------------------------------------------------

    def diagnostico(self) -> list[tuple[str, str]]:
        """Informações técnicas para suporte (ADR-0004): fora do cabeçalho habitual."""
        info = self.info
        try:
            dados = str(caminho_dados())
        except Exception:  # noqa: BLE001
            dados = "(não definida)"

        if self.status.disponivel:
            verificacao = f"atualização disponível ({self._novidade().removesuffix(' disponível')})"
        elif self.status.erro:
            verificacao = f"erro: {self.status.erro}"
        else:
            verificacao = "em dia" if self.status.online else "offline (não verificado)"

        itens = [
            ("Versão", exibir(self.versao)),
            ("Commit", (info.commit if info and info.commit else "(sem repositório Git)")),
            ("Branch local", (info.branch_local if info and info.branch_local else "—")),
            ("Atualiza de", (info.ref_remota if info else "—")),
            ("Repositório", (info.url_remoto if info and info.url_remoto else "—")),
            ("Verificação", verificacao),
            ("Instalação", str(self.raiz)),
            ("Pasta de dados", dados),
            ("Python", f"{platform.python_version()} — {sys.executable}"),
            ("Git", getattr(self.updater, "executavel_git", None) or shutil.which("git") or "não encontrado"),
            ("Sistema", f"{platform.system()} {platform.release()} ({platform.machine()})"),
            ("Plugins", f"{len(self.carga.plugins)} carregado(s), {len(self.carga.erros)} com erro, "
                        f"{len(self.carga.incompativeis)} oculto(s)"),
            ("Log", str(self.registro.arquivo)),
        ]
        for entrada in self.registro.ultimas(5):
            if entrada.get("evento") == "atualizacao":
                texto = (f"{exibir(entrada.get('versao_antes'))} → {exibir(entrada.get('versao_depois'))} "
                         f"({str(entrada.get('commit_antes', ''))[:7]} → {str(entrada.get('commit_depois', ''))[:7]})")
            else:
                texto = f"falha: {entrada.get('erro', '')}"
            itens.append((f"Atualização {entrada.get('data', '')}", texto))
        return itens
