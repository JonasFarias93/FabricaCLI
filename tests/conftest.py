"""Fixtures compartilhadas para os testes do FabricaCLI."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def caminho_config(tmp_path: Path) -> Path:
    """Caminho de um config.json temporário, isolado por teste."""
    return tmp_path / "config.json"


@pytest.fixture
def escrever_json():
    """Helper para escrever um dict como JSON em um caminho, em UTF-8."""
    def _escrever(caminho: Path, dados: dict) -> None:
        caminho.write_text(
            json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return _escrever


@pytest.fixture
def ler_json():
    """Helper para ler um JSON do disco e devolver como dict."""
    def _ler(caminho: Path) -> dict:
        return json.loads(caminho.read_text(encoding="utf-8"))
    return _ler