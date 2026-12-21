from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Listing:
    """Um anúncio num site. Campos desconhecidos ficam a None."""
    source: str
    source_id: str
    url: str
    title: str = ""
    price: Optional[int] = None
    area: Optional[float] = None          # m² (área útil/privativa quando o site a dá)
    rooms: Optional[int] = None           # quartos (T2 = 2)
    bathrooms: Optional[int] = None
    floor: Optional[int] = None           # 0 = r/c, -1 = cave
    lift: Optional[bool] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    location_precise: bool = True         # False se o site só dá zona aproximada
    parish: str = ""
    seller_type: str = ""                 # "particular" | "agencia" | ""
    agency: str = ""
    description: str = ""
    photos: list[str] = field(default_factory=list)
    floor_plan: bool = False
    language: str = "pt"
    published_at: str = ""
    plans: list[str] = field(default_factory=list)   # imagens das plantas
    address: str = ""                    # rua, quando o site a dá
    garage: Optional[bool] = None
    storage: Optional[bool] = None
    year: Optional[int] = None            # ano de construção
    energy: str = ""                      # certificado energético
    has_details: bool = False
    venda: str = ""                      # "banco" (imóvel de banco) | "leilao" | ""
    leilao_fim: str = ""                 # data/hora em que o leilão termina (ISO)
    leilao_abertura: Optional[int] = None  # lance de abertura / valor mínimo
    details_at: str = ""                 # quando lemos a ficha completa pela última vez (ISO)
    details_v: int = 0                    # versão do leitor de fichas (para reler quando lemos mais campos)             # True se já lemos a ficha completa

    def to_dict(self) -> dict:
        return asdict(self)
