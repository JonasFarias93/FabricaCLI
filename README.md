# FabricaCLI

[![Verificação](https://github.com/JonasFarias93/FabricaCLI/actions/workflows/verificacao.yml/badge.svg)](https://github.com/JonasFarias93/FabricaCLI/actions/workflows/verificacao.yml)

> Plataforma modular para automação de tarefas técnicas, baseada em plugins, com atualização integrada e foco em simplicidade operacional.
Desenvolvido pela **Equipe de Configuração da Fábrica de Farmácias (RD)**.

---

## Visão do Projeto

O FabricaCLI é uma plataforma desenvolvida para centralizar ferramentas de automação utilizadas no dia a dia da equipe técnica.

Seu objetivo é oferecer um ambiente único, padronizado e facilmente expansível, onde novas funcionalidades possam ser adicionadas como plugins independentes, sem necessidade de alterar o núcleo da aplicação.

O projeto prioriza:

- Arquitetura modular
- Atualização simplificada
- Facilidade de manutenção
- Baixo atrito para criação de novos plugins

---

## Objetivos

- Centralizar ferramentas técnicas em uma única aplicação.
- Permitir expansão através de plugins independentes.
- Funcionar em ambientes controlados sem depender de instalações complexas.
- Manter um núcleo pequeno, estável e reutilizável.
- Garantir rastreabilidade das mudanças através de documentação e versionamento.

---

## Estado Atual

Versão publicada: **v0.03** (arquivo `VERSION`; regra no ADR-0004). Roda nos PDVs direto do pendrive/HD, montado do jeito automático: `sudo bash /caminho/FabricaCLI/FabricaCLI.sh`.

Nesta etapa estão sendo definidos:

- arquitetura do núcleo;
- contrato dos plugins;
- sistema de atualização;
- estrutura de configuração;
- documentação inicial.

---

## Como executar

### Na sala de configuração (instalação)

- **Windows:** descompacte `FabricaCLI-<commit>-windows.zip` e dê dois cliques em **`FabricaCLI.bat`**. Python e Git vêm embutidos.
- **Linux:** extraia `FabricaCLI-<commit>-linux.tar.gz` e rode **`FabricaCLI.sh`**. O Python vem embutido, e o Git é o do sistema.

Não precisa ter administrador nem internet. Detalhes em `docs/distribuicao.md`.

### No desenvolvimento

```bash
conda env create -f environment.yml   # primeira vez
conda activate fabricacli
python main.py
python -m pytest                       # testes
python scripts/montar_pacote.py        # gera os pacotes Windows e Linux em dist/
python scripts/verificar_versao.py     # versão alinhada com as tags? (o GitHub também verifica)
```

> **Clone de desenvolvimento na `dev`:** o `config.json` atualiza da `main`. Para usar o `[A] Atualizar Sistema` no clone, crie um `config.local.json` com `{"atualizacao": {"branch": "dev"}}`. Sem isso, o updater bloqueia a atualização, para não trocar o conteúdo da sua `dev` pelo da `main`.

Na primeira execução, o FabricaCLI pergunta onde guardar a pasta `dados/` (entradas e saídas dos plugins, fora do Git). Para criar plugins, veja `plugins/README.md`, inclusive o **padrão obrigatório para rodar do pendrive/HD**.

### Publicar uma versão (esteira de produção — ADR-0004)

Durante o desenvolvimento, registre cada mudança em `## [Não lançado]` no `CHANGELOG.md`. Depois da validação em instalação independente:

```bash
git switch main && git pull && git merge --ff-only dev
python scripts/publicar_versao.py v0.02 --publicar   # testes, CHANGELOG, VERSION, tag e envio
git switch dev && git merge main && git push origin dev
```

Não envie a `main` com `git push` antes do script: ele envia a branch e a tag juntas. A verificação automática do GitHub acusa qualquer código na `main` que não tenha passado pela esteira.

---

## Estrutura da Documentação

| Documento | Descrição |
|-----------|-----------|
| CHANGELOG.md | Histórico das versões |
| docs/roadmap.md | Evolução planejada do projeto |
| docs/adr/ | Registro das decisões arquiteturais |
| VERSION | Versão oficial do FabricaCLI (ADR-0004) |
| .github/workflows/verificacao.yml | Verificação automática no GitHub: testes e alinhamento versão × tags |
| plugins/README.md | Como criar um plugin |
| docs/distribuicao.md | Instalação e geração do pacote portátil |
| docs/validacao-atualizacao.md | Roteiro de validação do sistema de atualização |
| docs/validacao-v0.01.md | Checklist de aprovação da v0.01 (passo 8 da esteira) |
| docs/validacao-coleta-mac.md | Validação de campo do `coleta_mac` e do modo pendrive |
| docs/ | Documentação técnica do núcleo |

---

## Filosofia

O FabricaCLI é desenvolvido seguindo um princípio simples:

> **Arquitetura → Documentação → Código**

Toda decisão arquitetural relevante é documentada antes de sua implementação.

---

## Licença

Consulte o arquivo LICENSE.