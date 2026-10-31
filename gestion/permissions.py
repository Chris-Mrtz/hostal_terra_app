"""
Control de acceso por rol (RNF-SEG-02). El bloqueo se hace en el servidor:
ocultar un enlace del menú no basta.

- API (DRF): EsPersonal, EsAdmin y PermisosPorAccionMixin.
- Vistas de Django (CBV): RolRequeridoMixin (se suma a LoginRequiredMixin).
"""
from django.contrib.auth.mixins import UserPassesTestMixin
from rest_framework.permissions import BasePermission

from .models import RolUsuario


def rol_de(usuario) -> str | None:
    """Rol del usuario autenticado y activo, o None."""
    if not (usuario and usuario.is_authenticated and usuario.is_active):
        return None
    perfil = getattr(usuario, "perfil", None)
    return perfil.rol if perfil else None


def es_admin(usuario) -> bool:
    return rol_de(usuario) == RolUsuario.ADMIN


class EsPersonal(BasePermission):
    """Personal del hostal: ADMIN o RECEPCIONISTA."""

    message = "Debe iniciar sesión con una cuenta del personal."

    def has_permission(self, request, view):
        return rol_de(request.user) in (RolUsuario.ADMIN, RolUsuario.RECEPCIONISTA)


class EsAdmin(BasePermission):
    """Solo la administradora: usuarios, auditoría, reportes, catálogo, habitaciones y borrado."""

    message = "Esta función es solo para la administradora."

    def has_permission(self, request, view):
        return es_admin(request.user)


class PermisosPorAccionMixin:
    """
    Permisos por acción del ViewSet:
        permisos_por_accion = {"list": [EsPersonal], "destroy": [EsAdmin], "*": [EsPersonal]}
    "*" se aplica a las acciones no listadas. Por defecto, todo es solo para el personal.
    """

    permisos_por_accion: dict = {}

    def get_permissions(self):
        clases = self.permisos_por_accion.get(self.action, self.permisos_por_accion.get("*", [EsPersonal]))
        return [clase() for clase in clases]


class RolRequeridoMixin(UserPassesTestMixin):
    """Para vistas de Django: restringe por rol. Usar junto a LoginRequiredMixin."""

    roles_permitidos = (RolUsuario.ADMIN,)

    def test_func(self):
        return rol_de(self.request.user) in self.roles_permitidos
