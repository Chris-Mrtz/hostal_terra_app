"""
Tarea programada (una vez al día): anonimiza a los huéspedes cuya retención venció (RF-22,
Leyes N° 19.628 y N° 21.719). No toca a quienes tengan reservas activas.

    python manage.py anonimizar_huespedes --simular   # solo informa cuántos hay
    python manage.py anonimizar_huespedes             # los anonimiza (irreversible)

Es segura de ejecutar varias veces: un huésped ya anonimizado no vuelve a procesarse.
"""
from django.core.management.base import BaseCommand, CommandError

from gestion.services import anonimizar_vencidos


class Command(BaseCommand):
    help = "Anonimiza a los huéspedes con la retención de datos personales vencida."

    def add_arguments(self, parser):
        parser.add_argument("--simular", action="store_true", help="Informa cuántos hay, sin modificar datos.")

    def handle(self, *args, **opciones):
        r = anonimizar_vencidos(simular=opciones["simular"])
        if opciones["simular"]:
            self.stdout.write(f"Huéspedes con la retención vencida: {r['vencidos']} (no se modificó nada).")
            return
        self.stdout.write(self.style.SUCCESS(
            f"Huéspedes anonimizados: {r['anonimizados']} de {r['vencidos']} · con error: {r['con_error']}"
        ))
        if r["con_error"]:
            raise CommandError("Hubo huéspedes sin anonimizar: revise el log.")
