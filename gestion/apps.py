from django.apps import AppConfig


class GestionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gestion"
    verbose_name = "Gestión Hostal Terra"

    def ready(self):
        from . import signals  # noqa: F401  (registra receptores)
        from .patterns import registrar_observadores_por_defecto

        registrar_observadores_por_defecto()
