"""
Monta os pacotes de instalação portáteis do FabricaCLI (ADR-0003).

Roda na máquina de quem publica (com internet, Git e Python). Gera, por plataforma:

    <saida>/FabricaCLI-<commit>-windows.zip      Windows 64-bit: Python embeddable + MinGit
    <saida>/FabricaCLI-<commit>-linux.tar.gz     Linux x86_64: Python portátil (Git do sistema)

Conteúdo comum: clone do repositório (com .git, apontando para o remoto por HTTPS),
Python portátil em python/ com pip e dependências já instalados e, opcionalmente,
config.local.json com a branch de atualização.

O pacote Linux precisa ser gerado no Linux (ou WSL): o Windows não preserva os
links simbólicos e as permissões de execução do Python portátil.

Uso:
    python scripts/montar_pacote.py                         # Windows e Linux, branch main
    python scripts/montar_pacote.py --plataforma windows
    python scripts/montar_pacote.py --branch dev --branch-atualizacao dev
    python scripts/montar_pacote.py --ajuda                 # todas as opções
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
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
        return self.url.rsplit("/", 1)[-1].replace("%2B", "+")


# --- versões fixas (ADR-0003) -------------------------------------------------------
# Para trocar de versão: atualize versão, URL e SHA-256 (conferir na página oficial).

PYTHON_WINDOWS = Componente(
    nome="Python embeddable (Windows)",
    versao="3.14.10",
    url="https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip",
    sha256="90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159",
)
PYTHON_LINUX = Componente(
    nome="Python portátil (Linux, python-build-standalone)",
    versao="3.14.7",
    url="https://github.com/astral-sh/python-build-standalone/releases/download/20260924/"
        "cpython-3.14.7%2B20260924-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz",
    sha256="bd0d0568ccded07bbf1c87727230dc5dd0187e706a87da23c4de78388a229b78",
)
MINGIT = Componente(
    nome="MinGit",
    versao="2.56.0.4",
    url="https://github.com/git-for-windows/git/releases/download/v2.56.0.windows.4/MinGit-2.56.0.4-64-bit.zip",
    sha256="e3bf78351fe777fba47ddee5950082f8a98bb0f02604fdc7ba3ee2cb68ffa877",
)
PYTHON = PYTHON_WINDOWS  # compatibilidade com o nome anterior


@dataclass(frozen=True)
class Plataforma:
    nome: str
    python: Componente
    git: Componente | None          # MinGit no Windows; no Linux, Git do sistema
    plataformas_pip: tuple[str, ...]
    extensao: str

    def site_packages(self, versao_python: str) -> str:
        if self.nome == "windows":
            return "python/Lib/site-packages"
        return f"python/lib/python{versao_curta(versao_python)}/site-packages"


WINDOWS = Plataforma("windows", PYTHON_WINDOWS, MINGIT, ("win_amd64",), ".zip")
LINUX = Plataforma("linux", PYTHON_LINUX, None,
                   ("manylinux_2_28_x86_64", "manylinux2014_x86_64"), ".tar.gz")
PLATAFORMAS = {"windows": WINDOWS, "linux": LINUX}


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


def eh_windows() -> bool:
    return os.name == "nt"


def pip_disponivel() -> bool:
    """O Python que roda o script precisa de pip para instalar as dependências no pacote."""
    proc = subprocess.run([sys.executable, "-m", "pip", "--version"], capture_output=True, text=True)
    return proc.returncode == 0


# --- etapas -----------------------------------------------------------------------

def obter_componente(comp: Componente, cache: Path, baixar: Baixador) -> Path:
    """Baixa (ou reaproveita do cache) e confere o SHA-256."""
    cache.mkdir(parents=True, exist_ok=True)
    arquivo = cache / comp.arquivo
    if not arquivo.is_file():
        log(f"Baixando {comp.nome} {comp.versao}...")
        temporario = arquivo.with_name(arquivo.name + ".parcial")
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
    por HTTPS o Git usa o gerenciador de credenciais (ou nem pede login, se o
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


def extrair(arquivo: Path, destino: Path) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    if arquivo.name.endswith((".tar.gz", ".tgz")):
        with tarfile.open(arquivo) as tf:
            # 'tar' preserva links simbólicos e bits de execução, mas bloqueia caminhos
            # absolutos ou que saiam da pasta de destino.
            if hasattr(tarfile, "tar_filter"):
                tf.extractall(destino, filter="tar")
            else:  # pragma: no cover — Python sem filtros de extração
                tf.extractall(destino)
        return
    with zipfile.ZipFile(arquivo) as zf:
        zf.extractall(destino)


def configurar_pth(pasta_python: Path) -> Path:
    """
    Ajusta o pythonXY._pth do embeddable (Windows): inclui Lib\\site-packages e ativa
    'import site' (necessário para o pip e as dependências). A pasta do programa
    entra no sys.path pelo próprio main.py.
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


def instalar_python(plataforma: Plataforma, arquivo: Path, raiz: Path) -> None:
    log(f"Instalando {plataforma.python.nome} em python/...")
    if plataforma.nome == "windows":
        extrair(arquivo, raiz / "python")
        configurar_pth(raiz / "python")
        return

    extrair(arquivo, raiz)  # o tar do python-build-standalone já traz a pasta python/
    if not (raiz / "python" / "bin" / "python3").exists():
        raise MontagemError(f"{arquivo.name} não contém python/bin/python3.")
    preparar_para_pendrive(raiz / "python")


# Pastas do Python portátil que não são usadas para rodar o FabricaCLI. A share/terminfo
# tem centenas de links e nomes que só diferem por maiúsculas (colidem em FAT/exFAT).
PASTAS_DISPENSAVEIS_LINUX = ("share", "include")


def preparar_para_pendrive(pasta_python: Path) -> None:
    """
    Deixa o Python portátil copiável para pendrive (FAT32/exFAT), que não guarda links
    simbólicos: remove pastas dispensáveis e troca cada link restante por uma cópia real.
    """
    for nome in PASTAS_DISPENSAVEIS_LINUX:
        alvo = pasta_python / nome
        if alvo.is_dir() and not alvo.is_symlink():
            shutil.rmtree(alvo)

    links = sorted((p for p in pasta_python.rglob("*") if p.is_symlink()), key=lambda p: len(p.parts))
    for link in reversed(links):  # mais profundos primeiro
        destino = link.resolve()
        if not destino.exists():
            link.unlink()  # link quebrado: nada a copiar
            continue
        link.unlink()
        if destino.is_dir():
            shutil.copytree(destino, link, symlinks=False)
        else:
            shutil.copy2(destino, link)
    log(f"Python preparado para pendrive: {len(links)} link(s) substituído(s) por cópias.")


def verificar_nomes_para_pendrive(raiz: Path) -> None:
    """Recusa nomes que só diferem por maiúsculas/minúsculas: colidem em FAT, exFAT e NTFS."""
    vistos: dict[str, Path] = {}
    colisoes = []
    for caminho in raiz.rglob("*"):
        chave = str(caminho.relative_to(raiz)).lower()
        if chave in vistos:
            colisoes.append(f"{vistos[chave].relative_to(raiz)} × {caminho.relative_to(raiz)}")
        else:
            vistos[chave] = caminho
    if colisoes:
        raise MontagemError(
            "Arquivos com nomes que só diferem por maiúsculas/minúsculas (colidem em pendrive):\n  "
            + "\n  ".join(colisoes[:10])
        )


def versao_curta(versao: str) -> str:
    """'3.14.10' -> '3.14' (formato do --python-version do pip)."""
    return ".".join(versao.split(".")[:2])


def comando_pip(site_packages: Path, dependencias: list[str], versao_python: str,
                plataforma: Plataforma = WINDOWS) -> list[str]:
    """pip do Python que roda o script, instalando wheels da plataforma alvo no python/ do pacote."""
    opcoes_plataforma = [arg for p in plataforma.plataformas_pip for arg in ("--platform", p)]
    return [
        sys.executable, "-m", "pip", "install",
        "--target", str(site_packages),
        *opcoes_plataforma,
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


def compactar_zip(pasta: Path, arquivo: Path) -> None:
    with zipfile.ZipFile(arquivo, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(pasta.rglob("*")):
            zf.write(item, Path("FabricaCLI") / item.relative_to(pasta))


def compactar_tar(pasta: Path, arquivo: Path) -> None:
    """tar.gz preserva as permissões de execução (o Python portátil já vem sem links simbólicos)."""
    def anonimizar(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        return info

    with tarfile.open(arquivo, "w:gz") as tf:
        tf.add(pasta, arcname="FabricaCLI", filter=anonimizar)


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
    plataforma: Plataforma = WINDOWS,
    python: Componente | None = None,
    mingit: Componente | None = None,
    forcar: bool = False,
    gerar_zip: bool = True,
    baixar: Baixador = baixar_padrao,
    executar: Executor = executar_padrao,
) -> Path:
    """
    Monta o pacote de uma plataforma e retorna o caminho do arquivo compactado
    (ou da pasta, se gerar_zip=False).

    A montagem acontece numa pasta temporária do sistema e só o resultado vai para
    a saída. Assim a saída pode ficar num drive do Windows montado no WSL
    (/mnt/d), onde o 'git clone' falha por não conseguir ajustar permissões.
    """
    if plataforma.nome == "linux" and eh_windows():
        raise MontagemError(
            "O pacote Linux precisa ser gerado no Linux ou no WSL: o Windows não preserva "
            "os links simbólicos e as permissões de execução do Python portátil."
        )

    if branch_atualizacao and branch_atualizacao != branch:
        raise MontagemError(
            f"--branch-atualizacao '{branch_atualizacao}' diferente de --branch '{branch}': a instalação "
            "ficaria numa branch e atualizaria de outra, e o updater bloqueia isso. Use o mesmo valor "
            f"nas duas opções (ex.: --branch {branch_atualizacao} --branch-atualizacao {branch_atualizacao})."
        )

    if not pip_disponivel():
        raise MontagemError(
            f"O Python que está rodando este script ({sys.executable}) não tem pip.\n"
            "Rode o script com o ambiente de desenvolvimento ativo: conda activate fabricacli"
        )

    python = python or plataforma.python
    git_embutido = (mingit or plataforma.git) if plataforma.git else None

    saida = Path(saida).resolve()
    pasta_final = saida / f"FabricaCLI-{plataforma.nome}"
    cache = saida / "_cache"
    repo_pacote = url_https(repo)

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

    log(f"=== Pacote {plataforma.nome} ===")
    # Downloads primeiro: se um hash falhar, nada foi montado ainda.
    arquivo_python = obter_componente(python, cache, baixar)
    arquivo_git = obter_componente(git_embutido, cache, baixar) if git_embutido else None

    with tempfile.TemporaryDirectory(prefix="fabricacli-", ignore_cleanup_errors=True) as temporaria:
        raiz = Path(temporaria) / "FabricaCLI"

        # Clona pelo endereço de quem publica (ex.: SSH, que funciona no WSL), mas o
        # pacote fica apontando para HTTPS: as máquinas da sala não têm chave SSH.
        clonar(repo, branch, raiz, executar)
        if repo_pacote != repo:
            executar(["git", "-C", str(raiz), "remote", "set-url", "origin", repo_pacote])
            log(f"Pacote vai se atualizar por HTTPS: {repo_pacote}")
        # NTFS, FAT32 e exFAT (pendrive) não guardam o bit de execução: sem isso,
        # arquivos executáveis do repositório apareceriam como modificados.
        executar(["git", "-C", str(raiz), "config", "core.filemode", "false"])

        instalar_python(plataforma, arquivo_python, raiz)

        dependencias = Updater(raiz).coletar_dependencias()
        log(f"Instalando pip e dependências: {', '.join(dependencias) or '(nenhuma)'}...")
        site_packages = raiz / plataforma.site_packages(python.versao)
        site_packages.mkdir(parents=True, exist_ok=True)
        executar(comando_pip(site_packages, dependencias, python.versao, plataforma))

        if arquivo_git:
            log("Instalando MinGit em git/...")
            extrair(arquivo_git, raiz / "git")

        if branch_atualizacao:
            escrever_config_local(raiz, branch_atualizacao)
            log(f"config.local.json: atualizações virão de '{branch_atualizacao}'.")

        verificar_nomes_para_pendrive(raiz)

        if not gerar_zip:
            # Linux precisa das permissões de execução (copy2); no Windows/drvfs, copiar
            # permissões falha, e o conteúdo basta (copyfile).
            copiar = shutil.copy2 if plataforma.nome == "linux" else shutil.copyfile
            try:
                shutil.copytree(raiz, pasta_final, copy_function=copiar,
                                symlinks=True, dirs_exist_ok=False)
            except (OSError, shutil.Error) as erro:
                raise MontagemError(
                    f"Não foi possível copiar a pasta montada para '{pasta_final}': {erro}.\n"
                    "Gere o pacote compactado (sem --sem-zip) e descompacte no destino."
                ) from erro
            log(f"Pronto: {pasta_final}")
            return pasta_final

        arquivo = saida / f"FabricaCLI-{commit_atual(raiz)}-{plataforma.nome}{plataforma.extensao}"
        if arquivo.exists() and not forcar:
            raise MontagemError(f"{arquivo} já existe. Use --forcar para substituir.")
        log(f"Compactando em {arquivo.name}...")
        if plataforma.extensao == ".zip":
            compactar_zip(raiz, arquivo)
        else:
            compactar_tar(raiz, arquivo)
        log(f"Pronto: {arquivo}")
        return arquivo


def plataformas_escolhidas(opcao: str) -> list[Plataforma]:
    if opcao != "todas":
        return [PLATAFORMAS[opcao]]
    if eh_windows():
        log("No Windows, só o pacote Windows é gerado. Gere o pacote Linux no Linux ou no WSL.")
        return [WINDOWS]
    return [WINDOWS, LINUX]


def repo_padrao() -> str:
    proc = subprocess.run(
        ["git", "-C", str(RAIZ_PROJETO), "remote", "get-url", "origin"],
        capture_output=True, text=True,
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Monta os pacotes de instalação portáteis do FabricaCLI (Windows e Linux).",
        add_help=False,
    )
    parser.add_argument("-h", "--ajuda", action="help", help="mostra esta ajuda")
    parser.add_argument("--plataforma", choices=["windows", "linux", "todas"], default="todas",
                        help="pacote a gerar (padrão: todas)")
    parser.add_argument("--saida", type=Path, default=RAIZ_PROJETO / "dist",
                        help="pasta de saída (padrão: dist/)")
    parser.add_argument("--repo", default=repo_padrao(),
                        help="URL do repositório (padrão: origin deste projeto)")
    parser.add_argument("--branch", default="main", help="branch a empacotar (padrão: main)")
    parser.add_argument("--branch-atualizacao", default=None,
                        help="grava config.local.json para atualizar de outra branch (ex.: dev)")
    parser.add_argument("--forcar", action="store_true", help="substitui um pacote já montado")
    parser.add_argument("--sem-zip", action="store_true",
                        help="gera só a pasta, sem compactar")
    args = parser.parse_args(argv)

    if not args.repo:
        parser.error("não foi possível descobrir o repositório; informe --repo")

    try:
        for plataforma in plataformas_escolhidas(args.plataforma):
            montar(args.saida, args.repo, args.branch, args.branch_atualizacao, plataforma,
                   forcar=args.forcar, gerar_zip=not args.sem_zip)
    except MontagemError as erro:
        print(f"\n[montar_pacote] ERRO: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
