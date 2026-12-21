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


_DIRS = [("nascente", "Nascente"), ("poente", "Poente"), ("norte", "Norte"), ("sul", "Sul"),
         ("este", "Nascente"), ("oeste", "Poente"), ("east", "Nascente"), ("west", "Poente"), ("south", "Sul"), ("north", "Norte")]


def orientation(text: str) -> str:
    """Orientação solar citada no anúncio, por exemplo "Nascente/Poente"."""
    t = norm(text)
    found = []
    for m in re.finditer(r"(?:orientad[oa]|orientacao(?: solar)?|exposicao(?: solar)?|virad[oa]s? (?:a|para)|voltad[oa]s? (?:a|para)|facing|exposure)"
                         r"[ :]*((?:(?:a|o|para|de|e|,|/|-|\s)+(?:nascente|poente|norte|sul|este|oeste|east|west|south|north)){1,3})", t):
        for w, lab in _DIRS:
            if re.search(r"\b" + w + r"\b", m.group(1)) and lab not in found:
                found.append(lab)
    if not found:
        for w, lab in (("nascente", "Nascente"), ("poente", "Poente")):
            if re.search(r"\b(?:a|de|para|ao)\s+" + w + r"\b", t) and lab not in found:
                found.append(lab)
    return "/".join(found)


def condo_fee(text: str) -> int | None:
    """Valor mensal do condomínio em euros, se o anúncio o indicar."""
    t = norm(text)
    m = re.search(r"(?:condominio|condo(?:minium)? fees?|quota(?: de condominio)?)[^\d\n]{0,30}?(\d{1,3}(?:[.,]\d{1,2})?)\s*(?:€|euros|eur)", t) or \
        re.search(r"(\d{1,3}(?:[.,]\d{1,2})?)\s*(?:€|euros|eur)\s*(?:/\s*mes\s*)?(?:de |do |por mes de )?condominio", t)
    if not m:
        return None
    v = float(m.group(1).replace(",", "."))
    after = t[m.end():m.end() + 25]
    if re.match(r"\s*(?:/\s*|por |ao |por cada )?(?:ano|anual)", after):
        v /= 12
    elif re.match(r"\s*(?:/\s*|por |ao |por cada )?trimestr", after):
        v /= 3
    elif re.match(r"\s*(?:/\s*|por |ao |por cada )?semestr", after):
        v /= 6
    return int(round(v)) if 5 <= v <= 600 else None


BUSY = r"(?:almirante reis|fontes pereira de melo|avenida da republica|av\.? da republica|segunda circular|2\.?a circular|avenida de berna|gago coutinho|estados unidos da america|avenida da liberdade|av\.? da liberdade|marques de pombal|campo grande|avenida de ceuta|infante dom henrique|24 de julho|avenida da india|calouste gulbenkian|avenida de roma|joao xxi|rua de campolide|avenida lusiada|avenida de berlim|eixo norte|radial de benfica|estrada de benfica)"


def light_noise(text: str, address: str, floor: int | None) -> list[list]:
    """Pistas de luz e ruído: lista de [texto, +1 bom / -1 mau]."""
    t, a = norm(text), norm(address)
    out = []
    if re.search(BUSY, a) or re.search(r"\b(?:avenida|rua) (?:muito )?movimentad", t):
        out.append(["Rua ou avenida de muito trânsito: pode ser barulhenta", -1])
    if re.search(r"\bsossegad|\bsilencios|\btranquil|\bquiet\b|\bcalmo\b|\bcalma\b", t):
        out.append(["O anúncio fala em zona sossegada ou silenciosa", 1])
    if re.search(r"vidros duplos|caixilharia (?:nova|com corte termico|pvc|alumin)|double glaz", t):
        out.append(["Vidros duplos ou caixilharia nova (menos ruído)", 1])
    if re.search(r"\bluminos|muita luz|\bsoalheir|bright|sunny|luz natural", t):
        out.append(["O anúncio descreve a casa como luminosa", 1])
    if re.search(r"\bexterior\b|tres frentes|duas frentes|3 frentes|2 frentes|frente e traseiras", t):
        out.append(["Casa com mais do que uma frente ou exterior", 1])
    if re.search(r"\binterior\b(?! design)|logradouro interior|virad[oa] para (?:o )?saguao|saguao", t):
        out.append(["Menciona interior ou saguão: confirmar luz", -1])
    if re.search(r"vista (?:rio|desafogad|panoramic|de rio|sobre o rio|cidade)|river view|desafogad", t):
        out.append(["Vista desafogada", 1])
    if floor is not None and floor <= 0:
        out.append(["Rés-do-chão ou cave: menos luz e mais ruído da rua", -1])
    elif floor is not None and floor >= 4:
        out.append([f"{floor}.º andar: normalmente mais luz e menos ruído", 1])
    if re.search(r"\bbar(?:es)?\b|discoteca|vida noturna|nightlife", t):
        out.append(["Fala em bares ou vida noturna perto", -1])
    return out


NEED = r"(?:necessita|precisa|carece|requer)(?: de)?(?: umas?)?"
BRUTO = re.compile(r"\bem bruto\b|\bem (?:estado de )?ruina|\bgutted\b"
                   r"|para (?:recuperar|reabilitar|restaurar|remodelar|renovar) (?:totalmente|na totalidade|integralmente|por completo)"
                   r"|para (?:remodelacao|reabilitacao|renovacao|recuperacao) (?:total|integral|completa)"
                   rf"|{NEED} (?:obras? )?(?:totais|profundas|de fundo|de remodelacao total|de remodelacao integral|de (?:uma )?(?:remodelacao|reabilitacao|renovacao) (?:total|integral|completa))"
                   r"|requires? (?:a )?(?:full|complete|total) (?:renovation|refurbishment)")


BOM_ESTADO = re.compile(r"remodelad|renovad|reabilitad|recuperad|restaurad|como nov|bom estado|excelente estado|otimo estado|optimo estado"
                        r"|impecavel|a estrear|obra nova|construcao nova|novo empreendimento|chave na mao|pronto a habitar|pronta a habitar"
                        r"|refurbished|renovated|brand new|move[- ]in ready|newly built")


def condition(text: str) -> str | None:
    """'bruto' quando o anúncio fala de casa em bruto ou para obra total; 'obras' quando diz que precisa de obras."""
    t = norm(text)
    t2 = t
    if BRUTO.search(t2):
        return "bruto"
    if needs_works(t2):
        return "obras"
    if not BOM_ESTADO.search(t2):
        return "desconhecido"   # o anúncio não diz em que estado está: conta como pior caso
    return None


def needs_works(text: str) -> bool:
    t = norm(text)
    return bool(re.search(r"para (?:remodelar|recuperar|renovar|reabilitar|remodelacao|recuperacao|renovacao|reabilitacao)|precisa de (?:obras|remodelacao)|necessita de (?:obras|remodelacao)"
                          r"|com necessidade de obras|para restauro|to (?:renovate|refurbish)|needs? (?:renovation|refurbishment|work)|renovation project", t))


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


# Imóveis de bancos anunciados nos portais (pelo próprio banco ou por empresas que gerem casas dos bancos)
BANCOS = re.compile(r"\b(santander|totta urbe|millennium|bcp|caixa geral|cgd|caixa imobili|novo ?banco|bpi expresso|"
                    r"montepio|credito agricola|hipoges|whitestar|altamira|servdebt|doval|intrum|imoveis da banca|"
                    r"vantagem banca)\b")
TEXTO_BANCO = re.compile(r"(imovel|propriedade|casa|apartamento) (proveniente )?(da banca|do banco|de banco)|venda pelo banco")


def bank_owned(agency: str, text: str) -> bool:
    """True se o anunciante é um banco/gestora de imóveis de bancos ou o texto diz que a casa é do banco."""
    return bool(BANCOS.search(norm(agency or ""))) or bool(TEXTO_BANCO.search(norm(text or "")))
