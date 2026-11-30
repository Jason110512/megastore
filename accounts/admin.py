from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
<<<<<<< HEAD
from .models import CodigoVerificacion, EventoSeguridad, IntentoAcceso, Usuario
=======
from .models import Usuario
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35

@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ('username', 'nombre_completo', 'correo', 'rol', 'activo', 'fecha_registro')
    list_filter = ('rol', 'activo', 'is_staff')
    search_fields = ('username', 'nombre_completo', 'correo')
    ordering = ('-fecha_registro',)
    fieldsets = UserAdmin.fieldsets + (
<<<<<<< HEAD
        ('Datos Mega Store', {'fields': ('nombre_completo', 'correo', 'rol', 'activo', 'correo_verificado')}),
    )


class SoloLectura(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(EventoSeguridad)
class EventoSeguridadAdmin(SoloLectura):
    """Bitácora: inicios de sesión, fallos, bloqueos, códigos de verificación, sesiones expiradas..."""
    list_display = ('momento', 'tipo', 'username', 'ip', 'detalle')
    list_filter = ('tipo',)
    search_fields = ('username', 'ip', 'detalle')
    date_hierarchy = 'momento'


@admin.register(IntentoAcceso)
class IntentoAccesoAdmin(admin.ModelAdmin):
    """Intentos fallidos vigentes. Para DESBLOQUEAR a alguien: borra sus filas aquí (o usa «manage.py desbloquear <usuario>»)."""
    list_display = ('clave', 'momento')
    search_fields = ('clave',)

    def has_add_permission(self, request):
        return False


@admin.register(CodigoVerificacion)
class CodigoVerificacionAdmin(SoloLectura):
    list_display = ('usuario', 'proposito', 'correo', 'creado', 'expira', 'intentos', 'usado')
    list_filter = ('proposito', 'usado')
    exclude = ('codigo_hash', 'sal')                    # nunca se muestran
=======
        ('Datos Mega Store', {'fields': ('nombre_completo', 'correo', 'rol', 'activo')}),
    )
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
