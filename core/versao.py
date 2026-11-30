"""
Versão oficial do FabricaCLI (ADR-0004).

A versão é o identificador da **entrega**, apresentado ao usuário (ex.: ``v0.01``).
Ela fica no arquivo ``VERSION`` na raiz do repositório e só muda quando uma
entrega é aprovada na esteira de produção (``scripts/publicar_versao.py``).

O hash do commit continua existindo, mas como identificador de desenvolvimento:
aparece só no Diagnóstico e nos logs.

Formato: ``v<maior>.<menor com dois dígitos>``, ex.: v0.01, v0.02, ..., v0.99, v1.00.
"""

import re
from pathlib import Path

ARQUIVO_VERSAO = "VERSION"
_FORMATO = re.compile(r"^v(\d+)\.(\d{2})$")


class VersaoInvalidaError(ValueError):
    """Texto fora do formato v<maior>.<menor com dois dígitos>."""


def validar(versao: str) -> str:
    versao = versao.strip()
    if not _FORMATO.match(versao):
        raise VersaoInvalidaError(
            f"Versão inválida: '{versao}'. Use o formato v<maior>.<menor com dois dígitos>, ex.: v0.01."
        )
    return versao


def chave(versao: str) -> tuple[int, int]:
    """Chave de ordenação: chave('v0.10') > chave('v0.09')."""
    maior, menor = _FORMATO.match(validar(versao)).groups()
    return int(maior), int(menor)


def proxima(versao: str) -> str:
    """v0.01 -> v0.02; v0.99 -> v1.00."""
    maior, menor = chave(versao)
    if menor == 99:
        return f"v{maior + 1}.00"
    return f"v{maior}.{menor + 1:02d}"


def ler_versao(raiz: Path) -> str | None:
    """Versão de uma instalação ou repositório. None se não houver VERSION válido."""
    arquivo = Path(raiz) / ARQUIVO_VERSAO
    try:
        return validar(arquivo.read_text(encoding="utf-8"))
    except (OSError, VersaoInvalidaError):
        return None


def exibir(versao: str | None) -> str:
    """Texto para a interface: a versão, ou 'sem versão' (instalações anteriores à regra)."""
    return versao or "sem versão"
