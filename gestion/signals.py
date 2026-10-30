from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import PerfilUsuario, RolUsuario


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="crear_perfil_usuario")
def crear_perfil_usuario(sender, instance, created, **kwargs):
    """Todo usuario nuevo recibe un PerfilUsuario (superusuario => ADMIN)."""
    if created:
        PerfilUsuario.objects.get_or_create(
            usuario=instance,
            defaults={"rol": RolUsuario.ADMIN if instance.is_superuser else RolUsuario.RECEPCIONISTA},
        )
