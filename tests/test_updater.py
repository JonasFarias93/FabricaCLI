"""
Testes do Updater com repositórios Git reais e temporários (sem rede).

Cenário montado pela fixture ``repos``:

    remoto.git   ← repositório bare (faz o papel do GitHub)
    instalacao/  ← clone usado pela máquina da sala de configuração
    dev/         ← clone do mantenedor, que publica as novidades

O pip é sempre simulado: nenhum pacote é instalado de verdade.
"""

import subprocess
import textwrap
from dataclasses import dataclass
from pathlib import Path

import pytest

from core.updater import (
    AtualizacaoError,
    InfoInstalacao,
    Updater,
    _host_e_porta,
    localizar_git,
    checar_conexao_padrao,
)

PLUGIN = textwrap.dedent("""
    from core.base_plugin import BasePlugin

    class Plugin(BasePlugin):
        nome = "{nome}"
        descricao = "x"
        versao = "1"
        def executar(self, opcao=None): ...
""")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@dataclass
class Repos:
    remoto: Path
    instalacao: Path
    dev: Path

    def publicar(self, arquivos: dict[str, str | None], mensagem: str) -> str:
        """Escreve (ou remove, se None) arquivos no clone dev, commita e faz push."""
        for caminho, conteudo in arquivos.items():
            alvo = self.dev / caminho
            if conteudo is None:
                git(self.dev, "rm", "-rq", caminho)
            else:
                alvo.parent.mkdir(parents=True, exist_ok=True)
                alvo.write_text(conteudo, encoding="utf-8")
                git(self.dev, "add", caminho)
        git(self.dev, "commit", "-qm", mensagem)
        git(self.dev, "push", "-q", "origin", "main")
        return git(self.dev, "rev-parse", "HEAD")


@pytest.fixture
def repos(tmp_path: Path, monkeypatch) -> Repos:
    for var, valor in {
        "GIT_AUTHOR_NAME": "Teste", "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "Teste", "GIT_COMMITTER_EMAIL": "t@t",
        "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig_vazio"),
    }.items():
        monkeypatch.setenv(var, valor)

    remoto = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)

    dev = tmp_path / "dev"
    subprocess.run(["git", "clone", "-q", str(remoto), str(dev)], check=True)
    git(dev, "checkout", "-qb", "main")
    r = Repos(remoto, tmp_path / "instalacao", dev)
    r.publicar({"main.py": "# fabrica\n", "plugins/base/main.py": PLUGIN.format(nome="Base")},
               "chore: estrutura inicial")

    subprocess.run(["git", "clone", "-q", str(remoto), str(r.instalacao)], check=True)
    return r


@pytest.fixture
def pip_falso():
    class PipFalso:
        def __init__(self):
            self.chamadas: list[list[str]] = []
            self.resposta = (True, "Successfully installed")

        def __call__(self, comando):
            self.chamadas.append(comando)
            return self.resposta
    return PipFalso()


@pytest.fixture
def updater(repos, pip_falso) -> Updater:
    return Updater(repos.instalacao, executar_pip=pip_falso)


# --- verificar() ------------------------------------------------------------------

class TestVerificar:

    def test_sem_novidades(self, updater):
        status = updater.verificar()

        assert status.online is True
        assert status.disponivel is False
        assert status.erro is None
        assert status.commit_local == status.commit_remoto

    def test_detecta_atualizacao_sem_aplicar(self, repos, updater):
        antes = git(repos.instalacao, "rev-parse", "HEAD")
        novo = repos.publicar({"README.md": "novo"}, "docs: readme")

        status = updater.verificar()

        assert status.disponivel is True
        assert status.commit_remoto == novo
        assert git(repos.instalacao, "rev-parse", "HEAD") == antes  # nada aplicado
        assert not (repos.instalacao / "README.md").exists()

    def test_offline_segue_sem_erro_e_sem_fetch(self, repos):
        repos.publicar({"README.md": "novo"}, "docs: readme")
        updater = Updater(repos.instalacao, checar_conexao=lambda url, t: False)

        status = updater.verificar()

        assert status.online is False
        assert status.disponivel is False
        assert status.erro is None
        # o fetch não aconteceu: a ref remota local continua no commit antigo
        assert git(repos.instalacao, "rev-parse", "origin/main") == git(repos.instalacao, "rev-parse", "HEAD")

    def test_checador_de_conexao_recebe_url_e_timeout(self, repos):
        chamadas = []
        updater = Updater(repos.instalacao, timeout_conexao=2.0,
                          checar_conexao=lambda url, t: chamadas.append((url, t)) or True)

        updater.verificar()

        assert chamadas == [(str(repos.remoto), 2.0)]

    def test_fetch_falhando_vira_erro_sem_excecao(self, repos):
        git(repos.instalacao, "remote", "set-url", "origin", str(repos.remoto.parent / "nao_existe.git"))

        status = Updater(repos.instalacao).verificar()

        assert status.online is True
        assert status.disponivel is False
        assert "fetch" in status.erro

    def test_pasta_que_nao_e_repositorio_vira_erro_sem_excecao(self, tmp_path):
        status = Updater(tmp_path).verificar()

        assert status.online is False
        assert status.erro


# --- atualizar() -------------------------------------------------------------------

class TestAtualizar:

    def test_aplica_e_gera_changelog_em_ordem(self, repos, updater):
        repos.publicar({"a.txt": "1"}, "feat: primeira")
        novo = repos.publicar({"b.txt": "2"}, "fix: segunda")

        resultado = updater.atualizar()

        assert resultado.houve_mudanca
        assert resultado.commit_depois == novo
        assert git(repos.instalacao, "rev-parse", "HEAD") == novo
        assert [c.split(" ", 1)[1] for c in resultado.commits] == ["fix: segunda", "feat: primeira"]

    def test_sem_novidades_nao_muda_nada(self, updater):
        resultado = updater.atualizar()

        assert not resultado.houve_mudanca
        assert resultado.commits == []
        assert resultado.plugins_novos == resultado.plugins_removidos == []

    def test_git_sempre_vence_sobre_alteracoes_locais(self, repos, updater):
        (repos.instalacao / "main.py").write_text("# editado na máquina\n")
        repos.publicar({"README.md": "novo"}, "docs: readme")

        updater.atualizar()

        assert (repos.instalacao / "main.py").read_text() == "# fabrica\n"

    def test_arquivos_ignorados_sobrevivem(self, repos, updater):
        repos.publicar({".gitignore": "config.local.json\n"}, "chore: gitignore")
        updater.atualizar()
        local = repos.instalacao / "config.local.json"
        local.write_text('{"dados": "D:/dados"}')
        repos.publicar({"README.md": "novo"}, "docs: readme")

        updater.atualizar()

        assert local.read_text() == '{"dados": "D:/dados"}'

    def test_detecta_plugins_novos_e_removidos(self, repos, updater):
        repos.publicar({
            "plugins/coletor_mac/main.py": PLUGIN.format(nome="Coletor"),
            "plugins/base/main.py": None,
        }, "feat: troca plugin")

        resultado = updater.atualizar()

        assert resultado.plugins_novos == ["coletor_mac"]
        assert resultado.plugins_removidos == ["base"]

    def test_falha_de_git_lanca_erro_e_nao_altera_nada(self, repos, updater):
        antes = git(repos.instalacao, "rev-parse", "HEAD")
        git(repos.instalacao, "remote", "set-url", "origin", str(repos.remoto.parent / "nao_existe.git"))

        with pytest.raises(AtualizacaoError):
            updater.atualizar()

        assert git(repos.instalacao, "rev-parse", "HEAD") == antes

    def test_branch_configuravel(self, repos, pip_falso):
        git(repos.dev, "checkout", "-qb", "dev")
        (repos.dev / "so_dev.txt").write_text("x")
        git(repos.dev, "add", "so_dev.txt")
        git(repos.dev, "commit", "-qm", "feat: só na dev")
        git(repos.dev, "push", "-q", "origin", "dev")

        git(repos.instalacao, "fetch", "-q", "origin", "dev")
        git(repos.instalacao, "checkout", "-q", "-b", "dev", "origin/dev~1")  # cópia na dev, um commit atrás

        resultado = Updater(repos.instalacao, branch="dev", executar_pip=pip_falso).atualizar()

        assert (repos.instalacao / "so_dev.txt").exists()
        assert [c.split(" ", 1)[1] for c in resultado.commits] == ["feat: só na dev"]


# --- dependências -------------------------------------------------------------------

class TestDependencias:

    def test_junta_nucleo_e_plugins_sem_duplicatas(self, repos, updater, pip_falso):
        repos.publicar({
            "requirements.txt": "rich>=13\n# comentário\n\ntextual>=0.40  # TUI\n",
            "plugins/base/requirements.txt": "PyPDF2>=4.0,<5.0\nrich>=13\n-r outro.txt\n",
        }, "chore: deps")

        resultado = updater.atualizar()

        assert resultado.dependencias == ["rich>=13", "textual>=0.40", "PyPDF2>=4.0,<5.0"]
        comando = pip_falso.chamadas[0]
        assert comando[1:4] == ["-m", "pip", "install"]
        assert comando[4:] == resultado.dependencias
        assert resultado.pip_ok

    def test_pip_passa_pelo_carregador_quando_python_sem_permissao(self, repos, updater, pip_falso,
                                                                    monkeypatch, tmp_path):
        # Pendrive/HD em FAT: o FabricaCLI.sh iniciou o Python pelo ld-linux.
        python = tmp_path / "python3"
        python.write_text("")
        python.chmod(0o644)
        carregador = tmp_path / "ld-linux-x86-64.so.2"
        carregador.write_text("")
        monkeypatch.setattr("sys.executable", str(python))
        monkeypatch.setenv("FABRICA_CARREGADOR", str(carregador))
        repos.publicar({"requirements.txt": "rich>=13\n"}, "deps")

        updater.atualizar()

        assert pip_falso.chamadas[0][:4] == [str(carregador), str(python), "-m", "pip"]

    def test_requirements_de_plugin_ignorado_nao_entra(self, repos, updater):
        repos.publicar({"plugins/_rascunho/requirements.txt": "pacote_x\n",
                        "plugins/_rascunho/main.py": "x = 1\n"}, "wip")

        assert updater.atualizar().dependencias == []

    def test_sem_dependencias_nao_chama_pip(self, repos, updater, pip_falso):
        repos.publicar({"README.md": "x"}, "docs")

        updater.atualizar()

        assert pip_falso.chamadas == []

    def test_falha_do_pip_e_reportada_e_nao_desfaz_atualizacao(self, repos, updater, pip_falso):
        pip_falso.resposta = (False, "ERROR: Cannot install biblioteca_y<2.0")
        novo = repos.publicar({"plugins/base/requirements.txt": "biblioteca_y<2.0\n"}, "deps")

        resultado = updater.atualizar()

        assert resultado.pip_ok is False
        assert "biblioteca_y<2.0" in resultado.pip_saida
        assert git(repos.instalacao, "rev-parse", "HEAD") == novo


# --- teste de conexão ------------------------------------------------------------------

class TestConexao:

    @pytest.mark.parametrize("url, esperado", [
        ("https://github.com/JonasFarias93/FabricaCLI.git", ("github.com", 443)),
        ("http://gitlab.local:8080/repo.git", ("gitlab.local", 8080)),
        ("git@github.com:JonasFarias93/FabricaCLI.git", ("github.com", 22)),
        ("ssh://git@github.com:2222/repo.git", ("github.com", 2222)),
        ("/home/usuario/remoto.git", (None, 0)),
        ("C:\\repos\\remoto.git", (None, 0)),
        ("file:///srv/remoto.git", (None, 0)),
    ])
    def test_extrai_host_e_porta(self, url, esperado):
        assert _host_e_porta(url) == esperado

    def test_remoto_local_e_considerado_online(self, tmp_path):
        assert checar_conexao_padrao(str(tmp_path), 0.1) is True

    def test_host_inacessivel_e_offline(self, monkeypatch):
        def recusar(*args, **kwargs):
            raise OSError("sem rede")
        monkeypatch.setattr("core.updater.socket.create_connection", recusar)

        assert checar_conexao_padrao("https://github.com/x/y.git", 0.1) is False


# --- reinício após mudança no núcleo -----------------------------------------------------

class TestRequerReinicio:

    def test_mudanca_so_em_plugins_e_docs_nao_requer_reinicio(self, repos, updater):
        repos.publicar({"plugins/base/main.py": PLUGIN.format(nome="Base v2"),
                        "README.md": "docs"}, "feat: plugin")

        resultado = updater.atualizar()

        assert sorted(resultado.arquivos_alterados) == ["README.md", "plugins/base/main.py"]
        assert resultado.requer_reinicio is False

    def test_mudanca_no_nucleo_requer_reinicio(self, repos, updater):
        repos.publicar({"core/hub.py": "# novo\n"}, "feat: núcleo")

        assert updater.atualizar().requer_reinicio is True

    def test_sem_mudanca_nao_requer_reinicio(self, updater):
        resultado = updater.atualizar()

        assert resultado.arquivos_alterados == []
        assert resultado.requer_reinicio is False


# --- identificação da instalação -----------------------------------------------------------

class TestDescrever:

    def test_descreve_pasta_branch_e_commit(self, repos, updater):
        info = updater.descrever()

        assert info.raiz == repos.instalacao.resolve()
        assert info.branch_local == "main"
        assert info.commit == git(repos.instalacao, "rev-parse", "HEAD")
        assert info.ref_remota == "origin/main"
        assert f"commit {info.commit[:7]} (main) · atualiza de origin/main" in info.resumo()

    def test_commit_muda_apos_atualizar(self, repos, updater):
        novo = repos.publicar({"x.txt": "1"}, "feat: x")
        updater.atualizar()

        assert updater.descrever().commit == novo

    def test_fora_de_repositorio_nao_lanca(self, tmp_path):
        info = Updater(tmp_path).descrever()

        assert info.commit is None
        assert "sem repositório Git" in info.resumo()
        assert isinstance(info, InfoInstalacao)


# --- tempo limite, credenciais e Git embutido ----------------------------------------------

@pytest.fixture
def espiao_git(monkeypatch):
    """Registra (comando, timeout, env) de cada chamada ao Git, executando-a de verdade."""
    chamadas = []
    original = subprocess.run

    def _run(cmd, *args, **kwargs):
        chamadas.append((cmd, kwargs.get("timeout"), kwargs.get("env") or {}))
        return original(cmd, *args, **kwargs)

    monkeypatch.setattr("core.updater.subprocess.run", _run)
    return chamadas


def _fetches(chamadas):
    return [(t, env) for cmd, t, env in chamadas if "fetch" in cmd]


class TestLimitesECredenciais:

    def test_verificacao_usa_limite_curto_e_nunca_pede_login(self, repos, espiao_git):
        Updater(repos.instalacao, timeout_verificacao=10.0, timeout_git=60.0).verificar()

        [(timeout, env)] = _fetches(espiao_git)
        assert timeout == 10.0
        assert env["GCM_INTERACTIVE"] == "never"
        assert env["GIT_TERMINAL_PROMPT"] == "0"

    def test_atualizacao_manual_usa_limite_longo_e_permite_login(self, repos, espiao_git, pip_falso, monkeypatch):
        monkeypatch.delenv("GCM_INTERACTIVE", raising=False)
        Updater(repos.instalacao, timeout_verificacao=10.0, timeout_git=60.0,
                executar_pip=pip_falso).atualizar()

        [(timeout, env)] = _fetches(espiao_git)
        assert timeout == 60.0
        assert "GCM_INTERACTIVE" not in env

    def test_fetch_lento_na_abertura_vira_erro_sem_travar(self, repos, monkeypatch):
        original = subprocess.run
        def _run(cmd, *args, **kwargs):
            if "fetch" in cmd:
                raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
            return original(cmd, *args, **kwargs)
        monkeypatch.setattr("core.updater.subprocess.run", _run)

        status = Updater(repos.instalacao).verificar()

        assert status.online is True
        assert "Tempo esgotado" in status.erro


class TestGitEmbutido:

    def test_sem_git_embutido_usa_o_do_path(self, tmp_path):
        assert localizar_git(tmp_path) == "git"

    def test_prefere_git_embutido_da_instalacao(self, tmp_path, monkeypatch):
        monkeypatch.setattr("core.updater.NOME_EXECUTAVEL_GIT", "git.exe")
        exe = tmp_path / "git" / "cmd" / "git.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("")

        assert localizar_git(tmp_path) == str(exe)

    def test_updater_chama_o_executavel_escolhido(self, repos, espiao_git):
        import shutil
        Updater(repos.instalacao, executavel_git=shutil.which("git")).descrever()

        assert all(cmd[0] == shutil.which("git") for cmd, _, _ in espiao_git)


# --- versão oficial (ADR-0004) ---------------------------------------------------------------

class TestVersao:

    def test_status_traz_versao_local_e_remota(self, repos, updater):
        repos.publicar({"VERSION": "v0.01\n"}, "release: v0.01")
        updater.atualizar()
        repos.publicar({"VERSION": "v0.02\n", "a.txt": "x"}, "release: v0.02")

        status = updater.verificar()

        assert status.disponivel
        assert (status.versao_local, status.versao_remota) == ("v0.01", "v0.02")

    def test_verificar_le_versao_remota_sem_tocar_na_arvore(self, repos, updater):
        repos.publicar({"VERSION": "v0.02\n"}, "release: v0.02")

        status = updater.verificar()

        assert status.versao_remota == "v0.02"
        assert status.versao_local is None
        assert not (repos.instalacao / "VERSION").exists()

    def test_resultado_traz_versao_antes_e_depois(self, repos, updater):
        repos.publicar({"VERSION": "v0.01\n"}, "release: v0.01")
        updater.atualizar()
        repos.publicar({"VERSION": "v0.02\n"}, "release: v0.02")

        resultado = updater.atualizar()

        assert (resultado.versao_antes, resultado.versao_depois) == ("v0.01", "v0.02")
        assert resultado.mensagens == ["release: v0.02"]

    def test_instalacao_anterior_a_regra_fica_sem_versao(self, repos, updater):
        repos.publicar({"VERSION": "v0.01\n"}, "release: v0.01")

        resultado = updater.atualizar()

        assert (resultado.versao_antes, resultado.versao_depois) == (None, "v0.01")

    def test_descrever_traz_versao_e_url(self, repos, updater):
        repos.publicar({"VERSION": "v0.05\n"}, "release")
        updater.atualizar()

        info = updater.descrever()

        assert info.versao == "v0.05"
        assert info.url_remoto == str(repos.remoto)


# --- proteção: branch local diferente da configurada ---------------------------------------

class TestBranchIncompativel:
    """Clone de desenvolvimento na 'dev' com config apontando para 'main' (caso real de 30/11)."""

    @pytest.fixture
    def copia_na_dev(self, repos):
        git(repos.dev, "checkout", "-qb", "dev")
        (repos.dev / "so_dev.txt").write_text("trabalho da dev")
        git(repos.dev, "add", "so_dev.txt")
        git(repos.dev, "commit", "-qm", "feat: só na dev")
        git(repos.dev, "push", "-q", "origin", "dev")
        git(repos.instalacao, "fetch", "-q", "origin", "dev")
        git(repos.instalacao, "checkout", "-q", "-b", "dev", "origin/dev")
        return repos.instalacao

    def test_atualizar_e_bloqueado_sem_alterar_nada(self, copia_na_dev, pip_falso):
        antes = git(copia_na_dev, "rev-parse", "dev")

        with pytest.raises(AtualizacaoError, match="branch 'dev'.*origin/main.*bloqueada"):
            Updater(copia_na_dev, branch="main", executar_pip=pip_falso).atualizar()

        assert git(copia_na_dev, "rev-parse", "dev") == antes
        assert git(copia_na_dev, "rev-parse", "--abbrev-ref", "HEAD") == "dev"
        assert (copia_na_dev / "so_dev.txt").read_text() == "trabalho da dev"
        assert pip_falso.chamadas == []

    def test_verificar_avisa_sem_fetch(self, copia_na_dev, espiao_git):
        status = Updater(copia_na_dev, branch="main").verificar()

        assert status.online and not status.disponivel
        assert "config.local.json" in status.erro
        assert _fetches(espiao_git) == []

    def test_mesma_branch_continua_atualizando(self, copia_na_dev, repos, pip_falso):
        git(repos.dev, "checkout", "-q", "main")
        repos.publicar({"x.txt": "1"}, "na main")  # irrelevante para quem segue a dev
        git(repos.dev, "checkout", "-q", "dev")
        (repos.dev / "y.txt").write_text("2")
        git(repos.dev, "add", "y.txt")
        git(repos.dev, "commit", "-qm", "feat: nova na dev")
        git(repos.dev, "push", "-q", "origin", "dev")

        resultado = Updater(copia_na_dev, branch="dev", executar_pip=pip_falso).atualizar()

        assert resultado.mensagens == ["feat: nova na dev"]
        assert not (copia_na_dev / "x.txt").exists()


# --- pendrive com sudo: dono dos arquivos diferente do usuário -------------------------------

class TestDonoDiferente:

    def test_repositorio_de_outro_dono_continua_funcionando(self, repos, pip_falso):
        """Reproduz o 'dubious ownership' do Git (pendrive FAT/exFAT rodando com sudo)."""
        import os
        if os.geteuid() != 0:
            pytest.skip("precisa de root para trocar o dono dos arquivos")
        subprocess.run(["chown", "-R", "nobody:", str(repos.instalacao)], check=True)
        recusado = subprocess.run(["git", "-C", str(repos.instalacao), "rev-parse", "HEAD"],
                                  capture_output=True, text=True)
        assert "dubious ownership" in recusado.stderr  # o problema existe sem a correção
        novo = repos.publicar({"x.txt": "1"}, "feat: x")
        updater = Updater(repos.instalacao, executar_pip=pip_falso)

        status = updater.verificar()
        resultado = updater.atualizar()

        assert status.erro is None and status.disponivel
        assert resultado.commit_depois == novo

    def test_comando_inclui_safe_directory_da_instalacao(self, repos, espiao_git):
        Updater(repos.instalacao).descrever()

        assert all(cmd[1:3] == ["-c", f"safe.directory={repos.instalacao.resolve().as_posix()}"]
                   for cmd, _, _ in espiao_git)


# --- falha no meio do reset ------------------------------------------------------------------

def test_falha_durante_o_reset_e_marcada_como_parcial(repos, pip_falso, monkeypatch):
    """Visto num FAT simulado: o reset atualiza o índice e falha ao gravar o histórico da ref."""
    repos.publicar({"x.txt": "1"}, "feat: x")
    updater = Updater(repos.instalacao, executar_pip=pip_falso)
    original = updater._git

    def git_com_falha(*args, **kwargs):
        if args[0] == "reset":
            raise AtualizacaoError("unable to append to '.git/logs/HEAD'")
        return original(*args, **kwargs)
    monkeypatch.setattr(updater, "_git", git_com_falha)

    with pytest.raises(AtualizacaoError) as erro:
        updater.atualizar()
    assert erro.value.parcial is True


def test_falha_antes_do_reset_nao_e_parcial(repos, updater):
    git(repos.instalacao, "remote", "set-url", "origin", str(repos.remoto.parent / "nao_existe.git"))

    with pytest.raises(AtualizacaoError) as erro:
        updater.atualizar()
    assert erro.value.parcial is False
