"""
Tarea programada (una vez al día): envía por correo el enlace de check-in digital a las reservas
confirmadas que llegan en los próximos CHECKIN_DIAS_ANTICIPACION días y aún no lo recibieron.

    python manage.py enviar_enlaces_checkin

Es segura de ejecutar varias veces: no repite envíos exitosos y reintenta hasta 3 fallos por reserva.
En Render: un "Cron Job" con el comando anterior (p. ej. todos los días a las 09:00).
"""
from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError

from gestion.services_checkin import enviar_enlaces_pendientes


class Command(BaseCommand):
    help = "Envía el enlace de check-in digital a las reservas confirmadas que llegan pronto."

    def handle(self, *args, **opciones):
        try:
            r = enviar_enlaces_pendientes()
        except ImproperlyConfigured as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(
            f"Enlaces enviados: {r['enviados']} · omitidos: {r['omitidos']} · con error: {r['con_error']}"
        ))
        if r["con_error"]:
            self.stderr.write(self.style.WARNING("Hubo envíos con error: revise la bitácora (envío de enlace de check-in)."))
