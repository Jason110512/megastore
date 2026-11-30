from django.core.management.base import BaseCommand, CommandError

from accounts.models import IntentoAcceso


class Command(BaseCommand):
    help = 'Desbloquea una cuenta o una IP bloqueada por intentos fallidos (account lockout).'

    def add_arguments(self, parser):
        parser.add_argument('usuario', nargs='?', help='Nombre de usuario a desbloquear')
        parser.add_argument('--ip', help='Dirección IP a desbloquear')
        parser.add_argument('--todos', action='store_true', help='Limpia TODOS los bloqueos')

    def handle(self, *args, **opts):
        if opts['todos']:
            n, _ = IntentoAcceso.objects.all().delete()
        elif opts['usuario'] or opts['ip']:
            claves = []
            if opts['usuario']:
                claves.append('u:' + opts['usuario'].strip().lower())
            if opts['ip']:
                claves.append('ip:' + opts['ip'].strip())
            n, _ = IntentoAcceso.objects.filter(clave__in=claves).delete()
        else:
            raise CommandError('Indica un usuario, --ip o --todos.')
        self.stdout.write(self.style.SUCCESS(f'Listo: se limpiaron {n} registro(s) de intentos fallidos.'))
