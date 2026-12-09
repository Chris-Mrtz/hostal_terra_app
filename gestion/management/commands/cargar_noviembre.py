"""
Traspaso de las 20 reservas de noviembre de 2026 anotadas en papel (datos de ejemplo identificables).

    python manage.py cargar_noviembre               # crea las 20 reservas (completadas y pagadas)
    python manage.py cargar_noviembre --eliminar    # borra SOLO estas reservas, sus huéspedes, pagos y documentos
    python manage.py cargar_noviembre --eliminar --si

Cómo se reconoce lo cargado para poder borrarlo sin tocar datos reales:
  * Huéspedes: email que termina en @registro-nov2026.cl (reservas, pagos y documentos salen de ahí).
  * Las habitaciones son las reales del hostal: se crean solo si faltan y NO se borran al eliminar.

Las reservas se crean con las reglas reales (reserva -> confirmación -> documento y firma -> check-in ->
check-out -> pago) y con la sincronización desactivada: no se envía ningún correo ni se avisa a Booking.com, y
no quedan registros en las tablas inmutables (LogSincronizacion, bitácora, envíos de enlace).
"""
import random
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError, RestrictedError

from gestion.models import (
    CanalOrigen, DocumentoHuesped, EstadoPago, Habitacion, Huesped, MetodoPago, Pago, Reserva,
    TipoArchivoHuesped, TipoDocumento, TipoHabitacion,
)

from .cargar_demo import _con_hora, _png, _rut

DOMINIO_HUESPED = "@registro-nov2026.cl"
ANIO, MES = 2026, 11
SEMILLA = 20261109

# numero, tipo, capacidad, precio por noche (CLP)
HABITACIONES = [
    ("102", TipoHabitacion.MATRIMONIAL, 2, 42990),
    ("104", TipoHabitacion.MATRIMONIAL, 2, 42990),
    ("106", TipoHabitacion.MATRIMONIAL, 2, 42990),
    ("108", TipoHabitacion.DOBLE, 2, 58990),
    ("110", TipoHabitacion.DOBLE, 2, 58990),
    ("112", TipoHabitacion.DOBLE, 2, 58990),
]

D, W = CanalOrigen.DIRECTA, CanalOrigen.WEB
RUT, PAS, DNI = TipoDocumento.RUT, TipoDocumento.PASAPORTE, TipoDocumento.DNI
# nombres, apellidos, tipo, documento (RUT: sin dígito verificador), nacionalidad, slug de email,
# habitación, día de llegada, día de salida, canal, método de pago (None = según nacionalidad)
RESERVAS = [
    ("Pierre", "Dubois", PAS, "20CD45678", "Francia", "pierre.dubois", "104", 1, 4, W, None),
    ("Anna", "Schmidt", PAS, "C02K81M45", "Alemania", "anna.schmidt", "102", 2, 5, W, None),
    ("Lucas", "Fernández", DNI, "31456722", "Argentina", "lucas.fernandez", "106", 3, 6, W, None),
    ("Oliver", "Clarke", PAS, "PA2849113", "Australia", "oliver.clarke", "108", 5, 9, D, MetodoPago.EFECTIVO),
    ("Javiera", "Núñez", RUT, 20456731, "Chile", "javiera.nunez", "110", 6, 8, D, None),
    ("Camila", "Soto", RUT, 16457812, "Chile", "camila.soto", "102", 7, 9, D, None),
    ("Valentina", "Rojas", RUT, 18345621, "Chile", "valentina.rojas", "104", 8, 10, D, None),
    ("Diego", "Muñoz", RUT, 13987456, "Chile", "diego.munoz", "106", 10, 12, D, None),
    ("Francisca", "Araya", RUT, 19654328, "Chile", "francisca.araya", "108", 11, 13, D, None),
    ("Ethan", "Miller", PAS, "563219874", "Estados Unidos", "ethan.miller", "102", 12, 16, W, None),
    ("Kenji", "Tanaka", PAS, "TK8412657", "Japón", "kenji.tanaka", "110", 13, 18, W, None),
    ("Lucía", "Navarro", PAS, "XDA417253", "España", "lucia.navarro", "104", 14, 17, W, None),
    ("Jan", "de Vries", PAS, "NX7K2C9L4", "Países Bajos", "jan.devries", "106", 15, 19, W, None),
    ("Giulia", "Ferrari", PAS, "YB4417289", "Italia", "giulia.ferrari", "108", 17, 20, W, None),
    ("Noa", "Levi", PAS, "38291746", "Israel", "noa.levi", "112", 20, 25, D, MetodoPago.EFECTIVO),
    ("Marina", "Costa", PAS, "GH654321", "Brasil", "marina.costa", "102", 21, 24, W, None),
    ("Sebastián", "Vera", RUT, 17123459, "Chile", "sebastian.vera", "108", 22, 24, D, None),
    ("Sophie", "Tremblay", PAS, "GA428731", "Canadá", "sophie.tremblay", "106", 24, 28, W, None),
    ("Tomás", "Contreras", RUT, 14876325, "Chile", "tomas.contreras", "110", 25, 27, D, None),
    ("Matías", "Fuentes", RUT, 15234987, "Chile", "matias.fuentes", "102", 27, 29, D, None),
]


def _huespedes():
    return Huesped.objects.filter(email__iendswith=DOMINIO_HUESPED)


class Command(BaseCommand):
    help = "Carga (o elimina con --eliminar) las 20 reservas de noviembre de 2026 traspasadas desde papel."

    def add_arguments(self, parser):
        parser.add_argument("--eliminar", action="store_true", help="Borra únicamente lo cargado por este comando.")
        parser.add_argument("--si", action="store_true", help="No pedir confirmación al eliminar (para scripts).")

    def handle(self, *args, **opciones):
        if opciones["eliminar"]:
            return self._eliminar(opciones["si"])
        if _huespedes().exists():
            self.stdout.write(self.style.WARNING(
                "Las reservas de noviembre ya están cargadas. No se cargó nada. "
                "Use --eliminar para quitarlas y vuelva a ejecutar."
            ))
            return
        try:
            with transaction.atomic():
                resumen = self._cargar()
        except ValidationError as exc:
            raise CommandError(f"No se cargó nada: {exc}")
        self.stdout.write(self.style.SUCCESS("Reservas de noviembre cargadas:"))
        for clave, valor in resumen.items():
            self.stdout.write(f"  {clave}: {valor}")

    # ------------------------------------------------------------------ eliminar
    def _eliminar(self, sin_confirmar: bool):
        huespedes = _huespedes()
        reservas = Reserva.objects.filter(huesped__in=huespedes)
        cuentas = {"reservas": reservas.count(), "huéspedes": huespedes.count()}
        if not any(cuentas.values()):
            self.stdout.write("No hay reservas de noviembre que eliminar.")
            return
        self.stdout.write(f"Se eliminarán: {cuentas['reservas']} reservas y {cuentas['huéspedes']} huéspedes (con sus pagos y documentos).")
        if not sin_confirmar:
            try:
                respuesta = input("Escriba 'si' para confirmar: ").strip().lower()
            except EOFError:
                raise CommandError("No hay entrada interactiva: use --si para confirmar.")
            if respuesta != "si":
                raise CommandError("Cancelado: no se eliminó nada.")
        try:
            with transaction.atomic():
                Pago.objects.filter(reserva__in=reservas).delete()
                DocumentoHuesped.objects.filter(huesped__in=huespedes).delete()
                reservas.delete()
                huespedes.delete()
        except (RestrictedError, ProtectedError) as exc:
            raise CommandError(f"No se pudo eliminar: hay registros asociados (por ejemplo consumos). No se borró nada. Detalle: {exc}")
        self.stdout.write(self.style.SUCCESS("Reservas de noviembre eliminadas."))

    # ------------------------------------------------------------------ cargar
    def _cargar(self) -> dict:
        rng = random.Random(SEMILLA)
        hoy = date.today()
        admin = get_user_model().objects.filter(is_active=True, is_superuser=True).order_by("id").first()

        habitaciones, limpieza_original = {}, {}
        for numero, tipo, capacidad, precio in HABITACIONES:
            hab, _ = Habitacion.objects.get_or_create(
                numero=numero, defaults={"tipo_habitacion": tipo, "capacidad_plazas": capacidad, "precio_noche": precio},
            )
            habitaciones[numero] = hab
            limpieza_original[hab.pk] = hab.estado_limpieza

        chilenos = 0
        total_ingresos = noches_totales = 0
        for nombres, apellidos, tipo, documento, nacionalidad, slug, numero, dia_in, dia_out, canal, metodo in RESERVAS:
            inicio, fin = date(ANIO, MES, dia_in), date(ANIO, MES, dia_out)
            if metodo is None:  # chilenos alternan efectivo y transferencia; extranjeros por la web pagan con tarjeta
                if nacionalidad == "Chile":
                    metodo = (MetodoPago.EFECTIVO, MetodoPago.TRANSFERENCIA)[chilenos % 2]
                    chilenos += 1
                else:
                    metodo = MetodoPago.TARJETA
            h = Huesped(
                nombres=nombres, apellidos=apellidos, tipo_documento=tipo, nacionalidad=nacionalidad,
                email=f"{slug}{DOMINIO_HUESPED}", telefono=f"+56 9 {rng.randint(1000, 9999)} {rng.randint(1000, 9999)}",
                fec_vencimiento_doc=hoy + timedelta(days=rng.randint(400, 1500)), consentimiento_ley=True,
            )
            h.asignar_documento(_rut(documento) if tipo == RUT else documento, tipo)
            h.save()
            DocumentoHuesped.crear(h, _png(f"{h.nombre_completo} - {tipo}"), TipoArchivoHuesped.DOCUMENTO_IDENTIDAD)

            r = Reserva(
                huesped=h, habitacion=habitaciones[numero], fecha_inicio=inicio, fecha_fin=fin, canal_origen=canal,
                cantidad_huespedes=rng.randint(1, 2), usuario_crea=admin if canal == CanalOrigen.DIRECTA else None,
            )
            r.omitir_sincronizacion = True  # sin correos, sin Booking y sin registros inmutables
            r.save()
            r.confirmar()
            DocumentoHuesped.crear(h, _png(f"Firma {r.codigo_reserva}"), TipoArchivoHuesped.FIRMA, reserva=r)
            r.registrar_checkin()
            Reserva.objects.filter(pk=r.pk).update(fecha_checkin=_con_hora(inicio, 14, rng.randint(0, 59)))
            r.registrar_checkout()
            Reserva.objects.filter(pk=r.pk).update(fecha_checkout=_con_hora(fin, 11, rng.randint(0, 59)))

            monto = int(Decimal(r.total_alojamiento))
            Pago(reserva=r, monto_total=monto, metodo_pago=metodo, estado_pago=EstadoPago.PAGADO,
                 fecha_pago=_con_hora(fin, 11, 30)).save()
            total_ingresos += monto
            noches_totales += (fin - inicio).days

        # El check-out deja las habitaciones "por limpiar"; se devuelve el estado real que tenían.
        for pk, estado in limpieza_original.items():
            Habitacion.objects.filter(pk=pk).update(estado_limpieza=estado)

        return {
            "reservas": f"{len(RESERVAS)} (todas con check-out y pago)",
            "canales": f"{sum(1 for x in RESERVAS if x[9] == D)} directas, {sum(1 for x in RESERVAS if x[9] == W)} web",
            "nacionalidad": f"{sum(1 for x in RESERVAS if x[4] == 'Chile')} chilena, {sum(1 for x in RESERVAS if x[4] != 'Chile')} extranjera",
            "noches": noches_totales,
            "ingresos": f"${total_ingresos:,}".replace(",", "."),
        }
