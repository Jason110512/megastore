from django.apps import AppConfig


class ChatbotConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'chatbot'
    verbose_name = 'Asistente virtual'

    def ready(self):
        # Invalida el índice de búsqueda del bot cuando cambia el catálogo.
        from django.db.models.signals import post_delete, post_save
        from store.models import Categoria, Producto
        from . import catalog

        for model in (Producto, Categoria):
            post_save.connect(catalog.invalidate_index, sender=model,
                              dispatch_uid=f'chatbot_idx_save_{model.__name__}')
            post_delete.connect(catalog.invalidate_index, sender=model,
                                dispatch_uid=f'chatbot_idx_del_{model.__name__}')
