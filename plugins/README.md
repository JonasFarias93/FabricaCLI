# Plugins

Cada subpasta desta pasta com um `main.py` é carregada automaticamente pelo FabricaCLI e aparece no menu. Não é preciso alterar o núcleo.

```text
plugins/
└── meu_plugin/
    ├── main.py            ← obrigatório: uma classe que herda de BasePlugin
    ├── README.md          ← manual exibido em "Ver manual"
    ├── config.json        ← opcional
    └── requirements.txt   ← opcional: dependências extras (use >=)
```

Exemplo mínimo de `main.py`:

```python
from core.base_plugin import BasePlugin


class MeuPlugin(BasePlugin):
    nome = "Meu Plugin"
    descricao = "O que ele faz, em uma linha"
    versao = "1.0.0"

    def executar(self, opcao=None):
        for arquivo in self.listar_arquivos_entrada():
            ...  # processa e grava em self.pasta_saida
```

- Para conversar com o usuário durante a execução (menus, perguntas, mensagens, QR code), use `self.ui` (ADR-0005), por exemplo `self.ui.escolher(...)`, `self.ui.mensagem(...)` ou `self.ui.mostrar_texto(...)`. Veja `plugins/coleta_mac/` como exemplo.
- Pastas que começam com `_` ou `.` são ignoradas (útil para rascunhos).
- Um plugin com erro não derruba o sistema: ele aparece em "Plugins com erro" no menu principal.
- Contrato completo: `docs/especificacao-tecnica-v2.md`, seção 3.
