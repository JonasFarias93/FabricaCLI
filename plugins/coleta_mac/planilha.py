"""
CSV consolidado das coletas (macs_coletados.csv).

Mesmas colunas e formato do script anterior (pdv-toolkit/qr-code), para não
quebrar quem já consome a planilha. Cada coleta acrescenta uma linha, mesmo que
a máquina já tenha sido coletada antes: a máquina pode voltar para a matriz e
ser reutilizada em outra loja, e o técnico localiza o cadastro pela data e hora.
"""

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

COLUNAS = ["hostname", "interface", "mac_address", "data_hora"]
FORMATO_DATA = "%Y-%m-%d %H:%M:%S"


@dataclass(frozen=True)
class Coleta:
    hostname: str
    interface: str
    mac: str
    data_hora: str  # FORMATO_DATA

    @property
    def data_hora_exibicao(self) -> str:
        """'2026-11-30 14:05:09' -> '30/11/2026 14:05:09' (para o técnico)."""
        try:
            return datetime.strptime(self.data_hora, FORMATO_DATA).strftime("%d/%m/%Y %H:%M:%S")
        except ValueError:
            return self.data_hora


def agora() -> str:
    return datetime.now().strftime(FORMATO_DATA)


def registrar(arquivo: Path, coleta: Coleta) -> None:
    novo = not arquivo.is_file() or arquivo.stat().st_size == 0
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("a", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        if novo:
            escritor.writerow(COLUNAS)
        escritor.writerow([coleta.hostname, coleta.interface, coleta.mac, coleta.data_hora])


def ler(arquivo: Path) -> list[Coleta]:
    """Todas as coletas, da mais recente para a mais antiga. Linhas incompletas são ignoradas."""
    if not arquivo.is_file():
        return []
    with arquivo.open(newline="", encoding="utf-8-sig") as f:
        coletas = [
            Coleta(linha["hostname"], linha["interface"], linha["mac_address"], linha["data_hora"])
            for linha in csv.DictReader(f)
            if all(linha.get(c) for c in COLUNAS)
        ]
    # A data no formato ano-mês-dia ordena corretamente como texto; empate mantém a ordem do arquivo.
    return sorted(coletas, key=lambda c: c.data_hora, reverse=True)
