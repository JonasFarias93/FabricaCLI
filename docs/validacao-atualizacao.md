# Validação do sistema de atualização em ambiente controlado

Etapa formal de validação, a ser concluída antes de considerar o sistema pronto.

## Objetivo

Confirmar, numa instalação independente, que o FabricaCLI:

1. **detecta automaticamente** uma nova versão ao abrir (🔔 no menu, sem aplicar nada);
2. **aplica a atualização** quando o usuário escolhe `[A] Atualizar Sistema`;
3. disponibiliza o plugin novo no menu, sem reiniciar, e o executa a partir da **própria cópia**.

> Pela especificação v2 (seção 2), a verificação é automática e a aplicação é manual. Os dois comportamentos são validados separadamente: o item 1 é o cenário B e o item 2 é o cenário C.

## Rodadas

| Rodada | Onde | O que valida a mais |
|---|---|---|
| 1 | Mesmo computador do desenvolvimento, cópia em outra pasta do HD | Independência das instalações, identificação (pasta/commit/origem), detecção, aplicação manual e carregamento do plugin pela cópia |
| 2 | Outro computador, de preferência **sem Python e sem Git instalados** (`where python` e `where git` não encontram nada) | Credenciais Git, máquina sem dependências e condições reais da operação |

Na rodada 1, abra a cópia sempre pelo `FabricaCLI.bat`, **nunca** com o Python do ambiente de desenvolvimento. Na rodada 2, o plugin de teste já estará no repositório: publique uma nova versão dele (por exemplo, `versao = "1.0.1"`) no passo 4.

## Pré-requisitos

- **Máquina de quem publica:** o ambiente de desenvolvimento (Conda) com internet. É só nela que se usa Conda.
- **Máquina de teste:** **nada instalado**. A cópia roda com o Python e o Git embutidos no pacote (ADR-0003). Não use Conda nem `python` do sistema para abrir a cópia: isso esconderia justamente a falha que este teste precisa detectar.
- Se o repositório for privado: no primeiro "Atualizar Sistema", o Git embutido pode abrir a janela de login do GitHub (veja `docs/distribuicao.md`).

## Passo a passo

### 1. Preparar a versão inicial

Anote o commit atual da `dev` (no GitHub, ou com `git ls-remote origin dev`).

Commit inicial: `__________`

### 2. Gerar o pacote e criar a cópia independente

No projeto de desenvolvimento:

```bash
python scripts/montar_pacote.py --plataforma windows --branch dev --branch-atualizacao dev
```

No Linux, use `--plataforma linux`, extraia o `.tar.gz` e abra pelo `FabricaCLI.sh` (ver `docs/distribuicao.md`).

Descompacte `dist/FabricaCLI-<commit>-windows.zip` em `D:\teste\` (vai criar `D:\teste\FabricaCLI\`).

- [ ] A montagem terminou com "Pronto" e o `<commit>` do nome do zip é o do passo 1
- [ ] Existem `D:\teste\FabricaCLI\python\python.exe` e `D:\teste\FabricaCLI\git\cmd\git.exe`
- [ ] Existe `D:\teste\FabricaCLI\config.local.json` com `"branch": "dev"`
- [ ] A montagem mostrou "Pacote vai se atualizar por HTTPS" (se o seu `origin` for SSH). Uma instalação apontando para `git@github.com:` falha na sala com `Permission denied (publickey)`

> O `config.local.json` aponta a cópia para a `dev`. **Não** altere o `config.json` da cópia: ele é versionado e voltaria para `main` no primeiro `reset --hard`. O `config.local.json` está no `.gitignore`, sobrevive às atualizações e tem prioridade sobre o `config.json`.

### 3. Abrir a cópia pelo inicializador

Dê dois cliques em `D:\teste\FabricaCLI\FabricaCLI.bat`. Pelo terminal, rode a partir de uma pasta neutra, **nunca** de dentro da pasta de desenvolvimento:

```bat
cd C:\
D:\teste\FabricaCLI\FabricaCLI.bat
```

Na primeira execução, informe uma pasta de dados de teste (ex.: `D:\teste\dados`). O título do menu deve mostrar a **versão** (ADR-0004):

```text
FabricaCLI v0.01
```

Abra `[D] Diagnóstico` e confira os dados técnicos, que não aparecem no menu habitual:

- [ ] "Instalação" é a pasta da cópia (não a do projeto de desenvolvimento)
- [ ] "Commit" começa com o commit do passo 1
- [ ] "Atualiza de" é `origin/dev`
- [ ] "Repositório" começa com `https://`
- [ ] "Python" aponta para o `python` **dentro** da cópia
- [ ] Menu sem 🔔
- [ ] **Teste negativo do inicializador:** renomeie `python\` para `python_x\`, abra o `FabricaCLI.bat` e confirme que ele **para** com "Python embutido não encontrado". Depois volte o nome para `python\`.

Saia com `[S]`.

### 4. Publicar uma atualização

No repositório de desenvolvimento, publique na `dev` o plugin de teste `plugins/teste_atualizacao/` (modelo abaixo). Anote o commit novo.

Commit publicado: `__________`

### 5. Cenário B: detecção automática

Abra a cópia de novo pelo `FabricaCLI.bat` (como no passo 3).

- [ ] Menu mostra **🔔 Atualização disponível**: `nova revisão de v0.01` (mesma versão, commit novo) ou `v0.01 → v0.02` (versão nova)
- [ ] O plugin "Teste de Atualização" **ainda não** aparece
- [ ] No `[D] Diagnóstico`, o commit **ainda é o antigo** (nada foi aplicado)

### 6. Cenário C: atualização manual

Escolha `[A] Atualizar Sistema` e confirme com `s`.

- [ ] O resumo mostra `Atualização concluída: v0.01 → v0.02` (ou `v0.01 (nova revisão)`) e a mensagem do commit do plugin, **sem hash**
- [ ] "Plugins novos: teste_atualizacao"
- [ ] Ao voltar ao menu: 🔔 sumiu, o título mostra a versão nova e o plugin aparece **sem reiniciar**
- [ ] No `[D] Diagnóstico`: o commit é o novo, e o histórico mostra a atualização com versões e commits
- [ ] Existe `logs\atualizacoes.log` na pasta da cópia, com uma linha dessa atualização

### 7. Confirmar que o código vem da cópia

Execute o plugin "Teste de Atualização". Ele mostra de onde foi carregado:

- [ ] "Plugin carregado de" aponta para `D:\teste\FabricaCLI\plugins\teste_atualizacao`
- [ ] "Núcleo carregado de" aponta para `D:\teste\FabricaCLI\core`
- [ ] "Python" aponta para `D:\teste\FabricaCLI\python\python.exe` (o embutido, não um Python do sistema)
- [ ] `D:\teste\dados\teste_atualizacao\saida\prova.txt` foi criado

### 8. Cenários de borda (opcional, recomendado)

- [ ] **Offline:** com a rede desligada, a cópia abre normalmente, com o aviso "Modo offline" ou de erro de verificação
- [ ] **Alteração local descartada:** edite um arquivo versionado na cópia, publique outro commit e atualize. A edição deve sumir, e o `config.local.json` e a pasta de dados devem continuar intactos

## Modelo do plugin de teste

`plugins/teste_atualizacao/main.py`:

```python
import sys
from datetime import datetime
from pathlib import Path

import core.base_plugin
from core.base_plugin import BasePlugin


class TesteAtualizacao(BasePlugin):
    nome = "Teste de Atualização"
    descricao = "Mostra de onde o FabricaCLI está rodando (validação do updater)"
    versao = "1.0.0"

    def executar(self, opcao=None):
        nucleo = Path(core.base_plugin.__file__).resolve().parent
        linhas = [
            f"Plugin carregado de: {self.pasta_plugin}",
            f"Núcleo carregado de: {nucleo}",
            f"Python: {sys.executable}",
            f"Executado em: {datetime.now():%d/%m/%Y %H:%M:%S}",
        ]
        print("\n".join(linhas))
        (self.pasta_saida / "prova.txt").write_text("\n".join(linhas), encoding="utf-8")
```

## Resultado

| Cenário | Rodada 1 (mesmo computador) | Rodada 2 (outro computador) | Observações |
|---|---|---|---|
| A — instalação independente | | | |
| B — detecção automática | | | |
| C — atualização manual | | | |
| Borda — offline | | | |
| Borda — alteração local | | | |

Rodada 1 — validado por: ________ Data: ________ Commits: `______` → `______`

Rodada 2 — validado por: ________ Data: ________ Commits: `______` → `______`
