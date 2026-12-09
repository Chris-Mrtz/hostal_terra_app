"""
Traspaso de las reservas de noviembre de 2026 anotadas en papel (20, ya completadas y pagadas) y carga de
12 reservas futuras de diciembre de 2026 (datos de ejemplo identificables).

    python manage.py cargar_noviembre               # crea lo que falte: noviembre y/o diciembre
    python manage.py cargar_noviembre --eliminar    # borra SOLO estas reservas, sus huéspedes, pagos y documentos
    python manage.py cargar_noviembre --eliminar --si

Cómo se reconoce lo cargado para poder borrarlo sin tocar datos reales:
  * Huéspedes de noviembre: email que termina en @registro-nov2026.cl.
  * Huéspedes de diciembre: email que termina en @registro-dic2026.cl.
    Las reservas, pagos y documentos salen de esos huéspedes.
  * Las habitaciones son las reales del hostal: se crean solo si faltan y NO se borran al eliminar.

Cada bloque se carga una sola vez: si noviembre ya está cargado, volver a ejecutar el comando agrega solo
diciembre (y viceversa). Todo se carga en una única transacción: si algo falla, no se carga nada.

Las reservas de noviembre se crean con las reglas reales (reserva -> confirmación -> documento y firma ->
check-in -> check-out -> pago). Las de diciembre son FUTURAS: quedan PENDIENTES o CONFIRMADAS (algunas con un
anticipo del 30 %), sin check-in ni check-out. Por eso OCUPAN las fechas en el calendario y en la
disponibilidad del sitio público, y el comando falla (sin cargar nada) si chocan con una reserva existente.
La sincronización va desactivada: no se envía ningún correo ni se avisa a Booking.com, y no quedan registros
en las tablas inmutables (LogSincronizacion, bitácora, envíos de enlace).
"""
import random
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError, Q, RestrictedError

from gestion.models import (
    CanalOrigen, DocumentoHuesped, EstadoPago, EstadoReserva, Habitacion, Huesped, MetodoPago, Pago, Reserva,
    TipoArchivoHuesped, TipoDocumento, TipoHabitacion,
)

from .cargar_demo import _con_hora, _png, _rut

DOMINIO_HUESPED = "@registro-nov2026.cl"
DOMINIO_DICIEMBRE = "@registro-dic2026.cl"
ANIO, MES = 2026, 11
SEMILLA = 20261109
SEMILLA_DICIEMBRE = 20261209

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

CONF, PEND = EstadoReserva.CONFIRMADA, EstadoReserva.PENDIENTE
# Reservas FUTURAS de diciembre de 2026 (el día de salida nunca pasa del 31). Mismas columnas que RESERVAS, más:
# estado (CONFIRMADA o PENDIENTE) y si dejó un anticipo del 30 % (solo en las confirmadas).
# El método del anticipo es transferencia para chilenos y tarjeta para extranjeros (nunca efectivo: no pasa por caja).
RESERVAS_DICIEMBRE = [
    ("Léa", "Martin", PAS, "21FA83407", "Francia", "lea.martin", "102", 12, 15, W, CONF, True),
    ("Felipe", "Vargas", RUT, 12876543, "Chile", "felipe.vargas", "104", 12, 16, D, CONF, False),
    ("Hannah", "Weber", PAS, "C4TN90271", "Alemania", "hannah.weber", "106", 13, 17, W, CONF, True),
    ("Martín", "Gómez", DNI, "33218946", "Argentina", "martin.gomez", "108", 14, 18, W, CONF, True),
    ("Emily", "Johnson", PAS, "571904882", "Estados Unidos", "emily.johnson", "110", 15, 19, W, CONF, False),
    ("Paula", "Ibáñez", RUT, 17654209, "Chile", "paula.ibanez", "112", 16, 20, D, PEND, False),
    ("Marco", "Bianchi", PAS, "YA7701385", "Italia", "marco.bianchi", "102", 18, 22, W, CONF, False),
    ("Carolina", "Pizarro", RUT, 19345876, "Chile", "carolina.pizarro", "104", 19, 23, D, CONF, True),
    ("Lucas", "Almeida", PAS, "FG702418", "Brasil", "lucas.almeida", "106", 20, 26, W, CONF, True),
    ("Elena", "Ruiz", PAS, "PAB550391", "España", "elena.ruiz", "108", 22, 26, W, PEND, False),
    ("Nicolás", "Herrera", RUT, 15908271, "Chile", "nicolas.herrera", "110", 26, 30, D, CONF, False),
    ("Grace", "Campbell", PAS, "GB4417620", "Canadá", "grace.campbell", "102", 27, 31, W, CONF, True),
]


def _huespedes(*dominios):
    """Huéspedes de los dominios dados (por defecto, los de noviembre y diciembre)."""
    filtro = Q()
    for dominio in dominios or (DOMINIO_HUESPED, DOMINIO_DICIEMBRE):
        filtro |= Q(email__iendswith=dominio)
    return Huesped.objects.filter(filtro)


def _crear_huesped(rng, hoy, dominio, nombres, apellidos, tipo, documento, nacionalidad, slug) -> Huesped:
    """Huésped de ejemplo con su documento cifrado y el escaneo de identidad (el orden de las llamadas a rng no cambia)."""
    h = Huesped(
        nombres=nombres, apellidos=apellidos, tipo_documento=tipo, nacionalidad=nacionalidad,
        email=f"{slug}{dominio}", telefono=f"+56 9 {rng.randint(1000, 9999)} {rng.randint(1000, 9999)}",
        fec_vencimiento_doc=hoy + timedelta(days=rng.randint(400, 1500)), consentimiento_ley=True,
    )
    h.asignar_documento(_rut(documento) if tipo == RUT else documento, tipo)
    h.save()
    DocumentoHuesped.crear(h, _png(f"{h.nombre_completo} - {tipo}"), TipoArchivoHuesped.DOCUMENTO_IDENTIDAD)
    return h


def _asegurar_habitaciones() -> dict:
    """Habitaciones reales: se crean solo si faltan. Devuelve {numero: Habitacion}."""
    habitaciones = {}
    for numero, tipo, capacidad, precio in HABITACIONES:
        habitaciones[numero], _ = Habitacion.objects.get_or_create(
            numero=numero, defaults={"tipo_habitacion": tipo, "capacidad_plazas": capacidad, "precio_noche": precio},
        )
    return habitaciones


class Command(BaseCommand):
    help = (
        "Carga (o elimina con --eliminar) las 20 reservas de noviembre de 2026 traspasadas desde papel "
        "y las 12 reservas futuras de diciembre de 2026."
    )

    def add_arguments(self, parser):
        parser.add_argument("--eliminar", action="store_true", help="Borra únicamente lo cargado por este comando.")
        parser.add_argument("--si", action="store_true", help="No pedir confirmación al eliminar (para scripts).")

    def handle(self, *args, **opciones):
        if opciones["eliminar"]:
            return self._eliminar(opciones["si"])
        bloques = [
            ("noviembre", DOMINIO_HUESPED, self._cargar),
            ("diciembre", DOMINIO_DICIEMBRE, self._cargar_diciembre),
        ]
        pendientes = []
        for nombre, dominio, cargar in bloques:
            if _huespedes(dominio).exists():
                self.stdout.write(self.style.WARNING(
                    f"Las reservas de {nombre} ya están cargadas: se omiten. Use --eliminar para quitarlas todas y vuelva a ejecutar."
                ))
            else:
                pendientes.append((nombre, cargar))
        if not pendientes:
            return
        resumenes = []
        try:
            with transaction.atomic():  # una sola transacción: si diciembre choca con otra reserva, tampoco se carga noviembre
                for nombre, cargar in pendientes:
                    resumenes.append((nombre, cargar()))
        except ValidationError as exc:
            raise CommandError(f"No se cargó nada: {exc}")
        for nombre, resumen in resumenes:
            self.stdout.write(self.style.SUCCESS(f"Reservas de {nombre} cargadas:"))
            for clave, valor in resumen.items():
                self.stdout.write(f"  {clave}: {valor}")

    # ------------------------------------------------------------------ eliminar
    def _eliminar(self, sin_confirmar: bool):
        huespedes = _huespedes()
        reservas = Reserva.objects.filter(huesped__in=huespedes)
        cuentas = {"reservas": reservas.count(), "huéspedes": huespedes.count()}
        if not any(cuentas.values()):
            self.stdout.write("No hay reservas de noviembre ni de diciembre que eliminar.")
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
        self.stdout.write(self.style.SUCCESS("Reservas de noviembre y diciembre eliminadas."))

    # ------------------------------------------------------------------ cargar
    def _cargar(self) -> dict:
        rng = random.Random(SEMILLA)
        hoy = date.today()
        admin = get_user_model().objects.filter(is_active=True, is_superuser=True).order_by("id").first()

        habitaciones = _asegurar_habitaciones()
        limpieza_original = {hab.pk: hab.estado_limpieza for hab in habitaciones.values()}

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
            h = _crear_huesped(rng, hoy, DOMINIO_HUESPED, nombres, apellidos, tipo, documento, nacionalidad, slug)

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

    def _cargar_diciembre(self) -> dict:
        """Reservas futuras: PENDIENTES o CONFIRMADAS (algunas con anticipo), sin check-in ni check-out."""
        rng = random.Random(SEMILLA_DICIEMBRE)
        hoy = date.today()
        admin = get_user_model().objects.filter(is_active=True, is_superuser=True).order_by("id").first()
        habitaciones = _asegurar_habitaciones()

        noches_totales = anticipos = 0
        for nombres, apellidos, tipo, documento, nacionalidad, slug, numero, dia_in, dia_out, canal, estado, con_anticipo in RESERVAS_DICIEMBRE:
            inicio, fin = date(ANIO, 12, dia_in), date(ANIO, 12, dia_out)
            h = _crear_huesped(rng, hoy, DOMINIO_DICIEMBRE, nombres, apellidos, tipo, documento, nacionalidad, slug)

            r = Reserva(
                huesped=h, habitacion=habitaciones[numero], fecha_inicio=inicio, fecha_fin=fin, canal_origen=canal,
                cantidad_huespedes=rng.randint(1, 2), usuario_crea=admin if canal == CanalOrigen.DIRECTA else None,
            )
            r.omitir_sincronizacion = True  # sin correos con el enlace de check-in, sin Booking y sin registros inmutables
            r.save()
            if estado == EstadoReserva.CONFIRMADA:
                r.confirmar()
                if con_anticipo:
                    monto = int(Decimal(r.total_alojamiento) * Decimal("0.3"))
                    metodo = MetodoPago.TRANSFERENCIA if nacionalidad == "Chile" else MetodoPago.TARJETA
                    dia = min(hoy - timedelta(days=rng.randint(0, 6)), inicio - timedelta(days=1))
                    Pago(reserva=r, monto_total=monto, metodo_pago=metodo, estado_pago=EstadoPago.PAGADO,
                         fecha_pago=_con_hora(dia, 12, 0)).save()
                    anticipos += monto
            noches_totales += (fin - inicio).days

        confirmadas = sum(1 for x in RESERVAS_DICIEMBRE if x[10] == EstadoReserva.CONFIRMADA)
        return {
            "reservas": f"{len(RESERVAS_DICIEMBRE)} futuras ({confirmadas} confirmadas, {len(RESERVAS_DICIEMBRE) - confirmadas} pendientes)",
            "canales": f"{sum(1 for x in RESERVAS_DICIEMBRE if x[9] == D)} directas, {sum(1 for x in RESERVAS_DICIEMBRE if x[9] == W)} web",
            "nacionalidad": f"{sum(1 for x in RESERVAS_DICIEMBRE if x[4] == 'Chile')} chilena, {sum(1 for x in RESERVAS_DICIEMBRE if x[4] != 'Chile')} extranjera",
            "noches": noches_totales,
            "anticipos": f"${anticipos:,}".replace(",", "."),
        }
