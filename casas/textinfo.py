"""Regras sobre o texto do anúncio (sem IA) para completar o que os sites não dão em campos próprios."""
from __future__ import annotations

import html
import re
import unicodedata


def clean(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


NUM = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "two": 2, "three": 3, "one": 1}


def _num(s: str) -> int | None:
    s = s.strip()
    return int(s) if s.isdigit() else NUM.get(s)


def bathrooms(text: str) -> int | None:
    t = norm(text)
    m = re.search(r"\b(\d|um|uma|dois|duas|tres|two|three)\s*(?:casas?[ -]de[ -]banho|wc'?s?|i\.?s\.?|bathrooms?|banheiros?)\b", t)
    if m:
        return _num(m.group(1))
    return None


def has_suite(text: str) -> bool | None:
    t = norm(text)
    if re.search(r"\bsuite\b|\ben[- ]?suite\b|quarto com casa de banho|master bedroom with", t):
        return True
    return None


def lift(text: str) -> bool | None:
    t = norm(text)
    if re.search(r"sem elevador|nao tem elevador|without (?:a )?lift|no (?:lift|elevator)|walk-?up", t):
        return False
    if re.search(r"\belevador(?:es)?\b|\blift\b|\belevator\b", t):
        return True
    return None


STREET = r"(?:rua|avenida|av\.|travessa|largo|praca|praça|calcada|calçada|alameda|estrada|beco|campo|praceta|bairro)"


def looks_like_street(s: str) -> bool:
    return bool(re.match(STREET + r"\b", norm(s)))


def street_from_text(text: str) -> str:
    """Primeira rua mencionada no texto do anúncio (pode não ser a do imóvel)."""
    m = re.search(r"\b((?:Rua|Avenida|Av\.|Travessa|Largo|Praça|Calçada|Alameda|Estrada|Praceta)"
                  r"(?:[ \t]+(?:(?:d[aeo]s?|de|e)[ \t]+)?[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÀ-ÿ'-]+){1,5})", text)
    return m.group(1).strip() if m else ""


def garage(text: str) -> bool | None:
    t = norm(text)
    if re.search(r"sem (?:garagem|estacionamento|lugar de garagem)|nao tem (?:garagem|estacionamento)", t):
        return False
    if re.search(r"\bgaragem\b|lugar de (?:estacionamento|parqueamento)|\bbox\b|parking space|\bgarage\b|estacionamento (?:proprio|privativo|incluido)", t):
        return True
    return None


def storage(text: str) -> bool | None:
    t = norm(text)
    if re.search(r"sem arrecadacao", t):
        return False
    if re.search(r"\barrecadac|\barrumos\b|\bstorage room\b|\bsotao\b", t):
        return True
    return None


def outdoor(text: str) -> str:
    t = norm(text)
    if re.search(r"\bterraco|\bterrace\b|rooftop", t):
        return "Terraço"
    if re.search(r"\bvaranda|\bbalcon|\bmarquise", t):
        return "Varanda"
    return ""


def floor(text: str) -> int | None:
    t = norm(text)
    if re.search(r"\br/?c\b|res[- ]do[- ]chao|ground floor", t):
        return 0
    m = re.search(r"\b(\d{1,2})\s*(?:\.?\s*[oº°]|o)?\s*(?:andar|piso)\b", t)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)\s+floor\b", t)
    if m:
        return int(m.group(1))
    return None


def interior_room_warning(text: str) -> bool:
    t = norm(text)
    return bool(re.search(r"quarto interior|sem janela|divisao interior|escritorio interior|interior room|no window|"
                          r"t\d\s*\+\s*1|t\d\+1", t))


def space_for_bathroom(text: str) -> bool:
    t = norm(text)
    return bool(re.search(r"possibilidade de (?:fazer|criar|construir|instalar) (?:uma )?(?:segunda |2a )?(?:casa de banho|wc)|"
                          r"possivel (?:fazer|criar) (?:uma )?(?:segunda )?(?:casa de banho|wc)|potential (?:for a )?second bathroom", t))


def language(text: str) -> str:
    t = norm(text)
    en = len(re.findall(r"\b(?:the|and|with|bedroom|apartment|located|kitchen)\b", t))
    pt = len(re.findall(r"\b(?:de|com|quarto|apartamento|localizado|cozinha|uma)\b", t))
    return "en" if en > pt else "pt"


def opportunity_words(text: str, words: list[str]) -> list[str]:
    t = norm(text)
    return [w for w in words if norm(w) in t]


FORA_DE_LISBOA = ["Seixal", "Almada", "Barreiro", "Moita", "Montijo", "Amadora", "Odivelas", "Loures", "Oeiras",
                  "Sintra", "Cascais", "Mafra", "Sacavém", "Vila Franca de Xira", "Setúbal", "Palmela", "Sesimbra",
                  "Queluz", "Agualva", "Cacém", "Carnaxide", "Algés", "Corroios", "Amora", "Odivelas", "Pontinha",
                  "Póvoa de Santo Adrião", "Moscavide", "Portela", "Prior Velho", "Alverca", "Charneca da Caparica"]


def outside_lisbon(title: str, description: str) -> str | None:
    """Devolve o concelho/localidade fora de Lisboa se o anúncio o indicar claramente."""
    head = norm(title + "\n" + description[:500])
    for place in FORA_DE_LISBOA:
        p = norm(place)
        if re.search(rf"\({p}\)|\b(?:em|no|na|concelho d[eo]a?|freguesia d[eo]a?|\|)\s+{p}\b|,\s*{p}\b", head):
            return place
    return None
