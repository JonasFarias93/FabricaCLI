"""
Coleta de MAC — plugin oficial do FabricaCLI.

Adaptação do pdv-toolkit/qr-code (infra-automation) ao contrato v2:

- [1] Coletar MAC desta máquina: lê o MAC da placa de rede **com fio** (o Wi-Fi é
  ignorado), grava no CSV consolidado e mostra o QR code para o leitor.
- [2] Consultar MACs coletados: lista as coletas por data e hora e mostra o QR de
  novo (ex.: quando o leitor não pegou na hora).
"""

import socket

from core.base_plugin import BasePlugin

from . import planilha, qr, rede

ARQUIVO_CSV = "macs_coletados.csv"
POR_PAGINA = 10


class ColetaMac(BasePlugin):
    nome = "Coleta de MAC"
    descricao = "MAC da placa de rede com fio, com QR code para o leitor"
    versao = "1.0.1"

    OPCAO_COLETAR = "Coletar MAC desta máquina"
    OPCAO_CONSULTAR = "Consultar MACs coletados"

    @property
    def sistemas_suportados(self) -> list[str]:
        return ["linux"]  # lê /sys/class/net

    @property
    def opcoes_execucao(self) -> list[str]:
        return [self.OPCAO_COLETAR, self.OPCAO_CONSULTAR]

    @property
    def arquivo_csv(self):
        return self.pasta_saida / ARQUIVO_CSV

    def executar(self, opcao: str | None = None) -> None:
        if opcao == self.OPCAO_CONSULTAR:
            self.consultar()
        else:
            self.coletar()

    # --- [1] coletar ---------------------------------------------------------------

    def coletar(self) -> None:
        deteccao = rede.detectar_placas(rede.BASE_SYSFS)

        if not deteccao.cabeadas:
            if deteccao.sem_fio:
                self.ui.mensagem(
                    "Nenhuma placa de rede com fio encontrada. Só há Wi-Fi "
                    f"({', '.join(deteccao.sem_fio)}), e o MAC do Wi-Fi não serve para o NAC. "
                    "Nada foi gravado.", "erro")
            else:
                self.ui.mensagem("Nenhuma placa de rede com fio encontrada. Nada foi gravado.", "erro")
            return

        placa = deteccao.cabeadas[0] if len(deteccao.cabeadas) == 1 else self._escolher_placa(deteccao.cabeadas)
        if placa is None:
            self.ui.mensagem("Coleta cancelada. Nada foi gravado.", "aviso")
            return

        if deteccao.sem_fio:
            self.ui.mensagem(f"Wi-Fi ignorado ({', '.join(deteccao.sem_fio)}): o NAC usa o MAC da placa com fio.",
                             "aviso")
        if not placa.cabo_conectado:
            self.ui.mensagem(f"Cabo de rede não detectado em {placa.nome}. O MAC foi coletado mesmo assim.",
                             "aviso")

        coleta = planilha.Coleta(socket.gethostname(), placa.nome, placa.mac, planilha.agora())
        codigo = qr.qr_ascii(qr.conteudo_qr(coleta.mac))  # antes de gravar: sem QR, não registra
        planilha.registrar(self.arquivo_csv, coleta)
        self._mostrar(coleta, codigo)
        self.ui.mensagem(f"Gravado em: {self.arquivo_csv}", "sucesso")

    def _escolher_placa(self, placas: list[rede.Placa]) -> rede.Placa | None:
        opcoes = [
            (str(i), f"{p.nome} — {p.mac}" + ("  (cabo conectado)" if p.cabo_conectado else "  (sem cabo)"))
            for i, p in enumerate(placas, 1)
        ]
        opcoes.append(("V", "Cancelar"))
        escolha = self.ui.escolher("Mais de uma placa de rede com fio", opcoes,
                                   ["Escolha a placa usada na rede da loja (a que está com o cabo)."])
        return None if escolha == "V" else placas[int(escolha) - 1]

    # --- [2] consultar -------------------------------------------------------------

    def consultar(self) -> None:
        coletas = planilha.ler(self.arquivo_csv)
        if not coletas:
            self.ui.mensagem(f"Nenhuma coleta registrada ainda em {self.arquivo_csv}.", "info")
            return

        paginas = (len(coletas) + POR_PAGINA - 1) // POR_PAGINA
        pagina = 0
        while True:
            inicio = pagina * POR_PAGINA
            trecho = coletas[inicio:inicio + POR_PAGINA]
            opcoes = [
                (str(i), f"{c.data_hora_exibicao}  {c.hostname}  {c.mac}  ({c.interface})")
                for i, c in enumerate(trecho, 1)
            ]
            if pagina + 1 < paginas:
                opcoes.append(("P", "Próxima página (mais antigas)"))
            if pagina > 0:
                opcoes.append(("A", "Página anterior (mais recentes)"))
            opcoes.append(("V", "Voltar"))

            escolha = self.ui.escolher(
                "MACs coletados", opcoes,
                [f"{len(coletas)} coleta(s), da mais recente para a mais antiga — página {pagina + 1} de {paginas}",
                 "Escolha uma coleta para ver o QR code de novo."],
            )
            if escolha == "V":
                return
            if escolha == "P":
                pagina += 1
            elif escolha == "A":
                pagina -= 1
            else:
                self._mostrar(trecho[int(escolha) - 1])
                self.ui.pausar()

    # --- exibição ----------------------------------------------------------------------

    def _mostrar(self, coleta: planilha.Coleta, codigo: str | None = None) -> None:
        conteudo = qr.conteudo_qr(coleta.mac)
        codigo = codigo or qr.qr_ascii(conteudo)
        self.ui.mostrar_texto(
            f"Hostname  : {coleta.hostname}\n"
            f"Interface : {coleta.interface}\n"
            f"MAC       : {coleta.mac}\n"
            f"Data/Hora : {coleta.data_hora_exibicao}",
            titulo="Coleta de MAC",
        )
        self.ui.mostrar_texto(codigo, titulo="Aponte o leitor de código de barras para a tela")
        self.ui.mostrar_texto(f"Conteúdo do QR: {conteudo}")
