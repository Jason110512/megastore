# Verificación en 2 pasos: de SMS a correo electrónico.
#
# OJO: el campo «celular verificado» NO se conserva como «correo verificado». Todas las cuentas deben confirmar su correo
# una vez (con un código) en su próximo inicio de sesión; así nadie queda «verificado» con un correo que nunca se comprobó.

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_verificacion_sms'),
    ]

    operations = [
        migrations.CreateModel(
            name='CodigoVerificacion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('correo', models.CharField(max_length=254)),
                ('proposito', models.CharField(choices=[('registro', 'Verificar correo'), ('login', 'Inicio de sesión')], max_length=10)),
                ('sal', models.CharField(max_length=32)),
                ('codigo_hash', models.CharField(max_length=64)),
                ('creado', models.DateTimeField(default=django.utils.timezone.now)),
                ('expira', models.DateTimeField()),
                ('intentos', models.PositiveSmallIntegerField(default=0)),
                ('usado', models.BooleanField(default=False)),
                ('ip', models.GenericIPAddressField(blank=True, null=True)),
            ],
        ),
        migrations.RemoveField(
            model_name='usuario',
            name='telefono_verificado',
        ),
        migrations.AddField(
            model_name='usuario',
            name='correo_verificado',
            field=models.BooleanField(default=False),
        ),
        migrations.RemoveField(
            model_name='usuario',
            name='telefono',
        ),
        migrations.DeleteModel(
            name='CodigoSMS',
        ),
        migrations.AddField(
            model_name='codigoverificacion',
            name='usuario',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='codigos_verificacion', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddIndex(
            model_name='codigoverificacion',
            index=models.Index(fields=['usuario', 'proposito', 'creado'], name='accounts_co_usuario_d0e9c7_idx'),
        ),
        migrations.AddIndex(
            model_name='codigoverificacion',
            index=models.Index(fields=['correo', 'creado'], name='accounts_co_correo_ba0e16_idx'),
        ),
    ]
