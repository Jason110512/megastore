from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.shortcuts import redirect

urlpatterns = [
<<<<<<< HEAD
    path('chatbot/', include('chatbot.urls')),
    path('django-admin/', admin.site.urls),
    path('', lambda request: redirect('login'), name='home'),
    path('accounts/', include('accounts.urls')),
    path('', include('store.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
=======
    path('django-admin/', admin.site.urls),
    path('', lambda request: redirect('catalogo'), name='home'),
    path('accounts/', include('accounts.urls')),
    path('', include('store.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
