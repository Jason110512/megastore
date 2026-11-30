from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('registro/', views.registro_view, name='registro'),
    path('logout/', views.logout_view, name='logout'),
<<<<<<< HEAD
    path('verificar/', views.verificar_view, name='verificar_codigo'),
    path('reenviar/', views.reenviar_view, name='reenviar_codigo'),
    path('correo/', views.correo_view, name='agregar_correo'),
    path('sesion/estado/', views.sesion_estado, name='sesion_estado'),
    path('sesion/extender/', views.sesion_extender, name='sesion_extender'),
    path('perfil/', views.perfil_view, name='perfil'),
=======
    path('perfil/', views.perfil, name='perfil'),
    path('perfil/cambiar-password/', views.cambiar_password, name='cambiar_password'),
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
    path('usuarios/', views.gestion_usuarios, name='gestion_usuarios'),
    path('usuarios/<int:pk>/toggle/', views.toggle_usuario, name='toggle_usuario'),
    path('usuarios/<int:pk>/editar/', views.editar_usuario, name='editar_usuario'),
    path('usuarios/<int:pk>/eliminar/', views.eliminar_usuario, name='eliminar_usuario'),

<<<<<<< HEAD
    # ── Recuperación de contraseña ──────────────────────────────
=======
    # Recuperación de contraseña
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
    path('password-reset/',
        auth_views.PasswordResetView.as_view(
            template_name='accounts/password_reset.html',
            email_template_name='accounts/password_reset_email.html',
            subject_template_name='accounts/password_reset_subject.txt',
            success_url='/accounts/password-reset/done/'
        ),
        name='password_reset'),
<<<<<<< HEAD

=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
    path('password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='accounts/password_reset_done.html'
        ),
        name='password_reset_done'),
<<<<<<< HEAD

=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
    path('password-reset-confirm/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='accounts/password_reset_confirm.html',
            success_url='/accounts/password-reset-complete/'
        ),
        name='password_reset_confirm'),
<<<<<<< HEAD

=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
    path('password-reset-complete/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='accounts/password_reset_complete.html'
        ),
        name='password_reset_complete'),
]
