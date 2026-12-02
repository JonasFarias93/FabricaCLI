# Roadmap

## v0.03 — pendrive FAT nos PDVs

- [x] Python embutido roda no pendrive/HD FAT montado automaticamente, sem remontar (validado no PDV em 02/12/2026)
- [x] `pip` da atualização pelo mesmo caminho (`core.utils.comando_python()`)
- [x] Padrão obrigatório de plugins para rodar do pendrive, com verificação automática

## v0.02 — publicada em 30/11/2026

Pendências da v0.01, já resolvidas na `dev`:

- [x] Confirmação do `[A]` exibida duas vezes (digitação antecipada no terminal)
- [x] Atualização sem mudança entrava no histórico

Entregas:

- [x] Modo pendrive (uso de campo nos PDVs)
- [x] ADR-0005: interface para plugins
- [x] Plugin `coleta_mac` (coleta + consulta)
- [ ] **Validação de campo** (`docs/validacao-coleta-mac.md`): pendrive real, PDV com Wi-Fi, atualização rodando do pendrive

## Próximos plugins oficiais

1. ~~`coleta_mac`~~
2. Atualização do BD (`pdv-toolkit/bd-config`)
3. Configuração de rede (`pdv-toolkit/rede-config`)
