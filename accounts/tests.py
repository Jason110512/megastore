"""Pruebas de seguridad: verificación en 2 pasos por correo electrónico, bloqueo por intentos y registro con correo.
Ejecutar:  python manage.py test accounts -v 2
Ningún correo sale de verdad: el ejecutor de pruebas de Django usa el buzón en memoria (`django.core.mail.outbox`)."""
import contextlib
import io
import json
import re
import smtplib
import socket
import ssl
import time
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import correo
from . import seguridad as seg
from django.contrib import admin
from django.core.management import call_command
from django.core.management.base import CommandError

from .models import CodigoVerificacion, EventoSeguridad, IntentoAcceso, Usuario

PLAIN_STATIC = {'STATICFILES_STORAGE': 'django.contrib.staticfiles.storage.StaticFilesStorage'}   # sin collectstatic en las pruebas
CLAVE = 'Clave-Segura-9'
CORREO = 'ana@x.com'
CONSOLA = 'django.core.mail.backends.console.EmailBackend'
SMTP = 'django.core.mail.backends.smtp.EmailBackend'


@override_settings(**PLAIN_STATIC)
class Base(TestCase):
    def setUp(self):
        cache.clear()

    @property
    def sent(self):
        """Lo enviado hasta ahora: lista de (destinatario, texto del correo)."""
        return [(m.to[0], m.body) for m in mail.outbox]

    def codigo(self):
        return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)

    def usuario(self, nombre='ana', rol='cliente', verificado=True, **extra):
        extra.setdefault('correo', f'{nombre}@x.com')
        return Usuario.objects.create_user(nombre, extra['correo'], CLAVE, nombre_completo=nombre.title(), rol=rol,
                                           correo_verificado=verificado, **extra)

    def login(self, c, nombre='ana', clave=CLAVE):
        return c.post('/accounts/login/', {'username': nombre, 'password': clave})

    def autenticado(self, c):
        return '_auth_user_id' in c.session

    def con_segundo_paso(self, usuario):
        c = Client()
        c.force_login(usuario)
        s = c.session
        s['mfa_ok'] = True
        s.save()
        return c


# ───────────────────────── utilidades de correo ─────────────────────────
class CorreoUtilTests(TestCase):
    def test_normalizar(self):
        n = correo.normalizar_correo
        self.assertEqual(n(' Ana@Correo.COM '), 'ana@correo.com')
        self.assertEqual(n('nombre.apellido+tienda@mi-dominio.com.mx'), 'nombre.apellido+tienda@mi-dominio.com.mx')
        for malo in ('', None, 'ana', 'ana@', '@x.com', 'a b@x.com', 'ana@x', 'ana@@x.com', 'a' * 250 + '@x.com'):
            self.assertIsNone(n(malo), malo)

    def test_enmascarar_nunca_muestra_el_correo_completo(self):
        m = correo.enmascarar('jason@gmail.com')
        self.assertTrue(m.startswith('j'))
        self.assertTrue(m.endswith('@gmail.com'))
        self.assertNotIn('ason', m)
        self.assertEqual(correo.enmascarar('x'), '••••')
        self.assertEqual(correo.enmascarar(None), '••••')

    @override_settings(EMAIL_BACKEND=CONSOLA)
    def test_es_desarrollo_solo_con_la_consola(self):
        self.assertTrue(correo.es_desarrollo())
        with override_settings(EMAIL_BACKEND=SMTP):
            self.assertFalse(correo.es_desarrollo())

    def test_el_correo_del_codigo_trae_texto_y_html(self):
        correo.enviar_codigo('ana@x.com', '123456', 5, 'login')
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ['ana@x.com'])
        self.assertIn('123456', m.subject)
        self.assertIn('123456', m.body)
        self.assertIn('5 minutos', m.body)
        self.assertIn('Nunca lo compartas', m.body)
        html, tipo = m.alternatives[0]
        self.assertEqual(tipo, 'text/html')
        self.assertIn('123456', html)
        self.assertIn('iniciar sesión', m.body)

    def test_correo_de_registro_dice_confirmar(self):
        correo.enviar_codigo('ana@x.com', '654321', 5, 'registro')
        self.assertIn('confirmar tu correo', mail.outbox[0].body)


# ───────────────────────── errores de envío (SMTP simulado) ─────────────────────────
@override_settings(EMAIL_BACKEND=SMTP, EMAIL_HOST_USER='yo@gmail.com', EMAIL_HOST_PASSWORD='secreto-123')
class ErroresDeEnvioTests(TestCase):
    def _falla(self, exc):
        with mock.patch('accounts.correo.EmailMultiAlternatives.send', side_effect=exc):
            with self.assertRaises(correo.CorreoError) as cm:
                correo.enviar_correo('ana@x.com', 'a', 'b')
        self.assertNotIn('secreto-123', str(cm.exception) + cm.exception.pista)          # jamás se filtran credenciales
        return cm.exception.pista

    def test_los_errores_mas_comunes_se_explican_en_espanol(self):
        casos = [
            (smtplib.SMTPAuthenticationError(535, b'bad credentials'), 'EMAIL_HOST_PASSWORD'),
            (smtplib.SMTPAuthenticationError(535, b'bad credentials'), 'contraseña de aplicación'),
            (smtplib.SMTPRecipientsRefused({'ana@x.com': (550, b'no')}), 'dirección de destino'),
            (smtplib.SMTPSenderRefused(550, b'no', 'yo@gmail.com'), 'DEFAULT_FROM_EMAIL'),
            (smtplib.SMTPConnectError(421, b'busy'), 'EMAIL_HOST'),
            (smtplib.SMTPServerDisconnected('x'), 'EMAIL_HOST'),
            (socket.gaierror('sin dns'), 'EMAIL_HOST'),
            (TimeoutError(), 'EMAIL_HOST'),
            (ConnectionRefusedError(), 'EMAIL_HOST'),
            (ssl.SSLError('mal cifrado'), 'EMAIL_USE_TLS'),
            (OSError('otro'), 'EMAIL_PORT'),
        ]
        for exc, palabra in casos:
            self.assertIn(palabra, self._falla(exc), repr(exc))

    def test_error_desconocido_no_tiene_pista_pero_si_falla_limpio(self):
        self.assertEqual(self._falla(ValueError('raro')), '')

    def test_el_mensaje_del_error_no_incluye_el_texto_del_codigo(self):
        with mock.patch('accounts.correo.EmailMultiAlternatives.send', side_effect=smtplib.SMTPException('654321 secreto')):
            with self.assertRaises(correo.CorreoError) as cm:
                correo.enviar_codigo('ana@x.com', '654321', 5)
        self.assertNotIn('654321', str(cm.exception))


# ───────────────────────── códigos ─────────────────────────
@override_settings(CODIGO_RESEND_SECONDS=0)
class CodigosTests(Base):
    req = mock.Mock(META={'REMOTE_ADDR': '1.2.3.4'})

    def test_el_codigo_no_se_guarda_en_claro(self):
        u = self.usuario()
        ok, err, _ = seg.enviar_codigo(u, CORREO, 'login', self.req)
        self.assertTrue(ok, err)
        cod = self.codigo()
        fila = CodigoVerificacion.objects.get()
        self.assertEqual(len(cod), 6)
        self.assertEqual(len(fila.codigo_hash), 64)
        self.assertNotIn(cod, ' '.join(str(v) for v in (fila.codigo_hash, fila.sal, fila.correo, fila.proposito)))
        self.assertLessEqual((fila.expira - timezone.now()).total_seconds(), 300)

    def _nuevo(self):
        u = self.usuario()
        seg.enviar_codigo(u, CORREO, 'login', self.req)
        return u, self.codigo()

    def test_ok_y_un_solo_uso(self):
        u, cod = self._nuevo()
        self.assertEqual(seg.verificar_codigo(u, 'login', cod)[0], 'ok')
        self.assertEqual(seg.verificar_codigo(u, 'login', cod)[0], 'sin_codigo')       # no se puede reutilizar

    def test_incorrecto_descuenta_intentos_y_se_agota(self):
        u, cod = self._nuevo()
        malo = '000000' if cod != '000000' else '111111'
        estados = [seg.verificar_codigo(u, 'login', malo) for _ in range(5)]
        self.assertEqual([e[0] for e in estados], ['incorrecto'] * 4 + ['agotado'])
        self.assertEqual([e[1] for e in estados], [4, 3, 2, 1, 0])
        self.assertEqual(seg.verificar_codigo(u, 'login', cod)[0], 'sin_codigo')       # ni el correcto sirve ya

    def test_expirado(self):
        u, cod = self._nuevo()
        CodigoVerificacion.objects.update(expira=timezone.now() - timedelta(seconds=1))
        self.assertEqual(seg.verificar_codigo(u, 'login', cod)[0], 'expirado')

    def test_un_codigo_de_otro_proposito_no_sirve(self):
        u, cod = self._nuevo()
        self.assertEqual(seg.verificar_codigo(u, 'registro', cod)[0], 'sin_codigo')

    def test_el_codigo_nuevo_invalida_al_anterior(self):
        u, viejo = self._nuevo()
        seg.enviar_codigo(u, CORREO, 'login', self.req)
        nuevo = self.codigo()
        if viejo != nuevo:
            self.assertEqual(seg.verificar_codigo(u, 'login', viejo)[0], 'incorrecto')
        self.assertEqual(seg.verificar_codigo(u, 'login', nuevo)[0], 'ok')

    def test_error_al_enviar_no_deja_codigo_vigente(self):
        u = self.usuario()
        with mock.patch('accounts.correo.enviar_codigo', side_effect=correo.CorreoError('boom')):
            ok, err, dev = seg.enviar_codigo(u, CORREO, 'login', self.req)
        self.assertFalse(ok)
        self.assertIsNone(dev)
        self.assertNotIn('boom', err)                                                   # el error técnico no se muestra
        self.assertFalse(CodigoVerificacion.objects.filter(usado=False).exists())


class LimitesDeEnvioTests(Base):
    req = mock.Mock(META={'REMOTE_ADDR': '9.9.9.9'})

    def test_espera_de_30_segundos(self):
        u = self.usuario()
        self.assertTrue(seg.enviar_codigo(u, CORREO, 'login', self.req)[0])
        ok, err, _ = seg.enviar_codigo(u, CORREO, 'login', self.req)
        self.assertFalse(ok)
        self.assertIn('Espera', err)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(CODIGO_RESEND_SECONDS=0)
    def test_maximo_por_hora_usuario_correo_e_ip(self):
        u = self.usuario()
        for _ in range(5):
            self.assertTrue(seg.enviar_codigo(u, CORREO, 'login', self.req)[0])
        self.assertFalse(seg.enviar_codigo(u, CORREO, 'login', self.req)[0])            # 6.º en la hora: rechazado
        self.assertEqual(len(mail.outbox), 5)
        # mismo correo desde otra cuenta (alguien llenando un buzón ajeno)
        otro = self.usuario('luis')
        self.assertFalse(seg.enviar_codigo(otro, CORREO, 'registro', mock.Mock(META={'REMOTE_ADDR': '8.8.8.8'}))[0])
        # misma IP con correos distintos
        for i in range(20 - 5):
            v = self.usuario(f'u{i}')
            seg.enviar_codigo(v, f'u{i}@x.com', 'registro', self.req)
        w = self.usuario('ultimo')
        self.assertFalse(seg.enviar_codigo(w, 'ultimo@x.com', 'registro', self.req)[0])


# ───────────────────────── inicio de sesión en 2 pasos ─────────────────────────
@override_settings(CODIGO_RESEND_SECONDS=0)
class LoginDosPasosTests(Base):
    def test_con_correo_verificado_la_contrasena_sola_no_da_sesion(self):
        self.usuario()
        c = Client()
        r = self.login(c)
        self.assertRedirects(r, '/accounts/verificar/', fetch_redirect_response=False)
        self.assertFalse(self.autenticado(c))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][0], CORREO)
        self.assertEqual(c.get('/mis-ordenes/').status_code, 302)                          # página que exige sesión

    def test_codigo_incorrecto_no_da_sesion_y_correcto_si(self):
        self.usuario()
        c = Client()
        self.login(c)
        cod = self.codigo()
        malo = '000000' if cod != '000000' else '111111'
        r = c.post('/accounts/verificar/', {'codigo': malo})
        self.assertContains(r, 'Código incorrecto')
        self.assertFalse(self.autenticado(c))
        r = c.post('/accounts/verificar/', {'codigo': cod})
        self.assertRedirects(r, '/catalogo/', fetch_redirect_response=False)
        self.assertTrue(self.autenticado(c))
        self.assertTrue(c.session.get('mfa_ok'))
        self.assertEqual(c.get('/mis-ordenes/').status_code, 200)

    def test_la_pantalla_de_verificar_muestra_el_correo_enmascarado(self):
        self.usuario()
        c = Client()
        self.login(c)
        r = c.get('/accounts/verificar/')
        self.assertContains(r, 'a•••@x.com')
        self.assertNotContains(r, 'ana@x.com')

    def test_el_admin_tambien_pasa_por_el_codigo(self):
        self.usuario('jefe', rol='admin')
        c = Client()
        self.login(c, 'jefe')
        self.assertFalse(self.autenticado(c))
        r = c.post('/accounts/verificar/', {'codigo': self.codigo()})
        self.assertRedirects(r, '/admin/dashboard/', fetch_redirect_response=False)

    def test_primera_vez_confirma_el_correo_y_luego_usa_login(self):
        u = self.usuario('luis', verificado=False)
        c = Client()
        r = self.login(c, 'luis')
        self.assertRedirects(r, '/accounts/correo/', fetch_redirect_response=False)
        self.assertFalse(self.autenticado(c))
        self.assertEqual(self.sent, [])                                                     # todavía no se mandó nada
        self.assertContains(c.get('/accounts/correo/'), 'luis@x.com')                        # viene con el correo actual
        self.assertContains(c.post('/accounts/correo/', {'correo': 'abc'}), 'correo electrónico válido')
        r = c.post('/accounts/correo/', {'correo': 'Luis.Real@X.com'})
        self.assertRedirects(r, '/accounts/verificar/', fetch_redirect_response=False)
        self.assertEqual(self.sent[-1][0], 'luis.real@x.com')
        c.post('/accounts/verificar/', {'codigo': self.codigo()})
        u.refresh_from_db()
        self.assertTrue(u.correo_verificado)
        self.assertEqual((u.correo, u.email), ('luis.real@x.com', 'luis.real@x.com'))
        self.assertTrue(self.autenticado(c))
        # siguiente inicio de sesión: ya usa el código de "login"
        c2 = Client()
        self.login(c2, 'luis')
        self.assertEqual(CodigoVerificacion.objects.filter(proposito='login').count(), 1)

    def test_usuario_con_solo_el_email_de_django_se_ofrece_ese_correo(self):
        Usuario.objects.create_user('demo', 'demo@megastore.com', CLAVE)                  # como cliente1 de setup_data.py
        c = Client()
        self.assertRedirects(self.login(c, 'demo'), '/accounts/correo/', fetch_redirect_response=False)
        self.assertContains(c.get('/accounts/correo/'), 'demo@megastore.com')

    def test_usuario_sin_ningun_correo_debe_agregarlo(self):
        Usuario.objects.create_user('sin', '', CLAVE)
        c = Client()
        self.assertRedirects(self.login(c, 'sin'), '/accounts/correo/', fetch_redirect_response=False)
        self.assertRedirects(c.get('/accounts/verificar/'), '/accounts/correo/', fetch_redirect_response=False)
        self.assertRedirects(c.post('/accounts/reenviar/'), '/accounts/correo/', fetch_redirect_response=False)
        self.assertEqual(self.sent, [])

    def test_un_correo_de_otra_cuenta_no_se_puede_usar(self):
        self.usuario()                                                                     # ana@x.com
        self.usuario('luis', verificado=False)
        c = Client()
        self.login(c, 'luis')
        r = c.post('/accounts/correo/', {'correo': 'ANA@x.com'})
        self.assertContains(r, 'No pudimos usar ese correo')                                # sin revelar de quién es
        self.assertEqual(self.sent, [])

    def test_un_correo_confirmado_no_se_puede_cambiar_solo_con_la_contrasena(self):
        u = self.usuario()
        c = Client()
        self.login(c)
        r = c.post('/accounts/correo/', {'correo': 'atacante@x.com'})
        self.assertRedirects(r, '/accounts/verificar/', fetch_redirect_response=False)
        u.refresh_from_db()
        self.assertEqual((u.correo, u.email), (CORREO, CORREO))
        self.assertEqual([a for a, _ in self.sent], [CORREO])                              # el código fue al correo verdadero

    def test_el_pase_vence_a_los_10_minutos(self):
        self.usuario()
        c = Client()
        self.login(c)
        s = c.session
        s['mfa_pre']['t'] -= 601
        s.save()
        r = c.post('/accounts/verificar/', {'codigo': self.codigo()})
        self.assertRedirects(r, '/accounts/login/', fetch_redirect_response=False)
        self.assertFalse(self.autenticado(c))

    def test_sin_pase_no_se_puede_entrar_a_verificar(self):
        for url in ('/accounts/verificar/', '/accounts/correo/'):
            self.assertRedirects(Client().get(url), '/accounts/login/', fetch_redirect_response=False)
        self.assertEqual(Client().post('/accounts/verificar/', {'codigo': '123456'}).status_code, 302)

    def test_la_sesion_se_rota_al_iniciar_sesion(self):
        self.usuario()
        c = Client()
        c.get('/accounts/login/')
        antes = c.session.session_key
        self.login(c)
        c.post('/accounts/verificar/', {'codigo': self.codigo()})
        self.assertNotEqual(c.session.session_key, antes)                               # contra fijación de sesión

    def test_reenviar_codigo(self):
        self.usuario()
        c = Client()
        self.login(c)
        primero = self.codigo()
        r = c.post('/accounts/reenviar/', follow=True)
        self.assertContains(r, 'código nuevo')
        self.assertEqual(len(self.sent), 2)
        if primero != self.codigo():
            self.assertContains(c.post('/accounts/verificar/', {'codigo': primero}), 'incorrecto')
        self.assertEqual(c.get('/accounts/reenviar/').status_code, 302)                  # solo por POST

    def test_cancelar_borra_el_pase(self):
        self.usuario()
        c = Client()
        self.login(c)
        c.get('/accounts/login/?cancelar=1')
        self.assertRedirects(c.get('/accounts/verificar/'), '/accounts/login/', fetch_redirect_response=False)

    def test_mismo_mensaje_para_usuario_inexistente_y_contrasena_mala(self):
        self.usuario()
        a = self.login(Client(), 'ana', 'mala').content.decode()
        b = self.login(Client(), 'nadie', 'mala').content.decode()
        self.assertIn('Usuario o contraseña incorrectos', a)
        self.assertIn('Usuario o contraseña incorrectos', b)
        self.assertEqual(self.sent, [])

    def test_si_el_correo_no_se_puede_enviar_se_avisa_sin_detalles_tecnicos(self):
        self.usuario()
        c = Client()
        with mock.patch('accounts.correo.enviar_codigo', side_effect=correo.CorreoError('x', pista='EMAIL_HOST_PASSWORD mal')):
            self.login(c)
        r = c.get('/accounts/verificar/')
        self.assertContains(r, 'No pudimos enviar el correo')
        self.assertNotContains(r, 'EMAIL_HOST_PASSWORD')
        self.assertFalse(self.autenticado(c))

    @override_settings(EMAIL_2FA_ENABLED=False)
    def test_con_el_codigo_desactivado_entra_directo(self):
        self.usuario()
        c = Client()
        self.assertRedirects(self.login(c), '/catalogo/', fetch_redirect_response=False)
        self.assertTrue(self.autenticado(c))
        self.assertEqual(self.sent, [])


# ───────────────────────── registro con correo ─────────────────────────
@override_settings(CODIGO_RESEND_SECONDS=0)
class RegistroTests(Base):
    datos = {'nombre_completo': 'Rosa Pérez', 'username': 'rosa', 'correo': 'Rosa@X.com',
             'password1': CLAVE, 'password2': CLAVE}

    def test_la_cuenta_no_entra_hasta_confirmar_el_correo(self):
        c = Client()
        r = c.post('/accounts/registro/', self.datos)
        self.assertRedirects(r, '/accounts/verificar/', fetch_redirect_response=False)
        u = Usuario.objects.get(username='rosa')
        self.assertEqual((u.correo, u.email), ('rosa@x.com', 'rosa@x.com'))                # se guarda en minúsculas
        self.assertFalse(u.correo_verificado)
        self.assertFalse(self.autenticado(c))
        self.assertEqual(self.sent[-1][0], 'rosa@x.com')
        self.assertEqual(c.get('/mis-ordenes/').status_code, 302)
        c.post('/accounts/verificar/', {'codigo': self.codigo()})
        u.refresh_from_db()
        self.assertTrue(u.correo_verificado)
        self.assertTrue(self.autenticado(c))

    def test_el_formulario_ya_no_pide_celular(self):
        r = Client().get('/accounts/registro/')
        self.assertNotContains(r, 'telefono')
        self.assertNotContains(r, 'Celular')
        self.assertContains(r, 'name="correo"')

    def test_correo_obligatorio_y_valido(self):
        for malo in ('', 'hola', 'a@b', 'a b@x.com'):
            r = Client().post('/accounts/registro/', {**self.datos, 'correo': malo})
            self.assertEqual(r.status_code, 200)
            self.assertFalse(Usuario.objects.filter(username='rosa').exists(), malo)
        self.assertEqual(self.sent, [])

    def test_contrasena_debil_se_rechaza(self):
        r = Client().post('/accounts/registro/', {**self.datos, 'password1': '12345678', 'password2': '12345678'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Usuario.objects.filter(username='rosa').exists())

    def test_correo_ya_usado_por_otra_cuenta(self):
        self.usuario(correo='rosa@x.com')
        r = Client().post('/accounts/registro/', self.datos)
        self.assertContains(r, 'No pudimos usar ese correo')                               # sin revelar de quién es
        self.assertFalse(Usuario.objects.filter(username='rosa').exists())

    @override_settings(EMAIL_2FA_ENABLED=False)
    def test_sin_el_codigo_la_cuenta_entra_directo(self):
        c = Client()
        r = c.post('/accounts/registro/', self.datos)
        self.assertRedirects(r, '/catalogo/', fetch_redirect_response=False)
        self.assertTrue(self.autenticado(c))
        self.assertEqual(self.sent, [])


# ───────────────────────── perfil y administración de usuarios ─────────────────────────
class PerfilYAdminTests(Base):
    def test_el_correo_no_se_cambia_desde_el_perfil(self):
        u = self.usuario()
        c = self.con_segundo_paso(u)
        self.assertContains(c.get('/accounts/perfil/'), CORREO)
        r = c.post('/accounts/perfil/', {'nombre_completo': 'Ana Nueva', 'correo': 'atacante@x.com'})
        self.assertEqual(r.status_code, 302)
        u.refresh_from_db()
        self.assertEqual(u.nombre_completo, 'Ana Nueva')
        self.assertEqual((u.correo, u.email), (CORREO, CORREO))

    def test_el_admin_cambia_el_correo_de_un_usuario_y_se_sincroniza(self):
        jefe = self.usuario('jefe', rol='admin')
        u = self.usuario('luis')
        self.usuario('ana')                                                                 # dueña de ana@x.com
        c = self.con_segundo_paso(jefe)
        datos = {'nombre_completo': 'Luis', 'username': 'luis', 'correo': 'Nuevo@X.com', 'rol': 'cliente', 'activo': 'on'}
        r = c.post(f'/accounts/usuarios/{u.pk}/editar/', datos)
        self.assertEqual(r.status_code, 302)
        u.refresh_from_db()
        self.assertEqual((u.correo, u.email), ('nuevo@x.com', 'nuevo@x.com'))
        r = c.post(f'/accounts/usuarios/{u.pk}/editar/', {**datos, 'correo': CORREO.upper()})   # el de otra cuenta
        self.assertEqual(r.status_code, 200)
        u.refresh_from_db()
        self.assertEqual(u.correo, 'nuevo@x.com')

    def test_la_recuperacion_de_contrasena_sigue_mandando_correo(self):
        self.usuario()
        r = Client().post('/accounts/password-reset/', {'email': CORREO})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [CORREO])
        self.assertIn('/accounts/password-reset-confirm/', mail.outbox[0].body)


# ───────────────────────── modo desarrollo vs. real ─────────────────────────
@override_settings(CODIGO_RESEND_SECONDS=0)
class ModoDesarrolloTests(Base):
    """Con el backend de consola el código se imprime y (con DEBUG) sale en pantalla; con SMTP real, NUNCA."""
    def _verificar(self, c):
        self.usuario()
        self.consola = io.StringIO()
        with contextlib.redirect_stdout(self.consola):
            self.login(c)
        return c.get('/accounts/verificar/')

    def _codigo_de_consola(self):
        return re.search(r'^ {4}(\d{6})$', self.consola.getvalue(), re.M).group(1)

    @override_settings(DEBUG=True, EMAIL_BACKEND=CONSOLA)
    def test_en_desarrollo_se_muestra_el_codigo_y_se_imprime_en_la_consola(self):
        r = self._verificar(Client())
        self.assertContains(r, 'MODO DESARROLLO')
        self.assertContains(r, self._codigo_de_consola())
        self.assertIn('To: ana@x.com', self.consola.getvalue())

    @override_settings(DEBUG=False, EMAIL_BACKEND=CONSOLA)
    def test_sin_debug_nunca_se_muestra(self):
        r = self._verificar(Client())
        self.assertNotContains(r, 'MODO DESARROLLO')
        self.assertNotContains(r, self._codigo_de_consola())

    @override_settings(DEBUG=True, EMAIL_BACKEND=SMTP, EMAIL_HOST_USER='yo@gmail.com', EMAIL_HOST_PASSWORD='secreto-123')
    def test_con_smtp_real_nunca_se_muestra_aunque_haya_debug(self):
        enviados = []
        with mock.patch(f'{SMTP}.send_messages', side_effect=lambda ms: (enviados.extend(ms), len(ms))[1]):
            r = self._verificar(Client())
        self.assertEqual(len(enviados), 1)                                                  # sí salió por el backend SMTP
        cod = re.search(r'\b(\d{6})\b', enviados[0].body).group(1)
        self.assertNotContains(r, 'MODO DESARROLLO')
        self.assertNotContains(r, cod)
        self.assertContains(r, 'a•••@x.com')                                                 # el correo va enmascarado


# ───────────────────────── envío real: comando de prueba y bitácora ─────────────────────────
@override_settings(CODIGO_RESEND_SECONDS=0, **PLAIN_STATIC)
class EnvioRealTests(Base):
    req = mock.Mock(META={'REMOTE_ADDR': '7.7.7.7'})

    def test_un_fallo_de_smtp_queda_en_la_bitacora_con_su_pista_y_sin_secretos(self):
        u = self.usuario()
        with mock.patch('accounts.correo.EmailMultiAlternatives.send', side_effect=smtplib.SMTPAuthenticationError(535, b'clave 654321')):
            ok, err, dev = seg.enviar_codigo(u, CORREO, 'login', self.req)
        self.assertFalse(ok)
        self.assertNotIn('535', err)                                       # al usuario final no se le muestran detalles técnicos
        ev = EventoSeguridad.objects.get(tipo='correo_error')
        self.assertIn('EMAIL_HOST_PASSWORD', ev.detalle)
        self.assertNotIn('654321', ev.detalle)
        self.assertFalse(CodigoVerificacion.objects.filter(usado=False).exists())

    def test_el_codigo_enviado_queda_en_la_bitacora_con_el_correo_enmascarado(self):
        u = self.usuario()
        seg.enviar_codigo(u, CORREO, 'login', self.req)
        ev = EventoSeguridad.objects.get(tipo='codigo_enviado')
        self.assertIn('a•••@x.com', ev.detalle)
        self.assertNotIn(self.codigo(), ev.detalle)

    @override_settings(EMAIL_BACKEND=CONSOLA)
    def test_comando_probar_correo_en_modo_desarrollo(self):
        out = io.StringIO()
        with mock.patch('accounts.correo.enviar_correo') as enviar:
            call_command('probar_correo', 'yo@gmail.com', stdout=out)
        enviar.assert_called_once()
        self.assertEqual(enviar.call_args[0][0], 'yo@gmail.com')
        self.assertIn('MODO DESARROLLO', out.getvalue())
        self.assertIn('README_CORREO.md', out.getvalue())

    @override_settings(EMAIL_BACKEND=SMTP, EMAIL_HOST='smtp.gmail.com', EMAIL_HOST_USER='yo@gmail.com', EMAIL_HOST_PASSWORD='secreto-123')
    def test_comando_probar_correo_con_smtp_real(self):
        out = io.StringIO()
        with mock.patch('accounts.correo.enviar_correo') as enviar:
            call_command('probar_correo', 'Otro@Gmail.com', stdout=out)
        self.assertEqual(enviar.call_args[0][0], 'otro@gmail.com')
        self.assertIn('ENVÍO REAL', out.getvalue())
        self.assertIn('Enviado a', out.getvalue())
        self.assertNotIn('secreto-123', out.getvalue())                     # la contraseña nunca se imprime
        self.assertNotIn('yo@gmail.com', out.getvalue())                    # el usuario solo enmascarado
        self.assertIn('definida', out.getvalue())
        with mock.patch('accounts.correo.enviar_correo', side_effect=correo.CorreoError('x', pista=correo.PISTA_AUTH)):
            with self.assertRaises(CommandError) as cm:
                call_command('probar_correo', 'otro@gmail.com', stdout=io.StringIO())
        self.assertIn('contraseña de aplicación', str(cm.exception))
        self.assertNotIn('secreto-123', str(cm.exception))

    def test_comando_probar_correo_valida_el_destino_y_el_modo_estado(self):
        with self.assertRaises(CommandError):
            call_command('probar_correo', 'hola', stdout=io.StringIO())
        with self.assertRaises(CommandError):
            call_command('probar_correo', stdout=io.StringIO())
        out = io.StringIO()
        with mock.patch('accounts.correo.enviar_correo') as enviar:
            call_command('probar_correo', '--estado', stdout=out)
        enviar.assert_not_called()
        self.assertIn('EMAIL_BACKEND', out.getvalue())

    def test_el_comando_real_manda_el_correo_por_el_buzon_de_pruebas(self):
        call_command('probar_correo', 'yo@gmail.com', stdout=io.StringIO())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['yo@gmail.com'])


# ───────────────────────── bloqueo por intentos ─────────────────────────
class BloqueoTests(Base):
    def test_cinco_fallos_bloquean_aunque_luego_la_contrasena_sea_correcta(self):
        self.usuario()
        c = Client()
        for _ in range(5):
            self.assertContains(self.login(c, 'ana', 'mala'), 'incorrectos')
        r = self.login(c, 'ana', CLAVE)
        self.assertEqual(r.status_code, 429)
        self.assertContains(r, 'Demasiados intentos', status_code=429)
        self.assertEqual(self.sent, [])                                                  # ni se mandó correo
        self.assertFalse(self.autenticado(c))

    def test_el_bloqueo_no_alcanza_a_otros_usuarios_y_termina_solo(self):
        self.usuario()
        self.usuario('luis')
        for _ in range(5):
            self.login(Client(), 'ana', 'mala')
        self.assertEqual(self.login(Client(), 'luis').status_code, 302)                   # luis sigue entrando a verificar
        IntentoAcceso.objects.update(momento=timezone.now() - timedelta(minutes=16))
        self.assertEqual(self.login(Client(), 'ana').status_code, 302)                    # pasados 15 min, ana puede

    def test_los_intentos_durante_el_bloqueo_no_lo_alargan(self):
        self.usuario()
        for _ in range(5):
            self.login(Client(), 'ana', 'mala')
        n = IntentoAcceso.objects.count()
        self.login(Client(), 'ana', 'mala')
        self.assertEqual(IntentoAcceso.objects.count(), n)

    def test_un_login_correcto_limpia_los_fallos(self):
        self.usuario()
        for _ in range(3):
            self.login(Client(), 'ana', 'mala')
        self.login(Client(), 'ana')
        self.assertFalse(IntentoAcceso.objects.filter(clave='u:ana').exists())

    def test_bloqueo_por_ip(self):
        for i in range(25):
            self.login(Client(), f'x{i}', 'mala')                                         # 25 usuarios distintos, misma IP
        self.assertEqual(self.login(Client(), 'otro', 'mala').status_code, 429)



# ───────────────────────── middleware: no hay atajos ─────────────────────────
class MiddlewareTests(Base):
    def test_sesion_sin_segundo_paso_se_invalida(self):
        u = self.usuario()
        c = Client()
        c.force_login(u)                                   # sesión "a la fuerza": sin el código
        self.assertRedirects(c.get('/catalogo/'), '/accounts/login/', fetch_redirect_response=False)
        self.assertFalse(self.autenticado(c))

    def test_con_segundo_paso_todo_normal(self):
        u = self.usuario()
        c = Client()
        c.force_login(u)
        s = c.session
        s['mfa_ok'] = True
        s.save()
        self.assertEqual(c.get('/catalogo/').status_code, 200)

    def test_el_login_del_admin_de_django_no_es_un_atajo(self):
        root = Usuario.objects.create_superuser('root', 'r@x.com', CLAVE, rol='admin')
        c = Client()
        self.assertTrue(c.login(username='root', password=CLAVE))         # entra por /django-admin/ o similar
        r = c.get('/django-admin/')
        self.assertRedirects(r, '/accounts/login/', fetch_redirect_response=False)
        self.assertFalse(self.autenticado(c))

    def test_el_chatbot_sigue_funcionando_como_invitado(self):
        u = self.usuario()
        c = Client()
        c.force_login(u)
        r = c.post('/chatbot/mensaje/', json.dumps({'message': 'hola'}), content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['reply'])



# ───────────────────────── session timeout ─────────────────────────
@override_settings(CODIGO_RESEND_SECONDS=0)
class SesionTimeoutTests(Base):
    def entrar(self):
        u = self.usuario()
        c = Client()
        self.login(c)
        c.post('/accounts/verificar/', {'codigo': self.codigo()})
        self.assertTrue(self.autenticado(c))
        return u, c

    def retraso(self, c, ultima=None, inicio=None):
        s = c.session
        if ultima is not None:
            s['sesion_ultima'] = time.time() - ultima
        if inicio is not None:
            s['sesion_inicio'] = time.time() - inicio
        s.save()

    def test_sesion_activa_funciona_y_se_renueva(self):
        u, c = self.entrar()
        self.retraso(c, ultima=60)
        self.assertEqual(c.get('/mis-ordenes/').status_code, 200)
        self.assertGreater(c.session['sesion_ultima'], time.time() - 10)

    def test_inactividad_cierra_la_sesion(self):
        u, c = self.entrar()
        self.retraso(c, ultima=901)
        r = c.get('/mis-ordenes/')
        self.assertRedirects(r, '/accounts/login/?expirada=inactividad', fetch_redirect_response=False)
        self.assertFalse(self.autenticado(c))
        self.assertTrue(EventoSeguridad.objects.filter(tipo='sesion_expirada', detalle='inactividad').exists())
        self.assertContains(c.get('/accounts/login/?expirada=inactividad'), 'cerró por inactividad')

    def test_tiempo_maximo_absoluto(self):
        u, c = self.entrar()
        self.retraso(c, ultima=5, inicio=28801)
        self.assertRedirects(c.get('/mis-ordenes/'), '/accounts/login/?expirada=duracion', fetch_redirect_response=False)
        self.assertContains(c.get('/accounts/login/?expirada=duracion'), 'tiempo máximo')

    @override_settings(SESSION_IDLE_TIMEOUT=60)
    def test_el_tiempo_es_configurable(self):
        u, c = self.entrar()
        self.retraso(c, ultima=59)
        self.assertEqual(c.get('/mis-ordenes/').status_code, 200)
        self.retraso(c, ultima=61)
        self.assertEqual(c.get('/mis-ordenes/').status_code, 302)

    def test_consultar_el_estado_no_cuenta_como_actividad(self):
        u, c = self.entrar()
        self.retraso(c, ultima=100)
        d = c.get('/accounts/sesion/estado/').json()
        self.assertTrue(d['autenticado'])
        self.assertTrue(780 <= d['restante'] <= 800, d)
        self.assertEqual((d['timeout'], d['aviso']), (900, 60))
        self.assertLess(c.session['sesion_ultima'], time.time() - 95)                       # no se renovó

    def test_estado_para_invitados_y_sesion_vencida(self):
        self.assertEqual(Client().get('/accounts/sesion/estado/').json(), {'autenticado': False})
        u, c = self.entrar()
        self.retraso(c, ultima=901)
        d = c.get('/accounts/sesion/estado/').json()
        self.assertEqual((d['autenticado'], d['expirada']), (False, 'inactividad'))

    def test_seguir_conectado_reinicia_el_reloj(self):
        u, c = self.entrar()
        self.retraso(c, ultima=800)
        d = c.post('/accounts/sesion/extender/').json()
        self.assertGreater(d['restante'], 890)
        self.assertEqual(c.get('/accounts/sesion/extender/').status_code, 405)               # solo POST
        self.assertEqual(Client().post('/accounts/sesion/extender/').json(), {'autenticado': False})

    def test_el_chatbot_sigue_como_invitado_al_expirar(self):
        u, c = self.entrar()
        self.retraso(c, ultima=901)
        r = c.post('/chatbot/mensaje/', json.dumps({'message': 'hola'}), content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.autenticado(c))

    def test_sesion_sin_relojes_no_se_expulsa_se_estrena(self):
        u = self.usuario()
        c = Client()
        c.force_login(u)
        s = c.session
        s['mfa_ok'] = True
        s.save()
        self.assertEqual(c.get('/mis-ordenes/').status_code, 200)
        self.assertIn('sesion_ultima', c.session)

    def test_logout_por_inactividad_redirige_con_el_motivo(self):
        u, c = self.entrar()
        r = c.get('/accounts/logout/?expirada=inactividad')
        self.assertRedirects(r, '/accounts/login/?expirada=inactividad', fetch_redirect_response=False)
        self.assertFalse(self.autenticado(c))

    def test_logout_con_sesion_ya_vencida_conserva_el_motivo(self):
        r = Client().get('/accounts/logout/?expirada=inactividad')                          # sesión que el servidor ya cerró
        self.assertRedirects(r, '/accounts/login/?expirada=inactividad', fetch_redirect_response=False)

    def test_el_aviso_se_carga_en_las_paginas(self):
        self.assertContains(Client().get('/accounts/login/'), 'js/sesion.js')


# ───────────────────────── bitácora y lockout (extras) ─────────────────────────
@override_settings(CODIGO_RESEND_SECONDS=0)
class BitacoraYLockoutTests(Base):
    def test_eventos_del_flujo_completo_y_sin_secretos(self):
        self.usuario()
        c = Client()
        self.login(c)
        cod = self.codigo()
        c.post('/accounts/verificar/', {'codigo': cod})
        tipos = list(EventoSeguridad.objects.values_list('tipo', flat=True))
        for esperado in ('password_ok', 'codigo_enviado', 'login_ok'):
            self.assertIn(esperado, tipos)
        todo = ' '.join(f'{e.detalle} {e.username}' for e in EventoSeguridad.objects.all())
        self.assertNotIn(cod, todo)
        self.assertNotIn(CLAVE, todo)

    def test_fallos_y_bloqueo_quedan_registrados(self):
        self.usuario()
        for _ in range(5):
            self.login(Client(), 'ana', 'mala')
        self.assertEqual(EventoSeguridad.objects.filter(tipo='login_fallido', username='ana').count(), 5)
        self.assertTrue(EventoSeguridad.objects.filter(tipo='bloqueo').exists())
        self.login(Client(), 'ana')
        self.assertTrue(EventoSeguridad.objects.filter(tipo='bloqueo', detalle__contains='durante el bloqueo').exists())

    def test_se_avisa_cuantos_intentos_quedan(self):
        self.usuario()
        c = Client()
        self.login(c, 'ana', 'mala')
        r = self.login(c, 'ana', 'mala')
        self.assertContains(r, 'Te quedan 3 intento')
        c2 = Client()                                                                        # igual para usuarios que NO existen
        self.login(c2, 'nadie', 'mala')
        self.assertContains(self.login(c2, 'nadie', 'mala'), 'Te quedan 3 intento')

    def test_comando_desbloquear(self):
        self.usuario()
        for _ in range(5):
            self.login(Client(), 'ana', 'mala')
        self.assertEqual(self.login(Client(), 'ana').status_code, 429)
        call_command('desbloquear', 'ana', stdout=io.StringIO())
        self.assertEqual(self.login(Client(), 'ana').status_code, 302)
        call_command('desbloquear', '--ip', '1.2.3.4', stdout=io.StringIO())
        call_command('desbloquear', '--todos', stdout=io.StringIO())
        with self.assertRaises(CommandError):
            call_command('desbloquear', stdout=io.StringIO())

    def test_admin_de_django_muestra_la_bitacora_en_solo_lectura(self):
        for modelo in (EventoSeguridad, IntentoAcceso, CodigoVerificacion):
            self.assertIn(modelo, admin.site._registry)
        ev = admin.site._registry[EventoSeguridad]
        self.assertFalse(ev.has_add_permission(None))
        self.assertFalse(ev.has_change_permission(None))
        self.assertIn('codigo_hash', admin.site._registry[CodigoVerificacion].exclude)



class EnvFileTests(TestCase):
    def test_carga_variables_con_comentarios_comillas_y_export(self):
        import os
        import tempfile
        from core.envfile import cargar_env
        claves = ['ZZ_A', 'ZZ_B', 'ZZ_C', 'ZZ_D', 'ZZ_E']
        for k in claves:
            os.environ.pop(k, None)
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in claves])
        with tempfile.NamedTemporaryFile('w', suffix='.env', delete=False, encoding='utf-8') as f:
            f.write('# comentario\n\nZZ_A=uno\nexport ZZ_B="dos con espacios"\nZZ_C=\'tres\'\nZZ_D=cuatro # nota\nlinea sin igual\nZZ_E=\n')
        os.environ['ZZ_E'] = 'del entorno'                              # el entorno real manda sobre el archivo
        n = cargar_env(f.name)
        self.assertEqual((os.environ['ZZ_A'], os.environ['ZZ_B'], os.environ['ZZ_C'], os.environ['ZZ_D']),
                         ('uno', 'dos con espacios', 'tres', 'cuatro'))
        self.assertEqual(os.environ['ZZ_E'], 'del entorno')
        self.assertEqual(n, 4)
        self.assertEqual(cargar_env('/ruta/que/no/existe/.env'), 0)         # sin archivo: no pasa nada


