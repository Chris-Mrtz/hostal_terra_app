"""Perfil y rol del personal (extiende django.contrib.auth.User).
"""
from django.conf import settings
from django.db import models
from django.db.models import Q

from .choices import RolUsuario


# PerfilUsuario (extiende django.contrib.auth.User)
class PerfilUsuario(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil"
    )
    rol = models.CharField(max_length=15, choices=RolUsuario.choices, default=RolUsuario.RECEPCIONISTA)

    class Meta:
        db_table = "perfil_usuario"
        verbose_name = "perfil de usuario"
        verbose_name_plural = "perfiles de usuario"
        constraints = [
            models.CheckConstraint(condition=Q(rol__in=RolUsuario.values), name="ck_perfil_rol"),
        ]

    @property
    def es_admin(self) -> bool:
        return self.rol == RolUsuario.ADMIN

    def __str__(self):
        return f"{self.usuario} ({self.get_rol_display()})"
