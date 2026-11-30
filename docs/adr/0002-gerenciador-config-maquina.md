# ADR-0002 — Gerenciador da configuração por máquina

- **Status:** Aceito
- **Data:** 2026-11-30
- **Resolve:** a questão em aberto do ADR-0001

## Contexto

O ADR-0001 reservou o termo "local" para o `config.local.json`, que guarda as escolhas de cada máquina (por exemplo, o caminho da pasta `dados/`). Ficou em aberto qual gerenciador cuidaria desse arquivo.

O arquivo:

- não é versionado (está no `.gitignore`), então o `reset --hard` não toca nele;
- tem um único dono, a máquina, e só o Hub escreve nele.

## Decisão

1. Novo escopo `Escopo.MAQUINA`, com a implementação `ConfigManagerMaquina` (`core/config/maquina.py`).
2. A política de escrita é a **reescrita completa**, igual à do escopo `PLUGIN`: com um único dono, não há alterações externas a preservar. Por isso, `ConfigManagerMaquina` herda de `ConfigManagerPlugin` e só redefine o escopo.
3. Chaves usadas pelo Hub nesta versão:
   - `dados.caminho`: pasta raiz dos dados de trabalho dos plugins.

## Alternativas consideradas

- **Reutilizar `ConfigManagerPlugin` diretamente:** funcionaria, mas o escopo informado seria `PLUGIN`, o que esconderia a intenção e misturaria os conceitos que o ADR-0001 separou.
- **Patch, como no `GLOBAL`:** proteção desnecessária para um arquivo com um único escritor.

## Consequências

- Os três escopos (`GLOBAL`, `PLUGIN`, `MAQUINA`) ficam explícitos no código e nos testes.
- Se o `config.local.json` passar a ter outros escritores (por exemplo, uma ferramenta externa), a política de escrita deve ser revista.
