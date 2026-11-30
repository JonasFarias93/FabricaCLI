# Coleta de MAC

## Objetivo

Coletar o MAC address da **placa de rede com fio** de uma máquina de PDV, para o cadastro no NAC, e mostrar um QR code no terminal para o leitor de código de barras ler direto da tela, sem imprimir nada.

Adaptação do `pdv-toolkit/qr-code` (repositório `infra-automation`) ao FabricaCLI.

## Como usar

No menu do FabricaCLI: **Coleta de MAC**, e então:

- **[1] Coletar MAC desta máquina:** detecta a placa com fio, grava a coleta e mostra o QR code. Se houver mais de uma placa com fio, pergunta qual usar, indicando a que está com cabo conectado.
- **[2] Consultar MACs coletados:** lista todas as coletas, da mais recente para a mais antiga, com data e hora, 10 por página. Escolha uma para ver o QR code de novo.

No pendrive, como hoje: monte o pendrive e rode `sudo bash /caminho/FabricaCLI/FabricaCLI.sh`.

## Entradas necessárias

Nenhuma. O MAC é lido de `/sys/class/net`.

## Saídas geradas

`dados/coleta_mac/saida/macs_coletados.csv`, com as mesmas colunas do script anterior:

| hostname | interface | mac_address | data_hora |
|---|---|---|---|
| PDV-0123 | enp2s0 | 9C:6B:00:D3:9A:0E | 2026-11-30 14:05:09 |

- Cada coleta acrescenta uma linha, **mesmo que a máquina já tenha sido coletada**. Uma máquina pode ser reutilizada em outra loja, e o técnico localiza o cadastro pela data e hora.
- O QR code contém o MAC **sem `:`** (`9C6B00D39A0E`), porque alguns leitores trocam `:` por `Ç` conforme o layout de teclado. O CSV mantém o MAC com `:`.

## Regras de escolha da placa

| Situação | Comportamento |
|---|---|
| Uma placa com fio | coleta direto |
| Mais de uma placa com fio | pergunta qual, indicando cabo conectado ou não |
| Wi-Fi ativo junto com a placa com fio | o Wi-Fi é **ignorado** (aviso na tela) |
| Só Wi-Fi | **não coleta**: o MAC do Wi-Fi não serve para o NAC |
| Interfaces virtuais (lo, docker, VPN, bridges) | ignoradas |

A decisão usa o que o Linux informa sobre cada interface (`device`, `wireless`, `type`), e não o nome nem a ordem. O script anterior às vezes pegava o Wi-Fi porque a ordem do `os.listdir()` não é garantida. Desativar o Wi-Fi na BIOS continua sendo uma boa prática, mas deixa de ser obrigatório.

## Tratamento de erros conhecidos

- **"Nenhuma placa de rede com fio encontrada":** confira se a placa está habilitada na BIOS e se o driver carregou (`ip link`).
- **"Cabo de rede não detectado":** é só um aviso. O MAC é coletado mesmo sem cabo.
- **"Biblioteca 'qrcode' não encontrada":** nada é gravado. Use `[A] Atualizar Sistema` para instalar as dependências. No clone de desenvolvimento, rode com o ambiente ativo (`conda activate fabricacli`), e não com o `python3` do sistema.

## Dependências

`qrcode>=8`, Python puro. Vai já instalada no pacote portátil, sem precisar de internet.

## Compatibilidade

Linux (lê `/sys/class/net`). No Windows, o plugin não aparece no menu.
