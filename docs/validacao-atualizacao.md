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
| 2 | Outro computador | Credenciais Git e condições reais de uma máquina da operação |

Na rodada 1, abra a cópia sempre a partir de uma pasta neutra, **nunca** de dentro da pasta de desenvolvimento. Na rodada 2, o plugin de teste já estará no repositório: publique uma nova versão dele (por exemplo, `versao = "1.0.1"`) no passo 4.

## Pré-requisitos na máquina de teste

- Git instalado e com acesso ao repositório: o Git Credential Manager já autenticado para HTTPS, ou chave SSH configurada. O updater roda com `GIT_TERMINAL_PROMPT=0`, então **não pergunta senha**: sem credencial salva, a verificação falha e aparece como aviso no menu.
- Ambiente Python do projeto (`conda activate fabricacli`).

## Passo a passo

### 1. Preparar a versão inicial

Anote o commit atual da `dev` (no GitHub, ou com `git ls-remote origin dev`).

Commit inicial: `__________`

### 2. Criar a cópia independente no HD

Use um **clone** (não copie arquivos soltos), já na branch `dev`:

```bash
git clone -b dev https://github.com/JonasFarias93/FabricaCLI.git D:\teste\FabricaCLI
```

### 3. Apontar a cópia para a branch `dev`

Crie `D:\teste\FabricaCLI\config.local.json`:

```json
{
  "atualizacao": { "branch": "dev" }
}
```

> **Não** altere o `config.json` da cópia. Ele é versionado e voltaria para `main` no primeiro `reset --hard`. O `config.local.json` está no `.gitignore`, sobrevive às atualizações e tem prioridade sobre o `config.json`.

Abra a cópia **a partir de uma pasta neutra**, para garantir que nada vem da instalação de desenvolvimento:

```bash
cd C:\
python D:\teste\FabricaCLI\main.py
```

Na primeira execução, informe uma pasta de dados de teste (ex.: `D:\teste\dados`). Confira a primeira linha do menu:

```text
Instalação: D:\teste\FabricaCLI · commit XXXXXXX (dev) · atualiza de origin/dev
```

- [ ] Caminho é o da cópia (não o do projeto de desenvolvimento)
- [ ] Commit igual ao do passo 1
- [ ] Atualiza de `origin/dev`
- [ ] Menu sem 🔔

Saia com `[S]`.

### 4. Publicar uma atualização

No repositório de desenvolvimento, publique na `dev` o plugin de teste `plugins/teste_atualizacao/` (modelo abaixo). Anote o commit novo.

Commit publicado: `__________`

### 5. Cenário B: detecção automática

Abra a cópia de novo (mesmo comando do passo 3).

- [ ] Menu mostra **🔔 atualização disponível**
- [ ] O plugin "Teste de Atualização" **ainda não** aparece
- [ ] O commit na linha "Instalação" **ainda é o antigo** (nada foi aplicado)

### 6. Cenário C: atualização manual

Escolha `[A] Atualizar Sistema` e confirme com `s`.

- [ ] O resumo mostra `antigo → novo` e o commit do plugin de teste
- [ ] "Plugins novos: teste_atualizacao"
- [ ] Ao voltar ao menu: 🔔 sumiu, o commit é o novo e o plugin aparece **sem reiniciar**

### 7. Confirmar que o código vem da cópia

Execute o plugin "Teste de Atualização". Ele mostra de onde foi carregado:

- [ ] "Plugin carregado de" aponta para `D:\teste\FabricaCLI\plugins\teste_atualizacao`
- [ ] "Núcleo carregado de" aponta para `D:\teste\FabricaCLI\core`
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
