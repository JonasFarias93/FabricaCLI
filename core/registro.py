"""
Registro (log) de atualizações da instalação — ADR-0004, seção "informações técnicas".

Cada atualização (ou falha de atualização) vira uma linha JSON em
``logs/atualizacoes.log``, na pasta da instalação. A pasta ``logs/`` é ignorada
pelo Git, então o ``reset --hard`` não a apaga. É aqui que ficam os hashes de
commit, a branch e o resultado do pip: dados de diagnóstico e suporte que não
aparecem na interface habitual.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any


class RegistroAtualizacoes:

    def __init__(self, arquivo: Path) -> None:
        self.arquivo = Path(arquivo)

    def registrar(self, evento: str, **dados: Any) -> bool:
        """Acrescenta uma entrada. Nunca lança exceção: falha de log não pode travar o programa."""
        entrada = {"data": datetime.now().isoformat(timespec="seconds"), "evento": evento, **dados}
        try:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            with self.arquivo.open("a", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(entrada, ensure_ascii=False) + "\n")
            return True
        except OSError:
            return False

    def ultimas(self, quantidade: int = 5) -> list[dict[str, Any]]:
        """Entradas mais recentes primeiro. Linhas corrompidas são ignoradas."""
        try:
            linhas = self.arquivo.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        entradas = []
        for linha in reversed(linhas):
            try:
                entradas.append(json.loads(linha))
            except json.JSONDecodeError:
                continue
            if len(entradas) == quantidade:
                break
        return entradas
