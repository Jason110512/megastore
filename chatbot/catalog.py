"""Acceso al catálogo para el bot: búsqueda tolerante a errores y tarjetas.

El *índice* (nombres/descripciones normalizados) se cachea y se invalida por
señales al guardar/borrar productos. Los datos que importan (precio, stock)
SIEMPRE se leen frescos de la BD al responder.
"""
import logging
from decimal import Decimal

from django.core.cache import cache
from django.urls import NoReverseMatch, reverse

from . import knowledge as K
from . import nlp
from .intents import ALL_WORDS

logger = logging.getLogger(__name__)

INDEX_KEY = 'chatbot:index:v1'
INDEX_TTL = 300

# Palabras vacías (además de las palabras de intención, que se ignoran al buscar productos)
STOP = set("""
de del la las el los un una unos unas y o e u a al en con por para que es son ser esta este esto ese esa eso
esos esas mi mis tu tus su sus me te se lo le les nos como cual cuales cuanto cuanta cuantos cuantas donde
cuando quien muy mas menos ya si no tiene tengo favor pues entonces bueno ahora hoy sobre acerca algo cosa
cosas producto productos articulo articulos tienda mega store otro otra otros otras tambien solo solamente
gracias hola buenas dias tardes noches porque pero sin sus ahi aqui alla tan tanto mismo misma quiza
tal vez algun alguna alguno quiero quisiera busco necesito pesos peso mxn anterior ahi
uno dos tres cuatro cinco seis siete ocho nueve diez primero primer primera segundo segunda tercero tercer
tercera cuarto cuarta quinto quinta ultimo ultima
""".split()) | set(ALL_WORDS)

# Sinónimos (ya en forma "stem"): palabra del cliente -> términos del catálogo
SYNONYMS = {
    'aifon': ['iphone'], 'ifon': ['iphone'], 'iphon': ['iphone'], 'aifone': ['iphone'],
    'celular': ['iphone', 'smartphone', 'telefono', 'movil'],
    'telefono': ['iphone', 'smartphone', 'celular', 'movil'],
    'smartphone': ['iphone', 'celular', 'telefono'],
    'movil': ['iphone', 'smartphone', 'celular'],
    'reloj': ['smartwatch', 'watch'],
    'watch': ['smartwatch', 'reloj'],
    'auricular': ['audifono'],
    'audifono': ['auricular', 'headphone'],
    'headphone': ['audifono'],
    'cascos': ['audifono'],
    'tecnologia': ['electronica'],
    'electronico': ['electronica'],
    'gadget': ['electronica'],
    'deportivo': ['deporte'],
    'casa': ['hogar'],
    'moda': ['ropa'],
    'vestimenta': ['ropa'],
}


# ── Índice ─────────────────────────────────────────────────────────────
def _build_index():
    from store.models import Categoria, Producto

    prods = []
    for p in Producto.objects.filter(disponible=True).select_related('categoria'):
        name_tokens = [nlp.stem(t) for t in nlp.normalize(p.nombre).split()]
        desc_tokens = {nlp.stem(t) for t in nlp.normalize(p.descripcion or '').split() if len(t) > 3}
        cat = nlp.normalize(p.categoria.nombre) if p.categoria_id else ''
        prods.append({
            'id': p.id,
            'name': name_tokens,
            'desc': sorted(desc_tokens),
            'cat': [nlp.stem(t) for t in cat.split()],
        })
    cats = [{'id': c.id, 'name': c.nombre, 'tokens': [nlp.stem(t) for t in nlp.normalize(c.nombre).split()]}
            for c in Categoria.objects.all()]
    name_vocab = sorted({t for p in prods for t in p['name']})
    return {'products': prods, 'categories': cats, 'name_vocab': name_vocab}


def get_index():
    try:
        idx = cache.get(INDEX_KEY)
    except Exception:  # cache caído: seguimos sin él
        idx = None
    if idx is None:
        idx = _build_index()
        try:
            cache.set(INDEX_KEY, idx, INDEX_TTL)
        except Exception:
            pass
    return idx


def invalidate_index(sender=None, **kwargs):
    try:
        cache.delete(INDEX_KEY)
    except Exception:
        pass


# ── Búsqueda ───────────────────────────────────────────────────────────
class Hit:
    __slots__ = ('id', 'score', 'name_hits', 'cat_hits', 'name_cov')

    def __init__(self, pid):
        self.id = pid
        self.score = 0.0
        self.name_hits = 0
        self.cat_hits = 0
        self.name_cov = 0.0


class SearchResult:
    def __init__(self, hits, used, leftover, category):
        self.hits = hits            # ordenados por relevancia
        self.used = used            # índices de tokens que coincidieron
        self.leftover = leftover    # palabras significativas sin coincidencia
        self.category = category    # {'id','name'} o None

    @property
    def strong(self):
        """Hits que coinciden por NOMBRE de producto."""
        return [h for h in self.hits if h.name_hits >= 1]

    @property
    def single(self):
        """Id del producto si hay uno claramente ganador; si no, None."""
        s = self.strong
        if not s:
            return None
        if len(s) == 1:
            return s[0].id
        if s[0].score - s[1].score >= 0.5:
            return s[0].id
        return None


def _syn(st):
    """Sinónimos de un token ya 'stemmeado' (acepta plurales en -es: celulares -> celular)."""
    if st in SYNONYMS:
        return SYNONYMS[st]
    if st.endswith('e') and st[:-1] in SYNONYMS:
        return SYNONYMS[st[:-1]]
    return []


def _alts(stem_tok):
    return [stem_tok] + _syn(stem_tok)


def search(tokens, index=None):
    """Busca productos y categoría en una lista de tokens normalizados."""
    idx = index or get_index()
    vocab = set(idx['name_vocab'])
    cat_vocab = {t for c in idx['categories'] for t in c['tokens']}

    q = []  # (posición, token stem, ¿significativo?)
    for i, raw in enumerate(tokens):
        st = nlp.stem(raw)
        is_stop = (raw in STOP or st in STOP) and st not in vocab and st not in cat_vocab and not _syn(st)
        if is_stop or (len(raw) < 3 and not raw.isdigit()):
            continue
        q.append((i, st))

    hits, used = [], set()
    for p in idx['products']:
        h = Hit(p['id'])
        matched_name = set()
        for i, st in q:
            alts = _alts(st)
            best_name = max((nlp.token_sim(a, nt) for a in alts for nt in p['name']), default=0.0)
            best_cat = max((nlp.token_sim(a, ct) for a in alts for ct in p['cat']), default=0.0)
            best_desc = 0.4 if any(a in p['desc'] for a in alts) else 0.0
            if best_name >= 0.7:
                h.name_hits += 1
                h.score += best_name
                used.add(i)
                matched_name.update(nt for nt in p['name'] if any(nlp.token_sim(a, nt) >= 0.7 for a in alts))
            elif best_cat >= 0.7:
                h.cat_hits += 1
                h.score += best_cat * 0.5
                used.add(i)
            elif best_desc:
                h.score += best_desc
                used.add(i)
        if p['name']:
            h.name_cov = len(matched_name) / len(p['name'])
        h.score += 0.5 * h.name_cov
        if h.name_hits or h.cat_hits or h.score >= 0.8:
            hits.append(h)
    hits.sort(key=lambda h: (-h.score, -h.name_cov))

    # categoría mencionada
    category, cat_used = None, set()
    for c in idx['categories']:
        for i, st in q:
            if max(nlp.token_sim(a, ct) for a in _alts(st) for ct in c['tokens']) >= 0.85:
                category = {'id': c['id'], 'name': c['name']}
                cat_used.add(i)
        if category:
            break
    used |= cat_used

    # los números sueltos son cantidades ('agrega 2'), no palabras a buscar
    leftover = [tokens[i] for i, _st in q if i not in used and not tokens[i].isdigit()]
    return SearchResult(hits, used, leftover, category)


# ── Datos frescos y serialización ──────────────────────────────────────
def money(v) -> str:
    v = Decimal(v)
    s = f"{v:,.2f}"
    return '$' + (s[:-3] if s.endswith('.00') else s)


def stock_phrase(p) -> str:
    if p.stock <= 0:
        return 'Por ahora está agotado.'
    if p.stock < K.UMBRAL_POCAS_PIEZAS:
        return f"Quedan solo {p.stock} pieza{'s' if p.stock != 1 else ''}."
    return f'Hay {p.stock} piezas disponibles.'


def card(p) -> dict:
    try:
        img = p.imagen.url if p.imagen else None
    except Exception:
        img = None
    try:  # página de detalle del producto (si tu proyecto la tiene)
        url = reverse('detalle_producto', args=[p.id])
    except NoReverseMatch:
        url = None
    return {
        'url': url,
        'id': p.id,
        'nombre': p.nombre,
        'precio': money(p.precio),
        'stock': p.stock,
        'estrellas': p.estrellas,
        'categoria': p.categoria.nombre if p.categoria_id else '',
        'imagen': img,
        'agotado': p.stock <= 0,
        'pocas': 0 < p.stock < K.UMBRAL_POCAS_PIEZAS,
    }


def fetch(ids):
    """Productos disponibles por id, conservando el orden de `ids`."""
    from store.models import Producto
    qs = Producto.objects.filter(id__in=ids, disponible=True).select_related('categoria')
    by_id = {p.id: p for p in qs}
    return [by_id[i] for i in ids if i in by_id]


def short_name(name, limit=30) -> str:
    """Nombre corto para chips (corta en límite de palabra)."""
    if len(name) <= limit:
        return name
    cut = name[:limit].rsplit(' ', 1)[0]
    return cut or name[:limit]


def variants_text(p) -> str:
    """Colores/tallas si el modelo los expone (get_colores / get_tallas); nunca lanza error."""
    parts = []
    for method, label in (('get_colores', 'Colores'), ('get_tallas', 'Tallas')):
        try:
            vals = getattr(p, method)()
            if isinstance(vals, (list, tuple)) and vals and all(isinstance(v, str) for v in vals):
                parts.append(f"{label}: {', '.join(v.strip() for v in vals if v.strip())}")
        except Exception:  # noqa: BLE001
            continue
    return ' · '.join(parts)
