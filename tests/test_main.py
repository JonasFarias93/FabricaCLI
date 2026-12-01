"""
Teste de ponta a ponta: executa 'python main.py' num processo separado,
com a InterfaceRich real e o teclado simulado via stdin.
"""

import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parents[1]


def montar_instalacao(destino: Path) -> Path:
    """Copia main.py, core/ e config.json para uma pasta isolada (sem Git)."""
    raiz = destino / "fabrica"
    raiz.mkdir()
    shutil.copy(RAIZ_PROJETO / "main.py", raiz)
    shutil.copy(RAIZ_PROJETO / "config.json", raiz)
    shutil.copy(RAIZ_PROJETO / "VERSION", raiz)
    shutil.copytree(RAIZ_PROJETO / "core", raiz / "core",
                    ignore=shutil.ignore_patterns("__pycache__"))

    plugin = raiz / "plugins" / "contador"
    plugin.mkdir(parents=True)
    (plugin / "main.py").write_text(textwrap.dedent("""
        from core.base_plugin import BasePlugin

        class Contador(BasePlugin):
            nome = "Contador"
            descricao = "Conta arquivos da entrada"
            versao = "1.0.0"

            def executar(self, opcao=None):
                total = len(self.listar_arquivos_entrada())
                (self.pasta_saida / "total.txt").write_text(str(total))
    """), encoding="utf-8")
    return raiz


def rodar(raiz: Path, *entradas: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(raiz / "main.py")],
        input="\n".join(entradas) + "\n",
        capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=cwd,
        env={"PATH": "", "PYTHONIOENCODING": "utf-8", "COLUMNS": "100",
             "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")},
    )


def test_primeira_execucao_e_execucao_de_plugin(tmp_path):
    raiz = montar_instalacao(tmp_path)

    # Enter = pasta padrão | 1 = Contador | 1 = Executar | Enter = pausa | V = voltar | S = sair
    proc = rodar(raiz, "", "1", "1", "", "V", "S", cwd=tmp_path)

    assert proc.returncode == 0, proc.stderr
    dados = (tmp_path / "dados").resolve()
    assert json.loads((raiz / "config.local.json").read_text()) == {"dados": {"caminho": "../dados"}}
    assert (dados / "contador" / "saida" / "total.txt").read_text() == "0"
    assert "Contador" in proc.stdout
    versao = (RAIZ_PROJETO / "VERSION").read_text(encoding="utf-8").strip()
    assert f"FabricaCLI {versao}" in proc.stdout  # nunca fixar o número: ele muda a cada publicação
    assert "commit" not in proc.stdout.split("Escolha")[0]  # commit fora do menu habitual
    assert "Até logo" in proc.stdout


def test_segunda_execucao_nao_pergunta_e_funciona_fora_da_raiz(tmp_path):
    raiz = montar_instalacao(tmp_path)
    outra_pasta = tmp_path / "outra"
    outra_pasta.mkdir()
    rodar(raiz, "", "S", cwd=tmp_path)

    proc = rodar(raiz, "S", cwd=outra_pasta)  # aberto de outra pasta (ex.: atalho)

    assert proc.returncode == 0, proc.stderr
    assert "Primeira execução" not in proc.stdout
    assert "Até logo" in proc.stdout
