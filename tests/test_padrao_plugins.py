"""
Padrão obrigatório de plugins para rodar do pendrive/HD FAT (plugins/README.md).

No FAT montado automaticamente, nenhum arquivo tem permissão de execução. Por isso
todo plugin chama o próprio Python com ``core.utils.comando_python()`` e roda os
scripts da sua pasta pelo interpretador. Este teste varre todos os plugins.
"""

import re
from pathlib import Path

import pytest

PASTA_PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
ARQUIVOS = sorted(PASTA_PLUGINS.rglob("*.py"))

# sys.executable como comando: [sys.executable, ...] ou subprocess.x(sys.executable ...)
PYTHON_DIRETO = re.compile(r"\[\s*sys\.executable\b|\b(?:run|call|Popen|check_call|check_output)\(\s*sys\.executable\b")
# script relativo executado direto: "./algo"
EXECUCAO_DIRETA = re.compile(r"""["']\./[^"'\s]+["']""")


def _ids(arquivos):
    return [str(a.relative_to(PASTA_PLUGINS)) for a in arquivos]


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=_ids(ARQUIVOS))
def test_plugin_chama_o_python_por_comando_python(arquivo):
    texto = arquivo.read_text(encoding="utf-8")
    assert not PYTHON_DIRETO.search(texto), (
        f"{arquivo.name}: use [*comando_python(), ...] (core.utils) em vez de sys.executable. "
        "No pendrive FAT, o Python não tem permissão de execução."
    )


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=_ids(ARQUIVOS))
def test_plugin_nao_executa_script_direto(arquivo):
    texto = arquivo.read_text(encoding="utf-8")
    assert not EXECUCAO_DIRETA.search(texto), (
        f"{arquivo.name}: rode scripts pelo interpretador (ex.: ['bash', caminho]), não como './script'. "
        "No pendrive FAT, os arquivos não têm permissão de execução."
    )


def test_regras_pegam_os_casos_proibidos():
    assert PYTHON_DIRETO.search('subprocess.run([sys.executable, "-m", "pip"])')
    assert PYTHON_DIRETO.search("subprocess.Popen(sys.executable)")
    assert not PYTHON_DIRETO.search('f"Python: {sys.executable}"')  # só exibir é permitido
    assert not PYTHON_DIRETO.search('subprocess.run([*comando_python(), "-m", "pip"])')
    assert EXECUCAO_DIRETA.search('subprocess.run(["./coleta.sh"])')
    assert not EXECUCAO_DIRETA.search('subprocess.run(["bash", str(self.pasta_plugin / "coleta.sh")])')
