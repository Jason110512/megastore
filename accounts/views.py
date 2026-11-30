from django.shortcuts import render, redirect, get_object_or_404
<<<<<<< HEAD
from django.urls import reverse
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
import time

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from . import correo as mail, seguridad as seg
from .forms import CodigoForm, CorreoForm, LoginForm, PerfilForm, RegistroForm, UsuarioAdminForm
from .models import Usuario
from store.decorators import admin_required


def _destino(user):
    return 'admin_dashboard' if user.is_admin_store() else 'catalogo'


def _login_directo(request, user):
    """Camino sin código (solo si EMAIL_2FA=0)."""
    login(request, user)
    request.session[seg.MFA_OK] = True
    seg.marcar_sesion(request)
    seg.evento('login_ok', request, usuario=user, detalle='sin código (EMAIL_2FA=0)')
    messages.success(request, f'¡Bienvenido, {user.username}!')
    return redirect(_destino(user))


def _enviar_y_continuar(request, user, proposito):
    ok, error, dev = seg.enviar_codigo(user, user.correo_destino, proposito, request)
    if dev:
        request.session[seg.DEV_CODE] = dev
    if not ok:
        messages.error(request, error)
    return ok


def login_view(request):
    if request.user.is_authenticated:
        return redirect(_destino(request.user))
    if request.GET.get('cancelar'):
        seg.limpiar_preauth(request)
    motivo = request.GET.get('expirada')
    if request.method == 'GET' and motivo:
        messages.warning(request, 'Tu sesión llegó al tiempo máximo. Inicia sesión de nuevo.' if motivo == 'duracion'
                         else 'Tu sesión se cerró por inactividad. Inicia sesión de nuevo.')

    if request.method == 'POST':
        ip = seg.ip_cliente(request)
        username = request.POST.get('username', '')
        minutos = seg.minutos_bloqueo(username, ip)
        if minutos:   # bloqueo temporal por demasiados fallos (ni siquiera se revisa la contraseña)
            seg.evento('bloqueo', request, username=username, detalle=f'intento durante el bloqueo ({minutos} min)')
            messages.error(request, f'Demasiados intentos fallidos. Inténtalo de nuevo en {minutos} minuto(s).')
            return render(request, 'accounts/login.html', {'form': LoginForm()}, status=429)
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            seg.limpiar_fallos(user.username)
            seg.evento('password_ok', request, usuario=user)
            if not seg.habilitado():
                return _login_directo(request, user)
            seg.iniciar_preauth(request, user)           # contraseña correcta, pero todavía SIN sesión
            if user.correo_destino and user.correo_verificado:
                _enviar_y_continuar(request, user, 'login')
                return redirect('verificar_codigo')
            return redirect('agregar_correo')            # primera vez: hay que confirmar el correo
        seg.registrar_fallo(username, ip)
        quedan = seg.intentos_restantes(username)
        seg.evento('login_fallido', request, username=username, detalle=f'quedan {quedan} intentos')
        if quedan == 0:
            seg.evento('bloqueo', request, username=username, detalle='bloqueo temporal activado')
            messages.error(request, f'Usuario o contraseña incorrectos. Por seguridad, bloqueamos el acceso unos minutos.')
        else:
            messages.error(request, 'Usuario o contraseña incorrectos.' + (f' Te quedan {quedan} intento(s) antes de un bloqueo temporal.' if quedan <= 3 else ''))
    else:
        form = LoginForm()
    return render(request, 'accounts/login.html', {'form': form})
=======
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import RegistroForm, UsuarioAdminForm
from .models import Usuario, Administrador
from store.decorators import admin_required


def login_view(request):
    if request.user.is_authenticated:
        return redirect('/catalogo/')

    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()

        try:
            admin = Administrador.objects.get(username=username, activo=True)
            if admin.check_password(password):
                request.session['admin_id'] = admin.id
                request.session['admin_username'] = admin.username
                request.session['admin_nombre'] = admin.nombre
                request.session['es_admin'] = True
                request.session.save()
                return redirect('/admin/dashboard/')
        except Administrador.DoesNotExist:
            pass

        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_active:
            login(request, user)
            return redirect('/catalogo/')
        else:
            error = 'Usuario o contraseña incorrectos.'

    return render(request, 'accounts/login.html', {'error': error})
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35


def registro_view(request):
    if request.user.is_authenticated:
<<<<<<< HEAD
        return redirect('catalogo')
=======
        return redirect('/catalogo/')
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35

    if request.method == 'POST':
        form = RegistroForm(request.POST)
        if form.is_valid():
            user = form.save()
<<<<<<< HEAD
            if not seg.habilitado():
                login(request, user)
                request.session[seg.MFA_OK] = True
                seg.marcar_sesion(request)
                messages.success(request, '¡Cuenta creada exitosamente!')
                return redirect('catalogo')
            seg.iniciar_preauth(request, user)           # la cuenta existe, pero no entra hasta confirmar el correo
            _enviar_y_continuar(request, user, 'registro')
            return redirect('verificar_codigo')
        messages.error(request, 'Por favor corrige los errores.')
=======
            login(request, user)
            messages.success(request, '¡Cuenta creada exitosamente!')
            return redirect('/catalogo/')
        else:
            messages.error(request, 'Por favor corrige los errores.')
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
    else:
        form = RegistroForm()
    return render(request, 'accounts/registro.html', {'form': form})


<<<<<<< HEAD
def verificar_view(request):
    user = seg.usuario_preauth(request)
    if not user:
        messages.error(request, 'Tu verificación venció. Inicia sesión de nuevo.')
        return redirect('login')
    if not user.correo_destino:
        return redirect('agregar_correo')
    proposito = 'login' if user.correo_verificado else 'registro'

    if request.method == 'POST':
        form = CodigoForm(request.POST)
        if form.is_valid():
            estado, restantes = seg.verificar_codigo(user, proposito, form.cleaned_data['codigo'])
            if estado == 'ok':
                if proposito == 'registro':
                    user.correo_verificado = True
                    user.save(update_fields=['correo_verificado'])
                seg.completar_login(request, user)
                messages.success(request, f'¡Bienvenido, {user.username}!')
                return redirect(_destino(user))
            seg.evento('codigo_' + estado, request, usuario=user, detalle=proposito)
            messages.error(request, {
                'incorrecto': f'Código incorrecto. Te quedan {restantes} intento(s).',
                'agotado': 'Demasiados intentos con ese código. Pide uno nuevo.',
                'expirado': 'El código venció. Pide uno nuevo.',
            }.get(estado, 'No hay un código activo. Pide uno nuevo.'))
        else:
            messages.error(request, 'Escribe los 6 dígitos del código.')
    dev = request.session.get(seg.DEV_CODE) if (settings.DEBUG and mail.es_desarrollo()) else None
    return render(request, 'accounts/verificar_codigo.html', {
        'correo_mask': mail.enmascarar(user.correo_destino), 'proposito': proposito, 'dev_code': dev,
        'espera': getattr(settings, 'CODIGO_RESEND_SECONDS', 30)})


def reenviar_view(request):
    user = seg.usuario_preauth(request)
    if not user or request.method != 'POST':
        return redirect('login')
    if not user.correo_destino:
        return redirect('agregar_correo')
    if _enviar_y_continuar(request, user, 'login' if user.correo_verificado else 'registro'):
        messages.success(request, 'Te enviamos un código nuevo.')
    return redirect('verificar_codigo')


def correo_view(request):
    user = seg.usuario_preauth(request)
    if not user:
        messages.error(request, 'Tu verificación venció. Inicia sesión de nuevo.')
        return redirect('login')
    if user.correo_verificado:        # un correo ya confirmado NO se puede cambiar solo con la contraseña
        return redirect('verificar_codigo')
    form = CorreoForm(request.POST or None, usuario=user, initial={'correo': user.correo_destino})
    if request.method == 'POST' and form.is_valid():
        user.correo = user.email = form.cleaned_data['correo']
        user.save(update_fields=['correo', 'email'])
        _enviar_y_continuar(request, user, 'registro')
        return redirect('verificar_codigo')
    return render(request, 'accounts/agregar_correo.html', {'form': form})


def logout_view(request):                      # sin @login_required: debe funcionar también cuando la sesión ya venció
    if request.user.is_authenticated:
        seg.evento('logout', request, usuario=request.user)
    logout(request)
    motivo = request.GET.get('expirada')
    if motivo:                                   # lo usa el aviso de inactividad cuando se acaba el tiempo
        return redirect(f"{reverse('login')}?expirada={motivo}")
    messages.info(request, 'Sesión cerrada.')
    return redirect('login')


def sesion_estado(request):
    """Estado de la sesión para el aviso de inactividad. NO cuenta como actividad."""
    if not request.user.is_authenticated:
        return JsonResponse({'autenticado': False})
    return JsonResponse(seg.estado_sesion(request))


@require_POST
def sesion_extender(request):
    """«Seguir conectado»: el propio POST cuenta como actividad (lo registra el middleware)."""
    if not request.user.is_authenticated:
        return JsonResponse({'autenticado': False})
    request.session[seg.ULTIMA] = time.time()
    return JsonResponse(seg.estado_sesion(request))


@login_required
=======
def logout_view(request):
    if 'es_admin' in request.session:
        request.session.flush()
    if request.user.is_authenticated:
        logout(request)
    return redirect('/accounts/login/')


@login_required
def perfil(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre_completo', '').strip()
        correo = request.POST.get('correo', '').strip()
        if nombre:
            request.user.nombre_completo = nombre
        if correo:
            request.user.correo = correo
            request.user.email = correo
        request.user.save()
        messages.success(request, 'Perfil actualizado correctamente.')
        return redirect('/accounts/perfil/')
    return render(request, 'accounts/perfil.html', {'usuario': request.user})


@login_required
def cambiar_password(request):
    error = None
    if request.method == 'POST':
        password_actual = request.POST.get('password_actual')
        password_nueva = request.POST.get('password_nueva')
        password_confirm = request.POST.get('password_confirm')

        if not request.user.check_password(password_actual):
            error = 'La contraseña actual es incorrecta.'
        elif password_nueva != password_confirm:
            error = 'Las contraseñas nuevas no coinciden.'
        elif len(password_nueva) < 6:
            error = 'La contraseña debe tener al menos 6 caracteres.'
        else:
            request.user.set_password(password_nueva)
            request.user.save()
            login(request, request.user)
            messages.success(request, '¡Contraseña cambiada exitosamente!')
            return redirect('/accounts/perfil/')

    return render(request, 'accounts/cambiar_password.html', {'error': error})


>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
@admin_required
def gestion_usuarios(request):
    usuarios = Usuario.objects.all().order_by('-fecha_registro')
    return render(request, 'admin_panel/usuarios.html', {'usuarios': usuarios})


<<<<<<< HEAD
@login_required
=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
@admin_required
def toggle_usuario(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario != request.user:
        usuario.activo = not usuario.activo
        usuario.is_active = not usuario.is_active
        usuario.save()
        estado = 'activado' if usuario.activo else 'desactivado'
        messages.success(request, f'Usuario {usuario.username} {estado}.')
<<<<<<< HEAD
    return redirect('gestion_usuarios')


@login_required
=======
    return redirect('/accounts/usuarios/')


>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
@admin_required
def editar_usuario(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    if request.method == 'POST':
        form = UsuarioAdminForm(request.POST, instance=usuario)
        if form.is_valid():
            form.save()
            messages.success(request, 'Usuario actualizado.')
<<<<<<< HEAD
            return redirect('gestion_usuarios')
=======
            return redirect('/accounts/usuarios/')
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
    else:
        form = UsuarioAdminForm(instance=usuario)
    return render(request, 'admin_panel/editar_usuario.html', {'form': form, 'usuario': usuario})


<<<<<<< HEAD
@login_required
=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
@admin_required
def eliminar_usuario(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario != request.user:
        usuario.delete()
        messages.success(request, 'Usuario eliminado.')
<<<<<<< HEAD
    return redirect('gestion_usuarios')


@login_required
def perfil_view(request):
    if request.method == 'POST':
        form = PerfilForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Perfil actualizado.')
            return redirect('perfil')
        messages.error(request, 'Revisa los datos del formulario.')
    else:
        form = PerfilForm(instance=request.user)
    return render(request, 'accounts/perfil.html', {'form': form})
=======
    return redirect('/accounts/usuarios/')
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
