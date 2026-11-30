"""
Testes do ConfigManager: contrato, ConfigManagerPlugin e ConfigManagerGlobal.

O teste mais crítico deste módulo é `test_global_preserva_chaves_externas`,
que valida a promessa central do escopo GLOBAL: salvar() nunca deve apagar
chaves que foram adicionadas ao arquivo por fora, entre o carregar() e o
salvar() deste processo.
"""

import pytest

from core.config.global_ import ConfigManagerGlobal
from core.config.plugin import ConfigManagerPlugin
from core.config_manager import ConfigChaveAusenteError


# --- obter / obter_obrigatorio / existe (comuns às duas classes) -----------

class TestObtencaoDeValores:

    def test_obter_retorna_padrao_quando_chave_nao_existe(self, caminho_config):
        manager = ConfigManagerPlugin(caminho_config)
        manager.carregar()

        assert manager.obter("inexistente", padrao="valor_padrao") == "valor_padrao"

    def test_obter_retorna_valor_quando_chave_existe(self, caminho_config, escrever_json):
        escrever_json(caminho_config, {"timeout": 5})
        manager = ConfigManagerPlugin(caminho_config)
        manager.carregar()

        assert manager.obter("timeout") == 5

    def test_obter_suporta_notacao_aninhada(self, caminho_config, escrever_json):
        escrever_json(caminho_config, {"interface": {"tema": "escuro"}})
        manager = ConfigManagerPlugin(caminho_config)
        manager.carregar()

        assert manager.obter("interface.tema") == "escuro"

    def test_obter_obrigatorio_lanca_erro_quando_ausente(self, caminho_config):
        manager = ConfigManagerPlugin(caminho_config)
        manager.carregar()

        with pytest.raises(ConfigChaveAusenteError):
            manager.obter_obrigatorio("chave_critica")

    def test_existe_retorna_false_para_chave_ausente(self, caminho_config):
        manager = ConfigManagerPlugin(caminho_config)
        manager.carregar()

        assert manager.existe("qualquer_coisa") is False

    def test_carregar_com_arquivo_ausente_nao_lanca_erro(self, tmp_path):
        manager = ConfigManagerPlugin(tmp_path / "nao_existe.json")
        manager.carregar()  # não deve lançar

        assert manager.obter("qualquer_coisa") is None


# --- ConfigManagerPlugin: reescrita completa ---------------------------------

class TestConfigManagerPlugin:

    def test_salvar_sobrescreve_arquivo_inteiro(
        self, caminho_config, escrever_json, ler_json
    ):
        escrever_json(caminho_config, {"antigo": "valor", "modo": "rapido"})

        manager = ConfigManagerPlugin(caminho_config)
        manager.carregar()
        manager.definir("modo", "lento", persistir=False)
        manager.salvar()

        dados_em_disco = ler_json(caminho_config)
        # "antigo" não estava em memória após carregar+definir só "modo",
        # então reescrita completa deve mantê-lo (ele foi carregado, então
        # ainda está em self._dados) — mas uma chave adicionada por FORA
        # depois do carregar() deve ser perdida.
        assert dados_em_disco["modo"] == "lento"
        assert dados_em_disco["antigo"] == "valor"

    def test_salvar_perde_alteracao_externa_feita_apos_carregar(
        self, caminho_config, escrever_json, ler_json
    ):
        escrever_json(caminho_config, {"modo": "rapido"})

        manager = ConfigManagerPlugin(caminho_config)
        manager.carregar()

        # alguém edita o arquivo por fora DEPOIS do carregar()
        escrever_json(caminho_config, {"modo": "rapido", "debug": True})

        manager.definir("modo", "lento", persistir=False)
        manager.salvar()

        dados_em_disco = ler_json(caminho_config)
        # comportamento esperado e documentado para PLUGIN: reescrita total,
        # a chave "debug" adicionada por fora é perdida.
        assert "debug" not in dados_em_disco


# --- ConfigManagerGlobal: patch, preservando alterações externas -----------

class TestConfigManagerGlobal:

    def test_global_preserva_chaves_externas(
        self, caminho_config, escrever_json, ler_json
    ):
        """
        Teste crítico: se o config.json global for alterado por fora
        (outro processo, edição manual) entre o carregar() e o salvar()
        deste processo, essas chaves NÃO podem ser perdidas.
        """
        escrever_json(caminho_config, {"timeout_sync": 5})

        manager = ConfigManagerGlobal(caminho_config)
        manager.carregar()

        # alteração externa acontece DEPOIS do carregar() deste processo
        escrever_json(
            caminho_config,
            {"timeout_sync": 5, "debug": True, "repositorio": "https://exemplo"},
        )

        # este processo só sabe que quer mudar "timeout_sync"
        manager.definir("timeout_sync", 10, persistir=False)
        manager.salvar()

        dados_em_disco = ler_json(caminho_config)

        assert dados_em_disco["timeout_sync"] == 10          # alteração aplicada
        assert dados_em_disco["debug"] is True                 # preservado
        assert dados_em_disco["repositorio"] == "https://exemplo"  # preservado

    def test_global_aplica_apenas_chaves_alteradas_nesta_sessao(
        self, caminho_config, escrever_json, ler_json
    ):
        escrever_json(caminho_config, {"a": 1, "b": 2})

        manager = ConfigManagerGlobal(caminho_config)
        manager.carregar()
        manager.definir("a", 100, persistir=False)
        manager.salvar()

        dados_em_disco = ler_json(caminho_config)
        assert dados_em_disco["a"] == 100
        assert dados_em_disco["b"] == 2  # não foi tocado, permanece igual

    def test_global_persistir_true_salva_imediatamente(
        self, caminho_config, ler_json
    ):
        manager = ConfigManagerGlobal(caminho_config)
        manager.carregar()
        manager.definir("nova_chave", "valor", persistir=True)

        dados_em_disco = ler_json(caminho_config)
        assert dados_em_disco["nova_chave"] == "valor"

    def test_global_apos_salvar_estado_em_memoria_reflete_disco(
        self, caminho_config, escrever_json
    ):
        escrever_json(caminho_config, {"a": 1})

        manager = ConfigManagerGlobal(caminho_config)
        manager.carregar()

        escrever_json(caminho_config, {"a": 1, "b": 2})  # alteração externa

        manager.definir("a", 999, persistir=False)
        manager.salvar()

        # depois de salvar, obter() deve enxergar tanto a própria alteração
        # quanto a chave externa preservada — não só o snapshot antigo.
        assert manager.obter("a") == 999
        assert manager.obter("b") == 2

# --- ConfigManagerMaquina (config.local.json, ADR-0002) ----------------------

class TestConfigManagerMaquina:

    def test_escopo_e_maquina(self, caminho_config):
        from core.config import ConfigManagerMaquina
        from core.config_manager import Escopo

        assert ConfigManagerMaquina(caminho_config).escopo is Escopo.MAQUINA

    def test_salvar_reescreve_arquivo_completo(self, caminho_config, escrever_json, ler_json):
        from core.config import ConfigManagerMaquina

        manager = ConfigManagerMaquina(caminho_config)
        manager.carregar()
        escrever_json(caminho_config, {"externa": 1})  # alteração externa é descartada
        manager.definir("dados.caminho", "D:/dados")

        assert ler_json(caminho_config) == {"dados": {"caminho": "D:/dados"}}
