"""Testes do log de atualizações (ADR-0004)."""

from core.registro import RegistroAtualizacoes


def test_registra_e_le_mais_recentes_primeiro(tmp_path):
    registro = RegistroAtualizacoes(tmp_path / "logs" / "atualizacoes.log")
    for i in range(7):
        registro.registrar("atualizacao", versao_depois=f"v0.0{i}")

    ultimas = registro.ultimas(5)

    assert [e["versao_depois"] for e in ultimas] == ["v0.06", "v0.05", "v0.04", "v0.03", "v0.02"]
    assert all("data" in e and e["evento"] == "atualizacao" for e in ultimas)


def test_linhas_corrompidas_sao_ignoradas(tmp_path):
    arquivo = tmp_path / "atualizacoes.log"
    registro = RegistroAtualizacoes(arquivo)
    registro.registrar("atualizacao", versao_depois="v0.01")
    with arquivo.open("a", encoding="utf-8") as f:
        f.write("{ linha quebrada\n")

    assert [e["versao_depois"] for e in registro.ultimas()] == ["v0.01"]


def test_sem_arquivo_retorna_vazio(tmp_path):
    assert RegistroAtualizacoes(tmp_path / "nao_existe.log").ultimas() == []


def test_falha_de_escrita_nao_lanca(tmp_path):
    bloqueio = tmp_path / "arquivo"
    bloqueio.write_text("x")  # um arquivo onde deveria haver a pasta logs/

    assert RegistroAtualizacoes(bloqueio / "atualizacoes.log").registrar("atualizacao") is False


def test_acentos_preservados(tmp_path):
    registro = RegistroAtualizacoes(tmp_path / "a.log")
    registro.registrar("falha_atualizacao", erro="conexão recusada")

    assert "conexão recusada" in (tmp_path / "a.log").read_text(encoding="utf-8")
    assert registro.ultimas()[0]["erro"] == "conexão recusada"
