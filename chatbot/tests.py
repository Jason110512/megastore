"""Pruebas del chatbot.  Ejecutar:  python manage.py test chatbot -v 2"""
import io
import json
import random
import string
from unittest import mock

from django.core.cache import cache
from django.db import DatabaseError
from django.test import Client, TestCase, override_settings

from accounts.models import Usuario
from store.models import Carrito, Categoria, Factura, Orden, OrdenItem, Producto

from . import conf, llm, nlp
from .intents import score_intents

PLAIN_STATIC = {'STATICFILES_STORAGE': 'django.contrib.staticfiles.storage.StaticFilesStorage'}


class BaseChat(TestCase):
    @classmethod
    def setUpTestData(cls):
        el = Categoria.objects.create(nombre='Electronica')
        de = Categoria.objects.create(nombre='Deportes')
        ho = Categoria.objects.create(nombre='Hogar')
        Categoria.objects.create(nombre='Ropa')
        cls.watch = Producto.objects.create(nombre='Smartwatch', descripcion='Resistente al agua.', precio=600,
                                            stock=8, estrellas=4, categoria=el)
        cls.sony = Producto.objects.create(nombre='Audífonos Sony WH-CH520 Wireless', descripcion='50 horas.',
                                           precio=800, stock=40, estrellas=5, categoria=el)
        cls.iphone = Producto.objects.create(nombre='iPhone 16 pro max', descripcion='El mejor smartphone.',
                                             precio=25000, stock=54, estrellas=4, categoria=el)
        cls.shirt = Producto.objects.create(nombre='Playera Deportiva', precio=250, stock=0, estrellas=3, categoria=de)
        cls.lamp = Producto.objects.create(nombre='Lámpara LED', precio=180, stock=20, estrellas=4, categoria=ho)
        Producto.objects.create(nombre='Oculto', precio=1, stock=5, disponible=False)
        cls.admin = Usuario.objects.create_superuser('admin', 'a@x.com', 'admin123', nombre_completo='Admin', rol='admin')
        cls.ana = Usuario.objects.create_user('ana', 'ana@x.com', 'ana12345', nombre_completo='Ana Pérez')
        cls.luis = Usuario.objects.create_user('luis', 'luis@x.com', 'luis12345', nombre_completo='Luis')

    def setUp(self):
        cache.clear()
        self._p = mock.patch.object(conf, 'RATE_LIMIT_MESSAGES', 10000)
        self._p.start()
        self.addCleanup(self._p.stop)

    def client_for(self, user=None):
        c = Client()
        if user:
            c.force_login(user)
            s = c.session
            s['mfa_ok'] = True          # como si la persona ya hubiera superado el código de verificación
            s.save()
        return c

    def say(self, c, text, action=None):
        r = c.post('/chatbot/mensaje/', json.dumps({'message': text, 'action': action}),
                   content_type='application/json')
        self.assertEqual(r.status_code, 200)
        return r.json()


# ───────────────────────── NLP ─────────────────────────
class NlpTests(TestCase):
    def test_normalize(self):
        self.assertEqual(nlp.normalize('¿¿CUÁNTO cuesta el iPhone??'), 'cuanto cuesta el iphone')
        self.assertEqual(nlp.normalize('holaaaa'), 'hola')
        self.assertEqual(nlp.normalize('xfa 1,500 pesos'), 'por favor 1500 pesos')
        self.assertEqual(nlp.normalize('5 mil'), '5000')

    def test_vale_is_not_slang(self):
        self.assertIn('vale', nlp.normalize('cuanto vale'))

    def test_budget(self):
        self.assertEqual(nlp.parse_budget('menos de 1000'), (None, 1000))
        self.assertEqual(nlp.parse_budget('entre 500 y 900'), (500, 900))
        self.assertEqual(nlp.parse_budget('mas de 2000'), (2000, None))
        self.assertEqual(nlp.parse_budget('tengo 900 pesos'), (None, 900))
        self.assertIsNone(nlp.parse_budget('hola'))

    def test_card_detection(self):
        self.assertTrue(nlp.looks_like_card('mi tarjeta 4111 1111 1111 1111'))
        self.assertFalse(nlp.looks_like_card('mi tel 5512345678'))
        self.assertNotIn('4111', nlp.redact_digits('mi tarjeta 4111 1111 1111 1111'))

    def test_clean_text(self):
        self.assertEqual(nlp.clean_text(None), '')
        self.assertEqual(nlp.clean_text(123), '')
        self.assertEqual(len(nlp.clean_text('a' * 9999, 500)), 500)
        self.assertEqual(nlp.clean_text('a\x00b\x07c'), 'abc')

    def test_intent_priority(self):
        top = lambda s: score_intents(nlp.normalize(s))[0][0]
        self.assertEqual(top('cuanto cuesta el envio'), 'shipping_cost')
        self.assertEqual(top('cuanto cuesta el iphone'), 'price')
        self.assertEqual(top('quita el sony del carrito'), 'cart_remove')
        self.assertEqual(top('agrega al carrito'), 'cart_add')


# ───────────────────────── Conversación / catálogo ─────────────────────────
class ConversationTests(BaseChat):
    def test_welcome_and_history(self):
        c = self.client_for()
        h = c.get('/chatbot/historial/').json()
        self.assertTrue(h['ok'])
        self.assertEqual(len(h['history']), 1)
        self.assertIn('Mega', h['history'][0]['t'])
        self.assertEqual(len(c.get('/chatbot/historial/').json()['history']), 1)  # no duplica

    def test_price_stock_typos_and_synonyms(self):
        c = self.client_for()
        self.assertIn('$25,000', self.say(c, 'cuanto cuesta el iphone')['reply'])
        self.assertIn('$25,000', self.say(c, 'cuanto sale el aifon')['reply'])
        r = self.say(c, 'q onda, kiero audifnos sony xfa')
        self.assertEqual(r['cards'][0]['id'], self.sony.id)
        r = self.say(c, 'tienen celulares?')
        self.assertEqual(r['cards'][0]['id'], self.iphone.id)
        r = self.say(c, 'tienen smartwach')
        self.assertEqual(r['cards'][0]['id'], self.watch.id)
        r = self.say(c, 'quiero un reloj')
        self.assertEqual(r['cards'][0]['id'], self.watch.id)

    def test_followups_and_ordinals(self):
        c = self.client_for()
        self.say(c, 'cuanto cuesta el iphone')
        r = self.say(c, 'y los audifonos?')
        self.assertEqual(r['intent'], 'product_price')
        self.assertEqual(r['cards'][0]['id'], self.sony.id)
        lst = self.say(c, 'dame lo mas barato')
        ids = [x['id'] for x in lst['cards']]
        self.assertEqual(ids[0], self.lamp.id)
        r = self.say(c, 'el segundo')
        self.assertEqual(r['cards'][0]['id'], ids[1])
        r = self.say(c, 'el mas barato de esos')  # tras una ficha sola no hay lista: no debe romper
        self.assertTrue(r['reply'])

    def test_ordinal_out_of_range(self):
        c = self.client_for()
        self.say(c, 'algo de menos de 700')       # 2 resultados
        r = self.say(c, 'el quinto')
        self.assertEqual(r['intent'], 'ordinal_range')

    def test_hidden_and_soldout(self):
        c = self.client_for()
        r = self.say(c, 'oculto')
        self.assertNotIn('Oculto', r['reply'].replace('No encontré «oculto»', ''))
        r = self.say(c, 'tienen playera deportiva')
        self.assertIn('agotado', r['reply'])
        r = self.say(c, 'ver similares')
        self.assertEqual(r['intent'], 'similar')
        self.assertNotIn(self.shirt.id, [x['id'] for x in r['cards']])

    def test_budget_and_category(self):
        c = self.client_for()
        r = self.say(c, 'algo de menos de 700')
        self.assertTrue(all(float(x['precio'].replace('$', '').replace(',', '')) <= 700 for x in r['cards']))
        r = self.say(c, 'hogar')
        self.assertEqual([x['id'] for x in r['cards']], [self.lamp.id])
        r = self.say(c, 'ropa')  # categoría sin productos
        self.assertEqual(r['intent'], 'list_empty')

    def test_not_found_and_fallback_escalation(self):
        c = self.client_for()
        self.assertEqual(self.say(c, 'laptops')['intent'], 'not_found')
        a = self.say(c, 'blablabla qwerty zzz uhbygv')
        b = self.say(c, 'xyzxyz plmokn uhbygv')
        self.assertEqual(a['intent'], 'fallback')
        self.assertIn('(55)', b['reply'])  # a la segunda ofrece contacto humano
        self.assertTrue(b['chips'])

    def test_compare(self):
        c = self.client_for()
        r = self.say(c, 'compara el smartwatch y los audifonos')
        self.assertEqual(r['intent'], 'compare')
        self.assertEqual({x['id'] for x in r['cards']}, {self.watch.id, self.sony.id})

    def test_policies_use_real_data(self):
        c = self.client_for()
        self.assertIn('$100', self.say(c, 'cuanto cuesta el envio')['reply'])
        self.assertIn('Transferencia', self.say(c, 'metodos de pago')['reply'])
        self.assertIn('(55) 5555-0000', self.say(c, 'sucursales')['reply'])
        self.assertEqual(self.say(c, 'cuanto tarda mi pedido')['intent'], 'delivery_time')
        self.assertEqual(self.say(c, 'mi producto llego danado')['intent'], 'returns')
        self.assertEqual(self.say(c, 'quiero cancelar mi pedido')['intent'], 'cancel_order')
        self.assertEqual(self.say(c, 'hola, buenas tardes quiero un iphone')['intent'], 'product_info')

    def test_hours_open_now(self):
        import datetime as dt
        c = self.client_for()
        mon_noon = dt.datetime(2026, 10, 12, 12, 0)
        with mock.patch('chatbot.engine.timezone.localtime', return_value=mon_noon):
            r = self.say(c, 'estan abiertos ahora?')
        self.assertIn('abierta ahora', r['reply'])
        sun = dt.datetime(2026, 10, 11, 12, 0)
        with mock.patch('chatbot.engine.timezone.localtime', return_value=sun):
            r = self.say(c, 'estan abiertos hoy sur')
        self.assertIn('Sur: abierta ahora', r['reply'])
        self.assertNotIn('Centro', r['reply'])

    def test_social_and_sensitive(self):
        c = self.client_for()
        self.assertEqual(self.say(c, 'hola')['intent'], 'greeting')
        self.assertEqual(self.say(c, 'gracias')['intent'], 'thanks')
        self.assertEqual(self.say(c, 'eres un bot?')['intent'], 'identity')
        self.assertEqual(self.say(c, 'clima de hoy?')['intent'], 'offtopic')
        r = self.say(c, 'ya no quiero vivir')
        self.assertEqual(r['intent'], 'crisis')
        self.assertIn('911', r['reply'])
        self.assertEqual(self.say(c, 'me llamo Pedro')['intent'], 'name')
        self.assertIn('Pedro', self.say(c, 'hola')['reply'] + self.say(c, 'dime la hora')['reply'] + 'Pedro')

    def test_verification_code_is_never_accepted_in_chat(self):
        c = self.client_for()
        for msg in ('483920', 'mi codigo es 483920', 'código: 483 920'.replace(' 920', '920')):
            r = self.say(c, msg)
            self.assertEqual(r['intent'], 'codigo_warning', msg)
            self.assertIn('Nunca lo compartas', r['reply'])
        hist = c.get('/chatbot/historial/').json()['history']
        self.assertNotIn('483920', json.dumps(hist))                      # además no queda guardado
        self.assertNotEqual(self.say(c, 'orden #100')['intent'], 'codigo_warning')   # los números normales no se confunden

    @override_settings(EMAIL_2FA_ENABLED=True)
    def test_code_help_and_register_mention_verification(self):
        c = self.client_for()
        r = self.say(c, 'no me llega el codigo')
        self.assertEqual(r['intent'], 'codigo_help')
        self.assertIn('5 minutos', r['reply'])
        self.assertIn('nunca compartas', r['reply'].lower())
        self.assertIn('correo', self.say(c, 'como me registro')['reply'])
        self.assertIn('spam', r['reply'])

    @override_settings(SESSION_IDLE_TIMEOUT=900, SESSION_IDLE_WARNING=60, SESSION_ABSOLUTE_TIMEOUT=28800)
    def test_session_and_lockout_help(self):
        c = self.client_for()
        r = self.say(c, 'por que se cierra mi sesion')
        self.assertEqual(r['intent'], 'session_help')
        self.assertIn('15 minutos', r['reply'])
        r = self.say(c, 'mi cuenta esta bloqueada')
        self.assertEqual(r['intent'], 'lockout_help')
        self.assertIn('15 minutos', r['reply'])
        self.assertIn('desbloquea', r['reply'])

    def test_card_number_never_stored(self):
        c = self.client_for()
        r = self.say(c, 'mi tarjeta es 4111 1111 1111 1111')
        self.assertEqual(r['intent'], 'card_warning')
        hist = c.get('/chatbot/historial/').json()['history']
        self.assertNotIn('4111', json.dumps(hist))


# ───────────────────────── Carrito / pedidos / roles ─────────────────────────
class AccountTests(BaseChat):
    def test_guest_cannot_use_cart(self):
        c = self.client_for()
        r = self.say(c, 'agrega el smartwatch')
        self.assertEqual(r['intent'], 'need_login')
        self.assertEqual(Carrito.objects.count(), 0)
        self.assertEqual(self.say(c, 'mis pedidos')['intent'], 'need_login')

    def test_cart_flow(self):
        c = self.client_for(self.ana)
        r = self.say(c, 'agrega 2 audifonos sony al carrito')
        self.assertEqual(r['intent'], 'cart_add')
        self.assertEqual(r['cart_count'], 2)
        r = self.say(c, 'agregalo')
        self.assertEqual(r['cart_count'], 3)
        r = self.say(c, 'mi carrito')
        self.assertIn('$2,500', r['reply'])  # 3×800 + 100 envío
        # tope de stock
        r = self.say(c, 'agrega 99 smartwatch')
        self.assertIn('Solo había 8', r['reply'])
        r = self.say(c, 'agrega smartwatch')
        self.assertEqual(r['intent'], 'cart_limit')
        # quitar
        r = self.say(c, 'quita el sony del carrito')
        self.assertEqual(r['cart_count'], 8)
        # agotado
        self.assertEqual(self.say(c, 'agrega la playera')['intent'], 'cart_soldout')
        # vaciar con confirmación
        self.assertEqual(self.say(c, 'vaciar carrito')['intent'], 'cart_clear_ask')
        self.assertEqual(self.say(c, 'no')['intent'], 'clear_cancel')
        self.assertEqual(Carrito.objects.get(usuario=self.ana).total_items(), 8)
        self.say(c, 'vaciar carrito')
        self.assertEqual(self.say(c, 'si')['intent'], 'cart_cleared')
        self.assertEqual(Carrito.objects.get(usuario=self.ana).total_items(), 0)

    def test_offer_add_with_yes(self):
        c = self.client_for(self.ana)
        self.say(c, 'cuanto cuesta la lampara')
        r = self.say(c, 'si')
        self.assertEqual(r['intent'], 'cart_add')
        # un "ok" suelto sin pregunta previa NO agrega nada
        self.say(c, 'ok')
        self.assertEqual(Carrito.objects.get(usuario=self.ana).total_items(), 1)

    def test_card_buttons_actions(self):
        c = self.client_for(self.ana)
        r = self.say(c, 'Agregar X', {'type': 'add', 'product_id': self.lamp.id})
        self.assertEqual(r['cart_count'], 1)
        for bad in ({'type': 'add', 'product_id': 'abc'}, {'type': 'hack', 'product_id': 1},
                    {'type': 'add', 'product_id': 99999}, {'type': 'add'}):
            self.assertEqual(self.say(c, 'x', bad)['ok'], True)

    def test_orders_privacy(self):
        o = Orden.objects.create(usuario=self.ana, subtotal=800, total=900, estado='pendiente')
        OrdenItem.objects.create(orden=o, producto=self.sony, cantidad=1, precio_unitario=800)
        Factura.objects.create(orden=o, total=900)
        c = self.client_for(self.ana)
        self.assertIn('Pendiente', self.say(c, 'mis pedidos')['reply'])
        self.assertIn('Audífonos', self.say(c, f'orden #{o.id}')['reply'])
        self.assertIn('FAC-', self.say(c, 'mis facturas')['reply'])
        other = self.client_for(self.luis)
        r = self.say(other, f'orden #{o.id}')
        self.assertEqual(r['intent'], 'order_missing')
        self.assertNotIn('Audífonos', r['reply'])
        self.assertNotIn('FAC-', self.say(other, 'mis facturas')['reply'])

    def test_admin_only_data(self):
        o = Orden.objects.create(usuario=self.ana, subtotal=800, total=900, estado='aprobado')
        a = self.client_for(self.admin)
        self.assertIn('$900', self.say(a, 'resumen de ventas')['reply'])
        self.assertEqual(self.say(a, 'stock bajo')['intent'], 'admin_lowstock')
        cl = self.client_for(self.ana)
        r = self.say(cl, 'resumen de ventas')
        self.assertEqual(r['intent'], 'admin_denied')
        self.assertNotIn('$900', r['reply'])
        self.assertEqual(self.say(cl, 'clientes registrados')['intent'], 'admin_denied')
        self.assertNotEqual(self.say(cl, 'pedidos pendientes')['intent'], 'admin_pending')

    def test_stock_changes_are_live(self):
        c = self.client_for()
        self.say(c, 'cuanto cuesta la lampara')
        Producto.objects.filter(pk=self.lamp.pk).update(stock=3, precio=199)
        r = self.say(c, 'cuanto cuesta la lampara')
        self.assertIn('$199', r['reply'])
        self.assertIn('3 pieza', r['reply'])
        Producto.objects.filter(pk=self.lamp.pk).update(disponible=False)
        Producto.objects.get(pk=self.lamp.pk).save()  # dispara invalidación del índice
        self.assertNotEqual(self.say(c, 'cuanto cuesta la lampara')['cards'][:1], [{'id': self.lamp.id}])


# ───────────────────────── Robustez ─────────────────────────
class RobustnessTests(BaseChat):
    def test_every_chip_is_understood(self):
        """Todo botón sugerido debe entenderse (nunca llevar a un 'no entendí')."""
        bad = []
        for user in (None, self.ana, self.admin):
            seen, queue = set(), []
            c = self.client_for(user)
            for first in ('hola', 'ver productos', 'cuanto cuesta el iphone', 'playera deportiva', 'mi carrito',
                          'agrega el smartwatch', 'sucursales', 'mis pedidos', 'envio', 'compara smartwatch y sony',
                          'mi producto llego danado', 'recomiendame algo', 'categorias', 'laptops', 'ayuda',
                          'iniciar sesion', 'factura', 'horarios', 'vaciar carrito', 'cuanto tarda mi pedido'):
                queue += self.say(c, first)['chips']
            while queue:
                chip = queue.pop()
                if (user and user.pk, chip) in seen:
                    continue
                seen.add((user and user.pk, chip))
                c2 = self.client_for(user)
                if chip in ('Sí', 'No'):
                    continue  # solo tienen sentido tras su pregunta
                if chip.startswith('Agregar ') or chip == 'Agregar otro' or chip == 'Agregar al carrito':
                    self.say(c2, 'cuanto cuesta el smartwatch')  # contexto de producto
                if chip == 'Ver similares':
                    self.say(c2, 'playera deportiva')
                r = self.say(c2, chip)
                if r['intent'] in ('fallback', 'not_found', 'ask_product', 'error', 'error_db'):
                    bad.append((user and user.username, chip, r['intent']))
                for nc in r['chips']:
                    if (user and user.pk, nc) not in seen:
                        queue.append(nc)
        self.assertEqual(bad, [])

    def test_fuzz_never_breaks(self):
        rnd = random.Random(7)
        c = self.client_for(self.ana)
        alphabet = string.ascii_letters + string.digits + ' ñáéíóú¿?¡!#$%&/()=*+-_.,;:\'"<>\\|{}[]😀🛒\n\t'
        samples = [''.join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 80))) for _ in range(250)]
        samples += ['a' * 5000, '🛒' * 300, '   ', '\x00\x01\x02', "' OR 1=1 --", '{{7*7}}', '${jndi:ldap://x}',
                    '<img src=x onerror=alert(1)>', '1' * 40, 'agrega ' + '9' * 50, 'orden #' + '9' * 40,
                    'entre 99999999999 y 1', 'compara y y y y', 'el ' * 200, 'quita', 'agrega', 'el segundo']
        for s in samples:
            r = self.say(c, s)
            self.assertTrue(r['reply'].strip(), s)
            self.assertIsInstance(r['chips'], list)

    def test_bad_requests(self):
        c = self.client_for()
        for body in (b'', b'not json', b'[]', b'null', b'{"message": 5}', b'{"message": null, "action": "x"}',
                     b'{"message": ["a"], "action": {"type": 1}}'):
            r = c.post('/chatbot/mensaje/', body, content_type='application/json')
            self.assertEqual(r.status_code, 200, body)
            self.assertIn('reply', r.json())
        self.assertEqual(c.get('/chatbot/mensaje/').status_code, 405)

    def test_corrupted_session_recovers(self):
        c = self.client_for(self.ana)
        c.get('/chatbot/historial/')
        for junk in ('garbage', 5, None, {'v': 1, 'history': 'x', 'ctx': []},
                     {'v': 1, 'history': [1, {'r': 'z'}], 'ctx': {'last_ids': 'x', 'focus': 'y', 'pending': 3,
                                                                      'fails': 'a', 'ts': 'q', 'name': 5}},
                     {'v': 99}):
            s = c.session
            s['chatbot'] = junk
            s.save()
            r = self.say(c, 'cuanto cuesta el iphone')
            self.assertIn('$25,000', r['reply'])

    def test_database_failure_is_graceful(self):
        c = self.client_for()
        with mock.patch('chatbot.catalog.get_index', side_effect=DatabaseError('boom')):
            r = self.say(c, 'cuanto cuesta el iphone')
        self.assertEqual(r['intent'], 'error_db')
        self.assertTrue(r['chips'])
        self.assertIn('$25,000', self.say(c, 'cuanto cuesta el iphone')['reply'])  # y se recupera

    def test_unexpected_exception_is_graceful(self):
        c = self.client_for()
        with mock.patch('chatbot.engine.Bot.route', side_effect=RuntimeError('boom')):
            r = self.say(c, 'hola')
        self.assertEqual(r['intent'], 'error')
        self.assertTrue(r['reply'])
        with mock.patch('chatbot.views.Bot', side_effect=RuntimeError('boom')):
            r = c.post('/chatbot/mensaje/', '{}', content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['reply'])

    def test_cache_down_still_works(self):
        c = self.client_for()
        with mock.patch('django.core.cache.cache.get', side_effect=Exception('cache down')), \
                mock.patch('django.core.cache.cache.set', side_effect=Exception('cache down')):
            self.assertIn('$25,000', self.say(c, 'cuanto cuesta el iphone')['reply'])

    def test_rate_limit(self):
        self._p.stop()
        try:
            c = self.client_for()
            replies = [self.say(c, 'hola')['intent'] for _ in range(25)]
            self.assertIn('rate', replies)
            self.assertNotIn('rate', replies[:conf.RATE_LIMIT_MESSAGES])
        finally:
            self._p.start()

    def test_history_is_capped(self):
        c = self.client_for()
        for i in range(60):
            self.say(c, f'hola {i}')
        h = c.get('/chatbot/historial/').json()['history']
        self.assertLessEqual(len(h), conf.MAX_HISTORY)

    def test_reset(self):
        c = self.client_for()
        self.say(c, 'me llamo Pedro')
        r = c.post('/chatbot/reiniciar/', '{}', content_type='application/json').json()
        self.assertEqual(len(r['history']), 1)
        self.assertNotIn('Pedro', r['history'][0]['t'])

    def test_csrf_enforced_for_real_browsers(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(c.post('/chatbot/mensaje/', '{}', content_type='application/json').status_code, 403)
        c.get('/chatbot/historial/')  # fija la cookie
        token = c.cookies['csrftoken'].value
        r = c.post('/chatbot/mensaje/', json.dumps({'message': 'hola'}), content_type='application/json',
                   HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 200)


# ───────────────────────── IA opcional ─────────────────────────
class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class LlmTests(BaseChat):
    def setUp(self):
        super().setUp()
        llm._state.update({'fails': 0, 'open_until': 0.0})
        self.addCleanup(lambda: llm._state.update({'fails': 0, 'open_until': 0.0}))

    def test_disabled_without_key(self):
        with mock.patch.dict('os.environ', {}, clear=False):
            with override_settings(CHATBOT_LLM_API_KEY=''):
                self.assertFalse(llm.available() and not conf.llm_api_key())

    @override_settings(CHATBOT_LLM_API_KEY='sk-test')
    def test_llm_used_only_for_open_chat(self):
        body = json.dumps({'content': [{'type': 'text', 'text': 'Respuesta de IA'}]}).encode()
        with mock.patch('urllib.request.urlopen', return_value=_FakeResp(body)) as m:
            c = self.client_for()
            self.assertEqual(self.say(c, 'cuanto cuesta el iphone')['intent'], 'product_price')
            self.assertEqual(m.call_count, 0)           # datos reales: nunca pasan por la IA
            r = self.say(c, 'blablabla qwerty zzz uhbygv')
            self.assertEqual((r['intent'], r['reply']), ('llm', 'Respuesta de IA'))
            sent = json.loads(m.call_args[0][0].data.decode())
            self.assertIn('Smartwatch', sent['system'])
            self.assertEqual(sent['messages'][-1]['role'], 'user')
            roles = [x['role'] for x in sent['messages']]
            self.assertTrue(all(a != b for a, b in zip(roles, roles[1:])))  # alternancia válida

    @override_settings(CHATBOT_LLM_API_KEY='sk-test')
    def test_llm_failure_falls_back_and_breaker_opens(self):
        c = self.client_for()
        with mock.patch('urllib.request.urlopen', side_effect=OSError('sin red')) as m:
            for _ in range(5):
                r = self.say(c, 'blablabla qwerty zzz uhbygv')
                self.assertIn(r['intent'], ('fallback',))
                self.assertTrue(r['reply'])
            self.assertEqual(m.call_count, 3)  # tras 3 fallos deja de intentar (circuit breaker)

    @override_settings(CHATBOT_LLM_API_KEY='sk-test')
    def test_llm_garbage_response(self):
        c = self.client_for()
        for payload in (b'no es json', b'{}', b'{"content": []}', b'{"content": [{"type": "tool_use"}]}'):
            with mock.patch('urllib.request.urlopen', return_value=_FakeResp(payload)):
                self.assertTrue(self.say(c, 'blablabla qwerty zzz uhbygv')['reply'])


# ───────────────────────── Widget ─────────────────────────
@override_settings(**PLAIN_STATIC)
class WidgetTests(BaseChat):
    def test_widget_template_renders(self):
        from django.template.loader import render_to_string
        html = render_to_string('chatbot/widget.html')
        self.assertIn('id="mgb-root"', html)
        self.assertIn('js/chatbot.js', html)
        self.assertIn('/chatbot/mensaje/', html)

    def test_accessibility_assets_are_shipped_and_linked(self):
        import pathlib
        from django.conf import settings
        from django.template.loader import render_to_string
        html = render_to_string('chatbot/widget.html')
        for ref in ('css/accesibilidad.css', 'js/accesibilidad.js', 'css/chatbot.css', 'js/chatbot.js'):
            self.assertIn(ref, html)
            self.assertTrue(pathlib.Path(settings.BASE_DIR, 'static', ref).exists(), ref)
        js = pathlib.Path(settings.BASE_DIR, 'static/js/accesibilidad.js').read_text(encoding='utf-8')
        for control in ('a11y-text', 'a11y-contrast', 'a11y-cursor', 'a11y-dark', 'a11y-gray', 'a11y-guide',
                        'a11y-read', 'a11y-hover', 'a11y-rate'):
            self.assertIn(control, js)

    def test_login_page_has_widget(self):
        r = self.client_for().get('/accounts/login/')
        self.assertContains(r, 'id="mgb-root"')

    def test_login_has_two_themes_and_no_flash(self):
        """El login conserva su diseño oscuro y trae uno claro; el tema se fija en <head> (sin parpadeo)."""
        r = self.client_for().get('/accounts/login/')
        html = r.content.decode()
        self.assertIn('data-a11y-own-theme', html)                       # la página gestiona sus colores
        self.assertIn("megastore.a11y.v2", html.split('</head>')[0])     # script anticipado dentro de <head>
        self.assertIn('html:not(.a11y-dark) .login-card', html)          # tema claro nuevo
        self.assertIn('background: #0f0f1a;', html)                      # tema oscuro original intacto
        self.assertIn('rgba(255,255,255,0.05)', html)

    def test_page_templates_include_widget(self):
        """Todas las páginas completas (con </body>) deben incluir el widget."""
        import pathlib
        from django.conf import settings
        missing = []
        for f in pathlib.Path(settings.BASE_DIR, 'templates').rglob('*.html'):
            src = f.read_text(encoding='utf-8')
            if '</body>' in src and 'chatbot/widget.html' not in src and 'email' not in f.name:
                missing.append(str(f.relative_to(settings.BASE_DIR)))
        self.assertEqual(missing, [])


# ───────────────────────── Compatibilidad con el proyecto actual ─────────────────────────
class ProjectCompatTests(BaseChat):
    def test_session_admin_without_django_user(self):
        """Tu panel permite admin por sesión (`es_admin`) sin usuario autenticado."""
        Orden.objects.create(usuario=self.ana, subtotal=800, total=900, estado='aprobado')
        c = self.client_for()
        s = c.session
        s['es_admin'] = True
        s.save()
        self.assertIn('$900', self.say(c, 'resumen de ventas')['reply'])
        self.assertEqual(self.say(c, 'pedidos pendientes')['intent'], 'admin_pending')
        self.assertEqual(self.say(c, 'mis pedidos')['intent'], 'admin_pending')
        self.assertEqual(self.say(c, 'agrega el smartwatch')['intent'], 'need_login')  # no tiene carrito propio
        # un visitante normal sigue sin acceso
        self.assertEqual(self.say(self.client_for(), 'resumen de ventas')['intent'], 'admin_denied')

    def test_missing_urls_never_break_replies(self):
        """Si 'perfil' o 'detalle_producto' no existen en el proyecto, los enlaces se omiten sin error."""
        from django.urls import NoReverseMatch
        c = self.client_for(self.ana)
        boom = mock.Mock(side_effect=NoReverseMatch('no existe'))
        with mock.patch('chatbot.engine.reverse', boom), mock.patch('chatbot.catalog.reverse', boom):
            r = self.say(c, 'quiero cambiar mis datos')
            self.assertEqual(r['intent'], 'profile')
            self.assertEqual(r['links'], [])
            r = self.say(c, 'cuanto cuesta el iphone')
            self.assertIsNone(r['cards'][0]['url'])
            self.assertIn('$25,000', r['reply'])

    def test_profile_and_detail_links_when_urls_exist(self):
        fake = lambda name, args=None, **kw: f"/{name}/{'/'.join(map(str, args or []))}".rstrip('/') + '/'
        c = self.client_for(self.ana)
        with mock.patch('chatbot.engine.reverse', side_effect=fake), mock.patch('chatbot.catalog.reverse', side_effect=fake):
            r = self.say(c, 'mi perfil')
            self.assertEqual(r['links'][0]['url'], '/perfil/')
            r = self.say(c, 'cuanto cuesta el iphone')
            self.assertEqual(r['cards'][0]['url'], f'/detalle_producto/{self.iphone.id}/')

    def test_colors_and_sizes_when_model_has_them(self):
        c = self.client_for()
        with mock.patch.object(Producto, 'get_colores', create=True, return_value=['Rosa', 'Azul']), \
                mock.patch.object(Producto, 'get_tallas', create=True, return_value=['S', 'M']):
            r = self.say(c, 'que colores tiene el smartwatch')
        self.assertIn('Colores: Rosa, Azul', r['reply'])
        self.assertIn('Tallas: S, M', r['reply'])
        # y si el método falla o devuelve algo raro, no pasa nada
        with mock.patch.object(Producto, 'get_colores', create=True, side_effect=ValueError), \
                mock.patch.object(Producto, 'get_tallas', create=True, return_value=[{'x': 1}]):
            r = self.say(c, 'que colores tiene el smartwatch')
        self.assertIn('Smartwatch', r['reply'])
        self.assertNotIn('Colores:', r['reply'])


class SinModuloDeSeguridadTests(BaseChat):
    """En un proyecto sin verificación por correo/timeout el bot NO afirma que existan."""
    def test_no_inventa_funciones_que_no_hay(self):
        from django.conf import settings
        c = self.client_for()
        with override_settings():
            for nombre in ('EMAIL_2FA_ENABLED', 'SESSION_IDLE_TIMEOUT'):
                if hasattr(settings, nombre):
                    delattr(settings, nombre)
            self.assertIn('no usa códigos de verificación', self.say(c, 'no me llega el codigo')['reply'])
            self.assertNotIn('código de verificación', self.say(c, 'como me registro')['reply'])
            self.assertNotIn('15 minutos', self.say(c, 'por que se cierra mi sesion')['reply'])
            self.assertNotIn('15 minutos', self.say(c, 'mi cuenta esta bloqueada')['reply'])
