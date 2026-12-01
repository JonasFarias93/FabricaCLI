# ADR-0004 — Versionamento e identificação de versões

- **Status:** Aceito
- **Data:** 2026-11-30
- **Origem:** regra definida pelo mantenedor ("Regra de versionamento e identificação de versões — FabricaCLI")

## Contexto

A interface identificava a instalação pelo **hash do commit** (ex.: `commit 9a3f2fa`), um dado de desenvolvimento que não diz nada ao usuário da sala. Faltava um identificador oficial de entrega, estável e fácil de comunicar ("estou na v0.02").

## Decisões

### 1. Versão oficial

- Formato **`v<maior>.<menor com dois dígitos>`**: `v0.01`, `v0.02`, …, `v0.99`, `v1.00`. A versão inicial é **`v0.01`**.
- Fica no arquivo **`VERSION`**, na raiz do repositório: o identificador oficial do projeto. Leitura e validação em `core/versao.py`.
- É **independente do commit**. Uma alteração de código **não** muda a versão: ela só muda quando uma entrega é aprovada na esteira de produção.
- O antigo número "0.1.0 — Foundation" do README e do CHANGELOG passa a ser a **v0.01**.

### 2. Tags Git

- Toda versão publicada tem uma **tag anotada** com o mesmo nome (`v0.01`, `v0.02`…), criada no commit da versão.
- Tags de versão **nunca são reutilizadas nem movidas**. O script da esteira recusa uma tag que já exista, local ou no remoto.

### 3. Apresentação

| Na interface habitual | Só no Diagnóstico `[D]` e no log |
|---|---|
| `FabricaCLI v0.01` (título do menu) | hash do commit, branch local, ref de atualização |
| 🔔 `Atualização disponível: v0.01 → v0.02` | endereço do repositório, pasta da instalação e dos dados |
| `Atualização concluída: v0.01 → v0.02` e as mensagens das mudanças (sem hash) | Python e Git em uso, sistema, plugins, histórico de atualizações |

Casos especiais:

- Commits novos **sem** troca de versão (ex.: a branch `dev` de uma máquina de teste) aparecem como **"nova revisão de v0.01"**.
- Instalações anteriores a esta regra (sem `VERSION`) aparecem como **"sem versão"** até a primeira atualização.

### 4. Log de atualizações

Cada atualização, e cada falha de atualização, vira uma linha JSON em **`logs/atualizacoes.log`**, na pasta da instalação. A pasta `logs/` é ignorada pelo Git e sobrevive ao `reset --hard`. Cada linha registra data, versões antes e depois, commits antes e depois, ref, mensagens, plugins novos e removidos, dependências e resultado do pip. As 5 últimas aparecem no Diagnóstico.

### 5. Esteira de produção

| Passo da regra | Como |
|---|---|
| 1. Implementar a alteração | desenvolvimento normal (branch `dev`) |
| 2. Testes automatizados | `scripts/publicar_versao.py` roda o pytest **já com a versão nova gravada** (VERSION e CHANGELOG), no estado exato que será publicado; se falhar, desfaz tudo |
| 3. Atualizar o CHANGELOG | durante o desenvolvimento, registrar cada mudança em `## [Não lançado]`. Na publicação, o script transforma essa seção em `## [vX.YY] - data` e cria um `[Não lançado]` novo; se ela estiver vazia, recusa |
| 4–5. Definir e registrar a versão | o script grava o `VERSION` |
| 6. Criar a tag | o script cria a tag anotada |
| 7. Publicar | `--publicar` envia branch e tag **juntas** (`git push --atomic`). Sem a opção, só prepara localmente |
| 8. Validar numa instalação independente | manual: `docs/validacao-atualizacao.md` |
| depois de publicar | trazer o commit da versão para a `dev`: `git switch dev && git merge main && git push origin dev`. O script lembra |

Por padrão, o script só publica a partir da `main` (produção) e exige a árvore limpa.

**Sequência completa de uma publicação** (exemplo: v0.02). A `main` só é enviada pelo próprio script, junto com a tag:

```bash
git switch main && git pull && git merge --ff-only dev
python scripts/publicar_versao.py v0.02 --publicar
git switch dev && git merge main && git push origin dev
```

### 6. Verificação automática (GitHub Actions)

Para que a versão nunca fique desalinhada com a realidade, o GitHub verifica cada envio (`.github/workflows/verificacao.yml`):

| Onde | Verificação | Falha quando |
|---|---|---|
| `main` e `dev` | testes (`pytest`) | algum teste falha |
| `main` e `dev` | `VERSION` válido, tag existente, seção no CHANGELOG | a versão em uso nunca foi publicada pela esteira |
| só `main` | tag da versão = commit atual, CHANGELOG com data, nenhuma tag maior | código entrou na `main` sem passar pela esteira (ex.: `git push origin main` depois de um merge, sem publicar a versão) |

O mesmo verificador roda à mão: `python scripts/verificar_versao.py` (ou `--producao`, com as regras da `main`). O resultado aparece na aba **Actions** do GitHub e no selo do README.

## Consequências

- O usuário passa a falar de versões ("atualizei da v0.01 para a v0.02"), e o suporte tem o commit exato no Diagnóstico e no log.
- **A v0.01 foi publicada em 30/11/2026** (commit `8b2eeaa`, tag `v0.01`), depois da validação em instalação independente (`docs/validacao-v0.01.md`).
- O roteiro de validação passa a conferir a versão no título e o commit no Diagnóstico.
