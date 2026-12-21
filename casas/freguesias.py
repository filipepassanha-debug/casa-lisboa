"""Centro aproximado de cada freguesia de Lisboa, para anúncios que só dizem a freguesia
(sites de bancos e leilões). A casa fica marcada com localização aproximada."""
from __future__ import annotations

from . import textinfo

CENTROS = {
    "Ajuda": (38.7085, -9.1985), "Alcântara": (38.7080, -9.1780), "Alvalade": (38.7530, -9.1440),
    "Areeiro": (38.7420, -9.1340), "Arroios": (38.7300, -9.1370), "Avenidas Novas": (38.7400, -9.1480),
    "Beato": (38.7330, -9.1080), "Belém": (38.6990, -9.2120), "Benfica": (38.7480, -9.2000),
    "Campo de Ourique": (38.7180, -9.1660), "Campolide": (38.7330, -9.1650), "Carnide": (38.7620, -9.1880),
    "Estrela": (38.7100, -9.1620), "Lumiar": (38.7700, -9.1600), "Marvila": (38.7470, -9.1060),
    "Misericórdia": (38.7110, -9.1460), "Olivais": (38.7680, -9.1180), "Parque das Nações": (38.7650, -9.0950),
    "Penha de França": (38.7290, -9.1260), "Santa Clara": (38.7900, -9.1500),
    "Santa Maria Maior": (38.7110, -9.1340), "Santo António": (38.7210, -9.1470),
    "São Domingos de Benfica": (38.7480, -9.1750), "São Vicente": (38.7160, -9.1260),
}


def centro(nome: str):
    """(freguesia, lat, lon) para um nome como 'Santa Maria dos Olivais' ou 'OLIVAIS'; None se não reconhecer."""
    n = textinfo.norm(nome or "")
    if not n:
        return None
    for k, (la, lo) in sorted(CENTROS.items(), key=lambda kv: -len(kv[0])):
        if textinfo.norm(k) in n:
            return k, la, lo
    return None
