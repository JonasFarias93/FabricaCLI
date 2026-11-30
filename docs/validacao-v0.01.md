# Validação da v0.01 (passo 8 da esteira — ADR-0004)

Checklist curto para aprovar a **v0.01** numa **instalação independente** feita pelo pacote. Complementa a rodada 1 de [`validacao-atualizacao.md`](validacao-atualizacao.md), que validou o núcleo e o updater antes do versionamento.

Tempo estimado: 5 a 10 minutos.

## 0. Montar e instalar o pacote de teste

No clone de desenvolvimento (WSL), na `dev` atualizada:

```bash
git pull
conda activate fabricacli
python scripts/montar_pacote.py --plataforma linux --branch dev --branch-atualizacao dev --saida ~/fabrica-teste
mkdir -p ~/fabrica-teste/inst && tar xzf ~/fabrica-teste/FabricaCLI-*-linux.tar.gz -C ~/fabrica-teste/inst
cd /tmp && ~/fabrica-teste/inst/FabricaCLI/FabricaCLI.sh
```

> **Alternativa Windows:** use `--plataforma windows --saida /mnt/c/fabrica-teste`, descompacte o `.zip` no Windows e abra pelo `FabricaCLI.bat`.

Na primeira execução, informe uma pasta de dados de teste (ex.: `~/fabrica-teste/dados`).

Commit da `dev` no momento do teste: `__________`

## A. Menu principal

- [ ] O título mostra **`FabricaCLI v0.01`**
- [ ] Nenhum commit, branch ou caminho aparece no menu habitual
- [ ] "Teste de Atualização" aparece na lista e não há 🔔

## B. `[D] Diagnóstico`

- [ ] Versão: `v0.01`
- [ ] Commit: começa com o commit anotado no passo 0
- [ ] Branch local `dev`; Atualiza de `origin/dev`
- [ ] Repositório começa com **`https://`** (não `git@`)
- [ ] Python aponta para **dentro da instalação** (`.../inst/FabricaCLI/python/...`), não para o Conda
- [ ] Instalação: `.../inst/FabricaCLI`
- [ ] Verificação: `em dia`

## C. Atualização com versão

Avise para que seja publicada uma pequena mudança na `dev`, **sem** trocar a versão. Depois, saia e abra de novo pelo inicializador.

- [ ] O menu mostra **`🔔 Atualização disponível: nova revisão de v0.01`**
- [ ] `[A]` → o resumo mostra **`Atualização concluída: v0.01 (nova revisão)`** e a mensagem da mudança **sem hash**
- [ ] O 🔔 sumiu e o título continua `FabricaCLI v0.01`
- [ ] `[D]`: o commit é o novo, e o histórico mostra a atualização (`v0.01 → v0.01 (xxxxxxx → yyyyyyy)`)
- [ ] O arquivo `logs/atualizacoes.log` existe dentro da instalação

## D. Proteção de branch

No `config.local.json` da **instalação**, troque `"branch": "dev"` por `"branch": "main"` e abra de novo.

- [ ] Aparece "Não foi possível verificar atualizações — detalhes em [D] Diagnóstico"
- [ ] `[D]` → Verificação explica que a cópia está na `dev` e foi configurada para `origin/main`
- [ ] `[A]` → "A atualização falhou. Nada foi alterado." e o commit no `[D]` não muda

Volte o `config.local.json` para `"branch": "dev"`.

## E. Plugin pela instalação

Execute "Teste de Atualização".

- [ ] "Plugin carregado de", "Núcleo carregado de" e "Python" apontam para dentro de `.../inst/FabricaCLI/`

## Resultado

| Bloco | OK? | Observações |
|---|---|---|
| A — Menu | ✅ | `FabricaCLI v0.01`, sem commit no menu |
| B — Diagnóstico | ✅ | Repositório HTTPS; Python 3.14.7 da instalação; commit `1dbaff0` |
| C — Atualização com versão | ✅ | `v0.01 → v0.01 (1dbaff0 → 29d9f81)`; plugin 1.0.1; log gravado |
| D — Proteção de branch | ✅ | Verificação e `[A]` bloqueados duas vezes; commit inalterado; falhas no log |
| E — Plugin | ✅ | Plugin, núcleo e Python carregados de `~/fabrica-teste/inst/FabricaCLI/` |

Validado por: Jonas Farias. Data: 30/11/2026. Plataforma: Linux (WSL2), pacote `FabricaCLI-1dbaff0-linux.tar.gz`.

**Resultado:** v0.01 aprovada e publicada (commit `8b2eeaa`, tag `v0.01`). Achados menores, registrados para a v0.02 em `docs/roadmap.md`: confirmação do `[A]` exibida duas vezes; atualização sem mudança registrada no histórico.

## Se tudo passar: publicar a v0.01

```bash
git switch main && git merge --ff-only dev && git push origin main
python scripts/publicar_versao.py v0.01 --publicar
```

A tag `v0.01` não pode ser movida depois. Por isso, rode isso somente com todos os blocos aprovados.
