"""
Testes do script de montagem do pacote portátil (ADR-0003).

Sem rede: o Python embeddable e o MinGit são zips falsos com a mesma
estrutura dos oficiais, o "GitHub" é um repositório bare local e o pip é
simulado (os comandos são registrados, não executados).
"""

import hashlib
import json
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
        raiz = tmp_path / "dist" / "FabricaCLI"

        assert (raiz / "main.py").is_file()
        assert (raiz / ".git").is_dir()
        assert (raiz / "python" / "python.exe").is_file()
        assert (raiz / "python" / "Lib" / "site-packages").is_dir()
        assert (raiz / "git" / "cmd" / "git.exe").is_file()
        assert not (raiz / "config.local.json").exists()

    def test_pth_ativa_site_packages(self, tmp_path, origem, pip_registrado):
        montar(tmp_path, origem, pip_registrado, gerar_zip=False)

        linhas = (tmp_path / "dist" / "FabricaCLI" / "python" / "python314._pth").read_text().splitlines()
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
        raiz = tmp_path / "dist" / "FabricaCLI"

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
        montar(tmp_path, origem, pip_registrado, gerar_zip=False, branch_atualizacao="dev")

        config = json.loads((tmp_path / "dist" / "FabricaCLI" / "config.local.json").read_text())
        assert config == {"atualizacao": {"branch": "dev"}}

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
        raiz = tmp_path / "dist" / "FabricaCLI"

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

        assert not (tmp_path / "dist" / "FabricaCLI").exists()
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
        linhas_execucao = [l for l in texto.splitlines() if "main.py" in l]
        assert linhas_execucao == ['"%RAIZ%python\\python.exe" "%RAIZ%main.py" %*']

    def test_gitignore_ignora_python_git_e_dist_so_na_raiz(self):
        def ignorado(caminho: str) -> bool:
            return subprocess.run(["git", "-C", str(RAIZ_PROJETO), "check-ignore", "-q", caminho]).returncode == 0

        assert ignorado("python/python.exe")
        assert ignorado("git/cmd/git.exe")
        assert ignorado("dist/FabricaCLI-abc1234.zip")
        assert not ignorado("plugins/meu_plugin/git/arquivo.py")
