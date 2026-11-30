# ADR-0003 — Distribuição portátil (Python e Git embutidos)

- **Status:** Aceito
- **Data:** 2026-11-30
- **Detalha:** especificação técnica v2, seção 1 (Distribuição e Empacotamento)

## Contexto

A especificação v2 exige que o FabricaCLI **funcione numa máquina recém-formatada, sem Python e sem internet, sem instalação e sem administrador**, usando o Python *embeddable* oficial no Windows.

Uma verificação do repositório (30/11/2026) mostrou que isso não estava implementado: não havia pasta `python/`, script de montagem nem inicializador. A verificação mostrou também uma lacuna que a especificação não cobria: **o sistema de atualização depende do Git**, que uma máquina recém-formatada também não tem.

Além disso, o README e o roteiro de validação descreviam a execução pelo ambiente Conda, sem separar desenvolvimento de instalação.

## Decisões

### 1. Regra de verificação de atualização

- A verificação acontece **somente quando o programa é aberto**. Não há tarefa agendada, serviço em segundo plano nem verificação periódica.
- **Com internet:** verifica e mostra o 🔔 se houver novidade, sem aplicar nada.
- **Sem internet** (ou sem Git, ou sem credencial): o programa **abre e funciona assim mesmo**, só com um aviso no menu.
- A verificação da abertura tem **limite de 10s** e **nunca pede login**, nem por janela do Git Credential Manager (`GCM_INTERACTIVE=never`). O "Atualizar Sistema", acionado pelo usuário, tem limite de 60s e pode pedir login.

### 2. Python e Git embutidos, fora do repositório

```text
FabricaCLI/
├── FabricaCLI.bat     ← inicializador (versionado)
├── main.py, core/, plugins/, config.json ...   (versionados)
├── config.local.json  ← por máquina (ignorado)
├── python/            ← Python embeddable + dependências (ignorado)
└── git/               ← MinGit (ignorado)
```

- `python/` e `git/` ficam no `.gitignore`, então **não entram no repositório**. Binários no Git incham o histórico para sempre, e cada troca de versão somaria dezenas de MB.
- Por serem ignoradas, o `reset --hard` das atualizações **não toca** nessas pastas.
- Elas chegam à máquina por um **pacote de instalação** (`.zip`), gerado por `scripts/montar_pacote.py`.

### 3. Pacote de instalação

O script `scripts/montar_pacote.py` roda na máquina de quem publica (com internet) e gera `FabricaCLI-<commit>.zip`, contendo:

1. o **clone** do repositório (com `.git`, apontando para o remoto oficial), na branch escolhida;
2. o **Python embeddable** em `python/`, com o `._pth` ajustado para usar `Lib\site-packages`;
3. o **pip** e todas as dependências do núcleo e dos plugins, já instalados em `python/Lib/site-packages`;
4. o **MinGit** em `git/`;
5. opcionalmente, um `config.local.json` com a branch de atualização (para máquinas de teste).

Instalar = **descompactar e dar dois cliques em `FabricaCLI.bat`**. A primeira execução funciona **sem internet**. A internet só é necessária para atualizar, e nesse momento o `pip` instala dependências novas no `python/` da própria instalação.

Os arquivos baixados são conferidos por **SHA-256**. Se o hash não bater, a montagem é interrompida.

### 4. Versões fixas

| Componente | Versão | Observação |
|---|---|---|
| Python embeddable | **3.14.10** (64-bit) | Série 3.14: estável e madura. O `environment.yml` de desenvolvimento passa para 3.14 |
| MinGit | **2.56.0.4** (64-bit) | Inclui o Git Credential Manager (credencial salva no Windows) |

Trocar de versão = alterar as constantes do script, montar um pacote novo e redistribuir. **O updater não atualiza o Python nem o Git.**

### 5. Inicializador

`FabricaCLI.bat` executa `python\python.exe main.py` **da própria pasta**. Se `python\` não existir, ele **para com uma mensagem clara**, sem recorrer a um Python instalado no sistema. Assim uma instalação incompleta não passa despercebida.

O updater usa o `git\cmd\git.exe` da própria instalação quando existe. Caso contrário, usa o Git do `PATH` (o caso do ambiente de desenvolvimento).

### 6. Desenvolvimento × instalação

- **Desenvolvimento:** Conda (`environment.yml`) e `python main.py`, como hoje.
- **Instalação na sala:** só o pacote. Nada de Conda ou Python do sistema.

O README e o roteiro de validação passam a separar os dois casos.

## Alternativas consideradas

- **Versionar `python/` no repositório:** a instalação seria um simples clone, mas o repositório ficaria com dezenas de MB de binários para sempre. Também foi descartada porque o clone exigiria Git na máquina, justamente o que ela não tem.
- **Recorrer ao Python do sistema quando `python/` não existe:** esconderia exatamente a falha que a distribuição portátil existe para evitar.
- **Exigir o Git instalado:** contradiz "funcionar em máquina recém-formatada, sem administrador".

## Consequências

- Uma máquina nova recebe o `.zip` (pen drive ou pasta de rede) e funciona sem internet.
- Atualizações de código e de plugins continuam pelo updater. Mudanças de Python ou Git exigem um pacote novo.
- **Em aberto (da especificação, seção 6):** autenticação no repositório. O MinGit usa o Git Credential Manager, então, se o repositório for privado, cada máquina precisa de um login, feito uma vez no "Atualizar Sistema". A validação em outro computador (rodada 2 de `docs/validacao-atualizacao.md`) deve confirmar esse fluxo.
- Só Windows 64-bit nesta versão. No Linux, segue valendo o Python do sistema (especificação v2, seção 1).
