<<<<<<< HEAD
import re

from django import forms
from django.core.exceptions import ValidationError
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from . import correo as mail
from .models import Usuario


def validar_correo(valor, excluir=None):
    """Devuelve el correo normalizado (minúsculas) o lanza ValidationError (sin revelar de quién es un correo ya usado)."""
    n = mail.normalizar_correo(valor)
    if not n:
        raise ValidationError('Ingresa un correo electrónico válido (por ejemplo nombre@correo.com).')
    qs = Usuario.objects.filter(correo__iexact=n)
    if excluir is not None:
        qs = qs.exclude(pk=excluir.pk)
    if qs.exists():
        raise ValidationError('No pudimos usar ese correo. Prueba con otro.')
    return n


=======
from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from .models import Usuario


>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label='Usuario',
        widget=forms.TextInput(attrs={'placeholder': 'Usuario', 'class': 'form-control'})
    )
    password = forms.CharField(
        label='Contraseña',
        widget=forms.PasswordInput(attrs={'placeholder': 'Contraseña', 'class': 'form-control'})
    )


class RegistroForm(UserCreationForm):
    nombre_completo = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'placeholder': 'Nombre Completo', 'class': 'form-control'})
    )
    correo = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'placeholder': 'Correo Electrónico', 'class': 'form-control'})
    )
    username = forms.CharField(
        widget=forms.TextInput(attrs={'placeholder': 'Usuario', 'class': 'form-control'})
    )
    password1 = forms.CharField(
        label='Contraseña',
        widget=forms.PasswordInput(attrs={'placeholder': 'Contraseña', 'class': 'form-control'})
    )
    password2 = forms.CharField(
        label='Confirmar Contraseña',
        widget=forms.PasswordInput(attrs={'placeholder': 'Confirmar Contraseña', 'class': 'form-control'})
    )

    class Meta:
        model = Usuario
        fields = ['nombre_completo', 'username', 'password1', 'password2', 'correo']

<<<<<<< HEAD
    def clean_correo(self):
        return validar_correo(self.cleaned_data.get('correo'))

    def save(self, commit=True):
        user = super().save(commit=False)
        user.correo_verificado = False
=======
    def save(self, commit=True):
        user = super().save(commit=False)
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
        user.nombre_completo = self.cleaned_data['nombre_completo']
        user.correo = self.cleaned_data['correo']
        user.email = self.cleaned_data['correo']
        user.rol = 'cliente'
        if commit:
            user.save()
        return user


class UsuarioAdminForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ['nombre_completo', 'username', 'correo', 'rol', 'activo']
        widgets = {
            'nombre_completo': forms.TextInput(attrs={'class': 'form-control'}),
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'correo': forms.EmailInput(attrs={'class': 'form-control'}),
            'rol': forms.Select(attrs={'class': 'form-select'}),
            'activo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
<<<<<<< HEAD

    def clean_correo(self):
        valor = (self.cleaned_data.get('correo') or '').strip()
        return validar_correo(valor, excluir=self.instance) if valor else None

    def save(self, commit=True):
        user = super().save(commit=False)
        if user.correo:
            user.email = user.correo                      # el código de verificación y la recuperación de contraseña usan el mismo correo
        if commit:
            user.save()
        return user


class PerfilForm(forms.ModelForm):
    """Edición de los datos básicos del propio usuario. El correo NO se cambia aquí: es el segundo factor de acceso."""
    class Meta:
        model = Usuario
        fields = ['nombre_completo']
        widgets = {
            'nombre_completo': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nombre completo'}),
        }
        labels = {'nombre_completo': 'Nombre completo'}


class CodigoForm(forms.Form):
    codigo = forms.CharField(max_length=12)

    def clean_codigo(self):
        c = re.sub(r'\D', '', self.cleaned_data['codigo'])
        if len(c) != 6:
            raise ValidationError('El código tiene 6 dígitos.')
        return c


class CorreoForm(forms.Form):
    correo = forms.CharField(max_length=254)

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario

    def clean_correo(self):
        return validar_correo(self.cleaned_data['correo'], excluir=self.usuario)
=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
