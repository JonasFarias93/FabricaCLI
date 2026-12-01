"""Testes do verificador de alinhamento entre VERSION e tags (ADR-0004)."""

import subprocess
from pathlib import Path

import pytest

from scripts import verificar_versao as vv

CHANGELOG = "# Changelog\n\n## [Não lançado]\n\n## [v0.01] - 2026-11-30\n\n- inicial\n"


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def projeto(tmp_path, monkeypatch) -> Path:
    for var, valor in {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t",
                       "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t",
                       "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig_vazio")}.items():
        monkeypatch.setenv(var, valor)
    raiz = tmp_path / "projeto"
    subprocess.run(["git", "init", "-q", "-b", "main", str(raiz)], check=True)
    (raiz / "VERSION").write_text("v0.01\n")
    (raiz / "CHANGELOG.md").write_text(CHANGELOG)
    git(raiz, "add", "-A")
    git(raiz, "commit", "-qm", "release: v0.01")
    git(raiz, "tag", "-a", "v0.01", "-m", "FabricaCLI v0.01")
    return raiz


def commitar(raiz, mensagem="feat: algo"):
    (raiz / "x.txt").write_text(mensagem)
    git(raiz, "add", "-A")
    git(raiz, "commit", "-qm", mensagem)


class TestAlinhado:

    def test_main_publicada_pela_esteira(self, projeto):
        assert vv.verificar(projeto, producao=True) == []

    def test_dev_a_frente_da_tag_e_normal(self, projeto):
        commitar(projeto)  # desenvolvimento acumulado em [Não lançado]

        assert vv.verificar(projeto, producao=False) == []


class TestDesalinhado:

    def test_codigo_na_main_sem_passar_pela_esteira(self, projeto):
        commitar(projeto)

        [problema] = vv.verificar(projeto, producao=True)
        assert "sem passar pela esteira" in problema

    def test_version_sem_tag(self, projeto):
        (projeto / "VERSION").write_text("v0.02\n")
        (projeto / "CHANGELOG.md").write_text(CHANGELOG + "\n## [v0.02] - 2026-12-01\n")

        problemas = vv.verificar(projeto)
        assert any("a tag v0.02 não existe" in p for p in problemas)

    def test_version_invalido(self, projeto):
        (projeto / "VERSION").write_text("0.2\n")

        [problema] = vv.verificar(projeto)
        assert "Versão inválida" in problema

    def test_changelog_sem_a_secao(self, projeto):
        (projeto / "CHANGELOG.md").write_text("# Changelog\n")

        assert any("não tem a seção" in p for p in vv.verificar(projeto))

    def test_main_com_changelog_sem_data(self, projeto):
        (projeto / "CHANGELOG.md").write_text(CHANGELOG.replace("2026-11-30", "Em validação"))
        git(projeto, "commit", "-qam", "x")
        git(projeto, "tag", "-f", "-a", "v0.01", "-m", "x")

        assert any("precisa ter a data" in p for p in vv.verificar(projeto, producao=True))

    def test_tag_maior_que_o_version(self, projeto):
        git(projeto, "tag", "-a", "v0.02", "-m", "x")

        assert any("tags maiores" in p and "v0.02" in p for p in vv.verificar(projeto, producao=True))


def test_main_do_script(capsys, monkeypatch):
    monkeypatch.setattr(vv, "verificar", lambda raiz, producao: ["problema x"])
    assert vv.main(["--producao"]) == 1
    assert "problema x" in capsys.readouterr().err

    monkeypatch.setattr(vv, "verificar", lambda raiz, producao: [])
    assert vv.main([]) == 0


def test_projeto_real_esta_alinhado():
    """O próprio repositório: VERSION válido, tag existente e seção no CHANGELOG."""
    raiz = Path(__file__).resolve().parents[1]
    if not subprocess.run(["git", "-C", str(raiz), "tag", "--list", "v0.01"],
                          capture_output=True, text=True).stdout.strip():
        pytest.skip("clone sem tags (ex.: shallow)")
    assert vv.verificar(raiz) == []


def test_workflow_do_github_roda_testes_e_verificacao():
    raiz = Path(__file__).resolve().parents[1]
    texto = (raiz / ".github" / "workflows" / "verificacao.yml").read_text(encoding="utf-8")
    assert "python -m pytest -q" in texto
    assert "scripts/verificar_versao.py --producao" in texto
    assert "fetch-depth: 0" in texto
