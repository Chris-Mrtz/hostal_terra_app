"""
Sincronización periódica con Booking.com (RF-04, RF-21, RNF-04).
Pensado para ejecutarse como Cron Job cada 15 minutos (PASO 4); hoy se lanza a mano:

    python manage.py sincronizar_booking
"""
from django.core.management.base import BaseCommand

from gestion.services import conciliar_con_booking, reintentar_sincronizaciones


class Command(BaseCommand):
    help = "Reintenta los envíos fallidos a Booking.com y concilia las reservas recibidas."

    def add_arguments(self, parser):
        parser.add_argument("--solo-reintentos", action="store_true", help="No consultar avisos nuevos.")
        parser.add_argument("--solo-conciliacion", action="store_true", help="No reintentar envíos fallidos.")

    def handle(self, *args, **opciones):
        if not opciones["solo_conciliacion"]:
            r = reintentar_sincronizaciones()
            self.stdout.write(
                f"Reintentos: {r['reintentadas']} reintentadas, {r['exitosas']} exitosas, "
                f"{r['agotadas']} agotadas (requieren revisión)."
            )
        if not opciones["solo_reintentos"]:
            c = conciliar_con_booking()
            self.stdout.write(f"Conciliación: {c['procesados']} avisos procesados, {c['errores']} con error.")
