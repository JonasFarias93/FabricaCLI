"""
Esteira de produção do FabricaCLI (ADR-0004): publica uma nova versão.

Executa, nesta ordem, os passos 2 a 7 da regra de versionamento:

    3. CHANGELOG.md: usa a seção da versão ou transforma o '[Não lançado]' nela,
       e grava a data
    4-5. define e grava a versão no arquivo VERSION
    2. testes automatizados (pytest), já com a versão nova — se falharem, tudo é desfeito
    6. cria a tag Git anotada (ex.: v0.02)
    7. publica commit e tag no repositório      — só com --publicar (num único envio)

O passo 8 (validar a atualização numa instalação independente) continua manual:
siga docs/validacao-atualizacao.md.

Regras de segurança:
- a árvore precisa estar limpa (tudo já commitado);
- a versão precisa ser maior que a atual (ou igual, na primeira publicação);
- a tag não pode existir, nem local nem no remoto: tags nunca são movidas;
- por padrão, só publica a partir da branch main (produção).

Uso:
    python scripts/publicar_versao.py v0.02              # prepara commit e tag, sem publicar
    python scripts/publicar_versao.py v0.02 --publicar   # prepara e publica
"""

import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Callable

RAIZ_PROJETO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

from core.versao import ARQUIVO_VERSAO, VersaoInvalidaError, chave, ler_versao, validar  # noqa: E402

BRANCH_PRODUCAO = "main"


class PublicacaoError(Exception):
    """Pré-condição da esteira não atendida. Nada foi alterado."""


# (raiz) -> (sucesso, saída)
ExecutorTestes = Callable[[Path], tuple[bool, str]]


def rodar_testes_padrao(raiz: Path) -> tuple[bool, str]:
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=raiz,
                          capture_output=True, text=True)
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def log(mensagem: str) -> None:
    print(f"[publicar_versao] {mensagem}", flush=True)


def git(raiz: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise PublicacaoError(f"'git {' '.join(args)}' falhou: {(proc.stderr or proc.stdout).strip()}")
    return proc.stdout.strip()


def tag_existe(raiz: Path, tag: str, remoto: str) -> str | None:
    """Onde a tag já existe ('local' ou 'remoto'), ou None."""
    if git(raiz, "tag", "--list", tag):
        return "local"
    proc = subprocess.run(["git", "-C", str(raiz), "ls-remote", "--tags", remoto, f"refs/tags/{tag}"],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise PublicacaoError(f"Não foi possível consultar as tags do remoto '{remoto}': {proc.stderr.strip()}")
    return "remoto" if proc.stdout.strip() else None


NAO_LANCADO = "## [Não lançado]"
_SECAO = re.compile(r"^## \[", re.MULTILINE)


def conteudo_nao_lancado(texto: str) -> str | None:
    """Conteúdo da seção '## [Não lançado]' (sem o título), ou None se ela não existir."""
    inicio = texto.find(NAO_LANCADO)
    if inicio < 0:
        return None
    corpo_inicio = inicio + len(NAO_LANCADO)
    proxima = _SECAO.search(texto, corpo_inicio)
    return texto[corpo_inicio:proxima.start() if proxima else len(texto)]


def preparar_changelog(texto: str, versao: str) -> str:
    """
    Garante a seção da versão. Se ela não existe, as mudanças acumuladas em
    '## [Não lançado]' viram '## [vX.YY]' e um '## [Não lançado]' vazio é recriado
    acima. Sem nenhuma das duas (ou com o 'Não lançado' vazio), a publicação é recusada.
    """
    if re.search(rf"^## \[{re.escape(versao)}\]", texto, re.MULTILINE):
        return texto
    conteudo = conteudo_nao_lancado(texto)
    if conteudo is None or not conteudo.strip():
        raise PublicacaoError(
            f"Nada a publicar: o CHANGELOG.md não tem a seção '## [{versao}]' e o "
            f"'{NAO_LANCADO}' está vazio ou não existe. Registre as mudanças antes de publicar."
        )
    return texto.replace(NAO_LANCADO, f"{NAO_LANCADO}\n\n## [{versao}] - Em validação", 1)


def datar_changelog(changelog: Path, versao: str, hoje: date) -> None:
    """Prepara a seção da versão (ver preparar_changelog) e grava a data de publicação nela."""
    texto = preparar_changelog(changelog.read_text(encoding="utf-8"), versao)
    padrao = re.compile(rf"^## \[{re.escape(versao)}\].*$", re.MULTILINE)
    changelog.write_text(padrao.sub(f"## [{versao}] - {hoje.isoformat()}", texto, count=1), encoding="utf-8")


def publicar(
    raiz: Path,
    versao: str,
    enviar: bool = False,
    remoto: str = "origin",
    permitir_fora_da_main: bool = False,
    rodar_testes: ExecutorTestes = rodar_testes_padrao,
    hoje: date | None = None,
) -> str:
    """Executa a esteira. Retorna o hash do commit da versão."""
    raiz = Path(raiz)
    try:
        versao = validar(versao)
    except VersaoInvalidaError as erro:
        raise PublicacaoError(str(erro)) from erro

    # --- pré-condições: nada é alterado se alguma falhar -------------------------
    branch = git(raiz, "rev-parse", "--abbrev-ref", "HEAD")
    if branch != BRANCH_PRODUCAO and not permitir_fora_da_main:
        raise PublicacaoError(
            f"Você está na branch '{branch}'. Versões são publicadas a partir da '{BRANCH_PRODUCAO}' "
            "(esteira de produção). Use --fora-da-main só se tiver certeza."
        )

    if git(raiz, "status", "--porcelain"):
        raise PublicacaoError("Há alterações não commitadas. Commite ou descarte antes de publicar.")

    atual = ler_versao(raiz)
    if atual is not None and chave(versao) < chave(atual):
        raise PublicacaoError(f"{versao} é menor que a versão atual ({atual}).")

    onde = tag_existe(raiz, versao, remoto)
    if onde:
        raise PublicacaoError(
            f"A tag {versao} já existe ({onde}). Tags de versão nunca são reutilizadas nem movidas: "
            "escolha a próxima versão."
        )
    if atual is not None and versao == atual:
        log(f"{versao} já está no VERSION e ainda não tem tag: primeira publicação desta versão.")

    changelog = raiz / "CHANGELOG.md"
    if not changelog.is_file():
        raise PublicacaoError("CHANGELOG.md não encontrado.")
    preparar_changelog(changelog.read_text(encoding="utf-8"), versao)  # valida antes dos testes

    # --- 3 a 5. CHANGELOG e VERSION já com a versão nova ----------------------------
    arquivo_versao = raiz / ARQUIVO_VERSAO
    originais = {changelog: changelog.read_text(encoding="utf-8"),
                 arquivo_versao: arquivo_versao.read_text(encoding="utf-8") if arquivo_versao.exists() else None}
    datar_changelog(changelog, versao, hoje or date.today())
    arquivo_versao.write_text(versao + "\n", encoding="utf-8")

    # --- 2. testes, no estado exato que será publicado ---------------------------------
    # Rodar com a versão nova pega testes que dependem do número da versão (a v0.02
    # foi publicada com um teste que fixava "v0.01" e a verificação da main falhou).
    log("Executando os testes automatizados (com a versão nova)...")
    ok, saida = rodar_testes(raiz)
    if not ok:
        for arquivo, conteudo in originais.items():
            if conteudo is None:
                arquivo.unlink(missing_ok=True)
            else:
                arquivo.write_text(conteudo, encoding="utf-8")
        raise PublicacaoError(f"Os testes falharam com a versão {versao}. Nada foi alterado.\n{saida}")
    log(f"Testes: {saida.splitlines()[-1] if saida else 'ok'}")

    # --- 6. commit e tag -----------------------------------------------------------------
    git(raiz, "add", ARQUIVO_VERSAO, "CHANGELOG.md")
    git(raiz, "commit", "-q", "-m", f"release: {versao}")
    git(raiz, "tag", "-a", versao, "-m", f"FabricaCLI {versao}")
    commit = git(raiz, "rev-parse", "HEAD")
    log(f"Versão {versao} registrada no commit {commit[:7]} com a tag {versao}.")

    # --- 7. publicação -------------------------------------------------------------------
    if not enviar:
        log("Nada foi enviado ao repositório. Para publicar:")
        log(f"  git push --atomic {remoto} {branch} {versao}")
    else:
        # Branch e tag num único envio: a verificação automática da main (que exige a tag
        # no commit atual) nunca encontra a branch publicada sem a tag.
        git(raiz, "push", "-q", "--atomic", remoto, branch, versao)
        log(f"Publicado: branch {branch} e tag {versao} em '{remoto}'.")

    if branch == BRANCH_PRODUCAO:
        # O commit da versão nasce só na main: sem trazê-lo para a dev, as duas divergem
        # e o próximo 'merge --ff-only dev' falha (encontrado na publicação da v0.01).
        log("Traga o commit da versão de volta para a dev:")
        log(f"  git switch dev && git merge {BRANCH_PRODUCAO} && git push {remoto} dev")
    log("Passo 8: valide a atualização numa instalação independente (docs/validacao-atualizacao.md).")
    return commit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publica uma nova versão do FabricaCLI (ADR-0004).",
                                     add_help=False)
    parser.add_argument("-h", "--ajuda", action="help", help="mostra esta ajuda")
    parser.add_argument("versao", help="nova versão, ex.: v0.02")
    parser.add_argument("--publicar", action="store_true",
                        help="envia o commit e a tag ao repositório (sem isso, só prepara localmente)")
    parser.add_argument("--remoto", default="origin", help="remoto do Git (padrão: origin)")
    parser.add_argument("--fora-da-main", action="store_true",
                        help="permite publicar a partir de outra branch que não a main")
    args = parser.parse_args(argv)

    try:
        publicar(RAIZ_PROJETO, args.versao, enviar=args.publicar, remoto=args.remoto,
                 permitir_fora_da_main=args.fora_da_main)
    except PublicacaoError as erro:
        print(f"\n[publicar_versao] ERRO: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
