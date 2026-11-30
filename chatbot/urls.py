from django.urls import path

from . import views

urlpatterns = [
    path('mensaje/', views.message, name='chatbot_message'),
    path('historial/', views.history, name='chatbot_history'),
    path('reiniciar/', views.reset, name='chatbot_reset'),
]
