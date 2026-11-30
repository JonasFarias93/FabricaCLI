# Distribuição e instalação (Windows)

Decisões e justificativas: [ADR-0003](adr/0003-distribuicao-portatil.md).

## Instalar numa máquina (sem Python, sem Git, sem internet)

1. Copie o arquivo `FabricaCLI-<commit>.zip` para a máquina (pen drive ou pasta de rede).
2. Descompacte numa pasta com permissão de escrita, por exemplo `D:\FabricaCLI\`.
3. Dê dois cliques em **`FabricaCLI.bat`**.
4. Na primeira execução, informe onde guardar a pasta `dados/` (Enter = ao lado da instalação).

Não precisa de administrador nem de instalar nada. Sem internet, o programa abre normalmente e só avisa que não verificou atualizações.

> Se o `FabricaCLI.bat` disser "Python embutido não encontrado", a pasta não veio do pacote (por exemplo, é um clone do repositório). Use o `.zip` gerado pelo script abaixo.

## Gerar o pacote (quem publica)

Requisitos: internet, Git e Python 3.10+ com pip (o ambiente Conda de desenvolvimento serve).

```bash
# versão de produção (branch main)
python scripts/montar_pacote.py

# máquina de teste: empacota a dev e configura a instalação para atualizar da dev
python scripts/montar_pacote.py --branch dev --branch-atualizacao dev
```

O resultado fica em `dist/` (ignorado pelo Git):

```text
dist/
├── _cache/                    ← downloads reaproveitados nas próximas montagens
└── FabricaCLI-<commit>.zip    ← para distribuir
```

A montagem acontece numa pasta temporária do sistema, e só o `.zip` vai para a saída. Por isso a saída pode ficar num drive do Windows visto pelo WSL (ex.: `--saida /mnt/d/pacotes`). Com `--sem-zip`, o script gera a pasta `FabricaCLI/` em vez do zip, mas no WSL use essa opção só numa pasta do Linux.

No WSL, o jeito mais simples de levar o zip ao Windows é `explorer.exe dist`.

O script:

1. baixa o **Python embeddable 3.14.10** e o **MinGit 2.56.0.4** e confere o **SHA-256** (se o hash não bater, interrompe sem montar nada);
2. clona o repositório na branch escolhida (com `core.filemode=false`, porque o NTFS não guarda o bit de execução);
3. extrai o Python em `python/` e ajusta o `python314._pth` para usar `Lib\site-packages`;
4. instala o **pip** e as dependências do núcleo e dos plugins (wheels para Windows 64-bit);
5. extrai o MinGit em `git/`;
6. grava o `config.local.json` (só com `--branch-atualizacao`) e gera o `.zip`.

Outras opções: `python scripts/montar_pacote.py --ajuda`.

## Trocar a versão do Python ou do MinGit

1. Atualize as constantes `PYTHON` e `MINGIT` em `scripts/montar_pacote.py`, com versão, URL e **SHA-256 copiado da página oficial**.
2. Atualize o ADR-0003 e o `environment.yml`.
3. Gere um pacote novo e redistribua. O updater **não** atualiza o Python nem o Git.

## Credenciais do repositório

O pacote **sempre se atualiza por HTTPS**. Se quem publica clona por SSH (`git@github.com:...`), o script clona com o acesso SSH dessa pessoa, mas grava `https://github.com/...` como `origin` do pacote. As máquinas da sala não têm chave SSH.

O MinGit inclui o Git Credential Manager. Se o repositório for privado, o primeiro "Atualizar Sistema" de cada máquina pode abrir a janela de login do GitHub. A credencial fica salva no Windows. A verificação da abertura **nunca** abre essa janela: sem credencial, ela só mostra um aviso.
