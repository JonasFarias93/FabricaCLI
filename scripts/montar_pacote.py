"""
Monta o pacote de instalação portátil do FabricaCLI para Windows 64-bit (ADR-0003).

Roda na máquina de quem publica (com internet, Git e Python). Gera:

    <saida>/FabricaCLI/                    pasta pronta para uso
    <saida>/FabricaCLI-<commit>.zip        o mesmo conteúdo, para distribuir

Conteúdo: clone do repositório (com .git), Python embeddable em python/
(com pip e dependências já instalados), MinGit em git/ e, opcionalmente,
config.local.json com a branch de atualização.

Uso:
    python scripts/montar_pacote.py                       # branch main
    python scripts/montar_pacote.py --branch dev --branch-atualizacao dev
    python scripts/montar_pacote.py --ajuda               # todas as opções
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

RAIZ_PROJETO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

from core.updater import Updater  # noqa: E402  (coleta de dependências reaproveitada)


@dataclass(frozen=True)
class Componente:
    nome: str
    versao: str
    url: str
    sha256: str

    @property
    def arquivo(self) -> str:
        return self.url.rsplit("/", 1)[-1]


# --- versões fixas (ADR-0003) -------------------------------------------------------
# Para trocar de versão: atualize versão, URL e SHA-256 (conferir na página oficial).

PYTHON = Componente(
    nome="Python embeddable",
    versao="3.14.10",
    url="https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip",
    sha256="90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159",
)
MINGIT = Componente(
    nome="MinGit",
    versao="2.56.0.4",
    url="https://github.com/git-for-windows/git/releases/download/v2.56.0.windows.4/MinGit-2.56.0.4-64-bit.zip",
    sha256="e3bf78351fe777fba47ddee5950082f8a98bb0f02604fdc7ba3ee2cb68ffa877",
)


class MontagemError(Exception):
    """Falha que impede a montagem do pacote."""


# (url, destino) -> None
Baixador = Callable[[str, Path], None]
# (comando) -> None; deve lançar MontagemError em caso de falha
Executor = Callable[[list[str]], None]


def baixar_padrao(url: str, destino: Path) -> None:
    with urllib.request.urlopen(url, timeout=120) as resposta, open(destino, "wb") as arquivo:
        shutil.copyfileobj(resposta, arquivo)


def executar_padrao(comando: list[str]) -> None:
    proc = subprocess.run(comando, capture_output=True, text=True)
    if proc.returncode != 0:
        raise MontagemError(
            f"Comando falhou ({proc.returncode}): {' '.join(comando)}\n{proc.stdout}{proc.stderr}"
        )


def log(mensagem: str) -> None:
    print(f"[montar_pacote] {mensagem}", flush=True)


# --- etapas -----------------------------------------------------------------------

def obter_componente(comp: Componente, cache: Path, baixar: Baixador) -> Path:
    """Baixa (ou reaproveita do cache) e confere o SHA-256."""
    cache.mkdir(parents=True, exist_ok=True)
    arquivo = cache / comp.arquivo
    if not arquivo.is_file():
        log(f"Baixando {comp.nome} {comp.versao}...")
        temporario = arquivo.with_suffix(".parcial")
        baixar(comp.url, temporario)
        temporario.replace(arquivo)

    obtido = hashlib.sha256(arquivo.read_bytes()).hexdigest()
    if obtido != comp.sha256:
        arquivo.unlink()
        raise MontagemError(
            f"SHA-256 de {comp.arquivo} não confere.\n"
            f"  esperado: {comp.sha256}\n  obtido:   {obtido}\n"
            "O arquivo foi descartado. Confira o hash na página oficial antes de continuar."
        )
    log(f"{comp.nome} {comp.versao}: SHA-256 conferido.")
    return arquivo


def url_https(url: str) -> str:
    """
    Converte endereço SSH do GitHub para HTTPS. Máquinas da sala não têm chave SSH;
    por HTTPS o Git embutido usa o Git Credential Manager (ou nem pede login, se o
    repositório for público). Outros formatos (HTTPS, caminho local) ficam como estão.
    """
    for prefixo in ("git@github.com:", "ssh://git@github.com/"):
        if url.startswith(prefixo):
            caminho = url[len(prefixo):]
            if not caminho.endswith(".git"):
                caminho += ".git"
            return f"https://github.com/{caminho}"
    return url


def clonar(repo: str, branch: str, destino: Path, executar: Executor) -> None:
    log(f"Clonando {repo} (branch {branch})...")
    executar(["git", "clone", "--branch", branch, repo, str(destino)])


def extrair(arquivo_zip: Path, destino: Path) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(arquivo_zip) as zf:
        zf.extractall(destino)


def configurar_pth(pasta_python: Path) -> Path:
    """
    Ajusta o pythonXY._pth do embeddable: inclui Lib\\site-packages e ativa 'import site'
    (necessário para o pip e as dependências). A pasta do programa entra no sys.path
    pelo próprio main.py.
    """
    arquivos = sorted(pasta_python.glob("python*._pth"))
    if len(arquivos) != 1:
        raise MontagemError(f"Esperado um arquivo python*._pth em {pasta_python}, encontrado(s): {arquivos}")
    pth = arquivos[0]

    linhas = [l.strip() for l in pth.read_text(encoding="utf-8").splitlines()]
    linhas = [l for l in linhas if l and not l.startswith("#") and l != "import site"]
    if "Lib\\site-packages" not in linhas:
        linhas.append("Lib\\site-packages")
    linhas.append("import site")
    pth.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return pth


def versao_curta(versao: str) -> str:
    """'3.14.10' -> '3.14' (formato do --python-version do pip)."""
    return ".".join(versao.split(".")[:2])


def comando_pip(site_packages: Path, dependencias: list[str], versao_python: str) -> list[str]:
    """pip do Python que roda o script, instalando wheels para Windows 64-bit no python/ do pacote."""
    return [
        sys.executable, "-m", "pip", "install",
        "--target", str(site_packages),
        "--platform", "win_amd64",
        "--python-version", versao_curta(versao_python),
        "--implementation", "cp",
        "--only-binary=:all:",
        "--no-compile",
        "--upgrade",
        "pip", *dependencias,
    ]


def escrever_config_local(raiz: Path, branch_atualizacao: str) -> None:
    (raiz / "config.local.json").write_text(
        json.dumps({"atualizacao": {"branch": branch_atualizacao}}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def compactar(pasta: Path, arquivo_zip: Path) -> None:
    log(f"Compactando em {arquivo_zip.name}...")
    with zipfile.ZipFile(arquivo_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(pasta.rglob("*")):
            zf.write(item, Path(pasta.name) / item.relative_to(pasta))


def commit_atual(raiz: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(raiz), "rev-parse", "--short=7", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


# --- orquestração -----------------------------------------------------------------------

def montar(
    saida: Path,
    repo: str,
    branch: str = "main",
    branch_atualizacao: str | None = None,
    python: Componente = PYTHON,
    mingit: Componente = MINGIT,
    forcar: bool = False,
    gerar_zip: bool = True,
    baixar: Baixador = baixar_padrao,
    executar: Executor = executar_padrao,
) -> Path:
    """
    Monta o pacote e retorna o caminho do .zip (ou da pasta, se gerar_zip=False).

    A montagem acontece numa pasta temporária do sistema e só o resultado vai para
    a saída. Assim a saída pode ficar num drive do Windows montado no WSL
    (/mnt/d), onde o 'git clone' falha por não conseguir ajustar permissões.
    """
    saida = Path(saida).resolve()
    pasta_final = saida / "FabricaCLI"
    repo_pacote = url_https(repo)
    cache = saida / "_cache"

    if not gerar_zip and pasta_final.exists():
        if not forcar:
            raise MontagemError(f"{pasta_final} já existe. Use --forcar para substituir.")
        shutil.rmtree(pasta_final)
    try:
        saida.mkdir(parents=True, exist_ok=True)
    except OSError as erro:
        raise MontagemError(
            f"Não foi possível criar a pasta de saída '{saida}': {erro.strerror}.\n"
            "No WSL, um drive do Windows só aparece em /mnt/<letra> se estiver montado "
            "(ex.: sudo mount -t drvfs D: /mnt/d). Ou gere em dist/ e copie pelo Windows "
            "(explorer.exe dist)."
        ) from erro

    # Downloads primeiro: se um hash falhar, nada foi montado ainda.
    zip_python = obter_componente(python, cache, baixar)
    zip_mingit = obter_componente(mingit, cache, baixar)

    with tempfile.TemporaryDirectory(prefix="fabricacli-", ignore_cleanup_errors=True) as temporaria:
        raiz = Path(temporaria) / "FabricaCLI"

        # Clona pelo endereço de quem publica (ex.: SSH, que funciona no WSL), mas o
        # pacote fica apontando para HTTPS: as máquinas da sala não têm chave SSH.
        clonar(repo, branch, raiz, executar)
        if repo_pacote != repo:
            executar(["git", "-C", str(raiz), "remote", "set-url", "origin", repo_pacote])
            log(f"Pacote vai se atualizar por HTTPS: {repo_pacote}")
        # O pacote roda no Windows (NTFS não guarda o bit de execução): sem isso,
        # arquivos executáveis do repositório apareceriam como modificados.
        executar(["git", "-C", str(raiz), "config", "core.filemode", "false"])

        log("Instalando Python embeddable em python/...")
        extrair(zip_python, raiz / "python")
        configurar_pth(raiz / "python")

        dependencias = Updater(raiz).coletar_dependencias()
        log(f"Instalando pip e dependências: {', '.join(dependencias) or '(nenhuma)'}...")
        site_packages = raiz / "python" / "Lib" / "site-packages"
        site_packages.mkdir(parents=True, exist_ok=True)
        executar(comando_pip(site_packages, dependencias, python.versao))

        log("Instalando MinGit em git/...")
        extrair(zip_mingit, raiz / "git")

        if branch_atualizacao:
            escrever_config_local(raiz, branch_atualizacao)
            log(f"config.local.json: atualizações virão de '{branch_atualizacao}'.")

        if not gerar_zip:
            try:
                shutil.copytree(raiz, pasta_final, copy_function=shutil.copyfile,
                                symlinks=True, dirs_exist_ok=False)
            except (OSError, shutil.Error) as erro:
                raise MontagemError(
                    f"Não foi possível copiar a pasta montada para '{pasta_final}': {erro}.\n"
                    "Gere o .zip (sem --sem-zip) e descompacte pelo Windows."
                ) from erro
            log(f"Pronto: {pasta_final}")
            return pasta_final

        arquivo_zip = saida / f"FabricaCLI-{commit_atual(raiz)}.zip"
        if arquivo_zip.exists() and not forcar:
            raise MontagemError(f"{arquivo_zip} já existe. Use --forcar para substituir.")
        compactar(raiz, arquivo_zip)
        log(f"Pronto: {arquivo_zip}")
        return arquivo_zip


def repo_padrao() -> str:
    proc = subprocess.run(
        ["git", "-C", str(RAIZ_PROJETO), "remote", "get-url", "origin"],
        capture_output=True, text=True,
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Monta o pacote de instalação portátil do FabricaCLI (Windows 64-bit).",
        add_help=False,
    )
    parser.add_argument("-h", "--ajuda", action="help", help="mostra esta ajuda")
    parser.add_argument("--saida", type=Path, default=RAIZ_PROJETO / "dist",
                        help="pasta de saída (padrão: dist/)")
    parser.add_argument("--repo", default=repo_padrao(),
                        help="URL do repositório (padrão: origin deste projeto)")
    parser.add_argument("--branch", default="main", help="branch a empacotar (padrão: main)")
    parser.add_argument("--branch-atualizacao", default=None,
                        help="grava config.local.json para atualizar de outra branch (ex.: dev)")
    parser.add_argument("--forcar", action="store_true", help="substitui um pacote já montado")
    parser.add_argument("--sem-zip", action="store_true", help="gera só a pasta, sem o .zip")
    args = parser.parse_args(argv)

    if not args.repo:
        parser.error("não foi possível descobrir o repositório; informe --repo")

    try:
        montar(args.saida, args.repo, args.branch, args.branch_atualizacao,
               forcar=args.forcar, gerar_zip=not args.sem_zip)
    except MontagemError as erro:
        print(f"\n[montar_pacote] ERRO: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
