"""
Verifica se a versão do FabricaCLI está alinhada com as tags Git (ADR-0004).

Roda automaticamente no GitHub a cada envio (.github/workflows/verificacao.yml)
e pode ser rodado à mão:

    python scripts/verificar_versao.py               # qualquer branch
    python scripts/verificar_versao.py --producao    # regras da main

Regras em qualquer branch:
- o VERSION tem formato válido (v<maior>.<menor>);
- a tag dessa versão existe (a versão em uso sempre foi publicada pela esteira);
- o CHANGELOG.md tem a seção da versão.

Regras extras da main (produção), onde só entra o que foi publicado:
- a tag da versão aponta exatamente para o commit atual (HEAD);
- a seção da versão no CHANGELOG tem data (não está "Em validação");
- nenhuma tag de versão maior que o VERSION existe.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

from core.versao import ARQUIVO_VERSAO, VersaoInvalidaError, chave, validar  # noqa: E402

_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")


def _git(raiz: Path, *args: str) -> str | None:
    proc = subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else None


def verificar(raiz: Path, producao: bool = False) -> list[str]:
    """Lista de problemas encontrados (vazia = alinhado)."""
    raiz = Path(raiz)
    problemas: list[str] = []

    try:
        versao = validar((raiz / ARQUIVO_VERSAO).read_text(encoding="utf-8"))
    except OSError:
        return ["Arquivo VERSION não encontrado."]
    except VersaoInvalidaError as erro:
        return [str(erro)]

    commit_da_tag = _git(raiz, "rev-list", "-n", "1", f"refs/tags/{versao}")
    if commit_da_tag is None:
        problemas.append(
            f"VERSION diz {versao}, mas a tag {versao} não existe. Versões são publicadas pela "
            "esteira: python scripts/publicar_versao.py"
        )

    changelog = raiz / "CHANGELOG.md"
    texto = changelog.read_text(encoding="utf-8") if changelog.is_file() else ""
    secao = re.search(rf"^## \[{re.escape(versao)}\](.*)$", texto, re.MULTILINE)
    if secao is None:
        problemas.append(f"O CHANGELOG.md não tem a seção '## [{versao}]'.")

    if not producao:
        return problemas

    head = _git(raiz, "rev-parse", "HEAD")
    if commit_da_tag is not None and commit_da_tag != head:
        problemas.append(
            f"Na main, a tag {versao} deveria apontar para o commit atual ({(head or '?')[:7]}), "
            f"mas aponta para {commit_da_tag[:7]}. Código entrou na main sem passar pela esteira."
        )
    if secao is not None and not _DATA.search(secao.group(1)):
        problemas.append(f"Na main, a seção '## [{versao}]' do CHANGELOG precisa ter a data de publicação.")

    tags = (_git(raiz, "tag", "--list", "v*") or "").split()
    maiores = []
    for tag in tags:
        try:
            if chave(tag) > chave(versao):
                maiores.append(tag)
        except VersaoInvalidaError:
            continue
    if maiores:
        problemas.append(f"Existem tags maiores que o VERSION ({versao}): {', '.join(sorted(maiores))}.")
    return problemas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verifica o alinhamento entre VERSION e tags (ADR-0004).",
                                     add_help=False)
    parser.add_argument("-h", "--ajuda", action="help", help="mostra esta ajuda")
    parser.add_argument("--producao", action="store_true", help="aplica as regras da main")
    args = parser.parse_args(argv)

    problemas = verificar(RAIZ_PROJETO, producao=args.producao)
    if problemas:
        print("[verificar_versao] Versão DESALINHADA:", file=sys.stderr)
        for problema in problemas:
            print(f"  - {problema}", file=sys.stderr)
        return 1
    print("[verificar_versao] Versão alinhada com as tags.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
