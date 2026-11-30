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
- Contrato `BasePlugin` v2 (`core/base_plugin.py`): identidade, pastas de trabalho fora do Git (`pasta_entrada`, `pasta_saida`, `preparar_pastas`, `listar_arquivos_entrada` com filtro por `extensoes_aceitas`), `opcoes_execucao` e `suporta_sistema_atual()`.
- `core/plugin_loader.py`: descoberta automática de plugins, tolerante a falhas (erros isolados por plugin), filtro por sistema operacional e recarga sem reiniciar.
- `core/updater.py`: verificação automática de atualização (teste de conexão + `git fetch`, sem aplicar) e atualização manual com `reset --hard`, changelog de commits, detecção de plugins novos/removidos e instalação das dependências do núcleo e dos plugins.
- `core/utils.py`: `definir_caminho_dados()` / `caminho_dados()` para registrar a pasta de dados de trabalho, e `sistema_atual()`.

### Alterado

- `ConfigManagerLocal` renomeado para `ConfigManagerPlugin` e `Escopo.LOCAL` para `Escopo.PLUGIN` (módulo `core/config/local.py` → `core/config/plugin.py`). O termo "local" passa a designar apenas o `config.local.json` por máquina.
- `config.local.json` adicionado ao `.gitignore`.

### Removido

- Import não utilizado de `Path` em `core/config/base.py`.
