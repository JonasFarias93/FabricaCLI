FabricaCLI — Especificação Técnica v2

> Este documento consolida as decisões de arquitetura definidas na sessão de planejamento posterior à v1. Ele **não substitui** a especificação original — complementa e refina os pontos que evoluíram: distribuição, atualização automática, contrato de plugin e configuração por máquina.

---

## 📋 Sumário das decisões desta fase

| Área | Decisão |
|---|---|
| Distribuição | Python portátil embutido dentro do próprio FabricaCLI |
| Dependências | Ambiente único e compartilhado (não isolado por plugin) |
| Versionamento de libs | Faixa mínima (`>=`) na maioria dos casos |
| Atualização | Verificação automática + aplicação **manual** (botão "Atualizar Sistema") |
| Conflito local vs. remoto | Git sempre vence (`reset --hard`) |
| Rastreabilidade de update | Changelog detalhado, via `CHANGELOG.md` obrigatório |
| Dados de trabalho (entrada/saída) | Fora do repositório Git, caminho definido por máquina |
| Configuração | Separada em versionada (`config.json`) e local (`config.local.json`) |
| Interface futura | TUI completa com Textual, inspirada no Zellij |

---

## 1. 📦 Distribuição e Empacotamento

### Contexto de uso

Uso interno, dentro da sala de configuração da equipe. Ambiente controlado — não é necessário resolver para TI hostil, antivírus corporativo ou distribuição pública. Ainda assim, o objetivo é **funcionar em uma máquina recém-formatada, sem Python e sem internet**, o que justifica embutir um Python portátil.

### Estrutura de pastas final

```text
FABRICA/
├── python/                    ← Python portátil embutido (versão fixa, ex: 3.12.x)
├── main.py
├── config.json                ← versionado (igual pra todos)
├── config.local.json          ← NÃO versionado (.gitignore), por máquina
├── requirements.txt           ← dependências base do núcleo
├── CHANGELOG.md                ← obrigatório a cada mudança relevante
├── core/
│   ├── __init__.py
│   ├── base_plugin.py
│   ├── plugin_loader.py
│   ├── markdown_viewer.py
│   ├── updater.py
│   └── utils.py
└── plugins/
    └── leitor_pdfs_x/
        ├── __init__.py
        ├── main.py
        ├── README.md
        ├── config.json         ← opcional, específico do plugin
        └── requirements.txt    ← dependências EXTRAS do plugin (além do núcleo)

dados/                          ← FORA do Git. Caminho definido em config.local.json
└── leitor_pdfs_x/
    ├── entrada/
    └── saida/
```

> **Implementação:** ver [ADR-0003](adr/0003-distribuicao-portatil.md) e `docs/distribuicao.md`. `python/` e `git/` (MinGit) ficam fora do repositório e chegam pelo pacote gerado por `scripts/montar_pacote.py`: `.zip` para Windows (Python 3.14.10 embeddable + MinGit) e `.tar.gz` para Linux (Python 3.14.7 do python-build-standalone; Git do sistema).

### Por que Python embutido

- Garante que o Fabrica roda mesmo em máquina sem Python instalado.
- Windows possui uma versão **embeddable** oficial (zip pequeno, sem instalação, sem admin) — ideal para esse uso.
- Linux normalmente já tem Python de fábrica; o embutido serve como garantia extra, não como dependência crítica.
- Custo aceito: o pacote fica mais pesado. Decisão consciente em troca de garantia de funcionamento.

### Ambiente único de dependências

Uma única instalação de pacotes (`python/site-packages`) é compartilhada entre o núcleo e todos os plugins — em vez de um ambiente virtual isolado por plugin.

- ✅ Mais simples de manter, mais leve em disco.
- ⚠️ Risco de conflito de versão entre plugins — mitigado pela regra de versionamento abaixo.

### Regra de versionamento de dependências

Inspirado no que ferramentas como Docker Compose resolvem via imagens fixas — aqui alcançado via especificadores do `pip`, sem a necessidade de containers (que exigiriam Docker Engine instalado e privilégio de admin, contradizendo o requisito de "funcionar em qualquer máquina").

- **Python**: versão fixa, definida pelo interpretador embutido em `python/`. Nenhum plugin escolhe versão própria.
- **Dependências (núcleo e plugins)**: usar **faixa mínima** (`>=`) na maioria dos casos, evitando travamento excessivo (`==`) para reduzir conflitos entre plugins.
- **Conflito real de versão**: se o `pip install` falhar durante a atualização, o erro deve ser exibido de forma clara no changelog (ex: `⚠️ Conflito de dependência: PluginX exige biblioteca_y<2.0, mas o núcleo já usa 2.1`), nunca falhar silenciosamente.

---

## 2. 🔄 Sistema de Atualização

### Princípio

Verificação **automática**, aplicação **manual**. O usuário decide quando atualizar — o sistema só avisa que há novidade.

### Fluxo de verificação (a cada abertura)

```text
Abre o Fabrica
   │
   ▼
Testa conexão (2s)
   │
   ├── Offline → segue direto pro menu, modo offline
   │
   └── Online → git fetch (só verifica, NÃO aplica nada)
          │
          ▼
       Compara commit local vs. remoto
          │
          ├── Iguais → menu normal
          │
          └── Diferentes → menu mostra:
                 "🔔 Atualização disponível — [4] Atualizar Sistema"
```

### Fluxo da ação "Atualizar Sistema"

```text
[4] Atualizar Sistema
   │
   ▼
Guarda commit atual (git rev-parse HEAD) → "commit_antes"
   │
   ▼
git fetch origin
git reset --hard origin/main        ← Git sempre vence, sem perguntar
   │
   ▼
Guarda novo commit → "commit_depois"
   │
   ▼
git log commit_antes..commit_depois --oneline   → gera changelog
Compara plugins/ antes/depois                    → detecta plugins novos/removidos
   │
   ▼
Varre plugins/*/requirements.txt
Junta numa lista única e roda pip install (ambiente único)
   │
   ▼
Exibe changelog formatado (Rich): commits, plugins novos/removidos, libs instaladas
   │
   ▼
Recarrega plugins (sem precisar reiniciar o programa)
   │
   ▼
Volta ao menu principal, já atualizado
```

### Detalhes da implementação (`core/updater.py`)

- **Só na abertura do programa** (sem verificação agendada ou em segundo plano). Na verificação, o fetch tem **limite de 10s** e **nunca pede login** (`GCM_INTERACTIVE=never`). O "Atualizar Sistema" tem 60s e pode pedir login.
- **Git embutido:** usa `git/cmd/git.exe` da instalação quando existe; senão, o `git` do PATH.
- **Proteção de branch:** se a branch local for diferente da configurada, a verificação mostra um aviso e o `atualizar()` é bloqueado antes de qualquer `fetch` ou `reset`. Assim um `reset --hard` nunca troca o conteúdo de uma branch pelo de outra.
- **`verificar()` nunca lança exceção.** Sem conexão, o resultado é `online=False`. Se o fetch falhar ou a pasta não for um repositório, o problema vai em `erro`. Em qualquer caso o Hub segue para o menu.
- **Teste de conexão:** abre um socket TCP até o host do remoto (porta 443 para HTTPS, 22 para SSH, inclusive na sintaxe `git@host:repo`), com timeout padrão de 2s. Remoto em caminho local é tratado como online.
- **Branch configurável:** padrão `main`, mas aceita `dev` para máquinas de teste.
- **`atualizar()`:** uma falha de Git lança `AtualizacaoError` antes do `reset`, então nada é alterado. Falha do `pip` **não** desfaz a atualização: fica em `pip_ok`/`pip_saida` para ser exibida no changelog.
- **Dependências:** junta o `requirements.txt` da raiz (núcleo) e o de cada plugin descoberto, sem duplicatas. Linhas de comentário e de opção (`-r`, `--index-url`...) são ignoradas.
- O updater não recarrega os plugins: o Hub chama `PluginLoader.recarregar()` depois de exibir o resultado.
- Os comandos Git rodam com `GIT_TERMINAL_PROMPT=0`, para nunca travar esperando senha.

### Implicação aceita do `reset --hard`

Qualquer arquivo criado ou editado localmente dentro da árvore versionada (fora de `.gitignore`) é **perdido** a cada atualização. Por isso, dados de trabalho (entrada/saída de plugins) e configuração por máquina **nunca** podem ficar dentro da árvore sincronizada pelo Git — ver seções 3 e 4.

### Política de CHANGELOG.md

Regra: nenhuma mudança relevante deve ir para o `main` sem uma entrada correspondente no `CHANGELOG.md`, no formato:

```markdown
## [Não lançado]
- (mudanças em andamento, antes de subir pro main)

## [1.2.0] - 2026-07-20
### Adicionado
- Novo plugin: Conferência de Estoque
### Corrigido
- Bug no README do plugin Processar NFs
```

> Por enquanto é uma disciplina pessoal (projeto de um único mantenedor). Evolução futura: reforçar com hook de Git (`pre-push`) que bloqueia o push se o `CHANGELOG.md` não foi atualizado.

---

## 3. 🔌 Contrato de Plugin (v2)

### Descoberta automática (já implementada na v1)

O `plugin_loader.py` varre `plugins/` a cada abertura do programa. Qualquer pasta nova com um `main.py` válido, herdando de `BasePlugin`, aparece automaticamente no menu — **sem alterar o núcleo**. Colar a pasta do plugin dentro de `plugins/` é suficiente.

### Regras do `plugin_loader.py`

- **Candidato a plugin:** uma subpasta de `plugins/` com `main.py`. Pastas que começam com `_` ou `.` (ex.: `__pycache__`) são ignoradas.
- O `main.py` deve definir **exatamente uma** classe concreta herdeira de `BasePlugin`. Classes importadas de outros módulos não contam.
- **Resiliência:** um plugin com erro de sintaxe, exceção na importação ou no construtor, `sys.exit()`, nenhuma classe ou várias classes **não derruba o Hub**. Ele vai para `ResultadoCarga.erros`, com mensagem e traceback, e os demais carregam normalmente.
- **Compatibilidade:** plugins que não suportam o sistema atual vão para `ResultadoCarga.incompativeis` e ficam fora do menu.
- **Isolamento:** cada plugin é importado como pacote próprio (`fabrica_plugins.<pasta>`), então imports relativos (`from .helpers import x`) funcionam com ou sem `__init__.py`.
- **Recarga:** `carregar()`/`recarregar()` descarta os módulos da carga anterior, o que reflete plugins novos, alterados e removidos sem reiniciar o programa. Durante a importação não são gravados `.pyc`, para evitar reaproveitar bytecode antigo depois de um `reset --hard`.

### BasePlugin estendido

```python
from abc import ABC, abstractmethod
from pathlib import Path


class BasePlugin(ABC):

    @property
    @abstractmethod
    def nome(self) -> str: ...

    @property
    @abstractmethod
    def descricao(self) -> str: ...

    @property
    @abstractmethod
    def versao(self) -> str: ...

    @property
    def sistemas_suportados(self):
        return ["windows", "linux"]

    # --- Padrão 1: plugin de arquivo (entrada → saída) ---

    @property
    def pasta_entrada(self) -> Path:
        """Pasta de entrada, FORA do repositório Git."""
        return caminho_dados() / self.nome_pasta / "entrada"

    @property
    def pasta_saida(self) -> Path:
        return caminho_dados() / self.nome_pasta / "saida"

    @property
    def extensoes_aceitas(self) -> list[str]:
        """Extensões que o plugin processa. Vazio = qualquer uma."""
        return []

    def listar_arquivos_entrada(self) -> list[Path]:
        return sorted(
            f for f in self.pasta_entrada.glob("*")
            if not self.extensoes_aceitas or f.suffix.lower() in self.extensoes_aceitas
        )

    # --- Padrão 2: plugin com opções antes de executar ---

    @property
    def opcoes_execucao(self) -> list[str]:
        """Se não vazio, o núcleo mostra um sub-menu antes de executar()."""
        return []

    # --- Obrigatório em todo plugin ---

    @abstractmethod
    def executar(self, opcao: str | None = None): ...

    def obter_caminho_readme(self) -> Path:
        import sys
        modulo = sys.modules[self.__class__.__module__]
        return Path(modulo.__file__).parent / "README.md"
```

### Detalhes da implementação (`core/base_plugin.py`)

- **`nome_pasta`** — identificador do plugin no disco, igual ao nome da pasta do plugin (`plugins/leitor_pdfs_x/` → `leitor_pdfs_x`). Também nomeia as pastas de trabalho em `dados/`.
- **`pasta_plugin`** — pasta do código do plugin. `obter_caminho_readme()` aponta para o `README.md` que fica nela.
- **`caminho_dados()`** (`core/utils.py`) — o Hub registra a pasta de dados na inicialização com `definir_caminho_dados()`, a partir da configuração por máquina. Se um plugin consultar as pastas de trabalho antes disso, recebe `CaminhoDadosNaoDefinidoError`. Assim o contrato não depende de como o `config.local.json` é lido (ver ADR-0001).
- **`preparar_pastas()`** — cria `entrada/` e `saida/` caso não existam.
- **`listar_arquivos_entrada()`** — lista só arquivos (ignora subpastas), em ordem alfabética. As extensões são comparadas sem diferenciar maiúsculas, e o ponto inicial é opcional (`"pdf"` equivale a `".pdf"`). Retorna lista vazia se a pasta de entrada não existir.
- **`suporta_sistema_atual()`** — compara `sistemas_suportados` com o sistema em execução. O `plugin_loader` vai usar isso para esconder plugins incompatíveis.

> **Interface com o usuário (ADR-0005):** além de `opcoes_execucao`, o plugin conversa com o usuário durante a execução por `self.ui` (protocolo `InterfacePlugin` em `core/interface.py`), entregue pelo Hub antes de `executar()`.

### Padrão 1 — Plugin de arquivo (entrada → saída)

Exemplo: ler vários PDFs de uma pasta e devolver formatados em outra.

```text
dados/leitor_pdfs_x/entrada/   ← PDFs brutos
dados/leitor_pdfs_x/saida/     ← PDFs processados
```

O plugin usa `self.listar_arquivos_entrada()` e `self.pasta_saida` — sem reescrever lógica de varredura de pasta em cada plugin.

### Padrão 2 — Plugin com opções de execução

Exemplo: coletor de MAC, que pode coletar MAC de rede ou de impressora.

```python
class ColetarMacPlugin(BasePlugin):

    @property
    def opcoes_execucao(self):
        return ["MAC de rede", "MAC de impressora"]

    def executar(self, opcao=None):
        if opcao == "MAC de rede":
            ...
        elif opcao == "MAC de impressora":
            ...
```

Se `opcoes_execucao` estiver vazio, o menu permanece `[1] Executar` direto (comportamento da v1). Se houver opções, o núcleo desenha o sub-menu automaticamente — nenhum plugin precisa montar seu próprio menu manualmente, preservando a padronização visual entre plugins.

Um plugin pode combinar os dois padrões, usar apenas um, ou nenhum.

### Estrutura de pastas de um plugin

```text
plugins/
└── leitor_pdfs_x/
    ├── __init__.py
    ├── main.py
    ├── README.md
    ├── config.json          ← opcional
    └── requirements.txt     ← dependências extras (ex: PyPDF2>=4.0,<5.0)
```

### Padrão obrigatório para rodar do pendrive/HD (FAT)

Todo plugin precisa funcionar no pendrive/HD FAT montado automaticamente nos PDVs, onde nenhum arquivo tem permissão de execução (ADR-0003, seção 7). Por isso:

- **O próprio Python** é chamado com `core.utils.comando_python()`, nunca com `sys.executable` direto. No FAT, o `FabricaCLI.sh` inicia o Python pelo carregador do sistema (`ld-linux`), e os subprocessos precisam passar pelo mesmo caminho.
- **Scripts e programas da pasta do plugin** são chamados pelo interpretador (`bash script.sh`), nunca direto (`./script.sh`).
- Dados só em `pasta_saida`/`caminho_dados()`; nomes sem colisão de maiúsculas e sem links simbólicos; interação por `self.ui`.

Regras completas e exemplos: `plugins/README.md`. Verificação automática: `tests/test_padrao_plugins.py`.

### Documentação obrigatória (README.md) — mantida da v1

- Objetivo
- Entradas necessárias
- Saídas geradas
- Tratamento de erros conhecidos
- Dependências
- Compatibilidade

---

## 4. ⚙️ Configuração: global vs. local

Dois arquivos com papéis diferentes, para não perder configurações específicas de máquina a cada `reset --hard`:

| Arquivo | Versionado no Git? | Contém |
|---|---|---|
| `config.json` | ✅ Sim | Configurações do projeto, iguais para todos |
| `config.local.json` | ❌ Não (`.gitignore`) | Escolhas por máquina/técnico — ex: caminho da pasta `dados/` |

### Fluxo de primeira execução

```text
Abre o Fabrica pela primeira vez nessa máquina
   │
   ▼
Existe config.local.json?
   │
   ├── Não → Pergunta onde guardar a pasta dados/
   │          (Enter = padrão: ao lado do repositório)
   │          Salva a resposta em config.local.json
   │
   └── Sim → Lê o caminho salvo, segue direto
```

Isso permite que cada técnico organize suas pastas como preferir, sem depender de um caminho fixo no código nem perder a escolha a cada atualização.

### Contrato do ConfigManager

O acesso à configuração é encapsulado pelo `ConfigManager`, mantendo o isolamento entre a configuração global e a configuração de cada plugin.

- **Configuração global (`ConfigManagerGlobal`)** — representa o `config.json` compartilhado pelo sistema. Ao salvar, relê o arquivo do disco e aplica somente as chaves alteradas durante a sessão, preservando alterações externas.
- **Configuração de plugin (`ConfigManagerPlugin`)** — representa o `config.json` pertencente exclusivamente a um plugin. Ao salvar, reescreve o arquivo completo.
- **Isolamento** — plugins não acessam automaticamente a configuração global. Qualquer necessidade específica de uma informação global deve ser explicitamente repassada pela camada responsável pelo Hub.
- **Chaves aninhadas** — são acessadas por notação com ponto, como `secao.subchave`.
- **Chaves opcionais** — `obter(chave, padrao)` retorna o valor padrão quando a chave não existe.
- **Chaves obrigatórias** — `obter_obrigatorio(chave)` lança `ConfigChaveAusenteError` quando a chave não existe.

> **Terminologia (ver ADR-0001):** "local" designa exclusivamente o `config.local.json`, a configuração **por máquina**, não versionada. A configuração de cada plugin usa o escopo `PLUGIN`.

As duas implementações compartilham a lógica comum de carregamento, consulta e alteração por meio de uma classe base interna, enquanto mantêm políticas de persistência distintas por escopo.

---

## 4.1 🧭 Hub e interface atual (`main.py`, `core/hub.py`, `core/interface_rich.py`)

- **`main.py`** só monta o `Hub` com a `InterfaceRich`. Ele funciona mesmo quando aberto a partir de outra pasta (por exemplo, por um atalho).
- **Separação lógica × tela:** o `Hub` não imprime nada. Toda entrada e saída passa pelo protocolo `Interface`, e a migração para Textual (seção 5) troca só essa camada.
- **Primeira execução:** sem `dados.caminho` no `config.local.json`, o Hub pergunta o caminho. Enter usa o padrão `../dados`, ao lado do repositório; um caminho relativo é resolvido a partir da raiz; aspas coladas do Windows são aceitas. Se a pasta não puder ser criada, a pergunta se repete. Se a pasta salva tiver sido apagada, é recriada.
- **`config.json` (global):** `atualizacao.remoto` (padrão `origin`) e `atualizacao.branch` (padrão `main`). O `config.local.json` pode sobrepor essas duas chaves por máquina. Isso não pode ser feito no `config.json`, que é versionado e seria revertido pelo `reset --hard`.
- **Identificação da instalação (ADR-0004):** o título do menu mostra a versão oficial (`FabricaCLI v0.01`). Commit, branch, remoto e pastas ficam no `[D] Diagnóstico` e no `logs/atualizacoes.log`.
- **Menu principal:** plugins numerados, `[A] Atualizar Sistema` (com 🔔 quando há novidade), `[E] Plugins com erro` (só quando há erros) e `[S] Sair`. O cabeçalho mostra o aviso de atualização, o modo offline ou o erro de verificação, e quantos plugins estão ocultos por incompatibilidade.
- **Menu do plugin:** `[1] Executar` ou os itens de `opcoes_execucao`, `[M] Ver manual` (só com `README.md`) e `[V] Voltar`. Antes de executar, o Hub chama `preparar_pastas()`. Exceção, `sys.exit()` ou Ctrl+C dentro do plugin voltam ao menu com a mensagem e o traceback.
- **Atualizar Sistema:** pede confirmação e exibe o resultado (commits, plugins novos e removidos, dependências e saída do pip em caso de falha). Depois recarrega os plugins. Se a atualização mexeu em código do núcleo (`.py` fora de `plugins/`), avisa e oferece sair para reiniciar.

## 5. 🖥️ Interface do Usuário — Direção Futura

### Referência: Zellij

Visual de referência: painéis com bordas, navegação fluida por teclado e mouse, barra de atalhos.

### Framework escolhido: Textual

Biblioteca Python (dos mesmos criadores do Rich, já usado no projeto) para construir TUIs completas — suporta mouse, teclado, painéis, abas, temas via CSS.

### Conceitos-chave

| Conceito | Papel | Equivalente no Fabrica |
|---|---|---|
| `App` | A aplicação inteira, controla o terminal | Substitui o loop principal do `main.py` |
| `Screen` | Uma "página" completa, empilhável (push/pop) | Menu principal, tela de cada plugin |
| `Widget` | Componentes visuais (botão, texto, lista) | Itens de menu, barra de progresso, manual |
| CSS (`.tcss`) | Arquivo de estilo, separado do código | Cores, bordas, tema visual estilo Zellij |

> Migração de arquitetura, não só de estilo: o `main.py` atual (`input()`/`print()`) precisará ser reestruturado como uma `App` com `Screens`. Fica para uma fase posterior, depois que o núcleo e o contrato de plugin estiverem estáveis.

---

## 6. 🚧 Decisões em aberto

- **Repositório**: privado, no GitHub/GitLab (nuvem) — confirmado. Método de autenticação (SSH vs. Personal Access Token) ainda não decidido.
- **Hook `pre-push`** para reforçar a política de `CHANGELOG.md` obrigatório — evolução futura, não bloqueia o início.
- **Assinatura de código / distribuição fora da sala de configuração** — descartado por ora, cenário de uso é controlado.

---

## 7. 📈 O que muda em relação à v1

- Contrato `BasePlugin` ganha `pasta_entrada`, `pasta_saida`, `extensoes_aceitas`, `opcoes_execucao`.
- `core/updater.py` deixa de fazer `git pull` automático silencioso — passa a fazer `fetch` automático (só verifica) + `reset --hard` sob ação manual do usuário, com changelog.
- Cada plugin ganha seu próprio `requirements.txt` opcional, instalado no ambiente único durante a atualização.
- Configuração se divide em `config.json` (versionado) e `config.local.json` (não versionado).
- Interface planejada para migrar de Rich (menu de texto) para Textual (TUI completa).