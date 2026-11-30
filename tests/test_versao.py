"""Testes da versão oficial (ADR-0004)."""

import pytest

from core.versao import VersaoInvalidaError, chave, exibir, ler_versao, proxima, validar

RAIZ_PROJETO = __import__("pathlib").Path(__file__).resolve().parents[1]


class TestFormato:

    @pytest.mark.parametrize("versao", ["v0.01", "v0.10", "v1.00", "v12.34", " v0.02\n"])
    def test_validas(self, versao):
        assert validar(versao) == versao.strip()

    @pytest.mark.parametrize("versao", ["0.01", "v0.1", "v0.001", "v0.01.1", "V0.01", "v.01", "", "v0.0a"])
    def test_invalidas(self, versao):
        with pytest.raises(VersaoInvalidaError):
            validar(versao)

    def test_ordem_numerica_e_nao_textual(self):
        assert chave("v0.10") > chave("v0.09")
        assert chave("v1.00") > chave("v0.99")
        assert chave("v10.00") > chave("v9.99")

    @pytest.mark.parametrize("atual, seguinte", [("v0.01", "v0.02"), ("v0.09", "v0.10"), ("v0.99", "v1.00")])
    def test_proxima(self, atual, seguinte):
        assert proxima(atual) == seguinte


class TestLeitura:

    def test_le_arquivo_version(self, tmp_path):
        (tmp_path / "VERSION").write_text("v0.03\n")
        assert ler_versao(tmp_path) == "v0.03"

    @pytest.mark.parametrize("conteudo", [None, "", "abc", "0.03"])
    def test_ausente_ou_invalida_vira_none(self, tmp_path, conteudo):
        if conteudo is not None:
            (tmp_path / "VERSION").write_text(conteudo)
        assert ler_versao(tmp_path) is None

    def test_exibir(self):
        assert exibir("v0.01") == "v0.01"
        assert exibir(None) == "sem versão"

    def test_projeto_tem_versao_valida(self):
        assert ler_versao(RAIZ_PROJETO) is not None
