"""
Usuarios SOLO para pruebas de carga (tests/carga/locustfile.py). No usar en producción.

    python manage.py crear_usuarios_prueba            # recep3..recep7 + admin_prueba
    python manage.py crear_usuarios_prueba --eliminar # borra solo esos usuarios

recep1 y recep2 ya existen y no se tocan.
"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from gestion.models import PerfilUsuario, RolUsuario

RECEPCIONISTAS = [f"recep{n}" for n in range(3, 8)]
ADMIN = "admin_prueba"


class Command(BaseCommand):
    help = "Crea 5 recepcionistas y 1 administradora de prueba para Locust."

    def add_arguments(self, parser):
        parser.add_argument("--eliminar", action="store_true", help="Elimina los usuarios de prueba.")

    def handle(self, *args, **opciones):
        User = get_user_model()
        if opciones["eliminar"]:
            n, _ = User.objects.filter(username__in=RECEPCIONISTAS + [ADMIN]).delete()
            self.stdout.write(f"Eliminados {n} registros de usuarios de prueba.")
            return

        clave = os.environ.get("LOCUST_PASSWORD", "ClaveSegura123")
        clave_admin = os.environ.get("LOCUST_ADMIN_PASSWORD", clave)
        for username, rol, pwd in (
            [(u, RolUsuario.RECEPCIONISTA, clave) for u in RECEPCIONISTAS]
            + [(ADMIN, RolUsuario.ADMIN, clave_admin)]
        ):
            user, creado = User.objects.get_or_create(username=username, defaults={"is_active": True})
            user.is_active = True
            user.set_password(pwd)
            user.save()
            PerfilUsuario.objects.update_or_create(usuario=user, defaults={"rol": rol})
            self.stdout.write(f"{'Creado' if creado else 'Actualizado'}: {username} ({rol})")
