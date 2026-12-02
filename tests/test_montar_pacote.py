"""
Testes do script de montagem do pacote portátil (ADR-0003).

Sem rede: o Python embeddable e o MinGit são zips falsos com a mesma
estrutura dos oficiais, o "GitHub" é um repositório bare local e o pip é
simulado (os comandos são registrados, não executados).
"""

import hashlib
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from core.updater import Updater, localizar_git
from scripts import montar_pacote as mp

PTH_ORIGINAL = "python314.zip\n.\n\n# Uncomment to run site.main() automatically\n#import site\n"
RAIZ_PROJETO = Path(__file__).resolve().parents[1]


def criar_zip(caminho: Path, arquivos: dict[str, str]) -> mp.Componente:
    with zipfile.ZipFile(caminho, "w") as zf:
        for nome, conteudo in arquivos.items():
            zf.writestr(nome, conteudo)
    return mp.Componente(
        nome=caminho.stem, versao="3.14.10", url=f"https://exemplo/{caminho.name}",
        sha256=hashlib.sha256(caminho.read_bytes()).hexdigest(),
    )


@pytest.fixture
def origem(tmp_path, monkeypatch) -> dict:
    """Zips falsos (servidos por um 'baixador' local) e um repositório remoto bare."""
    for var, valor in {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t",
                       "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t",
                       "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig_vazio")}.items():
        monkeypatch.setenv(var, valor)

    servidor = tmp_path / "servidor"
    servidor.mkdir()
    python = criar_zip(servidor / "python-3.14.10-embed-amd64.zip",
                       {"python.exe": "exe", "python314.zip": "stdlib", "python314._pth": PTH_ORIGINAL})
    mingit = criar_zip(servidor / "MinGit-2.56.0.4-64-bit.zip",
                       {"cmd/git.exe": "exe", "etc/gitconfig": "[credential]\n\thelper = manager\n"})

    trabalho = tmp_path / "trabalho"
    remoto = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(trabalho)], check=True)
    (trabalho / "main.py").write_text("# fabrica\n")
    (trabalho / "requirements.txt").write_text("rich>=13\n")
    (trabalho / "plugins" / "pdf").mkdir(parents=True)
    (trabalho / "plugins" / "pdf" / "main.py").write_text("x = 1\n")
    (trabalho / "plugins" / "pdf" / "requirements.txt").write_text("pypdf>=4\n")
    (trabalho / ".gitignore").write_text("/python/\n/git/\nconfig.local.json\n")
    for cmd in (["add", "-A"], ["commit", "-qm", "inicial"], ["remote", "add", "origin", str(remoto)],
                ["push", "-q", "origin", "main"]):
        subprocess.run(["git", "-C", str(trabalho), *cmd], check=True)

    baixados: list[str] = []

    def baixar(url: str, destino: Path) -> None:
        baixados.append(url)
        destino.write_bytes((servidor / url.rsplit("/", 1)[-1]).read_bytes())

    return {"python": python, "mingit": mingit, "remoto": str(remoto), "baixar": baixar,
            "baixados": baixados, "trabalho": trabalho}


@pytest.fixture
def pip_registrado():
    """Executor que roda o git de verdade e só registra o comando do pip."""
    comandos: list[list[str]] = []

    def executar(comando: list[str]) -> None:
        if comando[1:3] == ["-m", "pip"]:
            comandos.append(comando)
            return
        mp.executar_padrao(comando)

    return comandos, executar


def montar(tmp_path, origem, pip_registrado, **kwargs):
    _, executar = pip_registrado
    return mp.montar(tmp_path / "dist", origem["remoto"], python=origem["python"],
                     mingit=origem["mingit"], baixar=origem["baixar"], executar=executar, **kwargs)


# --- montagem completa ------------------------------------------------------------------

class TestMontagem:

    def test_estrutura_do_pacote(self, tmp_path, origem, pip_registrado):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False)
        raiz = tmp_path / "dist" / "FabricaCLI-windows"

        assert (raiz / "main.py").is_file()
        assert (raiz / ".git").is_dir()
        assert (raiz / "python" / "python.exe").is_file()
        assert (raiz / "python" / "Lib" / "site-packages").is_dir()
        assert (raiz / "git" / "cmd" / "git.exe").is_file()
        assert not (raiz / "config.local.json").exists()

    def test_pth_ativa_site_packages(self, tmp_path, origem, pip_registrado):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False)

        linhas = (tmp_path / "dist" / "FabricaCLI-windows" / "python" / "python314._pth").read_text().splitlines()
        assert linhas == ["python314.zip", ".", "Lib\\site-packages", "import site"]

    def test_pip_instala_pip_e_dependencias_do_nucleo_e_plugins_para_windows(
        self, tmp_path, origem, pip_registrado
    ):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False)

        [comando] = pip_registrado[0]
        assert comando[-3:] == ["pip", "rich>=13", "pypdf>=4"]
        for par in (["--platform", "win_amd64"], ["--python-version", "3.14"],
                    ["--implementation", "cp"]):
            i = comando.index(par[0])
            assert comando[i:i + 2] == par
        assert "--only-binary=:all:" in comando
        destino = Path(comando[comando.index("--target") + 1])
        assert destino.parts[-4:] == ("FabricaCLI", "python", "Lib", "site-packages")
        assert not destino.is_relative_to(tmp_path / "dist")  # montado na pasta temporária

    def test_pacote_e_uma_instalacao_valida_para_o_updater(self, tmp_path, origem, pip_registrado, monkeypatch):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False)
        raiz = tmp_path / "dist" / "FabricaCLI-windows"

        info = Updater(raiz).descrever()
        assert info.branch_local == "main"
        assert info.commit is not None
        # python/ e git/ não sujam a árvore: o reset --hard nunca vai mexer neles
        status = subprocess.run(["git", "-C", str(raiz), "status", "--porcelain"],
                                capture_output=True, text=True, check=True).stdout
        assert status == ""
        monkeypatch.setattr("core.updater.NOME_EXECUTAVEL_GIT", "git.exe")
        assert localizar_git(raiz) == str(raiz / "git" / "cmd" / "git.exe")

    def test_branch_de_atualizacao_grava_config_local(self, tmp_path, origem, pip_registrado):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False, branch="main", branch_atualizacao="main")

        config = json.loads((tmp_path / "dist" / "FabricaCLI-windows" / "config.local.json").read_text())
        assert config == {"atualizacao": {"branch": "main"}}

    def test_gera_zip_com_tudo_dentro_de_fabricacli(self, tmp_path, origem, pip_registrado):
        arquivo = montar(tmp_path, origem, pip_registrado)

        assert arquivo.name.startswith("FabricaCLI-") and arquivo.suffix == ".zip"
        with zipfile.ZipFile(arquivo) as zf:
            nomes = set(zf.namelist())
        for esperado in ("FabricaCLI/main.py", "FabricaCLI/python/python.exe",
                         "FabricaCLI/git/cmd/git.exe", "FabricaCLI/.git/HEAD"):
            assert esperado in nomes


class TestPastaTemporaria:

    def test_clone_nunca_acontece_na_pasta_de_saida(self, tmp_path, origem):
        """Simula o /mnt/d do WSL: qualquer git dentro da saída falharia."""
        saida = tmp_path / "dist"

        def executar(comando):
            if any(str(saida) in parte for parte in comando):
                raise mp.MontagemError(f"git dentro da saída: {comando}")
            if comando[1:3] == ["-m", "pip"]:
                return
            mp.executar_padrao(comando)

        arquivo = mp.montar(saida, origem["remoto"], python=origem["python"], mingit=origem["mingit"],
                            baixar=origem["baixar"], executar=executar)

        assert arquivo.parent == saida
        assert sorted(p.name for p in saida.iterdir()) == sorted(["_cache", arquivo.name])

    def test_pacote_ignora_bit_de_execucao(self, tmp_path, origem, pip_registrado):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False)
        raiz = tmp_path / "dist" / "FabricaCLI-windows"

        valor = subprocess.run(["git", "-C", str(raiz), "config", "core.filemode"],
                               capture_output=True, text=True).stdout.strip()
        assert valor == "false"

    def test_nao_sobrescreve_zip_existente_sem_forcar(self, tmp_path, origem, pip_registrado):
        montar(tmp_path, origem, pip_registrado)

        with pytest.raises(mp.MontagemError, match="--forcar"):
            montar(tmp_path, origem, pip_registrado)
        assert montar(tmp_path, origem, pip_registrado, forcar=True).is_file()


# --- segurança e repetição ---------------------------------------------------------------

class TestSegurancaERepeticao:

    def test_hash_errado_interrompe_antes_de_montar_e_descarta_arquivo(self, tmp_path, origem, pip_registrado):
        adulterado = mp.Componente("Python embeddable", "3.14.10", origem["python"].url, "0" * 64)
        _, executar = pip_registrado

        with pytest.raises(mp.MontagemError, match="SHA-256"):
            mp.montar(tmp_path / "dist", origem["remoto"], python=adulterado, mingit=origem["mingit"],
                      baixar=origem["baixar"], executar=executar)

        assert not (tmp_path / "dist" / "FabricaCLI-windows").exists()
        assert not (tmp_path / "dist" / "_cache" / adulterado.arquivo).exists()

    def test_reaproveita_downloads_do_cache(self, tmp_path, origem, pip_registrado):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False)
        montar(tmp_path, origem, pip_registrado, gerar_zip=False, forcar=True)

        assert len(origem["baixados"]) == 2  # um download por componente, não quatro

    def test_nao_sobrescreve_pacote_existente_sem_forcar(self, tmp_path, origem, pip_registrado):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False)

        with pytest.raises(mp.MontagemError, match="--forcar"):
            montar(tmp_path, origem, pip_registrado, gerar_zip=False)

    def test_pasta_de_saida_inacessivel_vira_erro_claro(self, tmp_path, origem, pip_registrado):
        bloqueio = tmp_path / "arquivo"
        bloqueio.write_text("x")  # um arquivo no lugar da pasta: mkdir falha
        _, executar = pip_registrado

        with pytest.raises(mp.MontagemError, match="Não foi possível criar a pasta de saída"):
            mp.montar(bloqueio / "dist", origem["remoto"], python=origem["python"],
                      mingit=origem["mingit"], baixar=origem["baixar"], executar=executar)

    def test_branch_de_atualizacao_diferente_da_empacotada_e_recusada(self, tmp_path, origem, pip_registrado):
        with pytest.raises(mp.MontagemError, match="diferente de --branch"):
            montar(tmp_path, origem, pip_registrado, branch="main", branch_atualizacao="dev")
        assert origem["baixados"] == []  # recusado antes de qualquer download

    def test_python_sem_pip_e_recusado_antes_de_baixar(self, tmp_path, origem, pip_registrado, monkeypatch):
        monkeypatch.setattr(mp, "pip_disponivel", lambda: False)

        with pytest.raises(mp.MontagemError, match="conda activate fabricacli"):
            montar(tmp_path, origem, pip_registrado)
        assert origem["baixados"] == []
        assert not (tmp_path / "dist" / "_cache").exists()

    def test_falha_do_pip_interrompe_a_montagem(self, tmp_path, origem):
        def executar(comando):
            if comando[1:3] == ["-m", "pip"]:
                raise mp.MontagemError("pip falhou")
            mp.executar_padrao(comando)

        with pytest.raises(mp.MontagemError, match="pip falhou"):
            mp.montar(tmp_path / "dist", origem["remoto"], python=origem["python"],
                      mingit=origem["mingit"], baixar=origem["baixar"], executar=executar)

    def test_main_retorna_1_com_mensagem_clara(self, tmp_path, capsys, monkeypatch):
        def falha(*args, **kwargs):
            raise mp.MontagemError("sem rede")
        monkeypatch.setattr(mp, "montar", falha)

        assert mp.main(["--saida", str(tmp_path), "--repo", "x"]) == 1
        assert "ERRO: sem rede" in capsys.readouterr().err


# --- unidades -------------------------------------------------------------------------------

class TestUnidades:

    def test_configurar_pth_e_idempotente(self, tmp_path):
        (tmp_path / "python314._pth").write_text(PTH_ORIGINAL)
        mp.configurar_pth(tmp_path)
        primeira = (tmp_path / "python314._pth").read_text()
        mp.configurar_pth(tmp_path)

        assert (tmp_path / "python314._pth").read_text() == primeira
        assert primeira.count("import site") == 1

    def test_configurar_pth_sem_arquivo_falha(self, tmp_path):
        with pytest.raises(mp.MontagemError):
            mp.configurar_pth(tmp_path)

    @pytest.mark.parametrize("url, esperado", [
        ("git@github.com:JonasFarias93/FabricaCLI.git", "https://github.com/JonasFarias93/FabricaCLI.git"),
        ("git@github.com:JonasFarias93/FabricaCLI", "https://github.com/JonasFarias93/FabricaCLI.git"),
        ("ssh://git@github.com/JonasFarias93/FabricaCLI.git", "https://github.com/JonasFarias93/FabricaCLI.git"),
        ("https://github.com/JonasFarias93/FabricaCLI.git", "https://github.com/JonasFarias93/FabricaCLI.git"),
        ("/srv/remoto.git", "/srv/remoto.git"),
    ])
    def test_url_https(self, url, esperado):
        assert mp.url_https(url) == esperado

    def test_clona_pelo_endereco_original_e_pacote_aponta_para_https(self, tmp_path, origem):
        ssh = "git@github.com:JonasFarias93/FabricaCLI.git"
        clonados = []

        def executar(comando):
            if comando[:2] == ["git", "clone"]:
                clonados.append(comando[-2])
                comando = [*comando[:-2], origem["remoto"], comando[-1]]  # sem rede no teste
            if comando[1:3] == ["-m", "pip"]:
                return
            mp.executar_padrao(comando)

        raiz = mp.montar(tmp_path / "dist", ssh, python=origem["python"], mingit=origem["mingit"],
                         baixar=origem["baixar"], executar=executar, gerar_zip=False)

        assert clonados == [ssh]  # quem publica usa o próprio acesso (SSH)
        url = subprocess.run(["git", "-C", str(raiz), "remote", "get-url", "origin"],
                             capture_output=True, text=True, check=True).stdout.strip()
        assert url == "https://github.com/JonasFarias93/FabricaCLI.git"

    def test_endereco_https_ou_local_nao_e_alterado(self, tmp_path, origem, pip_registrado):
        raiz = montar(tmp_path, origem, pip_registrado, gerar_zip=False)

        url = subprocess.run(["git", "-C", str(raiz), "remote", "get-url", "origin"],
                             capture_output=True, text=True, check=True).stdout.strip()
        assert url == origem["remoto"]

    @pytest.mark.parametrize("versao, curta", [("3.14.10", "3.14"), ("3.15.0", "3.15")])
    def test_versao_curta(self, versao, curta):
        assert mp.versao_curta(versao) == curta

    def test_versoes_fixas_do_adr(self):
        assert mp.PYTHON.versao == "3.14.10" and mp.PYTHON.arquivo == "python-3.14.10-embed-amd64.zip"
        assert mp.MINGIT.versao == "2.56.0.4" and mp.MINGIT.arquivo == "MinGit-2.56.0.4-64-bit.zip"
        assert all(len(c.sha256) == 64 for c in (mp.PYTHON, mp.MINGIT))


# --- inicializador e .gitignore do projeto real ------------------------------------------------

class TestArquivosDoProjeto:

    def test_inicializador_usa_so_o_python_embutido(self):
        bat = (RAIZ_PROJETO / "FabricaCLI.bat").read_bytes()

        assert b"\r\n" in bat and b"\n" not in bat.replace(b"\r\n", b"")  # CRLF puro
        texto = bat.decode("ascii")
        assert '"%RAIZ%python\\python.exe" "%RAIZ%main.py"' in texto
        assert "exit /b 1" in texto  # para com mensagem se python\ não existir
        linhas_execucao = [l for l in texto.splitlines()
                           if "main.py" in l and not l.strip().lower().startswith("echo")]  # mensagens não executam
        assert linhas_execucao == ['"%RAIZ%python\\python.exe" "%RAIZ%main.py" %*']

    def test_gitignore_ignora_python_git_e_dist_so_na_raiz(self):
        def ignorado(caminho: str) -> bool:
            return subprocess.run(["git", "-C", str(RAIZ_PROJETO), "check-ignore", "-q", caminho]).returncode == 0

        assert ignorado("python/python.exe")
        assert ignorado("git/cmd/git.exe")
        assert ignorado("dist/FabricaCLI-abc1234.zip")
        assert not ignorado("plugins/meu_plugin/git/arquivo.py")


# --- pacote Linux --------------------------------------------------------------------------

def criar_tar_python_linux(caminho: Path) -> mp.Componente:
    """tar.gz com a mesma estrutura do python-build-standalone (python/bin/python3 -> python3.14)."""
    import io
    import tarfile

    with tarfile.open(caminho, "w:gz") as tf:
        for nome, conteudo, modo in [
            ("python/bin/python3.14", b"#!/bin/sh\necho python\n", 0o755),
            ("python/lib/python3.14/os.py", b"# stdlib\n", 0o644),
            ("python/lib/libpython3.14.so.1.0", b"ELF", 0o755),
            ("python/include/python3.14/Python.h", b"/* h */", 0o644),
            ("python/share/terminfo/h/hp2621", b"ti", 0o644),
        ]:
            info = tarfile.TarInfo(nome)
            info.size, info.mode = len(conteudo), modo
            tf.addfile(info, io.BytesIO(conteudo))
        for nome, alvo in [("python/bin/python3", "python3.14"),
                           ("python/lib/libpython3.14.so", "libpython3.14.so.1.0"),
                           ("python/share/terminfo/2/2621A", "../h/hp2621"),
                           ("python/share/terminfo/2/2621a", "../h/hp2621")]:
            link = tarfile.TarInfo(nome)
            link.type, link.linkname = tarfile.SYMTYPE, alvo
            tf.addfile(link)
    return mp.Componente("Python Linux (teste)", "3.14.7", f"https://exemplo/{caminho.name}",
                         hashlib.sha256(caminho.read_bytes()).hexdigest())


@pytest.fixture
def python_linux(tmp_path, origem):
    comp = criar_tar_python_linux(tmp_path / "servidor" / "cpython-3.14.7-linux.tar.gz")
    return comp


def montar_linux(tmp_path, origem, pip_registrado, python_linux, **kwargs):
    _, executar = pip_registrado
    return mp.montar(tmp_path / "dist", origem["remoto"], plataforma=mp.LINUX, python=python_linux,
                     baixar=origem["baixar"], executar=executar, **kwargs)


class TestPacoteLinux:

    def test_estrutura_sem_git_embutido(self, tmp_path, origem, pip_registrado, python_linux):
        raiz = montar_linux(tmp_path, origem, pip_registrado, python_linux, gerar_zip=False)

        assert raiz.name == "FabricaCLI-linux"
        assert os.access(raiz / "python" / "bin" / "python3.14", os.X_OK)
        assert (raiz / "python" / "lib" / "python3.14" / "site-packages").is_dir()
        assert not (raiz / "git").exists()  # no Linux, Git do sistema
        assert origem["baixados"] == [python_linux.url]  # MinGit não é baixado

    def test_pip_instala_wheels_linux_no_site_packages_do_python_portatil(
        self, tmp_path, origem, pip_registrado, python_linux
    ):
        montar_linux(tmp_path, origem, pip_registrado, python_linux, gerar_zip=False)

        [comando] = pip_registrado[0]
        plataformas = [comando[i + 1] for i, arg in enumerate(comando) if arg == "--platform"]
        assert plataformas == ["manylinux_2_28_x86_64", "manylinux2014_x86_64"]
        destino = Path(comando[comando.index("--target") + 1])
        assert destino.parts[-5:] == ("FabricaCLI", "python", "lib", "python3.14", "site-packages")
        assert comando[-3:] == ["pip", "rich>=13", "pypdf>=4"]

    def test_tar_gz_sem_links_e_com_execucao(self, tmp_path, origem, pip_registrado, python_linux):
        import tarfile

        arquivo = montar_linux(tmp_path, origem, pip_registrado, python_linux)

        assert arquivo.name.endswith("-linux.tar.gz")
        with tarfile.open(arquivo) as tf:
            membros = {m.name: m for m in tf.getmembers()}
        assert not [m for m in membros.values() if m.issym() or m.islnk()]  # copiável para pendrive
        python3 = membros["FabricaCLI/python/bin/python3"]
        assert python3.isfile() and python3.mode & 0o111  # cópia real, executável
        assert "FabricaCLI/.git/HEAD" in membros
        assert all(m.uid == 0 and m.uname == "" for m in membros.values())

    def test_pacote_linux_ignora_bit_de_execucao(self, tmp_path, origem, pip_registrado, python_linux):
        raiz = montar_linux(tmp_path, origem, pip_registrado, python_linux, gerar_zip=False)

        valor = subprocess.run(["git", "-C", str(raiz), "config", "core.filemode"],
                               capture_output=True, text=True).stdout.strip()
        assert valor == "false"  # FAT/exFAT do pendrive não guardam permissões

    def test_python_preparado_para_pendrive(self, tmp_path, origem, pip_registrado, python_linux):
        raiz = montar_linux(tmp_path, origem, pip_registrado, python_linux, gerar_zip=False)
        python = raiz / "python"

        assert not (python / "share").exists() and not (python / "include").exists()
        assert not [p for p in python.rglob("*") if p.is_symlink()]
        assert (python / "bin" / "python3").read_bytes() == (python / "bin" / "python3.14").read_bytes()
        assert (python / "lib" / "libpython3.14.so").read_bytes() == b"ELF"

    def test_no_windows_recusa_gerar_pacote_linux(self, tmp_path, origem, python_linux, monkeypatch):
        monkeypatch.setattr(mp, "eh_windows", lambda: True)

        with pytest.raises(mp.MontagemError, match="Linux ou no WSL"):
            mp.montar(tmp_path / "dist", origem["remoto"], plataforma=mp.LINUX, python=python_linux,
                      baixar=origem["baixar"])

    def test_tar_sem_python3_e_rejeitado(self, tmp_path, origem, pip_registrado):
        import io
        import tarfile

        caminho = tmp_path / "servidor" / "errado.tar.gz"
        with tarfile.open(caminho, "w:gz") as tf:
            info = tarfile.TarInfo("outra_coisa/arquivo")
            info.size = 1
            tf.addfile(info, io.BytesIO(b"x"))
        comp = mp.Componente("x", "3.14.7", "https://exemplo/errado.tar.gz",
                             hashlib.sha256(caminho.read_bytes()).hexdigest())

        with pytest.raises(mp.MontagemError, match="python/bin/python3"):
            montar_linux(tmp_path, origem, pip_registrado, comp, gerar_zip=False)


class TestEscolhaDePlataformas:

    def test_todas_no_linux_gera_windows_e_linux(self, monkeypatch):
        monkeypatch.setattr(mp, "eh_windows", lambda: False)
        assert mp.plataformas_escolhidas("todas") == [mp.WINDOWS, mp.LINUX]

    def test_todas_no_windows_gera_so_windows(self, monkeypatch):
        monkeypatch.setattr(mp, "eh_windows", lambda: True)
        assert mp.plataformas_escolhidas("todas") == [mp.WINDOWS]

    def test_main_monta_cada_plataforma(self, tmp_path, monkeypatch):
        chamadas = []
        monkeypatch.setattr(mp, "eh_windows", lambda: False)
        monkeypatch.setattr(mp, "montar", lambda *a, **k: chamadas.append(a[4].nome))

        assert mp.main(["--saida", str(tmp_path), "--repo", "x"]) == 0
        assert chamadas == ["windows", "linux"]

    def test_versao_fixa_do_python_linux(self):
        assert mp.PYTHON_LINUX.versao == "3.14.7"
        assert mp.PYTHON_LINUX.arquivo == "cpython-3.14.7+20260924-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
        assert mp.LINUX.site_packages("3.14.7") == "python/lib/python3.14/site-packages"


# --- inicializador Linux ---------------------------------------------------------------------

def copiar_inicializador(destino: Path) -> Path:
    destino.mkdir(parents=True, exist_ok=True)
    sh = destino / "FabricaCLI.sh"
    shutil.copy(RAIZ_PROJETO / "FabricaCLI.sh", sh)
    sh.chmod(0o755)
    return sh


class TestInicializadorLinux:

    def test_sem_python_embutido_para_com_mensagem(self, tmp_path):
        sh = copiar_inicializador(tmp_path / "instalacao")

        proc = subprocess.run([str(sh)], capture_output=True, text=True)

        assert proc.returncode == 1
        assert "Python embutido não encontrado" in proc.stderr

    def test_pacote_windows_no_linux_explica_qual_pacote_usar(self, tmp_path):
        raiz = tmp_path / "instalacao"
        sh = copiar_inicializador(raiz)
        (raiz / "python").mkdir()
        (raiz / "python" / "python.exe").write_text("MZ")

        proc = subprocess.run(["sh", str(sh)], capture_output=True, text=True)

        assert proc.returncode == 1
        assert "pacote para WINDOWS" in proc.stderr and "linux.tar.gz" in proc.stderr

    def test_clone_do_repositorio_orienta_desenvolvimento_ou_pacote(self, tmp_path):
        raiz = tmp_path / "clone"
        sh = copiar_inicializador(raiz)
        (raiz / ".git").mkdir()

        proc = subprocess.run(["sh", str(sh)], capture_output=True, text=True)

        assert proc.returncode == 1
        assert "clone do repositório" in proc.stderr and "conda activate fabricacli" in proc.stderr

    def test_pasta_python_incompleta(self, tmp_path):
        raiz = tmp_path / "instalacao"
        sh = copiar_inicializador(raiz)
        (raiz / "python" / "bin").mkdir(parents=True)

        proc = subprocess.run(["sh", str(sh)], capture_output=True, text=True)

        assert proc.returncode == 1
        assert "incompleta" in proc.stderr and "de novo" in proc.stderr

    def test_bat_tambem_reconhece_pacote_linux_e_clone(self):
        texto = (RAIZ_PROJETO / "FabricaCLI.bat").read_bytes().decode("ascii")
        assert 'if exist "%RAIZ%python\\bin\\python3"' in texto and "pacote para LINUX" in texto
        assert 'if exist "%RAIZ%.git\\"' in texto and "clone do repositorio" in texto
        assert "antivirus" in texto

    @staticmethod
    def _python_sem_bit_x(raiz: Path, corpo: str) -> Path:
        python = raiz / "python" / "bin" / "python3"
        python.parent.mkdir(parents=True)
        python.write_text(corpo)
        python.chmod(0o644)  # como no pendrive FAT montado com "showexec"
        return python

    @staticmethod
    def _carregador_falso(pasta: Path, funciona: bool = True) -> Path:
        # Faz o papel do ld-linux: roda o "binário" (aqui, um script sh) só lendo o arquivo.
        carregador = pasta / "ld-linux-falso"
        carregador.write_text('#!/bin/sh\nexec sh "$@"\n' if funciona else "#!/bin/sh\nexit 126\n")
        carregador.chmod(0o755)
        return carregador

    def test_python_sem_bit_x_roda_pelo_carregador_sem_remontar(self, tmp_path):
        raiz = tmp_path / "instalacao"
        sh = copiar_inicializador(raiz)
        python = self._python_sem_bit_x(
            raiz, 'echo "PYTHON=$0"; echo "ARGS=$*"; echo "CARREGADOR=$FABRICA_CARREGADOR"\n')
        carregador = self._carregador_falso(tmp_path)

        proc = subprocess.run(["sh", str(sh), "--teste"], capture_output=True, text=True,
                              env={**os.environ, "FABRICA_CARREGADOR_CANDIDATOS": f"/nao/existe {carregador}"})

        assert proc.returncode == 0, proc.stderr
        assert f"PYTHON={python}" in proc.stdout
        assert f"ARGS={raiz / 'main.py'} --teste" in proc.stdout
        assert f"CARREGADOR={carregador}" in proc.stdout
        assert "não pode ser executado" not in proc.stderr

    def test_noexec_de_verdade_orienta_a_montar_de_novo(self, tmp_path):
        raiz = tmp_path / "instalacao"
        sh = copiar_inicializador(raiz)
        self._python_sem_bit_x(raiz, "exit 0\n")
        carregador = self._carregador_falso(tmp_path, funciona=False)

        proc = subprocess.run(["sh", str(sh)], capture_output=True, text=True,
                              env={**os.environ, "FABRICA_CARREGADOR_CANDIDATOS": str(carregador)})

        assert proc.returncode == 1
        assert "noexec" in proc.stderr and "fmask=0022" in proc.stderr and "umount" in proc.stderr
        assert "não encontrado" not in proc.stderr

    def test_python_com_bit_x_nao_usa_carregador(self, tmp_path):
        raiz = tmp_path / "instalacao"
        sh = copiar_inicializador(raiz)
        python = raiz / "python" / "bin" / "python3"
        python.parent.mkdir(parents=True)
        python.write_text('#!/bin/sh\necho "CARREGADOR=[$FABRICA_CARREGADOR]"\n')
        python.chmod(0o755)

        proc = subprocess.run(["sh", str(sh)], capture_output=True, text=True,
                              env={**os.environ, "FABRICA_CARREGADOR": "/herdado/de/fora"})

        assert proc.returncode == 0, proc.stderr
        assert "CARREGADOR=[]" in proc.stdout

    def test_executa_main_com_o_python_da_propria_pasta_de_qualquer_diretorio(self, tmp_path):
        raiz = tmp_path / "instalacao"
        sh = copiar_inicializador(raiz)
        python = raiz / "python" / "bin" / "python3"
        python.parent.mkdir(parents=True)
        python.write_text('#!/bin/sh\necho "PYTHON=$0"; echo "ARGS=$*"; echo "UTF8=$PYTHONUTF8"\n')
        python.chmod(0o755)
        (tmp_path / "outro").mkdir()

        proc = subprocess.run([str(sh), "--teste"], capture_output=True, text=True, cwd=tmp_path / "outro")

        assert proc.returncode == 0, proc.stderr
        assert f"PYTHON={python}" in proc.stdout
        assert f"ARGS={raiz / 'main.py'} --teste" in proc.stdout
        assert "UTF8=1" in proc.stdout

    def test_avisa_quando_git_nao_esta_instalado(self, tmp_path):
        raiz = tmp_path / "instalacao"
        sh = copiar_inicializador(raiz)
        python = raiz / "python" / "bin" / "python3"
        python.parent.mkdir(parents=True)
        python.write_text("#!/bin/sh\nexit 0\n")
        python.chmod(0o755)
        bin_vazio = tmp_path / "bin_sem_git"
        bin_vazio.mkdir()
        for ferramenta in ("dirname",):
            (bin_vazio / ferramenta).symlink_to(shutil.which(ferramenta))

        proc = subprocess.run(["/bin/sh", str(sh)], capture_output=True, text=True,
                              env={"PATH": str(bin_vazio)})

        assert proc.returncode == 0
        assert "Git não encontrado" in proc.stderr

    def test_versionado_com_lf_e_bit_de_execucao(self):
        conteudo = (RAIZ_PROJETO / "FabricaCLI.sh").read_bytes()
        assert b"\r\n" not in conteudo
        assert conteudo.startswith(b"#!/bin/sh\n")
        modo = subprocess.run(["git", "-C", str(RAIZ_PROJETO), "ls-files", "-s", "FabricaCLI.sh"],
                              capture_output=True, text=True).stdout.split(" ")[0]
        assert modo == "100755"


class TestNomesParaPendrive:

    def test_colisao_de_maiusculas_e_recusada(self, tmp_path):
        (tmp_path / "Leia.txt").write_text("a")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "x").write_text("b")
        (tmp_path / "LEIA.TXT").write_text("c")

        with pytest.raises(mp.MontagemError, match="maiúsculas"):
            mp.verificar_nomes_para_pendrive(tmp_path)

    def test_nomes_distintos_passam(self, tmp_path):
        (tmp_path / "a.txt").write_text("a")
        (tmp_path / "b.txt").write_text("b")

        mp.verificar_nomes_para_pendrive(tmp_path)

    def test_link_quebrado_e_removido(self, tmp_path):
        python = tmp_path / "python"
        (python / "bin").mkdir(parents=True)
        (python / "bin" / "quebrado").symlink_to("nao_existe")

        mp.preparar_para_pendrive(python)

        assert not (python / "bin" / "quebrado").exists() and not (python / "bin" / "quebrado").is_symlink()
