from django.contrib.auth.models import AbstractUser
from django.db import models
<<<<<<< HEAD
from django.utils import timezone
=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35


class Usuario(AbstractUser):
    ROLES = (
        ('cliente', 'Cliente'),
        ('admin', 'Administrador'),
    )
    nombre_completo = models.CharField(max_length=150, blank=True)
    correo = models.EmailField(unique=True, blank=True, null=True)
    rol = models.CharField(max_length=10, choices=ROLES, default='cliente')
    fecha_registro = models.DateTimeField(auto_now_add=True)
    activo = models.BooleanField(default=True)
<<<<<<< HEAD
    # Verificación en 2 pasos por correo electrónico
    correo_verificado = models.BooleanField(default=False)
=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35

    def __str__(self):
        return f"{self.username} ({self.rol})"

    def is_admin_store(self):
        return self.rol == 'admin' or self.is_staff

<<<<<<< HEAD
    @property
    def correo_destino(self):
        """Dirección a la que se manda el código de verificación (el campo `correo`; si falta, el `email` de Django)."""
        return (self.correo or self.email or '').strip()


class CodigoVerificacion(models.Model):
    """Código de un solo uso enviado por correo. Nunca se guarda en claro: solo su huella (HMAC con sal)."""
    PROPOSITOS = (('registro', 'Verificar correo'), ('login', 'Inicio de sesión'))

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='codigos_verificacion')
    correo = models.CharField(max_length=254)
    proposito = models.CharField(max_length=10, choices=PROPOSITOS)
    sal = models.CharField(max_length=32)
    codigo_hash = models.CharField(max_length=64)
    creado = models.DateTimeField(default=timezone.now)
    expira = models.DateTimeField()
    intentos = models.PositiveSmallIntegerField(default=0)
    usado = models.BooleanField(default=False)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=['usuario', 'proposito', 'creado']),
            models.Index(fields=['correo', 'creado']),
        ]

    def __str__(self):
        return f"{self.usuario_id} · {self.proposito} · {self.creado:%d/%m %H:%M}"


class IntentoAcceso(models.Model):
    """Intentos fallidos de inicio de sesión (por usuario y por IP) para el bloqueo temporal."""
    clave = models.CharField(max_length=170, db_index=True)    # "u:<usuario>" o "ip:<dirección>"
    momento = models.DateTimeField(default=timezone.now, db_index=True)


class EventoSeguridad(models.Model):
    """Bitácora de seguridad (solo lectura en el admin). NUNCA guarda contraseñas ni códigos."""
    tipo = models.CharField(max_length=30, db_index=True)
    usuario = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='eventos_seguridad')
    username = models.CharField(max_length=150, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    detalle = models.CharField(max_length=200, blank=True)
    momento = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-momento']
        verbose_name_plural = 'eventos de seguridad'

    def __str__(self):
        return f'{self.momento:%Y-%m-%d %H:%M} · {self.tipo} · {self.username}'
=======

class Administrador(models.Model):
    nombre = models.CharField(max_length=150)
    username = models.CharField(max_length=100, unique=True)
    password = models.CharField(max_length=255)
    correo = models.EmailField(blank=True)
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Admin: {self.username}"

    def check_password(self, raw_password):
        from django.contrib.auth.hashers import check_password
        return check_password(raw_password, self.password)

    def set_password(self, raw_password):
        from django.contrib.auth.hashers import make_password
        self.password = make_password(raw_password)
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
