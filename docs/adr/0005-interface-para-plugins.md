# ADR-0005 — Interface do FabricaCLI disponível para os plugins

- **Status:** Aceito
- **Data:** 2026-11-30
- **Motivação:** plugin `coleta_mac`, opção "Consultar MACs coletados"

## Contexto

O contrato v2 (especificação, seção 3) previa só dois tipos de interação: as opções de `opcoes_execucao`, num sub-menu desenhado pelo núcleo, e o `executar(opcao)`. Isso não basta para plugins que precisam conversar com o usuário **durante** a execução. Por exemplo, a consulta do `coleta_mac` mostra a lista de coletas, o usuário escolhe uma e o plugin mostra o QR code de novo.

Sem um caminho oficial, cada plugin usaria `print`/`input` por conta própria, com aparências diferentes e sem como testar.

## Decisão

1. O Hub entrega a **sua interface** ao plugin antes de cada execução (`plugin.definir_interface(ui)`), e o plugin a usa como **`self.ui`**.
2. O plugin recebe só o subconjunto necessário, o protocolo **`InterfacePlugin`** (`core/interface.py`):

   | Método | Uso |
   |---|---|
   | `escolher(titulo, opcoes, cabecalho)` | menu; devolve a chave escolhida |
   | `mensagem(texto, tipo)` | `info`, `sucesso`, `aviso` ou `erro` |
   | `confirmar(pergunta)` | sim/não |
   | `mostrar_texto(texto, titulo)` | texto **exatamente como está**, sem quebra nem formatação (ex.: QR code em ASCII) |
   | `mostrar_markdown(texto)` | texto formatado |
   | `pausar()` | aguarda Enter |

3. A interface completa do Hub (`Interface`) estende a dos plugins com atualização, diagnóstico e erros de plugins. As duas ficam em `core/interface.py`, e não no Hub, para evitar import circular com o `BasePlugin`.
4. Usar `self.ui` antes da entrega gera `InterfaceNaoDefinidaError`, com uma mensagem clara.
5. **Caixa de saída:** durante `executar()`, o Hub abre `ui.saida_plugin(nome)`. Tudo o que o plugin mostra por `mensagem` e `mostrar_texto` vai para uma caixa com borda verde, diferente do menu azul. A caixa é desenhada antes de cada pergunta (`escolher`, `confirmar`, `pausar`) e ao terminar. O "concluído" e o "Pressione Enter" do Hub ficam fora dela. `print` não entra na caixa: use `self.ui`.

## Consequências

- Todos os plugins têm a aparência do FabricaCLI, e a troca futura para Textual continua restrita à camada de interface.
- Plugins interativos são testáveis com a mesma interface simulada dos testes do Hub.
- `print` continua funcionando, mas plugins novos devem preferir `self.ui`.
