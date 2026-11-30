# Changelog

Todas as mudanças relevantes deste projeto serão documentadas neste arquivo.

O formato segue as recomendações de Keep a Changelog, adaptado às necessidades do FabricaCLI.

---

## [0.1.0] - Em desenvolvimento

### Adicionado

- Estrutura inicial do projeto.
- README inicial.
- Estrutura da documentação.
- Definição da arquitetura base.
- Contrato inicial de plugins.
- Política de atualização do sistema.
- Definição da estratégia de configuração local e global.
- Implementação do ConfigManager global e de plugin, com suporte a chaves aninhadas, valores padrão, chaves obrigatórias e persistência específica por escopo.
- ADR-0001: terminologia dos escopos de configuração.

### Alterado

- `ConfigManagerLocal` renomeado para `ConfigManagerPlugin` e `Escopo.LOCAL` para `Escopo.PLUGIN` (módulo `core/config/local.py` → `core/config/plugin.py`). O termo "local" passa a designar apenas o `config.local.json` por máquina.
- `config.local.json` adicionado ao `.gitignore`.

### Removido

- Import não utilizado de `Path` em `core/config/base.py`.
