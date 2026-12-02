"""
Sistema de atualização (especificação v2, seção 2).

Princípio: verificação **automática**, aplicação **manual**.

- ``verificar()``: roda a cada abertura do Fabrica. Testa a conexão, faz
  ``git fetch`` (não aplica nada) e compara o commit local com o remoto.
  **Nunca lança exceção**: qualquer problema vira um ``StatusAtualizacao``
  offline ou com ``erro``, e o Hub segue para o menu.

- ``atualizar()``: acionado pelo botão "Atualizar Sistema". O Git sempre
  vence (``reset --hard``). Gera o changelog dos commits, detecta plugins
  novos e removidos e instala as dependências (núcleo + plugins) no ambiente
  único. Falha de Git → ``AtualizacaoError`` (nada é alterado antes do
  reset). Falha de ``pip`` não interrompe: fica registrada no resultado,
  pois a regra é "nunca falhar silenciosamente".

O updater não recarrega os plugins por conta própria: o Hub chama
``PluginLoader.recarregar()`` depois de exibir o resultado.
"""

import os
import re
import socket
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from core.plugin_loader import PluginLoader
from core.utils import comando_python
from core.versao import ARQUIVO_VERSAO, VersaoInvalidaError, ler_versao, validar


class AtualizacaoError(Exception):
    """
    Falha de Git durante a atualização.

    ``parcial=False``: nada foi alterado (falhou antes do reset).
    ``parcial=True``: falhou **durante** o reset; a árvore pode ter mudado em parte.
    """

    def __init__(self, mensagem: str, parcial: bool = False) -> None:
        super().__init__(mensagem)
        self.parcial = parcial


@dataclass(frozen=True)
class StatusAtualizacao:
    online: bool
    disponivel: bool = False
    commit_local: str | None = None
    commit_remoto: str | None = None
    erro: str | None = None
    versao_local: str | None = None
    versao_remota: str | None = None


@dataclass
class ResultadoAtualizacao:
    commit_antes: str
    commit_depois: str
    commits: list[str] = field(default_factory=list)
    plugins_novos: list[str] = field(default_factory=list)
    plugins_removidos: list[str] = field(default_factory=list)
    arquivos_alterados: list[str] = field(default_factory=list)
    dependencias: list[str] = field(default_factory=list)
    pip_ok: bool = True
    pip_saida: str = ""
    pasta_plugins: str = "plugins"
    versao_antes: str | None = None
    versao_depois: str | None = None

    @property
    def mensagens(self) -> list[str]:
        """Mensagens dos commits, sem o hash (para a interface do usuário)."""
        return [c.split(" ", 1)[1] if " " in c else c for c in self.commits]

    @property
    def houve_mudanca(self) -> bool:
        return self.commit_antes != self.commit_depois

    @property
    def requer_reinicio(self) -> bool:
        """True se mudou código do núcleo (fora de plugins/), que só é aplicado ao reiniciar."""
        return any(
            a.endswith(".py") and not a.startswith(f"{self.pasta_plugins}/")
            for a in self.arquivos_alterados
        )


@dataclass(frozen=True)
class InfoInstalacao:
    """Identifica a instalação em execução (útil para validar cópias independentes)."""
    raiz: Path
    ref_remota: str
    branch_local: str | None = None
    commit: str | None = None
    versao: str | None = None
    url_remoto: str | None = None

    def resumo(self) -> str:
        if self.commit is None:
            return f"Instalação: {self.raiz} · sem repositório Git"
        return (f"Instalação: {self.raiz} · commit {self.commit[:7]} "
                f"({self.branch_local}) · atualiza de {self.ref_remota}")


# (comando pip completo) -> (sucesso, saída combinada)
ExecutorPip = Callable[[list[str]], tuple[bool, str]]
# (url do remoto, timeout em segundos) -> conectado?
ChecadorConexao = Callable[[str, float], bool]


NOME_EXECUTAVEL_GIT = "git.exe" if os.name == "nt" else "git"


def localizar_git(raiz: Path) -> str:
    """Git embutido da instalação (MinGit em git/cmd/git.exe) ou, na falta dele, o do PATH."""
    embutido = Path(raiz) / "git" / "cmd" / NOME_EXECUTAVEL_GIT
    return str(embutido) if embutido.is_file() else "git"


def executar_pip_padrao(comando: list[str]) -> tuple[bool, str]:
    proc = subprocess.run(comando, capture_output=True, text=True)
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def checar_conexao_padrao(url_remoto: str, timeout: float) -> bool:
    """Abre um socket TCP até o host do remoto. Remoto em caminho local = sempre online."""
    host, porta = _host_e_porta(url_remoto)
    if host is None:
        return True
    try:
        with socket.create_connection((host, porta), timeout=timeout):
            return True
    except OSError:
        return False


def _host_e_porta(url: str) -> tuple[str | None, int]:
    # sintaxe scp do SSH: git@github.com:usuario/repo.git
    scp = re.match(r"^(?:[^@/]+@)?([^:/]+):(?!//)", url)
    if scp and not re.match(r"^[A-Za-z]:[\\/]", url):  # não confundir com C:\caminho
        return scp.group(1), 22

    partes = urlparse(url)
    if partes.scheme in ("http", "https", "ssh", "git") and partes.hostname:
        padrao = {"http": 80, "https": 443, "ssh": 22, "git": 9418}[partes.scheme]
        return partes.hostname, partes.port or padrao
    return None, 0  # file:// ou caminho local


class Updater:

    def __init__(
        self,
        raiz_repo: Path,
        remoto: str = "origin",
        branch: str = "main",
        pasta_plugins: str = "plugins",
        timeout_conexao: float = 2.0,
        timeout_git: float = 60.0,
        timeout_verificacao: float = 10.0,
        executavel_git: str | None = None,
        executar_pip: ExecutorPip = executar_pip_padrao,
        checar_conexao: ChecadorConexao = checar_conexao_padrao,
    ) -> None:
        self.raiz_repo = Path(raiz_repo)
        self.remoto = remoto
        self.branch = branch
        self.pasta_plugins = self.raiz_repo / pasta_plugins
        self.timeout_conexao = timeout_conexao
        self.timeout_git = timeout_git
        self.timeout_verificacao = timeout_verificacao
        self.executavel_git = executavel_git or localizar_git(self.raiz_repo)
        self._executar_pip = executar_pip
        self._checar_conexao = checar_conexao

    @property
    def ref_remota(self) -> str:
        return f"{self.remoto}/{self.branch}"

    def descrever(self) -> InfoInstalacao:
        """Pasta, branch local e commit desta instalação. Nunca lança exceção."""
        versao = ler_versao(self.raiz_repo)
        try:
            url = self._git("remote", "get-url", self.remoto)
        except AtualizacaoError:
            url = None
        try:
            return InfoInstalacao(
                raiz=self.raiz_repo.resolve(),
                ref_remota=self.ref_remota,
                branch_local=self._git("rev-parse", "--abbrev-ref", "HEAD"),
                commit=self._git("rev-parse", "HEAD"),
                versao=versao,
                url_remoto=url,
            )
        except AtualizacaoError:
            return InfoInstalacao(raiz=self.raiz_repo.resolve(), ref_remota=self.ref_remota,
                                  versao=versao, url_remoto=url)

    # --- verificação automática -------------------------------------------------

    def verificar(self) -> StatusAtualizacao:
        try:
            url = self._git("remote", "get-url", self.remoto)
        except AtualizacaoError as erro:
            return StatusAtualizacao(online=False, erro=str(erro))

        try:
            self._exigir_branch_compativel()
        except AtualizacaoError as erro:
            return StatusAtualizacao(online=True, erro=str(erro), versao_local=ler_versao(self.raiz_repo))

        if not self._checar_conexao(url, self.timeout_conexao):
            return StatusAtualizacao(online=False)

        try:
            # Verificação da abertura: limite curto e nunca pede login (nem por janela),
            # para o programa abrir rápido mesmo com rede instável ou sem credencial.
            self._git("fetch", "--quiet", self.remoto, self.branch,
                      timeout=self.timeout_verificacao, interativo=False)
            local = self._git("rev-parse", "HEAD")
            remoto = self._git("rev-parse", self.ref_remota)
        except AtualizacaoError as erro:
            return StatusAtualizacao(online=True, erro=str(erro))

        return StatusAtualizacao(
            online=True,
            disponivel=local != remoto,
            commit_local=local,
            commit_remoto=remoto,
            versao_local=ler_versao(self.raiz_repo),
            versao_remota=self._versao_na_ref(self.ref_remota),
        )

    # --- aplicação manual ----------------------------------------------------------

    def atualizar(self) -> ResultadoAtualizacao:
        self._exigir_branch_compativel()  # antes de qualquer fetch ou reset
        commit_antes = self._git("rev-parse", "HEAD")
        versao_antes = ler_versao(self.raiz_repo)
        plugins_antes = self._plugins_no_disco()

        self._git("fetch", "--quiet", self.remoto, self.branch)
        try:
            self._git("reset", "--hard", "--quiet", self.ref_remota)  # Git sempre vence
        except AtualizacaoError as erro:
            raise AtualizacaoError(str(erro), parcial=True) from erro

        commit_depois = self._git("rev-parse", "HEAD")
        plugins_depois = self._plugins_no_disco()

        resultado = ResultadoAtualizacao(
            commit_antes=commit_antes,
            commit_depois=commit_depois,
            commits=self._commits_entre(commit_antes, commit_depois),
            plugins_novos=sorted(plugins_depois - plugins_antes),
            plugins_removidos=sorted(plugins_antes - plugins_depois),
            arquivos_alterados=self._arquivos_entre(commit_antes, commit_depois),
            pasta_plugins=self.pasta_plugins.relative_to(self.raiz_repo).as_posix(),
            dependencias=self.coletar_dependencias(),
            versao_antes=versao_antes,
            versao_depois=ler_versao(self.raiz_repo),
        )

        if resultado.dependencias:
            comando = [*comando_python(), "-m", "pip", "install", *resultado.dependencias]
            resultado.pip_ok, resultado.pip_saida = self._executar_pip(comando)

        return resultado

    def coletar_dependencias(self) -> list[str]:
        """Junta requirements.txt da raiz e de cada plugin, sem duplicatas, na ordem encontrada."""
        arquivos = [self.raiz_repo / "requirements.txt"]
        arquivos += [p / "requirements.txt" for p in PluginLoader(self.pasta_plugins).descobrir()]

        dependencias: list[str] = []
        for arquivo in arquivos:
            if not arquivo.is_file():
                continue
            for linha in arquivo.read_text(encoding="utf-8").splitlines():
                linha = linha.split(" #", 1)[0].strip()
                if linha and not linha.startswith(("#", "-")) and linha not in dependencias:
                    dependencias.append(linha)
        return dependencias

    # --- internos ----------------------------------------------------------------------

    def _exigir_branch_compativel(self) -> None:
        """
        Bloqueia a atualização quando a branch local é diferente da configurada.

        Sem isso, um 'reset --hard origin/main' numa cópia que está na 'dev' (por
        exemplo, o clone de desenvolvimento) substituiria a branch 'dev' local pelo
        conteúdo da 'main'. Encontrado na validação de 30/11/2026.
        """
        local = self._git("rev-parse", "--abbrev-ref", "HEAD")
        if local != self.branch:
            raise AtualizacaoError(
                f"Esta cópia está na branch '{local}', mas está configurada para atualizar de "
                f"'{self.ref_remota}'. A atualização foi bloqueada para não substituir a branch "
                f"'{local}' pelo conteúdo de '{self.ref_remota}'. Para atualizar desta cópia, "
                f"defina \"atualizacao\": {{\"branch\": \"{local}\"}} no config.local.json."
            )

    def _versao_na_ref(self, ref: str) -> str | None:
        """Versão registrada no VERSION de um commit/ref (sem alterar a árvore local)."""
        try:
            return validar(self._git("show", f"{ref}:{ARQUIVO_VERSAO}"))
        except (AtualizacaoError, VersaoInvalidaError):
            return None

    def _plugins_no_disco(self) -> set[str]:
        return {p.name for p in PluginLoader(self.pasta_plugins).descobrir()}

    def _commits_entre(self, antes: str, depois: str) -> list[str]:
        if antes == depois:
            return []
        saida = self._git("log", "--oneline", "--no-decorate", f"{antes}..{depois}")
        return saida.splitlines()

    def _arquivos_entre(self, antes: str, depois: str) -> list[str]:
        if antes == depois:
            return []
        saida = self._git("diff", "--name-only", antes, depois)
        return saida.splitlines()

    def _git(self, *args: str, timeout: float | None = None, interativo: bool = True) -> str:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
        if not interativo:
            env["GCM_INTERACTIVE"] = "never"  # Git Credential Manager sem janela de login
        try:
            # safe.directory: no pendrive (FAT/exFAT) rodando com sudo, o dono dos arquivos
            # difere do usuário e o Git recusaria o repositório ("dubious ownership").
            proc = subprocess.run(
                [self.executavel_git, "-c", f"safe.directory={self.raiz_repo.resolve().as_posix()}",
                 "-C", str(self.raiz_repo), *args],
                capture_output=True, text=True, timeout=timeout or self.timeout_git, env=env,
            )
        except FileNotFoundError as erro:
            raise AtualizacaoError("Git não encontrado no sistema.") from erro
        except subprocess.TimeoutExpired as erro:
            raise AtualizacaoError(f"Tempo esgotado em 'git {args[0]}'.") from erro

        if proc.returncode != 0:
            detalhe = (proc.stderr or proc.stdout).strip()
            raise AtualizacaoError(f"'git {' '.join(args)}' falhou: {detalhe}")
        return proc.stdout.strip()
