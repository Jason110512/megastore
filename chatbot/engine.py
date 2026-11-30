"""Motor conversacional de Mega Store.

Flujo de cada mensaje:
  limpiar → (¿tarjeta? ¿acción de botón? ¿límite de ritmo?) → normalizar + corregir typos
  → pregunta pendiente → intención + entidades (producto/categoría/presupuesto)
  → handler con datos reales de la BD → respuesta (texto + tarjetas + botones rápidos).

Garantías de robustez:
  * Nunca se queda sin respuesta (fallback con salida siempre).
  * Errores de BD/inesperados se atrapan por capas y se responden con amabilidad.
  * Estado corrupto de sesión se reinicia solo.
  * No inventa políticas ni datos; lo que no sabe lo dice y deriva a una sucursal.
"""
import logging
import random
import re

from django.conf import settings
from django.db import DatabaseError
from django.db.models import Count, Q, Sum
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from . import catalog as C
from . import conf, llm, nlp, state as S
from . import knowledge as K
from .intents import VOCAB, VOCAB_LIST, score_intents
from .state import Reply

logger = logging.getLogger(__name__)

SOCIAL = {'greeting', 'farewell', 'thanks', 'help', 'identity', 'smalltalk', 'joke',
          'compliment', 'time', 'insult', 'offtopic'}
POLICY = {'session_help', 'lockout_help', 'codigo_help', 'locations', 'hours', 'shipping_cost', 'delivery_time', 'payment', 'security', 'invoice',
          'order_status', 'cancel_order', 'returns', 'contact', 'register', 'login', 'password',
          'logout', 'profile', 'complaint'}
ACTION_OF = {'price': 'price', 'stock': 'stock', 'rating': 'rating', 'info': 'info', 'search': 'info',
             'cart_add': 'add', 'cart_remove': 'remove', 'checkout': 'add'}
ACK = {'ok', 'entiendo', 'aja', 'ya', 'mm', 'mmm', 'claro', 'esta bien', 'perfecto', 'listo', 'bien',
       'bueno', 'genial', 'excelente', 'chido', 'padre', 'cool', 'de acuerdo', 'entendido', 'si',
       'ah', 'ahh', 'oh', 'ya veo', 'muy bien', 'super', 'va', 'sale', 'dale'}
AFFIRM_FIRST = {'si', 'ok', 'claro', 'va', 'sale', 'dale', 'perfecto', 'listo', 'adelante', 'aja',
                'exacto', 'correcto', 'confirmo', 'obvio', 'seguro', 'hazlo', 'afirmativo'}
NEGATIVE_FIRST = {'no', 'nel', 'nope', 'tampoco', 'negativo'}
NEGATIVE_PHRASES = {'mejor no', 'ahorita no', 'todavia no', 'nada', 'cancela', 'cancelar', 'olvidalo',
                    'dejalo', 'dejalo asi', 'ya no'}
ANAPHORA = {'ese', 'esa', 'este', 'esta', 'esto', 'eso', 'lo', 'la', 'mismo', 'misma', 'anterior', 'ahi', 'el'}


def is_affirm(norm):
    t = norm.split()
    return bool(t) and len(t) <= 5 and t[0] in AFFIRM_FIRST


def is_negative(norm):
    t = norm.split()
    if not t:
        return False
    return (len(t) <= 4 and t[0] in NEGATIVE_FIRST) or norm in NEGATIVE_PHRASES


class Bot:
    def __init__(self, request):
        self.request = request
        self.user = request.user if getattr(request, 'user', None) and request.user.is_authenticated else None
        # Admin = usuario con rol admin, o sesión de admin (flag `es_admin` que usa tu panel)
        self.is_admin = bool(request.session.get('es_admin')) or bool(self.user and self.user.is_admin_store())
        self.state = S.load(request.session)
        self.ctx = self.state['ctx']
        self.now = timezone.localtime()

    # ══════════════════════════════════════════════════════════════════
    #  Entrada pública
    # ══════════════════════════════════════════════════════════════════
    def respond(self, raw, action=None):
        text = nlp.clean_text(raw, conf.MAX_INPUT_CHARS)
        try:
            if isinstance(action, dict) and action.get('type'):
                if S.rate_limited(self.ctx):
                    reply = self.r_rate()
                else:
                    reply = self.do_action(action)
            elif not text:
                reply = Reply('¿Me cuentas qué necesitas? Puedo ayudarte con productos, tu carrito, '
                              'envíos, pedidos y sucursales.', chips=self.home_chips(), intent='empty')
            elif S.rate_limited(self.ctx):
                reply = self.r_rate()
            else:
                reply = self.understand(text)
        except DatabaseError:
            logger.exception('chatbot: error de base de datos')
            reply = Reply('Uy, ahorita no pude consultar la información de la tienda 😅. '
                          'Inténtalo de nuevo en unos segundos; si sigue fallando, llámanos a una sucursal.',
                          chips=['Sucursales', 'Ayuda'], intent='error_db', ok=False)
        except Exception:  # noqa: BLE001 — el bot nunca debe romperse
            logger.exception('chatbot: error inesperado')
            reply = Reply('Tuve un tropiezo procesando eso 😅, pero sigo aquí. '
                          '¿Lo intentamos de otra forma? Por ejemplo: «ver productos» o «mi carrito».',
                          chips=self.home_chips(), intent='error', ok=False)
        self.finish(text or '(vacío)', reply)
        return reply

    def welcome(self):
        """Mensaje inicial si la conversación está vacía."""
        name = self.display_name()
        hello = self.time_greeting()
        who = f', {name}' if name else ''
        if self.is_admin:
            txt = (f'¡{hello}{who}! Soy {K.NOMBRE_BOT}, tu asistente de {K.NOMBRE_TIENDA}. Como administrador '
                   'puedo darte ventas, pedidos pendientes y productos con poco stock, además de ayudarte '
                   'con todo lo de la tienda.')
        else:
            txt = (f'¡{hello}{who}! Soy {K.NOMBRE_BOT}, el asistente virtual de {K.NOMBRE_TIENDA} 🛍️. '
                   'Puedo ayudarte a encontrar productos, ver precios y existencias, armar tu carrito y '
                   'resolver dudas de envío, pedidos y sucursales. ¿Qué buscas hoy?')
        reply = Reply(txt, chips=self.home_chips(), intent='welcome')
        self.state['history'].append(self.entry_bot(reply))
        S.save(self.request.session, self.state)
        return reply

    def history_payload(self):
        hist = self.state['history']
        return {'history': hist}

    def reset(self):
        self.state = S.blank()
        self.ctx = self.state['ctx']
        S.save(self.request.session, self.state)

    # ══════════════════════════════════════════════════════════════════
    #  Utilidades
    # ══════════════════════════════════════════════════════════════════
    def display_name(self):
        if self.ctx.get('name'):
            return self.ctx['name']
        if self.user and self.user.nombre_completo:
            return self.user.nombre_completo.split()[0][:20]
        return ''

    def time_greeting(self):
        h = self.now.hour
        return 'Buenos días' if 5 <= h < 12 else 'Buenas tardes' if 12 <= h < 20 else 'Buenas noches'

    def home_chips(self):
        if self.is_admin:
            return ['Resumen de ventas', 'Pedidos pendientes', 'Stock bajo', 'Ver productos']
        if self.user:
            return ['Ver productos', 'Recomiéndame algo', 'Mi carrito', 'Mis órdenes']
        return ['Ver productos', 'Recomiéndame algo', 'Sucursales', '¿Cómo compro?']

    def entry_bot(self, reply):
        e = {'r': 'b', 't': reply.text}
        if reply.chips:
            e['chips'] = reply.chips[:5]
        if reply.cards:
            e['cards'] = reply.cards[:5]
        if reply.links:
            e['links'] = reply.links[:3]
        return e

    def finish(self, user_text, reply):
        ctx = self.ctx
        ctx['turns'] += 1
        ctx['last_intent'] = reply.intent or ctx.get('last_intent')
        if reply.intent not in ('fallback', 'llm', 'error', 'error_db', 'rate'):
            ctx['fails'] = 0
        shown = nlp.redact_digits(user_text)
        if reply.intent == 'codigo_warning':                      # un código de verificación jamás queda en el historial
            shown = re.sub(r'\d', '•', user_text)
        self.state['history'].append({'r': 'u', 't': shown})
        self.state['history'].append(self.entry_bot(reply))
        try:
            S.save(self.request.session, self.state)
        except Exception:  # noqa: BLE001
            logger.exception('chatbot: no se pudo guardar el estado')

    def remember(self, ids, focus=None):
        self.ctx['last_ids'] = [int(i) for i in ids][:8]
        self.ctx['focus'] = int(focus) if focus is not None else (int(ids[0]) if len(ids) == 1 else None)

    def link(self, label, name, *args):
        """Enlace interno; si la URL no existe en tu proyecto devuelve None (y se omite)."""
        try:
            return {'label': label, 'url': reverse(name, args=args)}
        except NoReverseMatch:
            logger.warning('chatbot: URL «%s» no existe; se omite el enlace', name)
            return None

    def need_login(self, what):
        return Reply(f'Para {what} necesitas iniciar sesión. Si aún no tienes cuenta, crearla toma un minuto 🙂',
                     chips=['Iniciar sesión', 'Crear cuenta', 'Ver productos'],
                     links=[self.link('Iniciar sesión', 'login'), self.link('Crear cuenta', 'registro')],
                     intent='need_login')

    def r_rate(self):
        return Reply('Voy un poquito rápido de más 😅. Dame unos segundos y seguimos.', intent='rate')

    # ══════════════════════════════════════════════════════════════════
    #  Comprensión
    # ══════════════════════════════════════════════════════════════════
    def understand(self, text):
        if nlp.looks_like_card(text):
            return Reply('⚠️ Por tu seguridad, **no compartas números de tarjeta, CVV ni contraseñas** por este '
                         'chat. Esos datos solo se capturan en la pantalla de pago. ¿En qué más te ayudo?',
                         chips=self.home_chips(), intent='card_warning')

        if re.fullmatch(r'[\s.,:;-]*\d{6}[\s.,:;-]*', text) or (re.search(r'(?i)\bc[oó]digo\b', text) and re.search(r'\b\d{6}\b', text)):
            return Reply('🔒 Parece un código de verificación. **Nunca lo compartas**, ni siquiera con este chat ni con Mega Store: '
                         'solo se escribe en la pantalla de verificación del inicio de sesión.',
                         chips=self.home_chips(), intent='codigo_warning')

        norm = nlp.normalize(text)
        tokens = norm.split()
        if not tokens:  # solo emojis / signos
            return Reply('😊 ¿En qué más te puedo ayudar?', chips=self.home_chips(), intent='ack')

        # Presentación: "me llamo Ana"
        m = re.search(r'(?i)\b(?:me llamo|mi nombre es)\s+([A-Za-zÁÉÍÓÚÜáéíóúüÑñ]{2,20})', text)
        if m:
            self.ctx['name'] = m.group(1).capitalize()
            return Reply(f"¡Mucho gusto, {self.ctx['name']}! 😊 ¿Qué te gustaría ver hoy?",
                         chips=self.home_chips(), intent='name')

        corr = ' '.join(nlp.autocorrect(tokens, VOCAB_LIST, VOCAB))

        pending_reply = self.try_pending(norm, tokens, corr)
        if pending_reply:
            return pending_reply
        return self.route(text, norm, tokens, corr)

    # ── Preguntas abiertas del bot ────────────────────────────────────
    def try_pending(self, norm, tokens, corr):
        pend = self.ctx.get('pending')
        if not pend:
            return None
        self.ctx['pending'] = None  # se consume siempre; los handlers pueden volver a abrirla
        typ = pend.get('type')

        if typ == 'confirm_clear':
            if is_affirm(norm):
                return self.do_clear()
            if is_negative(norm):
                return Reply('Perfecto, no vacié tu carrito 👍 ¿Quieres revisarlo o seguir comprando?',
                             chips=['Mi carrito', 'Seguir comprando'], intent='clear_cancel')
            return None

        if typ == 'offer_add':
            pid = pend.get('id')
            if isinstance(pid, int):
                if is_affirm(norm):
                    p = C.fetch([pid])
                    if p:
                        qty = nlp.parse_quantity(tokens)
                        return self.cart_add(p[0], qty or 1)
                elif is_negative(norm):
                    return Reply('Sin problema 🙂 ¿Quieres ver algo más?',
                                 chips=['Ver productos', 'Recomiéndame algo', 'Mi carrito'], intent='declined')
            return None

        if typ == 'await_product':
            action = pend.get('action')
            options = [i for i in pend.get('options', []) if isinstance(i, int)]
            res = C.search(tokens)
            pid = None
            strong = [h for h in res.strong if not options or h.id in options]
            if len(strong) == 1:
                pid = strong[0].id
            elif strong and strong[0].score - (strong[1].score if len(strong) > 1 else 0) >= 0.5:
                pid = strong[0].id
            if pid is None:
                pid = self.resolve_ref(norm, tokens, options or None)
            if pid is None:
                return None
            qty_tokens = [t for i, t in enumerate(tokens) if i not in res.used]
            return self.apply_action(action, pid, nlp.parse_quantity(qty_tokens))

        return None

    # ── Referencias: "el segundo", "ese", "el más barato" ─────────────
    def resolve_ref(self, norm, tokens, within=None):
        last = within or self.ctx.get('last_ids') or []
        if last:
            for t in tokens:
                if t in nlp.ORDINALS:
                    n = nlp.ORDINALS[t]
                    idx = len(last) - 1 if n < 0 else n - 1
                    if 0 <= idx < len(last):
                        return last[idx]
            if len(last) > 1 and re.search(r'\b(mas barato|economico|menos caro)\b', norm):
                prods = C.fetch(last)
                if prods:
                    return min(prods, key=lambda p: p.precio).id
            if len(last) > 1 and re.search(r'\b(mas caro|mas costoso)\b', norm):
                prods = C.fetch(last)
                if prods:
                    return max(prods, key=lambda p: p.precio).id
            if len(last) > 1 and re.search(r'\b(mejor calificado|mejor valorado|mas estrellas)\b', norm):
                prods = C.fetch(last)
                if prods:
                    return max(prods, key=lambda p: p.estrellas).id
        return None

    # ══════════════════════════════════════════════════════════════════
    #  Enrutamiento
    # ══════════════════════════════════════════════════════════════════
    def route(self, text, norm, tokens, corr):
        ctx = self.ctx
        scores = score_intents(corr)
        intent, score = scores[0] if scores else (None, 0.0)

        res = C.search(tokens)
        budget = nlp.parse_budget(norm)
        has_prod = bool(res.strong)

        # Políticas "admin_*" para quien no es admin → equivalentes de cliente
        if intent and intent.startswith('admin_') and not self.is_admin:
            intent = {'admin_pending': 'order_status', 'admin_lowstock': 'lowstock_public'}.get(intent, 'admin_denied')

        if intent == 'crisis':
            return self.h_crisis()

        # 1. Conversación social (el producto manda si hay uno claro)
        if intent in SOCIAL and not has_prod:
            return self.social(intent, text, norm, tokens)

        # 2. Información de la tienda / cuenta / pedidos
        if intent in POLICY and not (has_prod and score <= 1 and intent not in ('order_status', 'contact')):
            return self.policy(intent, norm, tokens)

        # 3. Administración
        if intent == 'admin_denied':
            return Reply('Esa información es solo para el equipo administrador 🔒. '
                         'Con gusto te ayudo con productos, tu carrito o tus pedidos.',
                         chips=self.home_chips(), intent='admin_denied')
        if intent == 'lowstock_public':
            return self.h_lowstock_public()
        if intent and intent.startswith('admin_'):
            return self.admin(intent)

        # 4. Carrito y compra (sin producto concreto)
        if intent == 'cart_clear':
            return self.h_cart_clear()
        if intent == 'cart_view' and not has_prod:
            return self.cart_view()
        if intent == 'checkout' and not has_prod:
            return self.h_checkout()

        # 5. Comparar / similares
        if intent == 'compare':
            return self.h_compare(norm, tokens)
        if intent == 'similar':
            return self.h_similar(res)

        # 6. Listados: categorías, recomendaciones, presupuesto, catálogo
        list_intents = {'cheap', 'premium', 'recommend', 'catalog', 'categories'}
        if not has_prod:
            if intent == 'categories':
                return self.h_categories()
            if intent in ('cheap', 'premium') and re.search(r'\b(esos|esas|ellos|estos|estas)\b', norm):
                ref = self.resolve_ref(norm, tokens)
                if ref is not None:
                    return self.apply_action('info', ref, None)
            by_category = res.category and intent in (None, 'search', 'stock', 'info', 'price', 'catalog',
                                                      'cheap', 'premium', 'recommend') + tuple(SOCIAL)
            if intent in list_intents or budget or by_category:
                return self.h_list(intent, res.category, budget)

        # 7. Producto concreto
        action = ACTION_OF.get(intent)
        if intent is None or intent in SOCIAL or intent in list_intents or intent == 'cart_view':
            action = None

        if action is None:
            if has_prod:
                follow = ctx.get('last_action') if (len(tokens) <= 5 and ctx.get('last_action') in
                                                    ('price', 'stock', 'rating')) else 'info'
                return self.pick_and_apply(follow, res, norm, tokens, intent)
            ref = self.resolve_ref(norm, tokens)
            if ref is not None:
                return self.apply_action('info', ref, None)
            last = ctx.get('last_ids') or []
            if last and any(t in nlp.ORDINALS for t in tokens):
                n = len(last)
                return Reply(f'Solo te mostré {n} opción{"es" if n != 1 else ""}. '
                             'Dime cuál quieres por su nombre o pídeme ver más productos.',
                             chips=['Ver productos', 'Recomiéndame algo'], intent='ordinal_range')
            if self.is_ack(norm):
                return Reply('¡Perfecto! ¿Te ayudo con algo más?', chips=self.home_chips(), intent='ack')
            if is_negative(norm):
                return Reply('Claro, sin problema 🙂 Aquí sigo por si necesitas algo.',
                             chips=self.home_chips(), intent='ack')
            if res.leftover and len(tokens) <= 2 and not scores and not llm.available():
                return self.h_not_found(res, 'info')
            return self.h_fallback(text, norm, tokens, res)

        return self.pick_and_apply(action, res, norm, tokens, intent)

    def is_ack(self, norm):
        return norm in ACK

    def pick_and_apply(self, action, res, norm, tokens, intent):
        ctx = self.ctx
        qty_tokens = [t for i, t in enumerate(tokens) if i not in res.used]
        qty = nlp.parse_quantity(qty_tokens)

        pid = res.single
        if pid is None:
            pid = self.resolve_ref(norm, tokens)
        if pid is None and len(res.strong) > 1:
            return self.h_ambiguous(action, res)
        if pid is None and not res.leftover and not res.strong:
            # "agrégalo", "¿cuánto cuesta?", "dime más": se refiere al producto en foco
            focus = ctx.get('focus')
            if focus:
                pid = focus
        if pid is None:
            if res.leftover:
                return self.h_not_found(res, action)
            return self.h_ask_product(action)
        return self.apply_action(action, pid, qty)

    def apply_action(self, action, pid, qty):
        prods = C.fetch([pid])
        if not prods:
            return Reply('Ese producto ya no está disponible 😕. Te muestro otras opciones:',
                         chips=['Ver productos', 'Recomiéndame algo'], intent='gone')
        p = prods[0]
        if action == 'add':
            return self.cart_add(p, qty or 1)
        if action == 'remove':
            return self.cart_remove(p, qty)
        if action in ('price', 'stock', 'rating'):
            self.ctx['last_action'] = action
        return self.product_reply(p, action)

    # ══════════════════════════════════════════════════════════════════
    #  Producto
    # ══════════════════════════════════════════════════════════════════
    def product_reply(self, p, action):
        s = C.stock_phrase(p)
        price = C.money(p.precio)
        if action == 'price':
            t = f'{p.nombre} cuesta {price}. {s}'
        elif action == 'stock':
            t = (f'Por ahora {p.nombre} está agotado 😕.' if p.stock <= 0
                 else f'Sí, tenemos {p.nombre}. {s} Precio: {price}.')
        elif action == 'rating':
            t = f'{p.nombre} tiene {p.estrellas} de 5 estrellas ⭐. Cuesta {price}. {s}'
        else:
            desc = (p.descripcion or '').strip()
            t = f'{p.nombre} — {price}.'
            if desc:
                t += f' {desc}'
            t += f' Calificación: {p.estrellas}/5 ⭐.'
            extra = C.variants_text(p)
            if extra:
                t += f' {extra}.'
            t += f' {s}'
        chips = []
        if p.stock > 0:
            t += ' ¿Lo agrego a tu carrito?'
            self.ctx['pending'] = {'type': 'offer_add', 'id': p.id}
            chips.append('Agregar al carrito')
        else:
            t += ' Si quieres, te muestro opciones similares.'
            chips.append('Ver similares')
        chips += ['Ver productos', 'Mi carrito']
        self.remember([p.id], p.id)
        return Reply(t, chips=chips, cards=[C.card(p)], intent=f'product_{action}')

    def h_ambiguous(self, action, res):
        ids = [h.id for h in res.strong[:5]]
        prods = C.fetch(ids)
        if not prods:
            return self.h_not_found(res, action)
        self.remember([p.id for p in prods])
        if action in ('add', 'remove'):
            self.ctx['pending'] = {'type': 'await_product', 'action': action, 'options': [p.id for p in prods]}
            t = 'Encontré varias opciones. ¿Cuál quieres? Puedes decir «el primero», «el segundo» o su nombre.'
        else:
            t = 'Encontré varias coincidencias; aquí tienes precio y existencias de cada una:'
        chips = [C.short_name(p.nombre) for p in prods[:3]]
        return Reply(t, chips=chips, cards=[C.card(p) for p in prods], intent='ambiguous')

    def h_ask_product(self, action):
        verbs = {'price': 'consultar el precio', 'stock': 'revisar la existencia', 'rating': 'ver la calificación',
                 'info': 'mostrarte', 'add': 'agregar', 'remove': 'quitar'}
        self.ctx['pending'] = {'type': 'await_product', 'action': action}
        top = C.fetch([h['id'] for h in C.get_index()['products'][:3]])
        return Reply(f'¿De qué producto quieres {verbs.get(action, "hablar")}? Dime el nombre o elige uno:',
                     chips=[C.short_name(p.nombre) for p in top] or self.home_chips(), intent='ask_product')

    def h_not_found(self, res, action):
        word = ' '.join(res.leftover[:3])
        cats = [c['name'] for c in C.get_index()['categories']][:3]
        t = (f'No encontré «{word}» en el catálogo 😕. Puede que se escriba distinto o que aún no lo manejemos.')
        cards = []
        weak = C.fetch([h.id for h in res.hits[:3]])
        if weak:
            t += ' Quizá te sirva alguno de estos:'
            cards = [C.card(p) for p in weak]
            self.remember([p.id for p in weak])
        else:
            t += ' Puedo mostrarte lo que sí tenemos.'
        return Reply(t, chips=cats + ['Ver productos'], cards=cards, intent='not_found')

    # ── Listados ──────────────────────────────────────────────────────
    def h_list(self, intent, category, budget):
        from store.models import Producto
        qs = Producto.objects.filter(disponible=True, stock__gt=0).select_related('categoria')
        title_bits = []
        if category:
            qs = qs.filter(categoria_id=category['id'])
            title_bits.append(f"de {category['name']}")
        if budget:
            lo, hi = budget
            if lo is not None:
                qs = qs.filter(precio__gte=lo)
            if hi is not None:
                qs = qs.filter(precio__lte=hi)
            if lo is not None and hi is not None:
                title_bits.append(f'entre {C.money(lo)} y {C.money(hi)}')
            elif hi is not None:
                title_bits.append(f'hasta {C.money(hi)}')
            else:
                title_bits.append(f'desde {C.money(lo)}')

        if intent == 'cheap':
            qs = qs.order_by('precio', '-estrellas')
            head = 'Estos son los más económicos (no manejo descuentos ni promociones registradas)'
        elif intent == 'premium':
            qs = qs.order_by('-precio', '-estrellas')
            head = 'Estos son los de gama más alta'
        elif intent == 'recommend':
            qs = qs.order_by('-estrellas', 'precio')
            head = 'Los mejor calificados'
        else:
            qs = qs.order_by('-estrellas', 'nombre')
            head = 'Esto es lo que tenemos'
        total = qs.count()
        prods = list(qs[:5])
        extra = (' ' + ' '.join(title_bits)) if title_bits else ''
        if not prods:
            cheapest = Producto.objects.filter(disponible=True, stock__gt=0).order_by('precio').first()
            t = f'No tengo productos{extra} por ahora 😕.'
            chips = ['Ver productos', 'Categorías']
            if cheapest:
                t += f' Lo más económico que hay es {cheapest.nombre} a {C.money(cheapest.precio)}.'
                chips.insert(0, 'Más baratos')
            return Reply(t, chips=chips, intent='list_empty')
        t = f'{head}{extra}:'
        if total > len(prods):
            t += f' (mostrando {len(prods)} de {total})'
        self.remember([p.id for p in prods])
        chips = [C.short_name(p.nombre) for p in prods[:3]]
        if intent != 'cheap':
            chips.append('Más baratos')
        links = [self.link('Ver catálogo completo', 'catalogo')] if total > len(prods) else []
        return Reply(t + ' ¿Cuál te interesa?', chips=chips, cards=[C.card(p) for p in prods], links=links,
                     intent=f'list_{intent or "catalog"}')

    def h_categories(self):
        from store.models import Categoria
        cats = Categoria.objects.annotate(n=Count('producto', filter=Q(producto__disponible=True))).order_by('nombre')
        cats = [c for c in cats if c.n > 0] or list(cats)
        if not cats:
            return Reply('Todavía no hay categorías registradas. Puedo mostrarte los productos disponibles.',
                         chips=['Ver productos'], intent='categories')
        lines = '\n'.join(f'• {c.nombre}' + (f' ({c.n} producto{"s" if c.n != 1 else ""})' if hasattr(c, 'n') else '')
                          for c in cats)
        return Reply(f'Tenemos estas categorías:\n{lines}\n¿Cuál te late?', chips=[c.nombre for c in cats[:4]],
                     intent='categories')

    def h_similar(self, res):
        from store.models import Producto
        focus = self.ctx.get('focus')
        base = C.fetch([focus]) if focus else (C.fetch([res.single]) if res.single else [])
        if not base:
            return self.h_list('recommend', res.category, None)
        p = base[0]
        qs = Producto.objects.filter(disponible=True, stock__gt=0).exclude(id=p.id)
        if p.categoria_id:
            same = qs.filter(categoria_id=p.categoria_id)
            qs = same if same.exists() else qs
        prods = list(qs.order_by('-estrellas', 'precio')[:4])
        if not prods:
            return Reply('Por ahora no tengo otras opciones disponibles 😕.',
                         chips=['Ver productos', 'Sucursales'], intent='similar_empty')
        self.remember([x.id for x in prods])
        return Reply(f'Si {p.nombre} no te convence o no hay, mira estas opciones:',
                     chips=[C.short_name(x.nombre) for x in prods[:3]], cards=[C.card(x) for x in prods],
                     intent='similar')

    def h_compare(self, norm, tokens):
        segments = re.split(r'\b(?:y|vs|versus|contra|con|o|e|entre|compara|comparar)\b', norm)
        found = []
        for seg in segments:
            toks = seg.split()
            if not toks:
                continue
            r = C.search(toks)
            if r.single and r.single not in found:
                found.append(r.single)
        if len(found) < 2:
            last = self.ctx.get('last_ids') or []
            if len(last) >= 2:
                found = last[:2]
        prods = C.fetch(found[:2]) if len(found) >= 2 else []
        if len(prods) < 2:
            return Reply('Para comparar necesito dos productos. Dime por ejemplo: «compara el Smartwatch y los '
                         'audífonos».', chips=['Ver productos'], intent='compare_ask')
        a, b = prods
        diff = abs(a.precio - b.precio)
        cheaper = a if a.precio < b.precio else b
        lines = []
        for p in (a, b):
            lines.append(f'• {p.nombre}: {C.money(p.precio)} · {p.estrellas}/5 ⭐ · '
                         f'{"agotado" if p.stock <= 0 else str(p.stock) + " en stock"}')
        t = 'Aquí va la comparación:\n' + '\n'.join(lines)
        if a.precio != b.precio:
            t += f'\n{cheaper.nombre} es {C.money(diff)} más barato.'
        if a.estrellas != b.estrellas:
            best = a if a.estrellas > b.estrellas else b
            t += f' {best.nombre} está mejor calificado.'
        self.remember([a.id, b.id])
        return Reply(t, chips=[f'Agregar {C.short_name(a.nombre, 18)}', f'Agregar {C.short_name(b.nombre, 18)}'],
                     cards=[C.card(a), C.card(b)], intent='compare')

    def h_lowstock_public(self):
        from store.models import Producto
        prods = list(Producto.objects.filter(disponible=True, stock__gt=0, stock__lt=K.UMBRAL_POCAS_PIEZAS)
                     .order_by('stock')[:5])
        if not prods:
            return Reply('Por ahora todos nuestros productos tienen buena existencia 👍.',
                         chips=['Ver productos'], intent='lowstock_public')
        self.remember([p.id for p in prods])
        return Reply('Estos productos se están acabando, ¡aprovecha!', chips=['Ver productos'],
                     cards=[C.card(p) for p in prods], intent='lowstock_public')

    # ══════════════════════════════════════════════════════════════════
    #  Carrito
    # ══════════════════════════════════════════════════════════════════
    def _cart(self, create=False):
        from store.models import Carrito
        if create:
            return Carrito.objects.get_or_create(usuario=self.user)[0]
        return Carrito.objects.filter(usuario=self.user).first()

    def cart_add(self, p, qty):
        if not self.user:
            return self.need_login('agregar productos al carrito')
        from store.models import CarritoItem
        if p.stock <= 0:
            self.remember([p.id], p.id)
            return Reply(f'{p.nombre} está agotado por ahora 😕. ¿Te muestro opciones similares?',
                         chips=['Ver similares', 'Ver productos'], cards=[C.card(p)], intent='cart_soldout')
        qty = max(1, min(int(qty or 1), 99))
        carrito = self._cart(create=True)
        item = CarritoItem.objects.filter(carrito=carrito, producto=p).first()
        current = item.cantidad if item else 0
        room = p.stock - current
        if room <= 0:
            self.remember([p.id], p.id)
            return Reply(f'Ya tienes en tu carrito las {current} piezas que hay disponibles de {p.nombre}.',
                         chips=['Mi carrito', 'Finalizar compra', 'Seguir comprando'],
                         cart_count=carrito.total_items(), intent='cart_limit')
        add = min(qty, room)
        if item:
            item.cantidad += add
            item.save()
        else:
            CarritoItem.objects.create(carrito=carrito, producto=p, cantidad=add)
        self.remember([p.id], p.id)
        t = f'Listo ✅ Agregué {add}× {p.nombre} a tu carrito.'
        if add < qty:
            t += f' (Solo había {add} más disponibles.)'
        n, total = carrito.total_items(), carrito.total()
        t += f' Llevas {n} artículo{"s" if n != 1 else ""} · subtotal {C.money(total)}.'
        return Reply(t, chips=['Finalizar compra', 'Seguir comprando', 'Mi carrito', 'Agregar otro'],
                     cart_count=n, intent='cart_add')

    def cart_remove(self, p, qty):
        if not self.user:
            return self.need_login('modificar tu carrito')
        from store.models import CarritoItem
        carrito = self._cart()
        item = CarritoItem.objects.filter(carrito=carrito, producto=p).first() if carrito else None
        if not item:
            return Reply(f'{p.nombre} no está en tu carrito.', chips=['Mi carrito', 'Ver productos'],
                         cart_count=carrito.total_items() if carrito else 0, intent='cart_remove_none')
        if qty and qty < item.cantidad:
            item.cantidad -= qty
            item.save()
            t = f'Listo, quité {qty} de {p.nombre}. Te quedan {item.cantidad}.'
        else:
            item.delete()
            t = f'Listo, quité {p.nombre} de tu carrito 🗑️.'
        n = carrito.total_items()
        return Reply(f'{t} Ahora llevas {n} artículo{"s" if n != 1 else ""}.',
                     chips=['Mi carrito', 'Seguir comprando'], cart_count=n, intent='cart_remove')

    def cart_view(self):
        if not self.user:
            return self.need_login('ver tu carrito')
        carrito = self._cart()
        items = list(carrito.items.select_related('producto')) if carrito else []
        if not items:
            return Reply('Tu carrito está vacío 🛒. ¿Quieres ver productos?',
                         chips=['Ver productos', 'Recomiéndame algo', 'Más baratos'], cart_count=0,
                         intent='cart_empty')
        lines = '\n'.join(f'• {i.cantidad}× {i.producto.nombre} — {C.money(i.subtotal())}' for i in items)
        sub = carrito.total()
        t = (f'Esto llevas en tu carrito:\n{lines}\nSubtotal: {C.money(sub)} · Envío: {C.money(K.COSTO_ENVIO)} · '
             f'**Total: {C.money(sub + K.COSTO_ENVIO)}**')
        self.remember([i.producto_id for i in items])
        return Reply(t, chips=['Finalizar compra', 'Seguir comprando', 'Vaciar carrito'],
                     links=[self.link('Ir a pagar', 'envio')], cart_count=carrito.total_items(), intent='cart_view')

    def h_cart_clear(self):
        if not self.user:
            return self.need_login('vaciar tu carrito')
        carrito = self._cart()
        if not carrito or not carrito.items.exists():
            return Reply('Tu carrito ya está vacío 🙂.', chips=['Ver productos'], cart_count=0, intent='cart_empty')
        self.ctx['pending'] = {'type': 'confirm_clear'}
        return Reply(f'¿Seguro que quieres vaciar tu carrito ({carrito.total_items()} pieza(s))? Responde «sí» o «no».',
                     chips=['Sí', 'No'], intent='cart_clear_ask')

    def do_clear(self):
        carrito = self._cart()
        if carrito:
            carrito.items.all().delete()
        return Reply('Listo, vacié tu carrito 🧹. ¿Empezamos de nuevo?',
                     chips=['Ver productos', 'Recomiéndame algo'], cart_count=0, intent='cart_cleared')

    def h_checkout(self):
        steps = ('Comprar es muy fácil:\n1) Agrega productos a tu carrito.\n2) Ve a «Ir a pagar» y llena tus datos '
                 f'de envío.\n3) Elige el método de pago ({", ".join(K.METODOS_PAGO)}).\n4) Confirma: se genera '
                 'tu orden y tu factura. El envío cuesta '
                 f'{C.money(K.COSTO_ENVIO)}.')
        if not self.user:
            return Reply(steps + '\nPrimero necesitas iniciar sesión.', chips=['Iniciar sesión', 'Crear cuenta', 'Ver productos'],
                         links=[self.link('Iniciar sesión', 'login'), self.link('Crear cuenta', 'registro')],
                         intent='checkout')
        carrito = self._cart()
        if carrito and carrito.items.exists():
            n, sub = carrito.total_items(), carrito.total()
            return Reply(f'Tienes {n} artículo{"s" if n != 1 else ""} en tu carrito (subtotal {C.money(sub)}). '
                         f'Para pagar, entra a la pantalla de envío y confirma tu pedido 👇',
                         chips=['Mi carrito', 'Métodos de pago', 'Costo de envío'],
                         links=[self.link('Ir a pagar', 'envio')], cart_count=n, intent='checkout')
        return Reply(steps + '\nTu carrito está vacío; empieza agregando algo 🛒.',
                     chips=['Ver productos', 'Recomiéndame algo'], intent='checkout')

    # ══════════════════════════════════════════════════════════════════
    #  Información de tienda / cuenta / pedidos
    # ══════════════════════════════════════════════════════════════════
    def policy(self, intent, norm, tokens):
        return getattr(self, f'p_{intent}')(norm, tokens)

    def p_locations(self, norm, tokens):
        suc = K.buscar_sucursal(tokens)
        lst = [suc] if suc else K.SUCURSALES
        t = 'Nuestras sucursales:\n' if not suc else ''
        t += '\n'.join(f"📍 {s['nombre']}: {s['direccion']}. Tel. {s['tel']}" for s in lst)
        return Reply(t, chips=['Horarios', 'Hablar con una persona', 'Ver productos'],
                     links=[{'label': f"Mapa {s['key'].capitalize()}", 'url': K.mapa_url(s)} for s in lst],
                     intent='locations')

    def p_hours(self, norm, tokens):
        suc = K.buscar_sucursal(tokens)
        lst = [suc] if suc else K.SUCURSALES
        if re.search(r'\b(ahora|ahorita|ya|hoy|abierto|abiertos|cerrado|cerrados)\b', norm):
            lines = []
            for s in lst:
                _, txt = K.estado_apertura(s, self.now)
                lines.append(f"• {s['nombre']}: {txt}")
            t = f'Hoy es {K.DIAS[self.now.weekday()]}, {self.now.strftime("%H:%M")} (hora CDMX):\n' + '\n'.join(lines)
        else:
            t = 'Horarios de atención:\n' + '\n'.join(f"🕒 {s['nombre']}: {s['horario']}" for s in lst)
        return Reply(t, chips=['Sucursales', 'Hablar con una persona', 'Ver productos'], intent='hours')

    def p_shipping_cost(self, norm, tokens):
        return Reply(f'El envío tiene un costo fijo de {C.money(K.COSTO_ENVIO)} por pedido 🚚. '
                     'Se suma al subtotal al momento de pagar.',
                     chips=['¿Cuánto tarda mi pedido?', 'Métodos de pago', 'Ver productos'], intent='shipping_cost')

    def p_delivery_time(self, norm, tokens):
        return Reply('Todavía no tengo registrado un tiempo de entrega exacto, así que prefiero no prometerte '
                     'fechas 🙏. Lo que sí sé: al confirmar tu compra el pedido queda *Pendiente*, el equipo lo '
                     'aprueba, luego pasa a *Enviado* y finalmente a *Entregado*; puedes seguirlo en «Mis órdenes». '
                     f'El envío cuesta {C.money(K.COSTO_ENVIO)}. Para saber si llegan a tu zona, consúltalo en una sucursal.',
                     chips=['Mis órdenes', 'Hablar con una persona', 'Costo de envío'], intent='delivery_time')

    def p_payment(self, norm, tokens):
        t = f'Puedes pagar con: {", ".join(K.METODOS_PAGO)}. Eliges el método en la pantalla de pago.'
        if re.search(r'\b(paypal|oxxo|msi|meses|mercado|spei|bitcoin|cripto)\b', norm):
            t += ' Otras opciones (PayPal, OXXO, meses sin intereses) no aparecen disponibles por ahora.'
        return Reply(t + ' Recuerda: nunca compartas datos de tu tarjeta por este chat.',
                     chips=['¿Cómo compro?', 'Costo de envío', 'Ver productos'], intent='payment')

    def p_security(self, norm, tokens):
        return Reply('Te cuento lo que sé: en el checkout los campos de tarjeta solo se usan en la pantalla y no se '
                     'guardan en la base de datos de la tienda; lo único que se registra es el método de pago '
                     'elegido. Y por favor nunca compartas tarjeta, CVV o contraseñas por este chat 🔒.',
                     chips=['Métodos de pago', '¿Cómo compro?'], intent='security')

    def p_invoice(self, norm, tokens):
        if not self.user and self.is_admin:
            from store.models import Factura
            fs = list(Factura.objects.select_related('orden', 'orden__usuario').order_by('-fecha_emision')[:5])
            lines = '\n'.join(f"• {f.numero} · Orden #{f.orden_id} · {f.orden.usuario.username} · {C.money(f.total)}"
                              for f in fs) or 'Aún no hay facturas.'
            return Reply(f'Últimas facturas de la tienda:\n{lines}', chips=['Resumen de ventas', 'Pedidos pendientes'],
                         links=[self.link('Ver facturas', 'mis_facturas')], intent='invoice')
        if not self.user:
            return self.need_login('ver tus facturas')
        from store.models import Factura
        fs = list(Factura.objects.filter(orden__usuario=self.user).select_related('orden').order_by('-fecha_emision')[:5])
        note = ('Se genera un comprobante automático por cada pedido. No tengo registro de datos fiscales (RFC) en la '
                'tienda en línea; si necesitas factura fiscal, consúltalo en una sucursal.')
        if not fs:
            return Reply('Aún no tienes facturas, se generan al confirmar un pedido. ' + note,
                         chips=['Ver productos', 'Sucursales'], intent='invoice')
        lines = '\n'.join(f"• {f.numero} · Orden #{f.orden_id} · {C.money(f.total)} · "
                          f"{timezone.localtime(f.fecha_emision).strftime('%d/%m/%Y')}" for f in fs)
        return Reply(f'Tus facturas más recientes:\n{lines}\n{note}', chips=['Mis órdenes', 'Sucursales'],
                     links=[self.link('Ver mis facturas', 'mis_facturas')], intent='invoice')

    def p_order_status(self, norm, tokens):
        if not self.user and self.is_admin:
            return self.admin('admin_pending')
        if not self.user:
            return self.need_login('consultar tus pedidos')
        from store.models import Orden
        m = re.search(r'(?:ordenes|orden|pedidos|pedido|numero|#)\s*#?\s*(\d{1,9})\b', norm)
        if m:
            o = Orden.objects.filter(usuario=self.user, id=int(m.group(1))).prefetch_related('items__producto').first()
            if not o:
                return Reply(f'No encuentro la orden #{m.group(1)} en tu cuenta 🤔. Revisa el número o mira tu lista.',
                             chips=['Mis órdenes'], links=[self.link('Mis órdenes', 'mis_ordenes')],
                             intent='order_missing')
            label, expl = K.ESTADOS_ORDEN.get(o.estado, (o.estado, ''))
            lines = '\n'.join(f'• {i.cantidad}× {i.producto.nombre} — {C.money(i.subtotal())}' for i in o.items.all())
            t = (f'Orden #{o.id} · {label} · {timezone.localtime(o.fecha).strftime("%d/%m/%Y")}\n{lines}\n'
                 f'Envío {C.money(o.costo_envio)} · **Total {C.money(o.total)}**\n{expl}')
            return Reply(t, chips=['Mis órdenes', 'Mis facturas', 'Ver productos'],
                         links=[self.link('Ver mis órdenes', 'mis_ordenes')], intent='order_detail')
        ords = list(Orden.objects.filter(usuario=self.user).order_by('-fecha')[:5])
        if not ords:
            return Reply('Todavía no tienes pedidos. Cuando compres, aquí podré decirte cómo van 📦.',
                         chips=['Ver productos', 'Recomiéndame algo'], intent='orders_empty')
        lines = '\n'.join(f"• #{o.id} · {K.ESTADOS_ORDEN.get(o.estado, (o.estado,))[0]} · {C.money(o.total)} · "
                          f"{timezone.localtime(o.fecha).strftime('%d/%m/%Y')}" for o in ords)
        last = ords[0]
        expl = K.ESTADOS_ORDEN.get(last.estado, ('', ''))[1]
        return Reply(f'Tus pedidos más recientes:\n{lines}\nSobre el #{last.id}: {expl} '
                     '(Dime «orden #número» para ver el detalle).',
                     chips=['Mis facturas', 'Ver productos'], links=[self.link('Ver mis órdenes', 'mis_ordenes')],
                     intent='orders')

    def p_cancel_order(self, norm, tokens):
        extra = ''
        if self.user:
            from store.models import Orden
            pend = list(Orden.objects.filter(usuario=self.user, estado='pendiente').values_list('id', flat=True)[:3])
            if pend:
                extra = f' Veo que tienes pendiente(s): {", ".join("#" + str(i) for i in pend)}.'
        c = K.SUCURSALES[0]
        return Reply('En la tienda en línea no hay un botón para que canceles tú mismo un pedido. Lo mejor es '
                     f'comunicarte cuanto antes con una sucursal indicando tu número de orden (ej. {c["nombre"]}: '
                     f'{c["tel"]}).{extra}',
                     chips=['Mis órdenes', 'Sucursales', 'Hablar con una persona'], intent='cancel_order')

    def p_returns(self, norm, tokens):
        c = K.SUCURSALES[0]
        return Reply('Lamento que hayas tenido un problema 😔. Aún no tengo registrada en el sistema una política de '
                     'devoluciones o garantías, así que prefiero no inventarla. Lo mejor es hablar directo con una '
                     f'sucursal con tu número de orden (ej. {c["nombre"]}: {c["tel"]}) y ellos te darán solución.',
                     chips=['Sucursales', 'Mis órdenes', 'Hablar con una persona'], intent='returns')

    def p_contact(self, norm, tokens):
        t = ('Por este chat no puedo pasarte con una persona, pero puedes comunicarte directamente:\n' +
             '\n'.join(f"📞 {s['nombre']}: {s['tel']} ({s['horario']})" for s in K.SUCURSALES))
        return Reply(t, chips=['Sucursales', 'Horarios', 'Ver productos'], intent='contact')

    def p_complaint(self, norm, tokens):
        return Reply('Lamento mucho la mala experiencia 🙏, tu molestia es válida. Cuéntame qué pasó y veo si puedo '
                     'ayudarte (pedido, producto, envío…). Si prefieres atención de una persona, aquí tienes los '
                     f'teléfonos: {" · ".join(s["nombre"].replace("Mega Store ", "") + " " + s["tel"] for s in K.SUCURSALES)}.',
                     chips=['Mis órdenes', 'Hablar con una persona', 'Sucursales'], intent='complaint')

    def p_session_help(self, norm, tokens):
        if not hasattr(settings, 'SESSION_IDLE_TIMEOUT'):      # proyecto sin el módulo de seguridad
            return Reply('Tu sesión se cierra cuando tú lo decides o cuando vence según la configuración de la tienda. Si se cerró, solo inicia sesión otra vez.',
                         chips=['Iniciar sesión', 'Ayuda'], intent='session_help')
        idle, aviso, absoluto = getattr(settings, 'SESSION_IDLE_TIMEOUT', 900), getattr(settings, 'SESSION_IDLE_WARNING', 60), getattr(settings, 'SESSION_ABSOLUTE_TIMEOUT', 28800)
        return Reply(f'Por seguridad, tu sesión se cierra sola tras {idle // 60} minutos sin actividad; te avisamos {aviso} segundos antes y puedes '
                     f'pulsar «Seguir conectado». Además, una sesión dura como máximo {absoluto // 3600} horas. Si se cerró, solo inicia sesión otra vez '
                     '(te pediremos el código que enviamos a tu correo).', chips=['Iniciar sesión', 'Ayuda'], intent='session_help')

    def p_lockout_help(self, norm, tokens):
        if not hasattr(settings, 'SESSION_IDLE_TIMEOUT'):
            return Reply('Si no puedes entrar, revisa tu usuario y contraseña, o recupera tu contraseña. Si sigue el problema, comunícate con una sucursal.',
                         chips=['Olvidé mi contraseña', 'Sucursales', 'Ayuda'], intent='lockout_help')
        return Reply('Si fallas la contraseña 5 veces seguidas, bloqueamos el acceso a esa cuenta por 15 minutos para protegerla de intrusos; se '
                     'desbloquea sola al pasar ese tiempo. Si necesitas entrar antes, comunícate con una sucursal para que un administrador la desbloquee. '
                     'Mientras tanto no sigas intentando: cada intento durante el bloqueo se registra.',
                     chips=['Sucursales', 'Olvidé mi contraseña', 'Ayuda'], intent='lockout_help')

    def p_codigo_help(self, norm, tokens):
        if not getattr(settings, 'EMAIL_2FA_ENABLED', False):
            return Reply('Por ahora esta tienda no usa códigos de verificación para iniciar sesión.', chips=['Iniciar sesión', 'Ayuda'], intent='codigo_help')
        return Reply('Para proteger tu cuenta usamos verificación en 2 pasos: al iniciar sesión te enviamos un código de 6 dígitos por correo '
                     'electrónico a la dirección que registraste. Vence en 5 minutos y sirve una sola vez; tienes 5 intentos por código y puedes pedir otro '
                     'tras 30 segundos en la misma pantalla. Si no te llega, revisa la carpeta de spam o correo no deseado y que la dirección sea correcta. '
                     'Por seguridad aún no se puede cambiar un correo ya confirmado desde la tienda: para eso comunícate con una sucursal. '
                     'Y recuerda: nunca compartas tu código.',
                     chips=['Iniciar sesión', 'Sucursales', 'Ayuda'], intent='codigo_help')

    def p_register(self, norm, tokens):
        if self.user:
            return Reply('¡Ya tienes sesión iniciada! 🎉 ¿Qué te gustaría ver?', chips=self.home_chips(), intent='register')
        return Reply('Crear tu cuenta es rápido' + (': te pedimos tus datos y tu correo, y confirmamos tu correo con un código de verificación.' if getattr(settings, 'EMAIL_2FA_ENABLED', False) else '.') + ' Con ella puedes armar tu carrito, comprar y ver tus pedidos y facturas.',
                     chips=['Iniciar sesión', 'Ver productos'],
                     links=[self.link('Crear cuenta', 'registro')], intent='register')

    def p_login(self, norm, tokens):
        if self.user:
            return Reply('Ya tienes la sesión iniciada ✅. ¿En qué te ayudo?', chips=self.home_chips(), intent='login')
        return Reply('Para entrar usa tu usuario y contraseña. Si no recuerdas tu contraseña, también puedes recuperarla.',
                     chips=['Olvidé mi contraseña', 'Crear cuenta'],
                     links=[self.link('Iniciar sesión', 'login'), self.link('Recuperar contraseña', 'password_reset')],
                     intent='login')

    def p_password(self, norm, tokens):
        return Reply('Para recuperar tu contraseña ingresa tu correo en la página de recuperación y te enviaremos un '
                     'enlace para crear una nueva 🔑.', chips=['Iniciar sesión', 'Crear cuenta'],
                     links=[self.link('Recuperar contraseña', 'password_reset')], intent='password')

    def p_logout(self, norm, tokens):
        if not self.user:
            return Reply('No tienes sesión iniciada 🙂.', chips=['Iniciar sesión'], intent='logout')
        return Reply('Para cerrar tu sesión usa este botón 👇 (aquí seguiré cuando regreses).',
                     links=[self.link('Cerrar sesión', 'logout')], chips=['Ver productos'], intent='logout')

    def p_profile(self, norm, tokens):
        if not self.user:
            return self.need_login('ver tu perfil')
        lk = self.link('Mi perfil', 'perfil')
        if lk:
            return Reply('Tus datos de cuenta están en tu perfil 👇', chips=['Mis órdenes', 'Ver productos'],
                         links=[lk], intent='profile')
        return Reply('No encuentro una página de perfil para editar tus datos 😕. Escríbenos o llama a una '
                     'sucursal y te ayudan.', chips=['Sucursales', 'Hablar con una persona'], intent='profile')

    # ══════════════════════════════════════════════════════════════════
    #  Administración
    # ══════════════════════════════════════════════════════════════════
    def admin(self, intent):
        from accounts.models import Usuario
        from store.models import Orden, Producto
        if intent == 'admin_sales':
            vend = Orden.objects.filter(estado__in=['aprobado', 'enviado', 'entregado']).aggregate(t=Sum('total'))['t'] or 0
            n = Orden.objects.filter(estado__in=['aprobado', 'enviado', 'entregado']).count()
            pend = Orden.objects.filter(estado='pendiente').count()
            return Reply(f'Ventas (órdenes aprobadas, enviadas o entregadas): **{C.money(vend)}** en {n} orden(es). '
                         f'Hay {pend} pendiente(s) por aprobar.', chips=['Pedidos pendientes', 'Stock bajo', 'Resumen general'],
                         links=[self.link('Dashboard', 'admin_dashboard')], intent=intent)
        if intent == 'admin_pending':
            qs = Orden.objects.filter(estado='pendiente').select_related('usuario').order_by('-fecha')
            n = qs.count()
            if not n:
                return Reply('No hay pedidos pendientes 🎉.', chips=['Resumen de ventas', 'Stock bajo'], intent=intent)
            lines = '\n'.join(f'• #{o.id} · {o.usuario.username} · {C.money(o.total)}' for o in qs[:6])
            return Reply(f'Hay {n} pedido(s) pendiente(s) de aprobar:\n{lines}', chips=['Resumen de ventas', 'Stock bajo'],
                         links=[self.link('Gestionar pedidos', 'admin_pedidos')], intent=intent)
        if intent == 'admin_lowstock':
            prods = list(Producto.objects.filter(stock__lt=K.UMBRAL_POCAS_PIEZAS).order_by('stock')[:8])
            if not prods:
                return Reply('Todos los productos tienen buen inventario 👍.', chips=['Resumen de ventas'], intent=intent)
            lines = '\n'.join(f'• {p.nombre}: {p.stock} pza(s)' + ('' if p.disponible else ' (no disponible)') for p in prods)
            return Reply(f'Productos con poco stock (menos de {K.UMBRAL_POCAS_PIEZAS}):\n{lines}',
                         chips=['Pedidos pendientes', 'Resumen de ventas'],
                         links=[self.link('Gestionar productos', 'admin_productos')], intent=intent)
        if intent == 'admin_customers':
            n = Usuario.objects.filter(rol='cliente').count()
            return Reply(f'Hay {n} cliente(s) registrado(s).', chips=['Resumen de ventas', 'Pedidos pendientes'],
                         links=[self.link('Usuarios', 'gestion_usuarios')], intent=intent)
        # admin_summary
        vend = Orden.objects.filter(estado__in=['aprobado', 'enviado', 'entregado']).aggregate(t=Sum('total'))['t'] or 0
        return Reply('Resumen: ' + f'{Producto.objects.filter(disponible=True).count()} productos activos · '
                     f'{Orden.objects.count()} órdenes ({Orden.objects.filter(estado="pendiente").count()} pendientes) · '
                     f'{Usuario.objects.filter(rol="cliente").count()} clientes · ventas {C.money(vend)}.',
                     chips=['Pedidos pendientes', 'Stock bajo'], links=[self.link('Dashboard', 'admin_dashboard')],
                     intent=intent)

    # ══════════════════════════════════════════════════════════════════
    #  Social
    # ══════════════════════════════════════════════════════════════════
    def social(self, intent, text, norm, tokens):
        name = self.display_name()
        if intent == 'greeting':
            again = any(h['r'] == 'u' for h in self.state['history'][-6:])
            if again:
                return Reply('¡Hola de nuevo! 😊 ¿En qué te ayudo?', chips=self.home_chips(), intent=intent)
            who = f', {name}' if name else ''
            return Reply(f'¡{self.time_greeting()}{who}! 👋 Soy {K.NOMBRE_BOT}, el asistente de {K.NOMBRE_TIENDA}. '
                         '¿Qué estás buscando hoy?', chips=self.home_chips(), intent=intent)
        if intent == 'farewell':
            return Reply('¡Hasta pronto! Gracias por visitar Mega Store 💖. Aquí estaré cuando me necesites.',
                         chips=['Ver productos'], intent=intent)
        if intent == 'thanks':
            return Reply('¡De nada! 😊 ¿Te ayudo con algo más?', chips=self.home_chips(), intent=intent)
        if intent == 'help':
            base = ['🔎 Buscar productos y ver precios, existencias y calificaciones',
                    '💡 Recomendarte lo mejor calificado, lo más barato o algo dentro de tu presupuesto',
                    '🛒 Agregar o quitar cosas de tu carrito y guiarte para pagar',
                    '📦 Ver el estado de tus órdenes y tus facturas',
                    '🚚 Costo de envío, métodos de pago, sucursales y horarios']
            if self.is_admin:
                base.append('📊 (Admin) ventas, pedidos pendientes y stock bajo')
            return Reply('Esto es lo que puedo hacer por ti:\n' + '\n'.join(base) +
                         '\nPrueba, por ejemplo: «audífonos Sony», «algo de menos de 1000» o «agrega el smartwatch».',
                         chips=self.home_chips(), intent=intent)
        if intent == 'identity':
            return Reply(f'Soy {K.NOMBRE_BOT}, el asistente virtual de {K.NOMBRE_TIENDA}: un programa, no una persona. '
                         'Consulto el catálogo y tu cuenta en tiempo real para ayudarte. Si necesitas a alguien de '
                         'carne y hueso, te doy los teléfonos de las sucursales.',
                         chips=['Hablar con una persona', 'Ayuda'], intent=intent)
        if intent == 'time':
            n = self.now
            return Reply(f'Hoy es {K.DIAS[n.weekday()]} {n.strftime("%d/%m/%Y")} y son las {n.strftime("%H:%M")} '
                         '(hora CDMX) 🕒.', chips=['Horarios', 'Ver productos'], intent=intent)
        if intent == 'joke':
            jokes = ['¿Por qué el carrito de compras fue al psicólogo? Porque se sentía muy vacío 🛒',
                     '¿Qué le dijo un producto a otro en la caja? «Nos vemos en el siguiente pedido» 😄',
                     'Mi mejor chiste es el precio de nuestras ofertas… bueno, esa es otra historia 😅']
            return Reply(random.choice(jokes) + '\n¿Te ayudo a encontrar algo?', chips=self.home_chips(), intent=intent)
        if intent == 'compliment':
            return Reply('¡Gracias, qué amable! 😊 Me da gusto ayudarte. ¿Qué más necesitas?',
                         chips=self.home_chips(), intent=intent)
        if intent == 'insult':
            return Reply('Entiendo que estés frustrado y lo siento 🙏. Quiero ayudarte: dime qué pasó o qué necesitas '
                         'y lo resolvemos paso a paso; o si prefieres, llama a una sucursal.',
                         chips=['Hablar con una persona', 'Ayuda'], intent=intent)
        if intent in ('smalltalk', 'offtopic'):
            ai = self.try_llm(text)
            if ai:
                return Reply(ai, chips=self.home_chips(), intent='llm')
            if intent == 'smalltalk':
                return Reply('¡Muy bien, gracias por preguntar! 😄 Listo para ayudarte con lo que necesites de la tienda.',
                             chips=self.home_chips(), intent=intent)
            return Reply('Eso se me sale de la tienda 😅. Yo me especializo en productos, tu carrito, envíos, '
                         'pedidos y sucursales. ¿Te ayudo con algo de eso?', chips=self.home_chips(), intent=intent)
        return self.h_fallback(text, norm, tokens, None)

    def h_crisis(self):
        return Reply('Lamento mucho que estés pasando por algo tan difícil 💛. No estás solo/a. Si estás en peligro o '
                     'piensas hacerte daño, por favor llama ahora al 911. En México también puedes comunicarte a la '
                     'Línea de la Vida: 800 911 2000. Hablar con alguien de confianza también puede ayudar. '
                     'Aquí sigo si quieres platicar o necesitas algo de la tienda.',
                     chips=['Ayuda'], intent='crisis')

    # ══════════════════════════════════════════════════════════════════
    #  IA opcional y fallback
    # ══════════════════════════════════════════════════════════════════
    def try_llm(self, text):
        if not llm.available():
            return None
        try:
            from store.models import Producto
            lines = [f'{p.nombre} — {C.money(p.precio)} — {p.stock} pzas'
                     for p in Producto.objects.filter(disponible=True).order_by('nombre')[:40]]
            return llm.ask(self.state['history'], text, self.display_name(), lines)
        except Exception:  # noqa: BLE001
            logger.exception('chatbot: IA falló, uso respuesta local')
            return None

    def h_fallback(self, text, norm, tokens, res):
        ctx = self.ctx
        ai = self.try_llm(text)
        if ai:
            ctx['fails'] = 0
            return Reply(ai, chips=self.home_chips(), intent='llm')
        ctx['fails'] += 1
        if ctx['fails'] >= 2:
            c = K.SUCURSALES[0]
            return Reply('Creo que no logro entenderte bien 😅, perdona. Si prefieres atención de una persona, llama a '
                         f'{c["nombre"]}: {c["tel"]}. Mientras, puedo ayudarte con esto:',
                         chips=self.home_chips(), intent='fallback')
        hints = ['Prueba con algo como «audífonos», «¿cuánto cuesta el iPhone?» o «algo de menos de 1000».',
                 'No estoy seguro de haber entendido 🤔. Puedo buscar productos, ver tu carrito o decirte el estado de tu pedido.']
        return Reply(random.choice(hints), chips=self.home_chips(), intent='fallback')

    # ══════════════════════════════════════════════════════════════════
    #  Acciones de botones de las tarjetas
    # ══════════════════════════════════════════════════════════════════
    def do_action(self, action):
        typ = action.get('type')
        try:
            pid = int(action.get('product_id'))
        except (TypeError, ValueError):
            return Reply('No pude identificar ese producto 😕.', chips=self.home_chips(), intent='bad_action')
        if typ not in ('add', 'info', 'remove'):
            return Reply('No reconozco esa acción 😕.', chips=self.home_chips(), intent='bad_action')
        return self.apply_action(typ, pid, 1 if typ == 'add' else None)
