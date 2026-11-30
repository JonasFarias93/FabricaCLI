"""
QR code em ASCII para o leitor de código de barras ler direto da tela.

O conteúdo do QR é o MAC **sem ':'** (ex.: 9C6B00D39A0E): leitores configurados
com layout de teclado diferente trocavam ':' por 'Ç' (decisão de campo do script
anterior, mantida). O CSV continua com o MAC formatado, com ':'.
"""

import io


def conteudo_qr(mac: str) -> str:
    return mac.replace(":", "").replace("-", "").upper()


def qr_ascii(conteudo: str) -> str:
    try:
        import qrcode  # dependência do plugin (requirements.txt)
    except ImportError as erro:
        raise RuntimeError(
            "Biblioteca 'qrcode' não encontrada. Use [A] Atualizar Sistema para instalar "
            "as dependências do plugin."
        ) from erro

    codigo = qrcode.QRCode(border=2)
    codigo.add_data(conteudo)
    codigo.make()
    saida = io.StringIO()
    codigo.print_ascii(out=saida, invert=True)
    return saida.getvalue().rstrip("\n")
