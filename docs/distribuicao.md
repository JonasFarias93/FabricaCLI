# Distribuição e instalação (Windows e Linux)

Decisões e justificativas: [ADR-0003](adr/0003-distribuicao-portatil.md).

A instalação é feita **uma vez por máquina**. Depois disso, a própria instalação se atualiza pelo repositório (`[A] Atualizar Sistema`). Um pacote novo só é necessário quando trocamos a versão do Python ou do MinGit.

| | Windows 64-bit | Linux x86_64 |
|---|---|---|
| Pacote | `FabricaCLI-<commit>-windows.zip` | `FabricaCLI-<commit>-linux.tar.gz` |
| Python | embutido (embeddable 3.14.10) | embutido (python-build-standalone 3.14.7) |
| Git | embutido (MinGit) | **do sistema** (pré-requisito) |
| Inicializador | `FabricaCLI.bat` | `FabricaCLI.sh` |

## Instalar no Windows (sem Python, sem Git, sem internet)

1. Copie `FabricaCLI-<commit>-windows.zip` para a máquina (pen drive ou pasta de rede).
2. Descompacte numa pasta com permissão de escrita, por exemplo `D:\FabricaCLI\`.
3. Dê dois cliques em **`FabricaCLI.bat`**.
4. Na primeira execução, informe onde guardar a pasta `dados/` (Enter = ao lado da instalação).

## Instalar no Linux (sem Python, sem internet; com Git)

1. Garanta que o Git está instalado: `git --version`. Se não estiver, instale com o gerenciador da distribuição (ex.: `sudo apt install git`). Esse é o único pré-requisito, e só é necessário para atualizar: sem Git, o programa funciona, mas não se atualiza.
2. Copie `FabricaCLI-<commit>-linux.tar.gz` para a máquina e extraia **na máquina de destino**:
   ```bash
   tar xzf FabricaCLI-<commit>-linux.tar.gz -C ~/
   ```
3. Execute:
   ```bash
   ~/FabricaCLI/FabricaCLI.sh
   ```
4. Na primeira execução, informe onde guardar a pasta `dados/`.

### Rodar direto do pendrive (Linux)

É o uso de campo nos PDVs, igual ao `pdv-toolkit` de antes. O pacote Linux já vem preparado para pendrive FAT32/exFAT: sem links simbólicos e sem nomes que colidem por maiúsculas/minúsculas.

1. Extraia o pacote **no pendrive**, a partir de uma máquina Linux ou do WSL:
   ```bash
   tar --no-same-owner --no-same-permissions -xzf FabricaCLI-<commit>-linux.tar.gz -C /caminho/do/pendrive
   ```
   As opções `--no-same-*` evitam avisos de permissão, que o FAT não guarda.
2. No PDV, monte o pendrive e rode, como hoje:
   ```bash
   sudo bash /caminho/do/pendrive/FabricaCLI/FabricaCLI.sh
   ```
3. Na primeira execução, aceite a pasta de dados padrão (Enter): ela fica **no próprio pendrive**, ao lado da instalação. O caminho é salvo como `../dados`, então o pendrive pode ser montado em `/mnt` numa máquina e em `/media/...` em outra que o FabricaCLI continua achando a mesma pasta e o mesmo CSV.

Não é preciso remontar o pendrive. O FAT não guarda permissão de execução, e a montagem automática do Linux (opção `showexec`) deixa o `python3` embutido sem o bit `x`. Nesse caso o `FabricaCLI.sh` inicia o Python pelo carregador do sistema (`ld-linux-x86-64.so.2`), que só precisa ler o arquivo, do mesmo jeito que o `bash` lê o `.sh`. O FabricaCLI usa o mesmo caminho quando chama o próprio Python (ex.: `pip` na atualização).

Só se a montagem tiver `noexec` de verdade (raro na montagem automática) aparece "foi montado com 'noexec'". Aí o inicializador mostra o comando para desmontar e montar de novo com `exec,fmask=0022,dmask=0022`. Um simples `remount,exec` não basta no FAT, porque a máscara de permissões só muda numa montagem nova.

### "Python embutido não encontrado"

Cada pacote traz o Python de **um** sistema, mas os dois inicializadores (`.bat` e `.sh`) vão em todos. O inicializador diz qual é o caso:

| Mensagem | O que fazer |
|---|---|
| "pacote para WINDOWS" (no Linux) ou "pacote para LINUX" (no Windows) | Use o pacote do sistema certo: `-linux.tar.gz` no Linux e `-windows.zip` no Windows |
| "clone do repositório" | Para desenvolver: `conda activate fabricacli && python main.py`. Para instalar: use o pacote |
| "pasta python incompleta" | Extraia o pacote de novo. No Windows, confira se o antivírus removeu o `python.exe` |

Nos dois sistemas: não precisa de administrador, e sem internet o programa abre normalmente, só avisando que não verificou atualizações. Se o inicializador disser "Python embutido não encontrado", a pasta não veio do pacote (por exemplo, é um clone do repositório).

## Gerar os pacotes (quem publica)

Requisitos: internet, Git e Python 3.10+ com pip. Use o ambiente de desenvolvimento: `conda activate fabricacli`. O `python3` do sistema costuma não ter pip, e o script avisa antes de começar. **O pacote Linux precisa ser gerado no Linux ou no WSL**, porque o Windows não preserva os links simbólicos e as permissões de execução. No Windows, o script gera só o pacote Windows.

```bash
# produção (branch main), Windows e Linux
python scripts/montar_pacote.py

# só uma plataforma
python scripts/montar_pacote.py --plataforma windows
python scripts/montar_pacote.py --plataforma linux

# máquina de teste: empacota a dev e configura a instalação para atualizar da dev
python scripts/montar_pacote.py --branch dev --branch-atualizacao dev
```

O resultado fica em `dist/` (ignorado pelo Git):

```text
dist/
├── _cache/                              ← downloads reaproveitados nas próximas montagens
├── FabricaCLI-<commit>-windows.zip
└── FabricaCLI-<commit>-linux.tar.gz
```

A montagem acontece numa pasta temporária do sistema, e só o arquivo compactado vai para a saída. Por isso a saída pode ficar num drive do Windows visto pelo WSL (ex.: `--saida /mnt/d/pacotes`). No WSL, o jeito mais simples de abrir a pasta no Windows é `explorer.exe dist`.

O script, para cada plataforma:

1. baixa o Python portátil (e, no Windows, o MinGit) e confere o **SHA-256**. Se o hash não bater, interrompe sem montar nada;
2. clona o repositório na branch escolhida e grava o endereço do pacote como **HTTPS**;
3. instala o Python em `python/`. No Windows, também ajusta o `python314._pth` para usar `Lib\site-packages` e usa `core.filemode=false`, porque o NTFS não guarda o bit de execução;
4. instala o **pip** e as dependências do núcleo e dos plugins (wheels da plataforma alvo);
5. no Windows, extrai o MinGit em `git/`;
6. grava o `config.local.json` (só com `--branch-atualizacao`) e compacta: `.zip` para Windows, `.tar.gz` para Linux (preserva permissões e links).

Outras opções: `python scripts/montar_pacote.py --ajuda`.

## Trocar a versão do Python ou do MinGit

1. Atualize as constantes `PYTHON_WINDOWS`, `PYTHON_LINUX` ou `MINGIT` em `scripts/montar_pacote.py`, com versão, URL e **SHA-256 copiado da fonte oficial**: a página da versão no python.org, o `SHA256SUMS` da release do python-build-standalone ou a página da release do Git for Windows.
2. Mantenha Windows e Linux na **mesma série** do Python (hoje, 3.14).
3. Atualize o ADR-0003 e o `environment.yml`.
4. Gere pacotes novos e redistribua. O updater **não** atualiza o Python nem o Git.

## Credenciais do repositório

O pacote **sempre se atualiza por HTTPS**. Se quem publica clona por SSH (`git@github.com:...`), o script clona com o acesso SSH dessa pessoa, mas grava `https://github.com/...` como `origin` do pacote. As máquinas da sala não têm chave SSH.

- **Windows:** o MinGit inclui o Git Credential Manager. Se o repositório for privado, o primeiro "Atualizar Sistema" de cada máquina pode abrir a janela de login do GitHub, e a credencial fica salva no Windows.
- **Linux:** usa a configuração de credenciais do Git do sistema.
- A verificação da abertura **nunca** pede login: sem credencial, ela só mostra um aviso.
