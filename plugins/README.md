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

## Padrão obrigatório: rodar do pendrive/HD

Nos PDVs, o FabricaCLI roda direto do pendrive/HD em FAT32/exFAT, montado do jeito automático. O FAT **não guarda permissão de execução** nem links simbólicos, então todo plugin segue estas regras:

| Regra | Faça | Não faça |
|---|---|---|
| Chamar o Python | `subprocess.run([*comando_python(), "-m", "pacote", ...])`, com `from core.utils import comando_python` | `subprocess.run([sys.executable, ...])`: dá "Permission denied" no FAT |
| Rodar script ou programa que vem na pasta do plugin | pelo interpretador: `["bash", str(self.pasta_plugin / "script.sh")]` | `./script.sh` ou o caminho direto: o arquivo não tem bit `x` no FAT |
| Gravar dados | em `self.pasta_saida` / `caminho_dados()` (no pendrive fica em `../dados`) | dentro da pasta do plugin ou em caminho fixo da máquina |
| Nomes de arquivo | únicos sem diferenciar maiúsculas/minúsculas, sem links simbólicos | `Leia.txt` e `LEIA.TXT` na mesma pasta |
| Falar com o usuário | `self.ui` (ADR-0005) | `print`/`input` |

Programas do sistema (ex.: `ip`, `git`, `nmcli`) podem ser chamados normalmente, porque não ficam no pendrive.

O `tests/test_padrao_plugins.py` verifica as duas primeiras regras em todos os plugins, e o `montar_pacote.py` recusa nomes que colidem. Um plugin fora do padrão não passa na esteira.
