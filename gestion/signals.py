from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import PerfilUsuario, RolUsuario


@receiver(user_logged_in, dispatch_uid="bitacora_inicio_sesion")
def registrar_inicio_sesion(sender, request, user, **kwargs):
    from .services import auditar

    auditar(user, "INICIO_SESION", tabla="auth_user", id_registro=user.pk)


@receiver(user_logged_out, dispatch_uid="bitacora_cierre_sesion")
def registrar_cierre_sesion(sender, request, user, **kwargs):
    from .services import auditar

    if user is not None:
        auditar(user, "CIERRE_SESION", tabla="auth_user", id_registro=user.pk)


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="crear_perfil_usuario")
def crear_perfil_usuario(sender, instance, created, **kwargs):
    """Todo usuario nuevo recibe un PerfilUsuario (superusuario => ADMIN)."""
    if created:
        PerfilUsuario.objects.get_or_create(
            usuario=instance,
            defaults={"rol": RolUsuario.ADMIN if instance.is_superuser else RolUsuario.RECEPCIONISTA},
        )
