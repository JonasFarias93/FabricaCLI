import sys
from datetime import datetime
from pathlib import Path

import core.base_plugin
from core.base_plugin import BasePlugin


class TesteAtualizacao(BasePlugin):
    nome = "Teste de Atualização"
    descricao = "Mostra de onde o FabricaCLI está rodando (validação do updater)"
    versao = "1.0.2"

    def executar(self, opcao=None):
        nucleo = Path(core.base_plugin.__file__).resolve().parent
        linhas = [
            f"Plugin carregado de: {self.pasta_plugin}",
            f"Núcleo carregado de: {nucleo}",
            f"Python: {sys.executable}",
            f"Executado em: {datetime.now():%d/%m/%Y %H:%M:%S}",
        ]
        self.ui.mostrar_texto("\n".join(linhas), titulo="Origem desta instalação")
        (self.pasta_saida / "prova.txt").write_text("\n".join(linhas), encoding="utf-8")
