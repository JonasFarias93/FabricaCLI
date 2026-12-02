# Changelog

Todas as mudanças relevantes deste projeto serão documentadas neste arquivo.

O formato segue as recomendações de Keep a Changelog, adaptado às necessidades do FabricaCLI.

Versões seguem o ADR-0004 (`v<maior>.<menor>`, ex.: v0.01). A data é gravada por `scripts/publicar_versao.py` na publicação.

---

## [Não lançado]

### Corrigido

- **Pendrive/HD FAT nos PDVs:** o `FabricaCLI.sh` parava em "O Python embutido existe, mas não pode ser executado" mesmo depois de `remount,exec`, porque a montagem automática do FAT (`showexec`) deixa o `python3` sem permissão de execução. Agora o Python é iniciado pelo carregador do sistema (`ld-linux`), sem precisar remontar: basta `sudo bash .../FabricaCLI.sh`, como no `coleta_mac.sh`. O `pip` da atualização passa pelo mesmo carregador (`core.utils.comando_python()`). Para `noexec` de verdade, a mensagem agora mostra o comando que funciona no FAT (`umount` + `mount` com `fmask`).

### Adicionado

- **Padrão obrigatório de plugins para o pendrive/HD** (`plugins/README.md` e especificação, seção 3): chamar o próprio Python com `comando_python()`, scripts da pasta do plugin pelo interpretador (`bash script.sh`), dados só na pasta de dados. O `tests/test_padrao_plugins.py` verifica todos os plugins na esteira.
- ADR-0003 (adendo de 02/12/2026), roteiro de validação de campo e roadmap atualizados.

### Alterado

- Os inicializadores (`FabricaCLI.sh` e `FabricaCLI.bat`) explicam o motivo de "Python embutido não encontrado": pacote do outro sistema (ex.: pacote Windows rodado no Linux), clone do repositório ou pasta `python` incompleta (inclusive `python.exe` removido pelo antivírus).

### Corrigido

- A verificação automática da `main` falhou na publicação da v0.02 por causa de um teste (`test_main.py`) que fixava o texto "FabricaCLI v0.01". O teste agora lê a versão do `VERSION`. O FabricaCLI v0.02 em si estava correto.
- `publicar_versao.py` passa a rodar os testes **com a versão nova já gravada** (VERSION e CHANGELOG), antes do commit e da tag. Se falharem, tudo é desfeito e nada é publicado.

## [v0.02] - 2026-11-30

### Adicionado

- **Verificação automática no GitHub** (`.github/workflows/verificacao.yml`): a cada envio para a `main` ou a `dev`, roda os testes e o `scripts/verificar_versao.py`. Na `main`, falha se a tag da versão não apontar para o commit atual, ou seja, se algo entrou sem passar pela esteira. Na `dev`, falha se a versão em uso não tiver tag.
- `publicar_versao.py`: sem a seção da versão no CHANGELOG, transforma o `[Não lançado]` nela e cria um novo vazio (recusa se não houver nada a publicar). Branch e tag vão juntas num único envio (`--atomic`).
- Identidade visual: logo FABRICA CLI com a versão **sempre acima do menu principal**, na abertura e a cada volta ao menu. Se o logo não couber com o menu na altura da tela, usa uma faixa compacta; em tela mínima, mostra só o menu. Em terminal estreito, o logo vira o nome em texto. Os menus dos plugins ficam sem o logo.
- Opção `[?] Sobre o FabricaCLI`, com o texto completo do projeto (sobre, como funciona, propósito, reconhecimento e desenvolvimento), paginado conforme a altura da tela, sem cortar seções (`core/identidade.py`). O indicador "Verificando atualizações…" aparece durante a verificação.
- A saída dos plugins aparece numa **caixa própria**, com borda verde, separada do menu azul. Mensagens, textos e QR do plugin ficam dentro dela; o "concluído" e o "Pressione Enter" ficam fora. A caixa é desenhada antes de cada pergunta do plugin.
- `FalhaConhecida` (`core.base_plugin`): falha prevista pelo plugin, mostrada pelo Hub só com a mensagem, sem traceback.
- Plugin oficial `coleta_mac`, adaptado do `pdv-toolkit/qr-code` (infra-automation):
  - coleta só o MAC da **placa de rede com fio**: o Wi-Fi e as interfaces virtuais são ignorados pelo que o Linux informa, e não pelo nome;
  - QR code em ASCII sem `:`;
  - CSV com as mesmas colunas de antes;
  - opção **Consultar MACs coletados**, com lista por data/hora, paginada, que mostra o QR de novo.
- ADR-0005: plugins usam a interface do FabricaCLI (`self.ui`: escolher, mensagem, confirmar, mostrar_texto, pausar). Os protocolos foram movidos para `core/interface.py`.
- Modo pendrive (uso de campo nos PDVs):
  - pacote Linux sem links simbólicos e sem pastas desnecessárias (`share/`, `include/`);
  - verificação de nomes que colidem por maiúsculas/minúsculas;
  - pasta de dados salva como caminho relativo (`../dados`) quando fica ao lado da instalação;
  - Git com `safe.directory` (pendrive com `sudo`) e `core.filemode=false` nos dois pacotes;
  - inicializador avisa quando o pendrive está montado com `noexec`.

### Corrigido

- `coleta_mac`: o QR é gerado **antes** de gravar o CSV, para que uma coleta não seja registrada sem o técnico ver o QR. Sem a biblioteca `qrcode`, aparece uma mensagem clara, sem traceback.
- Confirmação do `[A]` aparecia duplicada quando havia teclas digitadas antes da pergunta. Agora a digitação antecipada é descartada, para que um "s" digitado antes da hora não confirme sozinho, e uma resposta inválida mostra "Responda s ou n".
- Atualização sem mudança não entra mais no histórico.
- Falha **durante** o `reset` não diz mais "Nada foi alterado": orienta a rodar o `[A]` de novo.
- Caminho relativo da pasta de dados era lido a partir da pasta atual, e não da instalação.

## [v0.01] - 2026-11-30

### Adicionado

- Versão oficial do FabricaCLI (ADR-0004): arquivo `VERSION` (v0.01), versão no título do menu e nas mensagens de atualização (`v0.01 → v0.02`). O commit sai da interface habitual.
- Opção `[D] Diagnóstico`, com commit, branch, repositório, pastas, Python, Git, sistema, plugins e histórico de atualizações.
- Log de atualizações em `logs/atualizacoes.log` (ignorado pelo Git).
- `scripts/publicar_versao.py`: esteira de produção (testes, CHANGELOG, VERSION, tag anotada e publicação).
- Estrutura inicial do projeto.
- README inicial.
- Estrutura da documentação.
- Definição da arquitetura base.
- Contrato inicial de plugins.
- Política de atualização do sistema.
- Definição da estratégia de configuração local e global.
- Implementação do ConfigManager global e de plugin, com suporte a chaves aninhadas, valores padrão, chaves obrigatórias e persistência específica por escopo.
- ADR-0001: terminologia dos escopos de configuração.
- Contrato `BasePlugin` v2 (`core/base_plugin.py`): identidade, pastas de trabalho fora do Git (`pasta_entrada`, `pasta_saida`, `preparar_pastas`, `listar_arquivos_entrada` com filtro por `extensoes_aceitas`), `opcoes_execucao` e `suporta_sistema_atual()`.
- `core/plugin_loader.py`: descoberta automática de plugins, tolerante a falhas (erros isolados por plugin), filtro por sistema operacional e recarga sem reiniciar.
- `core/updater.py`: verificação automática de atualização (teste de conexão + `git fetch`, sem aplicar) e atualização manual com `reset --hard`, changelog de commits, detecção de plugins novos/removidos e instalação das dependências do núcleo e dos plugins.
- `main.py` e `core/hub.py`: ponto de entrada e orquestração, com primeira execução (pasta `dados/` salva no `config.local.json`), menu principal, menu de plugin com sub-menu de opções e manual, lista de plugins com erro e fluxo "Atualizar Sistema" com recarga de plugins e aviso de reinício.
- `core/interface_rich.py`: interface de terminal com Rich, isolada do Hub.
- `ConfigManagerMaquina` / `Escopo.MAQUINA` para o `config.local.json` (ADR-0002).
- `ResultadoAtualizacao.arquivos_alterados` e `requer_reinicio`.
- `config.json` com as configurações de atualização (`remoto`, `branch`), `requirements.txt` do núcleo (`rich>=13`) e `plugins/README.md`.
- Teste de ponta a ponta executando `main.py` com a interface real.
- `config.local.json` pode sobrepor `atualizacao.branch`/`atualizacao.remoto` por máquina (ex.: máquina de teste na `dev`).
- Linha de identificação da instalação no menu principal (pasta, commit, branch local e origem da atualização), via `Updater.descrever()`.
- Roteiro formal de validação do sistema de atualização (`docs/validacao-atualizacao.md`).
- Distribuição portátil para Windows (ADR-0003): `scripts/montar_pacote.py` gera um `.zip` com o repositório, o Python embeddable 3.14.10 (com pip e dependências) e o MinGit 2.56.0.4, conferindo o SHA-256 dos downloads. Inclui o inicializador `FabricaCLI.bat`, que usa só o Python embutido, e `docs/distribuicao.md`.
- `montar_pacote.py` monta numa pasta temporária e grava só o `.zip` na saída, para funcionar no WSL com saída em `/mnt/<drive>`. O clone do pacote usa `core.filemode=false`.
- O pacote sempre aponta para o repositório por HTTPS, mesmo quando quem publica usa SSH (encontrado na validação: `Permission denied (publickey)` no Windows).
- Plugin `teste_atualizacao`, usado na validação do sistema de atualização (`docs/validacao-atualizacao.md`).
- Pacote Linux (`FabricaCLI-<commit>-linux.tar.gz`) com Python portátil 3.14.7 (python-build-standalone) e inicializador `FabricaCLI.sh`. O Git do sistema é pré-requisito. O `montar_pacote.py` ganha `--plataforma windows|linux|todas`, e os pacotes passam a se chamar `-windows.zip` e `-linux.tar.gz`.
- Updater usa o Git embutido (`git/cmd/git.exe`) quando existe. A verificação da abertura tem limite de 10s e nunca abre janela de login.
- `core/utils.py`: `definir_caminho_dados()` / `caminho_dados()` para registrar a pasta de dados de trabalho, e `sistema_atual()`.

### Alterado

- Updater bloqueia a atualização quando a branch local é diferente da configurada (ex.: clone na `dev` configurado para a `main`), em vez de substituir a branch local. Encontrado na validação de 30/11/2026. O `montar_pacote.py` recusa `--branch` e `--branch-atualizacao` diferentes.
- README e roteiro de validação separam desenvolvimento (Conda) de instalação (pacote portátil). O ambiente de desenvolvimento passa a usar Python 3.14.
- `ConfigManagerLocal` renomeado para `ConfigManagerPlugin` e `Escopo.LOCAL` para `Escopo.PLUGIN` (módulo `core/config/local.py` → `core/config/plugin.py`). O termo "local" passa a designar apenas o `config.local.json` por máquina.
- `config.local.json` adicionado ao `.gitignore`.

### Removido

- Import não utilizado de `Path` em `core/config/base.py`.
