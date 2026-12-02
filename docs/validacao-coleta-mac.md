# Validação de campo — `coleta_mac` e modo pendrive

O que já foi validado automaticamente (testes) e num **pendrive FAT simulado** (FUSE):

- extração do pacote no FAT, execução com `bash`, primeira execução e pasta `../dados`;
- coleta, QR e consulta;
- pendrive remontado em outro caminho, achando a mesma pasta e o mesmo histórico;
- Git sem acusar arquivos modificados no FAT.

**O que falta validar com hardware real**, porque o simulador não permite acrescentar dados em arquivos existentes, uma limitação dele e não do FAT real:

## 1. Preparar

```bash
conda activate fabricacli && git pull
python scripts/montar_pacote.py --plataforma linux --branch dev --branch-atualizacao dev --saida ~/fabrica-teste
tar --no-same-owner --no-same-permissions -xzf ~/fabrica-teste/FabricaCLI-*-linux.tar.gz -C /caminho/do/pendrive
```

## 2. No PDV (pendrive real)

`sudo bash /caminho/do/pendrive/FabricaCLI/FabricaCLI.sh`

- [ ] Abre com o pendrive montado **do jeito automático**, sem remontar (FAT sem bit de execução, v0.03)
- [ ] O menu abre e mostra "Coleta de MAC"
- [ ] **[1] Coletar** num PDV **com Wi-Fi ligado**: coleta a placa com fio e avisa "Wi-Fi ignorado"
- [ ] O leitor de código de barras lê o QR da tela e preenche o MAC sem `:`
- [ ] **Coletar de novo:** o CSV ganha uma **segunda linha** (acrescentar em arquivo existente no FAT)
- [ ] **[2] Consultar:** as duas coletas aparecem por data/hora, e o QR de uma delas é lido de novo pelo leitor
- [ ] O CSV abre no Excel com as colunas `hostname, interface, mac_address, data_hora`

## 3. Outra máquina, mesmo pendrive

- [ ] Não pergunta a pasta de dados de novo, e a consulta mostra as coletas da máquina anterior

## 4. Atualização rodando do pendrive

Peça a publicação de uma mudança pequena na `dev`.

- [ ] 🔔 aparece, e o `[A]` conclui com "Atualização concluída: v0.01 (nova revisão)"
- [ ] `[D]` mostra o commit novo, e o histórico registra a atualização

## Resultado

| Item | OK? | Observações |
|---|---|---|
| 2. Coleta no PDV | | |
| 3. Outra máquina | | |
| 4. Atualização no pendrive | | |

Validado por: ________ Data: ________ PDV/modelo: ________
