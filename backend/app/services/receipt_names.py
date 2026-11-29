"""Nombres de ticket: limpieza («8410 LCH SEMI HACENDADO 1L» → «Leche semidesnatada») y casado
difuso con el catálogo (abreviaturas por prefijo/consonantes, errores de OCR por similitud).

Sin IA: diccionario de abreviaturas habituales de los tickets españoles + puntuación por palabras.
"""

import re
import unicodedata
from dataclasses import dataclass

# Abreviaturas frecuentes en tickets (Mercadona, Lidl, Carrefour, Dia, Eroski, Alcampo, Consum…).
# Clave sin tildes en mayúsculas; solo se expande la palabra entera (el resto lo casa match()).
# fmt: off
ABBREVIATIONS = {
    "LCH": "leche", "LECH": "leche", "LCHE": "leche", "SEMI": "semidesnatada",
    "SEMID": "semidesnatada", "SEMIDES": "semidesnatada", "SEMIDESN": "semidesnatada",
    "SDESN": "semidesnatada", "S/D": "semidesnatada", "DESN": "desnatada", "DESNAT": "desnatada",
    "ENT": "entera", "S/L": "sin lactosa", "SL": "sin lactosa", "S/LACT": "sin lactosa",
    "SLACT": "sin lactosa", "S/G": "sin gluten", "SG": "sin gluten", "S/A": "sin azúcar", "LACT": "lactosa", "PEQ": "pequeña",
    "YOG": "yogur", "YOGU": "yogur", "YOGS": "yogures", "NAT": "natural", "GRIEG": "griego",
    "QSO": "queso", "QUES": "queso", "RALL": "rallado", "LONCH": "lonchas", "LONCHS": "lonchas",
    "JAM": "jamón", "JAMON": "jamón", "SERR": "serrano", "COC": "cocido", "PECH": "pechuga",
    "PCHGA": "pechuga", "POLL": "pollo", "TERN": "ternera", "CERD": "cerdo", "PIC": "picada",
    "PICAD": "picada", "HAMB": "hamburguesa", "SALCH": "salchichas", "TOM": "tomate",
    "TOMAT": "tomate", "FRIT": "frito", "TRIT": "triturado", "ACEIT": "aceite", "ACTE": "aceite",
    "OLIV": "oliva", "OLV": "oliva", "VIRG": "virgen", "V.E.": "virgen extra",
    "VE": "virgen extra", "AOVE": "aceite de oliva virgen extra", "GIRAS": "girasol",
    "MANZ": "manzana", "PLAT": "plátano", "PLATANO": "plátano", "NARAN": "naranja",
    "NAR": "naranja", "PAT": "patata", "PATAT": "patata", "CEB": "cebolla", "CEBOLL": "cebolla",
    "ZANAH": "zanahoria", "LECHUG": "lechuga", "PIM": "pimiento", "PIMIEN": "pimiento",
    "CHAMP": "champiñón", "CHAMPI": "champiñón", "CALAB": "calabacín", "ESPAG": "espaguetis",
    "MACARR": "macarrones", "MACAR": "macarrones", "ARR": "arroz", "HARIN": "harina",
    "AZUC": "azúcar", "AZUCAR": "azúcar", "GALL": "galletas", "GALLET": "galletas",
    "CHOC": "chocolate", "CHOCO": "chocolate", "CERV": "cerveza", "REFR": "refresco",
    "MANTEQ": "mantequilla", "MANTEQUIL": "mantequilla", "MARG": "margarina", "HUEV": "huevos",
    "INTEG": "integral", "ATUN": "atún", "SARD": "sardinas", "MERL": "merluza", "SALM": "salmón",
    "SALMON": "salmón", "GAMB": "gambas", "CONG": "congelado", "CONGEL": "congelado",
    "FRESC": "fresco", "ZUM": "zumo", "GARB": "garbanzos", "LENT": "lentejas", "ALUB": "alubias",
    "MAYON": "mayonesa", "VINAG": "vinagre", "DESCAF": "descafeinado", "INFUS": "infusión",
    "SERVILL": "servilletas", "HIG": "higiénico", "DETERG": "detergente", "SUAVIZ": "suavizante",
    "LAVAV": "lavavajillas", "BOLL": "bollería", "MAGD": "magdalenas", "CROIS": "cruasán",
    "BAG": "baguette", "FILET": "filetes", "FTES": "filetes", "MUSL": "muslos",
    "CHULET": "chuletas", "ESPIN": "espinacas", "BROC": "brócoli", "AGUAC": "aguacate",
    "FRES": "fresas",
}

# Marcas blancas: no aportan nada al nombre del producto.
BRANDS = {
    "HACENDADO", "DELIPLUS", "BOSQUE VERDE", "COMPY", "MILBONA", "CARREFOUR", "CRF", "AUCHAN",
    "ALCAMPO", "EROSKI", "CONSUM", "DIA", "ALIADA", "BONAREA", "IFA", "ELIGES", "GOURMET", "PIKOK",
    "SOLDOR", "CIEN", "BELBAKE", "FREEWAY", "CHEF SELECT", "DULCELIA", "AHORRAMAS", "ALDI", "LIDL",
    "SIMPLY",
}
# Envase y medidas sueltas
PACKAGING = {
    "BOT", "BTE", "BOTE", "PACK", "PK", "BRIK", "BRICK", "UDS", "UD", "UN", "BDJ", "BANDEJA",
    "MALLA", "TARRINA", "TRA", "GRANEL", "LATA",
}
# fmt: on
_SIZE = re.compile(
    r"\b(\d+\s*X\s*)?\d+([.,]\d+)?\s*(L|LT|LTS|ML|CL|G|GR|GRS|KG|KGS|UDS?|U|UN|M)\b\.?"
    r"|\b\d+\s*X\s*\d+\b|\b\d{1,2}\s*X(?![A-Z])|\bP\d{1,2}\b|\bX\d{1,2}\b|\b\d+%"
)
STOPWORDS = {"de", "del", "la", "el", "los", "las", "en", "y", "con", "al", "a", "e", "para"}


def plain(s: str) -> str:
    """Mayúsculas sin tildes (ñ se conserva como N, igual que la imprime la mayoría de tickets)."""
    s = unicodedata.normalize("NFD", s.upper().replace("Ñ", "\0"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace("\0", "Ñ")


def clean(raw: str) -> str:
    """Nombre legible a partir del texto del ticket (sin código, tamaño, marca ni ruido)."""
    s = plain(raw)
    s = re.sub(r"^\s*\d{4,}\s+", "", s)  # código de artículo / EAN al principio
    s = re.sub(r"(?<=[A-ZÑ])\.(?=[A-ZÑ]{2})", ". ", s)  # «SALCH.FRANKF»
    s = re.sub(r"\bC/", "CON ", s)  # «C/HUESO»
    s = re.sub(r"\bS/(?!L\b|G\b|D\b|A\b)", "SIN ", s)  # «S/LACT» (S/L, S/G… son abreviaturas)
    s = re.sub(r"\bPACK-?\d*\b", " ", s)
    s = _SIZE.sub(" ", s)
    for b in sorted(BRANDS, key=len, reverse=True):
        s = re.sub(rf"(?<![A-Z]){re.escape(b)}(?![A-Z])", " ", s)
    out: list[str] = []
    for t in s.split():
        t = t.strip(",-*'\"“”‘’`´()[]")
        abbr = next(
            (
                ABBREVIATIONS[k]
                for k in (t, t.rstrip("."), t.replace(".", ""))
                if k in ABBREVIATIONS
            ),
            None,
        )
        t = t.strip(".")
        if not t or t in PACKAGING:
            continue
        if abbr:
            out.append(abbr)
        elif re.fullmatch(r"[A-ZÑ0-9/&%'-]+", t) and not re.fullmatch(r"[\d/,-]+", t):
            out.append(t.lower())
    # talla «L», letra suelta del OCR, preposición colgando («HAMBURGUESA DE», «ARROZ LARGO LA»)
    while len(out) > 1 and (len(out[-1]) == 1 or out[-1] in STOPWORDS):
        out.pop()
    name = " ".join(out).strip()
    return name[:1].upper() + name[1:]


# ---- Casado con el catálogo ----


def _tokens(s: str) -> list[str]:
    words = re.split(r"[^a-z0-9ñ]+", plain(s).lower())
    return [w for w in words if w and w not in STOPWORDS]


def _singular(w: str) -> str:
    if len(w) > 4 and w.endswith("es"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s"):
        return w[:-1]
    return w


def _subsequence(a: str, b: str) -> bool:
    it = iter(b)
    return all(c in it for c in a)


def similarity(a: str, b: str) -> float:
    """a = palabra del ticket, b = palabra del catálogo. 1 = igual; abreviatura/OCR = menos."""
    if a == b or _singular(a) == _singular(b):
        return 1.0
    if len(a) >= 3 and len(a) / len(b) >= 0.5:
        if b.startswith(a):  # «SEMID» → semidesnatada
            return 0.85 + 0.15 * len(a) / len(b)
        if a[0] == b[0] and _subsequence(a, b):  # «LCH» → leche
            return 0.75
    if len(a) >= 4 and len(b) >= 4:  # «LECHF» → leche (errores de OCR): 1 fallo, 2 si es larga
        d = _distance(a, b)
        if d <= (1 if max(len(a), len(b)) < 8 else 2):
            return 0.9 - 0.1 * d
    return 0.0


def _distance(a: str, b: str) -> int:
    """Levenshtein (palabras cortas: basta con la versión de dos filas)."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


@dataclass
class Candidate:
    name: str  # nombre del producto
    tokens: list[str]  # de su nombre o de uno de sus alias


def candidates(products) -> list[Candidate]:
    """Productos (con .name y .aliases) → lista para match()."""
    out: list[Candidate] = []
    for p in products:
        for n in [p.name, *(p.aliases or [])]:
            if tokens := _tokens(n):
                out.append(Candidate(p.name, tokens))
    return out


def match(name: str, cands: list[Candidate], raw: str = "") -> str | None:
    """Producto del catálogo cuyas palabras aparecen TODAS en la línea (exactas, abreviadas o con
    errores de OCR). Gana el más específico (más palabras) y luego el más parecido."""
    words = _tokens(name) + _tokens(raw)
    if not words:
        return None
    key = " ".join(_tokens(name))
    best: tuple[int, float] | None = None
    found: str | None = None
    for c in cands:
        if " ".join(c.tokens) == key or " ".join(c.tokens) == " ".join(_tokens(raw)):
            return c.name  # exacto (o alias aprendido de este mismo ticket)
        sims = []
        free = list(words)
        for t in c.tokens:
            s, i = max(((similarity(w, t), i) for i, w in enumerate(free)), default=(0.0, -1))
            if s < 0.7:
                break
            sims.append(s)
            free.pop(i)
        else:
            score = (len(c.tokens), sum(sims) / len(sims))
            if best is None or score > best:
                best, found = score, c.name
    return found
