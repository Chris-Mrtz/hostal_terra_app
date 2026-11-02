"""
Datos de demostración para la presentación (y su eliminación).

    python manage.py cargar_demo               # crea los datos de ejemplo
    python manage.py cargar_demo --eliminar    # borra SOLO los datos de ejemplo (pide confirmación)
    python manage.py cargar_demo --eliminar --si
    python manage.py cargar_demo --reiniciar   # borra y vuelve a crear

Cómo se reconoce lo que es de demostración (para poder borrarlo sin tocar datos reales):
  * Habitaciones: número que empieza con "D-" (D-101, D-102, ...).
  * Huéspedes:    email que termina en @demo.hostalterra.cl.
  * Servicios:    nombre que termina en " (demo)".
  * Reservas, pagos, consumos y documentos se encuentran a partir de lo anterior.

Los datos se generan con las reglas reales del sistema (reserva -> confirmación -> documentos y firma
-> check-in -> consumos -> check-out -> pagos), con fechas relativas a HOY: últimos ~85 días y las
próximas semanas. Las reservas se crean con la sincronización a Booking.com desactivada, así que no
dejan registros en LogSincronizacion ni en la bitácora (tablas inmutables que no se pueden borrar).
Es repetible: la semilla es fija.
"""
import io
import random
from datetime import datetime, time, timedelta
from decimal import Decimal
from itertools import cycle

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError, Q, RestrictedError, Sum
from django.utils import timezone
from PIL import Image, ImageDraw

from gestion.models import (
    CanalOrigen, CategoriaServicio, ConsumoServicio, DocumentoHuesped, EstadoConsumo, EstadoPago, EstadoReserva,
    Habitacion, Huesped, MetodoPago, Pago, Reserva, ServicioSecundario, TipoArchivoHuesped, TipoDocumento,
    TipoHabitacion, TipoOperacion, EstadoLimpieza,
)

PREFIJO_HABITACION = "D-"
DOMINIO_HUESPED = "@demo.hostalterra.cl"
SUFIJO_SERVICIO = " (demo)"
PREFIJO_ID_BOOKING = "DEMO-BK-"
SEMILLA = 20261102

# numero, tipo, capacidad, precio por noche (CLP), limpieza
HABITACIONES = [
    ("D-101", TipoHabitacion.DOBLE, 2, 38000, EstadoLimpieza.LIMPIA),
    ("D-102", TipoHabitacion.DOBLE, 2, 38000, EstadoLimpieza.SUCIA),
    ("D-103", TipoHabitacion.MATRIMONIAL, 2, 42000, EstadoLimpieza.LIMPIA),
    ("D-104", TipoHabitacion.MATRIMONIAL, 2, 42000, EstadoLimpieza.LIMPIA),
    ("D-105", TipoHabitacion.DOBLE, 3, 48000, EstadoLimpieza.LIMPIA),
    ("D-106", TipoHabitacion.DOBLE, 2, 38000, EstadoLimpieza.MANTENIMIENTO),
]

# nombres, apellidos, tipo de documento, numero base (RUT: sin dígito verificador), nacionalidad, slug de email
HUESPEDES = [
    ("Camila", "Soto", TipoDocumento.RUT, 17234561, "Chilena", "camila.soto"),
    ("Matías", "Fuentes", TipoDocumento.RUT, 15678903, "Chilena", "matias.fuentes"),
    ("Valentina", "Rojas", TipoDocumento.RUT, 18901237, "Chilena", "valentina.rojas"),
    ("Diego", "Muñoz", TipoDocumento.RUT, 14325671, "Chilena", "diego.munoz"),
    ("Francisca", "Araya", TipoDocumento.RUT, 19456782, "Chilena", "francisca.araya"),
    ("Sebastián", "Vera", TipoDocumento.RUT, 16789014, "Chilena", "sebastian.vera"),
    ("Javiera", "Núñez", TipoDocumento.RUT, 20123458, "Chilena", "javiera.nunez"),
    ("Tomás", "Contreras", TipoDocumento.RUT, 13456780, "Chilena", "tomas.contreras"),
    ("Lucas", "Fernández", TipoDocumento.DNI, "30456789", "Argentina", "lucas.fernandez"),
    ("Anna", "Schmidt", TipoDocumento.PASAPORTE, "C01X00T47", "Alemana", "anna.schmidt"),
    ("Pierre", "Dubois", TipoDocumento.PASAPORTE, "19AB12345", "Francesa", "pierre.dubois"),
    ("Marina", "Costa", TipoDocumento.PASAPORTE, "FZ123456", "Brasileña", "marina.costa"),
]

# nombre, categoria, precio, es arriendo
SERVICIOS = [
    ("Mate de cerámica pintado", CategoriaServicio.ARTESANIA, 9500, False),
    ("Gorro de lana de oveja", CategoriaServicio.ARTESANIA, 12000, False),
    ("Imán de la Patagonia", CategoriaServicio.ARTESANIA, 2500, False),
    ("Carpa 2 personas (arriendo por día)", CategoriaServicio.CAMPING, 12000, True),
    ("Saco de dormir (arriendo por día)", CategoriaServicio.CAMPING, 5000, True),
    ("Linterna frontal (arriendo por día)", CategoriaServicio.CAMPING, 2000, True),
    ("Cartucho de gas butano", CategoriaServicio.CAMPING, 4500, False),
    ("Café de grano 250 g", CategoriaServicio.CAFETERIA, 6500, False),
    ("Té e infusión", CategoriaServicio.CAFETERIA, 1800, False),
    ("Sándwich de la casa", CategoriaServicio.CAFETERIA, 4800, False),
    ("Desayuno adicional", CategoriaServicio.CAFETERIA, 5500, False),
]


def _consultas():
    """Todo lo que es de demostración, en el orden en que debe borrarse."""
    huespedes = Huesped.objects.filter(email__iendswith=DOMINIO_HUESPED)
    habitaciones = Habitacion.objects.filter(numero__startswith=PREFIJO_HABITACION)
    servicios = ServicioSecundario.objects.filter(nombre_producto__endswith=SUFIJO_SERVICIO)
    reservas = Reserva.objects.filter(huesped__in=huespedes)
    return {
        "consumos": ConsumoServicio.objects.filter(Q(servicio__in=servicios) | Q(reserva__in=reservas)),
        "pagos": Pago.objects.filter(reserva__in=reservas),
        "documentos": DocumentoHuesped.objects.filter(huesped__in=huespedes),
        "reservas": reservas,
        "huéspedes": huespedes,
        "servicios": servicios,
        "habitaciones": habitaciones,
    }


def _con_hora(fecha, hora=12, minuto=0):
    """Fecha y hora locales, sin pasar del momento actual (un check-in "de hoy a las 14:00" no puede estar en el futuro)."""
    momento = timezone.make_aware(datetime.combine(fecha, time(hora, minuto)))
    return min(momento, timezone.now() - timedelta(minutes=1))


def _rut(cuerpo: int) -> str:
    texto = str(cuerpo)
    suma = sum(int(d) * f for d, f in zip(reversed(texto), cycle(range(2, 8))))
    resto = 11 - (suma % 11)
    dv = "K" if resto == 10 else "0" if resto == 11 else str(resto)
    return f"{texto}-{dv}"


def _png(texto: str) -> bytes:
    """Imagen PNG real (el sistema valida el contenido de los archivos) con una leyenda."""
    img = Image.new("RGB", (360, 200), "white")
    dibujo = ImageDraw.Draw(img)
    dibujo.rectangle([4, 4, 355, 195], outline="black")
    dibujo.text((16, 16), "DOCUMENTO DE DEMOSTRACION", fill="black")
    dibujo.text((16, 44), texto[:48], fill="black")
    salida = io.BytesIO()
    img.save(salida, "PNG")
    return salida.getvalue()


class Command(BaseCommand):
    help = "Carga (o elimina con --eliminar) datos de demostración identificables."

    def add_arguments(self, parser):
        parser.add_argument("--eliminar", action="store_true", help="Borra únicamente los datos de demostración.")
        parser.add_argument("--reiniciar", action="store_true", help="Borra los datos de demostración y los vuelve a crear.")
        parser.add_argument("--si", action="store_true", help="No pedir confirmación al eliminar (para scripts).")

    def handle(self, *args, **opciones):
        if opciones["eliminar"] or opciones["reiniciar"]:
            self._eliminar(opciones["si"] or opciones["reiniciar"])
            if opciones["eliminar"]:
                return
        existentes = {k: q.count() for k, q in _consultas().items() if k in ("habitaciones", "huéspedes", "servicios")}
        if any(existentes.values()):
            self.stdout.write(self.style.WARNING(
                f"Ya hay datos de demostración ({existentes}). No se cargó nada. "
                "Use --reiniciar para recrearlos o --eliminar para quitarlos."
            ))
            return
        with transaction.atomic():
            resumen = self._cargar()
        self.stdout.write(self.style.SUCCESS("Datos de demostración cargados:"))
        for clave, valor in resumen.items():
            self.stdout.write(f"  {clave}: {valor}")
        self.stdout.write("Para quitarlos: python manage.py cargar_demo --eliminar")

    # ------------------------------------------------------------------ eliminar
    def _eliminar(self, sin_confirmar: bool):
        consultas = _consultas()
        cuentas = {k: q.count() for k, q in consultas.items()}
        if not any(cuentas.values()):
            self.stdout.write("No hay datos de demostración que eliminar.")
            return
        self.stdout.write("Se eliminarán los datos de demostración:")
        for clave, n in cuentas.items():
            self.stdout.write(f"  {clave}: {n}")
        if not sin_confirmar:
            try:
                respuesta = input("Escriba 'si' para confirmar: ").strip().lower()
            except EOFError:
                raise CommandError("No hay entrada interactiva: use --si para confirmar.")
            if respuesta != "si":
                raise CommandError("Cancelado: no se eliminó nada.")
        try:
            with transaction.atomic():
                for clave, consulta in consultas.items():
                    consulta.delete()
        except (RestrictedError, ProtectedError) as exc:
            raise CommandError(
                "No se pudo eliminar: hay registros reales asociados a datos de demostración "
                f"(por ejemplo una reserva real en una habitación D-xxx). No se borró nada. Detalle: {exc}"
            )
        self.stdout.write(self.style.SUCCESS("Datos de demostración eliminados."))

    # ------------------------------------------------------------------ cargar
    def _cargar(self) -> dict:
        rng = random.Random(SEMILLA)
        hoy = timezone.localdate()
        admin = get_user_model().objects.filter(is_active=True, is_superuser=True).order_by("id").first()

        habitaciones = [
            Habitacion.objects.create(numero=n, tipo_habitacion=t, capacidad_plazas=c, precio_noche=p, estado_limpieza=e)
            for n, t, c, p, e in HABITACIONES
        ]

        huespedes = []
        for nombres, apellidos, tipo, numero, nacionalidad, slug in HUESPEDES:
            h = Huesped(
                nombres=nombres, apellidos=apellidos, tipo_documento=tipo, nacionalidad=nacionalidad,
                email=f"{slug}{DOMINIO_HUESPED}", telefono=f"+56 9 {rng.randint(1000, 9999)} {rng.randint(1000, 9999)}",
                fec_vencimiento_doc=hoy + timedelta(days=rng.randint(400, 1500)), consentimiento_ley=True,
            )
            h.asignar_documento(_rut(numero) if tipo == TipoDocumento.RUT else numero, tipo)
            h.save()
            DocumentoHuesped.crear(h, _png(f"{h.nombre_completo} - {tipo}"), TipoArchivoHuesped.DOCUMENTO_IDENTIDAD)
            huespedes.append(h)

        servicios = []
        arriendos = set()
        for nombre, categoria, precio, es_arriendo in SERVICIOS:
            s = ServicioSecundario.objects.create(
                nombre_producto=nombre + SUFIJO_SERVICIO, categoria=categoria, precio_unitario=precio,
                stock_disponible=60 if es_arriendo else 500,
            )
            servicios.append(s)
            if es_arriendo:
                arriendos.add(s.pk)
        ventas = [s for s in servicios if s.pk not in arriendos]
        alquilables = [s for s in servicios if s.pk in arriendos]

        # --- Estadías por habitación, sin solapes: [llegada, salida) -----------------
        estadias = []
        for hab in habitaciones:
            cursor = hoy - timedelta(days=rng.randint(80, 88))
            while cursor < hoy + timedelta(days=24):
                cursor += timedelta(days=rng.randint(0, 3))
                noches = rng.randint(1, 5)
                estadias.append((hab, cursor, cursor + timedelta(days=noches)))
                cursor += timedelta(days=noches)
        estadias.sort(key=lambda e: (e[1], e[0].numero))

        agenda = {h.pk: [] for h in huespedes}  # estadías ya asignadas a cada huésped
        cuenta_estados = {e.value: 0 for e in EstadoReserva}
        n_pagos = n_consumos = 0
        anulados = 0
        for n, (hab, inicio, fin) in enumerate(estadias, start=1):
            if fin <= hoy:
                estado = EstadoReserva.CANCELADA if rng.random() < 0.12 else EstadoReserva.CHECKOUT
            elif inicio <= hoy:
                estado = EstadoReserva.CHECKIN
            else:
                x = rng.random()
                estado = EstadoReserva.CONFIRMADA if x < 0.65 else EstadoReserva.PENDIENTE if x < 0.90 else EstadoReserva.CANCELADA
            canal = rng.choices([CanalOrigen.BOOKING, CanalOrigen.DIRECTA, CanalOrigen.WEB], weights=[45, 35, 20])[0]
            # Un mismo huésped no puede estar en dos habitaciones a la vez (estadías sin solape).
            libres = [h for h in huespedes if all(fin <= i or inicio >= f for i, f in agenda[h.pk])]
            huesped = rng.choice(libres or huespedes)
            agenda[huesped.pk].append((inicio, fin))

            r = Reserva(
                huesped=huesped, habitacion=hab, fecha_inicio=inicio, fecha_fin=fin, canal_origen=canal,
                cantidad_huespedes=rng.randint(1, hab.capacidad_plazas),
                usuario_crea=admin if canal == CanalOrigen.DIRECTA else None,
                id_externo_booking=f"{PREFIJO_ID_BOOKING}{n:04d}" if canal == CanalOrigen.BOOKING else None,
            )
            r.omitir_sincronizacion = True  # datos de ejemplo: no se avisa a Booking.com ni queda log inmutable
            r.save()

            if estado == EstadoReserva.CANCELADA:
                r.cancelar()
            elif estado != EstadoReserva.PENDIENTE:
                r.confirmar()

            if estado in (EstadoReserva.CHECKIN, EstadoReserva.CHECKOUT):
                DocumentoHuesped.crear(huesped, _png(f"Firma {r.codigo_reserva}"), TipoArchivoHuesped.FIRMA, reserva=r)
                r.registrar_checkin()
                Reserva.objects.filter(pk=r.pk).update(fecha_checkin=_con_hora(inicio, 14, rng.randint(0, 59)))

                # Consumos durante la estadía (antes del check-out: después la reserva ya no los admite).
                ultimo_dia = min(fin, hoy + timedelta(days=1))
                dias = max((ultimo_dia - inicio).days, 1)
                for _ in range(rng.choice([0, 0, 1, 1, 2, 3])):
                    fecha = _con_hora(inicio + timedelta(days=rng.randrange(dias)), rng.randint(8, 20), rng.randint(0, 59))
                    if alquilables and rng.random() < 0.25:
                        c = ConsumoServicio(reserva=r, servicio=rng.choice(alquilables), tipo_operacion=TipoOperacion.ARRIENDO,
                                            estado=EstadoConsumo.CONFIRMADO, cantidad=1, fecha_solicitud=fecha)
                        c.save()
                        if estado == EstadoReserva.CHECKOUT:
                            c.registrar_devolucion()
                            ConsumoServicio.objects.filter(pk=c.pk).update(fecha_devolucion=_con_hora(fin, 10, 0))
                    else:
                        ConsumoServicio(reserva=r, servicio=rng.choice(ventas), tipo_operacion=TipoOperacion.VENTA,
                                        estado=EstadoConsumo.CONFIRMADO, cantidad=rng.randint(1, 3), fecha_solicitud=fecha).save()
                    n_consumos += 1

                if estado == EstadoReserva.CHECKIN and rng.random() < 0.5:
                    ConsumoServicio(reserva=r, servicio=rng.choice(ventas), tipo_operacion=TipoOperacion.SOLICITUD_HUESPED,
                                    estado=EstadoConsumo.PENDIENTE, cantidad=1,
                                    fecha_solicitud=timezone.now() - timedelta(minutes=rng.randint(5, 90))).save()
                    n_consumos += 1

                if estado == EstadoReserva.CHECKOUT:
                    r.registrar_checkout()
                    Reserva.objects.filter(pk=r.pk).update(fecha_checkout=_con_hora(fin, 11, rng.randint(0, 59)))

            # --- Pagos (solo PAGADO cuenta como ingreso en los reportes) -------------
            total = Decimal(r.total_alojamiento) + (
                r.consumos.filter(estado__in=(EstadoConsumo.CONFIRMADO, EstadoConsumo.DEVUELTO)).aggregate(t=Sum("subtotal"))["t"] or 0
            )
            metodo = lambda: rng.choice([MetodoPago.EFECTIVO, MetodoPago.TARJETA, MetodoPago.TRANSFERENCIA])  # noqa: E731
            pagos = []
            if estado == EstadoReserva.CHECKOUT:
                if rng.random() < 0.4:
                    anticipo = int(total * Decimal("0.4"))
                    pagos.append((anticipo, _con_hora(inicio - timedelta(days=rng.randint(3, 15)), 10, 0)))
                    pagos.append((int(total) - anticipo, _con_hora(fin, 11, 30)))
                else:
                    pagos.append((int(total), _con_hora(fin, 11, 30)))
            elif estado == EstadoReserva.CHECKIN:
                pagos.append((int(total * Decimal("0.5")), _con_hora(inicio, 14, 30)))
            elif estado == EstadoReserva.CONFIRMADA and rng.random() < 0.5:
                dia = min(hoy - timedelta(days=rng.randint(0, 6)), inicio - timedelta(days=1))
                pagos.append((int(total * Decimal("0.3")), _con_hora(dia, 12, 0)))
            for monto, fecha_pago in pagos:
                if monto > 0:
                    Pago(reserva=r, monto_total=monto, metodo_pago=metodo(), estado_pago=EstadoPago.PAGADO, fecha_pago=fecha_pago).save()
                    n_pagos += 1
            if estado == EstadoReserva.CHECKOUT and anulados < 2 and rng.random() < 0.15:
                # Un cobro duplicado que se anula (muestra el estado ANULADO, que no cuenta como ingreso).
                duplicado = Pago(reserva=r, monto_total=int(total), metodo_pago=MetodoPago.TARJETA,
                                 estado_pago=EstadoPago.PAGADO, fecha_pago=_con_hora(fin, 11, 45))
                duplicado.save()
                duplicado.anular()
                anulados += 1
                n_pagos += 1
            cuenta_estados[estado.value] += 1

        # --- Ventas al público (sin reserva) en los últimos 40 días ---------------------
        n_publico = 0
        for _ in range(14):
            fecha = _con_hora(hoy - timedelta(days=rng.randint(0, 40)), rng.randint(9, 19), rng.randint(0, 59))
            ConsumoServicio(reserva=None, servicio=rng.choice(ventas), tipo_operacion=TipoOperacion.VENTA,
                            estado=EstadoConsumo.CONFIRMADO, cantidad=rng.randint(1, 2), fecha_solicitud=fecha).save()
            n_publico += 1

        ingresos = Pago.objects.filter(reserva__huesped__in=huespedes, estado_pago=EstadoPago.PAGADO).aggregate(t=Sum("monto_total"))["t"] or 0
        return {
            "habitaciones": len(habitaciones),
            "huéspedes": len(huespedes),
            "servicios": len(servicios),
            "reservas": f"{len(estadias)} ({', '.join(f'{k}: {v}' for k, v in cuenta_estados.items() if v)})",
            "pagos": f"{n_pagos} (ingresos pagados: ${int(ingresos):,})".replace(",", "."),
            "consumos de reservas": n_consumos,
            "ventas al público": n_publico,
        }
