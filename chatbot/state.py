"""Estado de la conversación (vive en la sesión de Django) y estructura de respuesta.

El estado se valida al cargarlo: si por cualquier motivo está corrupto
(sesión vieja, versión anterior, manipulación) se reinicia en lugar de romper.
"""
import time

from . import conf

SESSION_KEY = 'chatbot'
VERSION = 1


def blank():
    return {
        'v': VERSION,
        'history': [],
        'ctx': {
            'last_ids': [],       # productos mostrados en el último listado (para "el segundo")
            'focus': None,        # producto del que se habla ("agrégalo", "¿cuánto cuesta?")
            'pending': None,      # pregunta abierta del bot (confirmaciones, "¿cuál producto?")
            'last_action': None,  # price | stock | rating | info (para "¿y el otro?")
            'last_intent': None,
            'fails': 0,           # fallbacks seguidos
            'turns': 0,
            'name': '',
            'ts': [],             # marcas de tiempo para el límite de ritmo
        },
    }


def _ok_ids(v):
    return isinstance(v, list) and all(isinstance(i, int) for i in v)


def load(session):
    try:
        st = session.get(SESSION_KEY)
        if not isinstance(st, dict) or st.get('v') != VERSION:
            return blank()
        hist, ctx = st.get('history'), st.get('ctx')
        if not isinstance(hist, list) or not isinstance(ctx, dict):
            return blank()
        out = blank()
        out['history'] = [h for h in hist if isinstance(h, dict) and h.get('r') in ('u', 'b')
                          and isinstance(h.get('t'), str)][-conf.MAX_HISTORY:]
        base = out['ctx']
        for k in base:
            if k in ctx:
                base[k] = ctx[k]
        # validación de tipos
        if not _ok_ids(base['last_ids']):
            base['last_ids'] = []
        if base['focus'] is not None and not isinstance(base['focus'], int):
            base['focus'] = None
        if base['pending'] is not None and not (isinstance(base['pending'], dict)
                                                and isinstance(base['pending'].get('type'), str)):
            base['pending'] = None
        for k in ('last_action', 'last_intent'):
            if base[k] is not None and not isinstance(base[k], str):
                base[k] = None
        for k in ('fails', 'turns'):
            if not isinstance(base[k], int):
                base[k] = 0
        if not isinstance(base['name'], str):
            base['name'] = ''
        base['name'] = base['name'][:30]
        if not (isinstance(base['ts'], list) and all(isinstance(t, (int, float)) for t in base['ts'])):
            base['ts'] = []
        return out
    except Exception:  # noqa: BLE001
        return blank()


def save(session, st):
    st['history'] = st['history'][-conf.MAX_HISTORY:]
    # Para no inflar la sesión: solo las 3 últimas respuestas conservan tarjetas/botones.
    bots = [h for h in st['history'] if h['r'] == 'b']
    for h in bots[:-3]:
        h.pop('cards', None)
        h.pop('links', None)
    for h in bots[:-1]:
        h.pop('chips', None)
    session[SESSION_KEY] = st
    session.modified = True


def rate_limited(ctx) -> bool:
    now = time.time()
    ctx['ts'] = [t for t in ctx['ts'] if now - t < conf.RATE_LIMIT_WINDOW][-conf.RATE_LIMIT_MESSAGES:]
    if len(ctx['ts']) >= conf.RATE_LIMIT_MESSAGES:
        return True
    ctx['ts'].append(now)
    return False


class Reply:
    def __init__(self, text, chips=None, cards=None, links=None, intent='', cart_count=None, ok=True):
        self.text = text
        self.chips = list(chips or [])
        self.cards = list(cards or [])
        self.links = [l for l in (links or []) if l]   # enlaces que no se pudieron resolver se omiten
        self.intent = intent
        self.cart_count = cart_count
        self.ok = ok

    def as_dict(self):
        return {
            'ok': self.ok,
            'reply': self.text,
            'chips': self.chips[:5],
            'cards': self.cards[:5],
            'links': self.links[:3],
            'cart_count': self.cart_count,
            'intent': self.intent,
        }
