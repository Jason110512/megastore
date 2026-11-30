from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts import correo as mail


class Command(BaseCommand):
    help = 'Manda un correo de prueba para comprobar la configuración (modo desarrollo o SMTP real) y explica qué falló.'

    def add_arguments(self, parser):
        parser.add_argument('destino', nargs='?', default='', help='Correo de destino: tucorreo@gmail.com')
        parser.add_argument('--estado', action='store_true', help='Solo muestra la configuración, sin enviar nada')

    def handle(self, *args, **opts):
        backend = getattr(settings, 'EMAIL_BACKEND', '')
        real = not mail.es_desarrollo()
        self.stdout.write(f"Modo de envío (EMAIL_BACKEND): {backend}  →  {'ENVÍO REAL' if real else 'MODO DESARROLLO (solo consola)'}")
        self.stdout.write(f"  EMAIL_HOST          : {getattr(settings, 'EMAIL_HOST', '') or '(vacío)'}")
        self.stdout.write(f"  EMAIL_PORT          : {getattr(settings, 'EMAIL_PORT', '')}  · TLS: {getattr(settings, 'EMAIL_USE_TLS', False)}  · SSL: {getattr(settings, 'EMAIL_USE_SSL', False)}")
        self.stdout.write(f"  EMAIL_HOST_USER     : {mail.enmascarar(getattr(settings, 'EMAIL_HOST_USER', '')) if getattr(settings, 'EMAIL_HOST_USER', '') else '(vacío)'}")
        self.stdout.write(f"  EMAIL_HOST_PASSWORD : {'definida' if getattr(settings, 'EMAIL_HOST_PASSWORD', '') else '(vacía)'}")
        self.stdout.write(f"  DEFAULT_FROM_EMAIL  : {getattr(settings, 'DEFAULT_FROM_EMAIL', '')}")
        if opts['estado']:
            return
        destino = mail.normalizar_correo(opts['destino'])
        if not destino:
            raise CommandError('Escribe un correo válido. Ejemplo: python manage.py probar_correo tucorreo@gmail.com')
        if not real:
            self.stdout.write(self.style.WARNING('MODO DESARROLLO: no se envía ningún correo real (solo se imprime abajo). '
                                                 'Para envío real pon EMAIL_HOST_USER y EMAIL_HOST_PASSWORD en el archivo .env (ver README_CORREO.md).'))
        try:
            mail.enviar_correo(destino, 'Mega Store: correo de prueba',
                               'Si recibes este mensaje, el envío de correos de Mega Store funciona.')
        except mail.CorreoError as exc:
            raise CommandError(f'No se pudo enviar. {exc} {exc.pista}'.strip())
        if real:
            self.stdout.write(self.style.SUCCESS(f'Enviado a {mail.enmascarar(destino)}. Debe llegar en unos segundos; si no lo ves, revisa la carpeta de spam.'))
