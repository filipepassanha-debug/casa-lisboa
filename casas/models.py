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
    has_details: bool = False             # True se já lemos a ficha completa

    def to_dict(self) -> dict:
        return asdict(self)
