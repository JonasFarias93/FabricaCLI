"""
Testes da esteira de publicação (ADR-0004), com repositórios Git reais temporários.
Os testes do projeto simulado são substituídos por um executor falso.
"""

import subprocess
from datetime import date
from pathlib import Path

import pytest

from scripts import publicar_versao as pv

CHANGELOG = """# Changelog

## [Não lançado]

## [v0.02] - Em validação

### Adicionado
- Coisa nova.

## [v0.01] - 2026-11-30

### Adicionado
- Primeira versão.
"""


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def projeto(tmp_path, monkeypatch) -> Path:
    for var, valor in {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t",
                       "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t",
                       "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig_vazio")}.items():
        monkeypatch.setenv(var, valor)

    remoto = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    raiz = tmp_path / "projeto"
    subprocess.run(["git", "init", "-q", "-b", "main", str(raiz)], check=True)
    (raiz / "VERSION").write_text("v0.01\n")
    (raiz / "CHANGELOG.md").write_text(CHANGELOG)
    git(raiz, "add", "-A")
    git(raiz, "commit", "-qm", "inicial")
    git(raiz, "tag", "-a", "v0.01", "-m", "FabricaCLI v0.01")
    git(raiz, "remote", "add", "origin", str(remoto))
    git(raiz, "push", "-q", "origin", "main", "v0.01")
    return raiz


def _suite_aprovada(raiz):
    return True, "5 passed in 0.1s"


def publicar(raiz, versao="v0.02", **kwargs):
    kwargs.setdefault("rodar_testes", _suite_aprovada)
    kwargs.setdefault("hoje", date(2026, 12, 1))
    return pv.publicar(raiz, versao, **kwargs)


class TestPublicacao:

    def test_prepara_version_changelog_commit_e_tag_sem_enviar(self, projeto):
        commit = publicar(projeto)

        assert (projeto / "VERSION").read_text() == "v0.02\n"
        assert "## [v0.02] - 2026-12-01" in (projeto / "CHANGELOG.md").read_text()
        assert git(projeto, "log", "-1", "--format=%s") == "release: v0.02"
        assert git(projeto, "rev-list", "-n1", "v0.02") == commit
        assert git(projeto, "cat-file", "-t", "v0.02") == "tag"  # anotada
        assert git(projeto, "ls-remote", "--tags", "origin", "v0.02") == ""  # nada enviado

    def test_publicacao_deixa_a_main_alinhada_para_a_verificacao(self, projeto, tmp_path):
        from scripts import verificar_versao as vv
        publicar(projeto, enviar=True)
        clone = tmp_path / "clone_ci"
        subprocess.run(["git", "clone", "-q", git(projeto, "remote", "get-url", "origin"), str(clone)], check=True)

        assert vv.verificar(clone, producao=True) == []  # o que a verificação do GitHub veria

    def test_envio_e_atomico(self, projeto, monkeypatch):
        comandos = []
        original = pv.git
        monkeypatch.setattr(pv, "git", lambda raiz, *a: comandos.append(a) or original(raiz, *a))

        publicar(projeto, enviar=True)

        envios = [c for c in comandos if c[0] == "push"]
        assert envios == [("push", "-q", "--atomic", "origin", "main", "v0.02")]

    def test_lembra_de_trazer_a_versao_para_a_dev(self, projeto, capsys):
        publicar(projeto)

        assert "git switch dev && git merge main && git push origin dev" in capsys.readouterr().out

    def test_publicar_envia_branch_e_tag(self, projeto):
        commit = publicar(projeto, enviar=True)

        remoto = git(projeto, "ls-remote", "origin")
        assert f"{commit}\trefs/heads/main" in remoto
        assert "refs/tags/v0.02" in remoto

    def test_primeira_publicacao_com_version_ja_gravado(self, tmp_path, monkeypatch, projeto):
        git(projeto, "tag", "-d", "v0.01")
        git(projeto, "push", "-q", "origin", ":refs/tags/v0.01")

        publicar(projeto, "v0.01")

        assert git(projeto, "cat-file", "-t", "v0.01") == "tag"


class TestNaoLancado:

    def test_nao_lancado_vira_a_versao_e_um_novo_vazio_e_criado(self, projeto):
        (projeto / "CHANGELOG.md").write_text(
            "# Changelog\n\n## [Não lançado]\n\n### Adicionado\n\n- Plugin coleta_mac.\n\n"
            "## [v0.01] - 2026-11-30\n\n- Primeira versão.\n")
        git(projeto, "commit", "-qam", "docs: changelog")

        publicar(projeto, "v0.02")

        texto = (projeto / "CHANGELOG.md").read_text()
        assert texto.index("## [Não lançado]") < texto.index("## [v0.02] - 2026-12-01") < texto.index("## [v0.01]")
        assert texto.index("Plugin coleta_mac") > texto.index("## [v0.02]")
        assert pv.conteudo_nao_lancado(texto).strip() == ""  # novo, vazio

    def test_nao_lancado_vazio_e_recusado(self, projeto):
        (projeto / "CHANGELOG.md").write_text("# Changelog\n\n## [Não lançado]\n\n## [v0.01] - 2026-11-30\n")
        git(projeto, "commit", "-qam", "docs: changelog")

        with pytest.raises(pv.PublicacaoError, match="Nada a publicar"):
            publicar(projeto, "v0.02")

    def test_secao_explicita_tem_prioridade(self, projeto):
        texto = pv.preparar_changelog(CHANGELOG, "v0.02")

        assert texto == CHANGELOG  # já tem '## [v0.02]': nada muda


class TestPreCondicoes:

    def _nada_mudou(self, projeto, commit_antes):
        assert git(projeto, "rev-parse", "HEAD") == commit_antes
        assert (projeto / "VERSION").read_text() == "v0.01\n"
        assert git(projeto, "tag", "--list", "v0.02") == ""

    @pytest.mark.parametrize("versao, trecho", [
        ("0.02", "Versão inválida"),
        ("v0.00", "menor que a versão atual"),
        ("v0.01", "já existe"),
        ("v0.03", "Nada a publicar"),
    ])
    def test_recusa_versao_errada(self, projeto, versao, trecho):
        antes = git(projeto, "rev-parse", "HEAD")

        with pytest.raises(pv.PublicacaoError, match=trecho):
            publicar(projeto, versao)
        self._nada_mudou(projeto, antes)

    def test_tag_existente_so_no_remoto_e_recusada(self, projeto, tmp_path):
        outro = tmp_path / "outro"
        subprocess.run(["git", "clone", "-q", git(projeto, "remote", "get-url", "origin"), str(outro)], check=True)
        git(outro, "tag", "-a", "v0.02", "-m", "x")
        git(outro, "push", "-q", "origin", "v0.02")

        with pytest.raises(pv.PublicacaoError, match=r"já existe \(remoto\)"):
            publicar(projeto)

    def test_arvore_suja_e_recusada(self, projeto):
        antes = git(projeto, "rev-parse", "HEAD")
        (projeto / "novo.txt").write_text("x")

        with pytest.raises(pv.PublicacaoError, match="não commitadas"):
            publicar(projeto)
        self._nada_mudou(projeto, antes)

    def test_fora_da_main_e_recusado_sem_permissao(self, projeto):
        git(projeto, "checkout", "-qb", "dev")

        with pytest.raises(pv.PublicacaoError, match="branch 'dev'"):
            publicar(projeto)
        assert publicar(projeto, permitir_fora_da_main=True)

    def test_testes_rodam_com_a_versao_nova_gravada(self, projeto):
        vistas = []

        def executor(raiz):
            vistas.append(((raiz / "VERSION").read_text().strip(),
                           "## [v0.02] - 2026-12-01" in (raiz / "CHANGELOG.md").read_text()))
            return True, "ok"

        publicar(projeto, rodar_testes=executor)

        assert vistas == [("v0.02", True)]

    def test_teste_que_depende_da_versao_e_pego_antes_da_tag(self, projeto):
        """Caso real da v0.02: um teste fixava 'v0.01'."""
        antes = git(projeto, "rev-parse", "HEAD")
        changelog_antes = (projeto / "CHANGELOG.md").read_text()

        def teste_com_versao_fixa(raiz):
            ok = (raiz / "VERSION").read_text().strip() == "v0.01"
            return ok, "1 failed: esperava FabricaCLI v0.01"

        with pytest.raises(pv.PublicacaoError, match="falharam com a versão v0.02"):
            publicar(projeto, rodar_testes=teste_com_versao_fixa)

        self._nada_mudou(projeto, antes)
        assert (projeto / "CHANGELOG.md").read_text() == changelog_antes
        assert git(projeto, "status", "--porcelain") == ""

    def test_testes_falhando_nao_altera_nada(self, projeto):
        antes = git(projeto, "rev-parse", "HEAD")

        with pytest.raises(pv.PublicacaoError, match="testes falharam"):
            publicar(projeto, rodar_testes=lambda raiz: (False, "1 failed"))
        self._nada_mudou(projeto, antes)


def test_main_retorna_1_com_mensagem_clara(capsys, monkeypatch):
    def falha(*a, **k):
        raise pv.PublicacaoError("motivo")
    monkeypatch.setattr(pv, "publicar", falha)

    assert pv.main(["v0.02"]) == 1
    assert "ERRO: motivo" in capsys.readouterr().err
