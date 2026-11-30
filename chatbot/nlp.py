"""Utilidades de lenguaje natural para español, sin dependencias externas.

Todo es determinista y barato: normalización, jerga/typos, números,
presupuestos y detección de datos sensibles (tarjetas).
"""
import re
import unicodedata
from difflib import SequenceMatcher, get_close_matches

# ── Jerga / abreviaturas habituales en chat ────────────────────────────
_SLANG = {
    'q': 'que', 'k': 'que', 'ke': 'que', 'qe': 'que', 'xq': 'porque', 'pq': 'porque',
    'porq': 'porque', 'xfa': 'por favor', 'xfavor': 'por favor', 'porfa': 'por favor',
    'porfavor': 'por favor', 'pls': 'por favor', 'plis': 'por favor', 'pa': 'para',
    'tb': 'tambien', 'tmb': 'tambien', 'tbn': 'tambien', 'd': 'de', 'x': 'por',
    'cel': 'celular', 'bn': 'bien', 'bno': 'bueno', 'grax': 'gracias', 'gracs': 'gracias',
    'thx': 'gracias', 'thanks': 'gracias', 'salu2': 'saludos', 'dnd': 'donde',
    'cnt': 'cuanto', 'cto': 'cuanto',
    'wey': '', 'we': '', 'bro': '', 'amigo': '', 'oye': '', 'oiga': '',
    'msj': 'mensaje', 'tel': 'telefono', 'tlf': 'telefono', 'ps': 'pues', 'pz': 'pues',
    'sip': 'si', 'simon': 'si', 'nel': 'no', 'nop': 'no', 'nope': 'no', 'yes': 'si',
    'okey': 'ok', 'okay': 'ok',
    'ola': 'hola', 'hla': 'hola', 'hol': 'hola', 'holi': 'hola', 'holis': 'hola', 'weno': 'bueno',
}

_NUM_WORDS = {
    'un': 1, 'uno': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5,
    'seis': 6, 'siete': 7, 'ocho': 8, 'nueve': 9, 'diez': 10,
}

ORDINALS = {
    'primero': 1, 'primer': 1, 'primera': 1, 'segundo': 2, 'segunda': 2,
    'tercero': 3, 'tercer': 3, 'tercera': 3, 'cuarto': 4, 'cuarta': 4,
    'quinto': 5, 'quinta': 5, 'ultimo': -1, 'ultima': -1,
}


def strip_accents(s: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))


def clean_text(raw, max_chars=500) -> str:
    """Limpia entrada del usuario: tipo, caracteres de control, espacios y longitud."""
    if not isinstance(raw, str):
        return ''
    t = ''.join(ch for ch in raw if ch == '\n' or ch == '\t' or (ord(ch) >= 32 and ord(ch) != 127))
    t = re.sub(r'\s+', ' ', t).strip()
    return t[:max_chars]


def normalize(text: str) -> str:
    """minúsculas, sin acentos, sin signos, jerga expandida, letras repetidas colapsadas."""
    t = strip_accents((text or '').lower())
    t = re.sub(r'(\d)\s*mil\b', lambda m: m.group(1) + '000', t)          # "5 mil" -> 5000
    t = re.sub(r'(?<=\d)[,.](?=\d{3}(?!\d))', '', t)                       # 1,500 -> 1500
    t = re.sub(r'([a-z])\1{2,}', r'\1', t)                                 # holaaaa -> hola
    t = re.sub(r'[^a-z0-9#\s]', ' ', t)
    words = [_SLANG.get(w, w) for w in t.split()]
    return ' '.join(' '.join(words).split())


def stem(w: str) -> str:
    """Stemming mínimo: quita la 's' final (plurales)."""
    if len(w) > 3 and w.endswith('s') and not w.endswith('ss'):
        return w[:-1]
    return w


def token_sim(a: str, b: str) -> float:
    """Similitud 0..1 entre dos tokens: exacto, prefijo o con errores de dedo."""
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if la >= 4 and lb >= 4 and (a.startswith(b) or b.startswith(a)):
        return 0.85
    if la >= 4 and lb >= 4 and abs(la - lb) <= 2 and a[0] == b[0]:
        r = SequenceMatcher(None, a, b).ratio()
        if r >= 0.8:
            return round(r * 0.9, 3)
    return 0.0


def autocorrect(tokens, vocab_list, vocab_set):
    """Corrige typos hacia el vocabulario conocido de intenciones (cutoff alto)."""
    out = []
    for t in tokens:
        if len(t) < 5 or t in vocab_set or any(c.isdigit() for c in t):
            out.append(t)
            continue
        m = get_close_matches(t, vocab_list, n=1, cutoff=0.84)
        out.append(m[0] if m else t)
    return out


# ── Números, ordinales y presupuestos ──────────────────────────────────
def parse_quantity(tokens):
    """Primer número (dígitos o palabra) en los tokens; None si no hay."""
    for t in tokens:
        if t.isdigit():
            n = int(t)
            if 0 < n <= 99:
                return n
        elif t in _NUM_WORDS:
            return _NUM_WORDS[t]
    return None


def parse_budget(norm: str):
    """Devuelve (min, max) en pesos o None. Entiende 'menos de 1000', 'entre 500 y 900'..."""
    m = re.search(r'\bentre (\d{2,7}) (?:y|a) (\d{2,7})\b', norm)
    if m:
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        return (a, b)
    m = re.search(r'\b(?:menos de|menor a|menor que|maximo|hasta|no mas de|debajo de|por debajo de|abajo de|bajo)'
                  r' (\d{2,7})\b', norm)
    if m:
        return (None, int(m.group(1)))
    m = re.search(r'\b(?:mas de|mayor a|mayor que|minimo|desde|arriba de|por encima de|superior a)'
                  r' (\d{2,7})\b', norm)
    if m:
        return (int(m.group(1)), None)
    m = re.search(r'\b(?:presupuesto|tengo|gastar|pagar|dispongo|cuento con)\b[a-z ]{0,18}?(\d{2,7})\b', norm)
    if m:
        return (None, int(m.group(1)))
    m = re.search(r'\b(\d{2,7}) (?:pesos|mxn)\b', norm)
    if m:
        return (None, int(m.group(1)))
    return None


# ── Datos sensibles ────────────────────────────────────────────────────
def _luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def looks_like_card(text: str) -> bool:
    """True si el texto contiene algo con forma de número de tarjeta (Luhn)."""
    for m in re.finditer(r'(?:\d[ -]?){13,19}', text or ''):
        digits = re.sub(r'\D', '', m.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            return True
    return False


def redact_digits(text: str) -> str:
    """Oculta secuencias largas de dígitos (tarjetas, teléfonos) antes de guardar historial."""
    return re.sub(r'(?:\d[ -]?){9,}', '••••', text or '')
