"""
Identidade visual do FabricaCLI: logo e textos institucionais.

Exibidos na abertura (versão compacta) e em "[?] Sobre o FabricaCLI" (completa).
O logo tem largura fixa (74 colunas) e é gerado com a fonte "ANSI Shadow"; em
terminais estreitos a interface usa o nome em texto simples.
"""

LOGO = """\
███████╗ █████╗ ██████╗ ██████╗ ██╗ ██████╗ █████╗      ██████╗██╗     ██╗
██╔════╝██╔══██╗██╔══██╗██╔══██╗██║██╔════╝██╔══██╗    ██╔════╝██║     ██║
█████╗  ███████║██████╔╝██████╔╝██║██║     ███████║    ██║     ██║     ██║
██╔══╝  ██╔══██║██╔══██╗██╔══██╗██║██║     ██╔══██║    ██║     ██║     ██║
██║     ██║  ██║██████╔╝██║  ██║██║╚██████╗██║  ██║    ╚██████╗███████╗██║
╚═╝     ╚═╝  ╚═╝╚═════╝ ╚═╝  ╚═╝╚═╝ ╚═════╝╚═╝  ╚═╝     ╚═════╝╚══════╝╚═╝"""

LARGURA_LOGO = 74

NOME_COMPLETO = "CENTRAL DE FERRAMENTAS OPERACIONAIS"
SUBTITULO = "Tecnologia a serviço da operação."
DESCRICAO = "Plataforma de Automação"
ORGANIZACAO = "Fábrica de Farmácias da RD Saúde"
ORGANIZACAO_CURTA = "Fábrica de Farmácias · RD Saúde"
ASSINATURA = "TECNOLOGIA A SERVIÇO DA OPERAÇÃO"
LEMA = ("Desenvolvido por quem conhece a operação,", "para quem faz a operação acontecer.")
MENSAGEM_FINAL = "Desejamos a todos um excelente trabalho!"

# Tela "Sobre o FabricaCLI": (título da seção, parágrafos)
SOBRE = (
    ("Sobre o projeto", (
        "A FabricaCLI é uma plataforma de automação desenvolvida para centralizar, organizar e "
        "disponibilizar ferramentas que auxiliam nas atividades operacionais da Fábrica de "
        "Farmácias da RD Saúde.",
        "Suas funcionalidades nascem da identificação de necessidades e desafios reais do dia a "
        "dia, buscando simplificar processos, otimizar tarefas e agilizar as entregas da operação.",
        "A plataforma possui uma arquitetura modular, permitindo incorporar novas ferramentas de "
        "maneira independente, mantendo uma experiência unificada e facilitando sua evolução contínua.",
    )),
    ("Como funciona", (
        "A FabricaCLI funciona por meio de um núcleo central (Core), responsável pela organização e "
        "gerenciamento da plataforma, integrado a plugins independentes, cada um dedicado a uma "
        "finalidade específica.",
        "Cada plugin possui sua própria documentação e orientações de utilização, permitindo que novas "
        "funcionalidades sejam incorporadas sem tornar a plataforma complexa.",
    )),
    ("Nosso propósito", (
        "Transformar necessidades operacionais em soluções práticas, reduzindo esforços manuais, "
        "promovendo padronização e proporcionando mais agilidade às atividades do dia a dia.",
    )),
    ("Reconhecimento", (
        "Desenvolvido pela equipe da Fábrica de Farmácias da RD Saúde.",
        "Uma iniciativa construída a partir da experiência, colaboração e conhecimento de quem "
        "vivencia diariamente os desafios da operação.",
    )),
)

DESENVOLVEDOR = "Jonas Farias Gregorio Filho"
GITHUB = ("github.com/JonasFarias93/FabricaCLI", "https://github.com/JonasFarias93/FabricaCLI")
LINKEDIN = ("linkedin.com/in/jonas-farias", "https://www.linkedin.com/in/jonas-farias/")
