"""
Detecção das placas de rede pelo /sys/class/net (Linux).

Regra do NAC: o MAC precisa ser o da **placa de rede com fio**. Por isso a
escolha é feita pelo que o próprio Linux informa sobre cada interface, e não
pelo nome nem pela ordem em que aparecem:

- física: tem ``device`` (exclui lo, docker, veth, bridges, VPN, ifb...);
- sem fio: tem ``wireless`` ou ``phy80211``. É ignorada mesmo se estiver ativa;
- Ethernet: ``type`` igual a 1.

O script anterior listava com ``os.listdir()``, cuja ordem não é garantida, e às
vezes pegava o Wi-Fi.
"""

from dataclasses import dataclass, field
from pathlib import Path

BASE_SYSFS = Path("/sys/class/net")
TIPO_ETHERNET = "1"
MAC_NULO = "00:00:00:00:00:00"


@dataclass(frozen=True)
class Placa:
    nome: str
    mac: str                # formato AA:BB:CC:DD:EE:FF
    cabo_conectado: bool


@dataclass
class Deteccao:
    cabeadas: list[Placa] = field(default_factory=list)
    sem_fio: list[str] = field(default_factory=list)


def _ler(arquivo: Path) -> str | None:
    try:
        return arquivo.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        # 'carrier' de uma interface desligada lança OSError (EINVAL) ao ser lido.
        return None


def detectar_placas(base: Path = BASE_SYSFS) -> Deteccao:
    """Placas físicas com fio (em ordem de nome) e nomes das placas sem fio encontradas."""
    deteccao = Deteccao()
    if not base.is_dir():
        return deteccao

    for interface in sorted(base.iterdir(), key=lambda p: p.name):
        if not (interface / "device").exists():
            continue  # virtual
        if (interface / "wireless").exists() or (interface / "phy80211").exists():
            deteccao.sem_fio.append(interface.name)
            continue
        if _ler(interface / "type") not in (None, TIPO_ETHERNET):
            continue
        mac = (_ler(interface / "address") or "").upper()
        if not mac or mac == MAC_NULO:
            continue
        deteccao.cabeadas.append(Placa(
            nome=interface.name,
            mac=mac,
            cabo_conectado=_ler(interface / "carrier") == "1",
        ))
    return deteccao
