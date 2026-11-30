# ADR-0001 — Terminologia dos escopos de configuração

- **Status:** Aceito
- **Data:** 2026-11-30

## Contexto

A especificação técnica v2 (seção 4) define dois arquivos de configuração:

- `config.json` — versionado, igual para todos;
- `config.local.json` — **não versionado**, específico de cada **máquina** (ex.: caminho da pasta `dados/`).

A primeira implementação do ConfigManager, porém, usou o nome `ConfigManagerLocal` / `Escopo.LOCAL` para outra coisa: o `config.json` de **cada plugin**.

Assim, a palavra "local" passou a ter dois significados (por máquina e por plugin). A ambiguidade apareceria assim que a primeira execução (criação do `config.local.json`) fosse implementada.

## Decisão

1. **"Local" significa exclusivamente "por máquina"** e se refere somente ao `config.local.json`.
2. A configuração exclusiva de um plugin passa a se chamar **escopo `PLUGIN`**:
   - `Escopo.LOCAL` → `Escopo.PLUGIN`
   - `ConfigManagerLocal` → `ConfigManagerPlugin`
   - `core/config/local.py` → `core/config/plugin.py`
3. A política de persistência não muda: `GLOBAL` aplica patch, `PLUGIN` reescreve o arquivo completo.
4. `config.local.json` entra no `.gitignore`, porque o `reset --hard` da atualização não pode apagá-lo.

## Consequências

- Os nomes do código passam a refletir **de quem** é a configuração, alinhados à especificação.
- Não há consumidores externos (v0.1.0 em desenvolvimento), então a renomeação é feita sem alias de compatibilidade.
- **Em aberto:** qual gerenciador vai cuidar do `config.local.json`. O arquivo é exclusivo da máquina, então a política de reescrita completa é a candidata natural. A decisão fica para quando o fluxo de primeira execução for implementado: pode ser um novo `Escopo.MAQUINA` ou a reutilização da implementação de reescrita.
