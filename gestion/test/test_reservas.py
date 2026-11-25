"""
Pruebas del ciclo de vida de la reserva (CU-01, CU-03): máquina de estados, anti-overbooking,
capacidad, requisitos de check-in, check-out con retención (Ley 21.719) y patrón Observer.
Casos del plan: CP-RES-01 a CP-RES-17 (docs/plan_y_resultados_pruebas.md).
"""
import io
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from PIL import Image

from ..models import (
    DocumentoHuesped, EstadoLimpieza, EstadoReserva, Habitacion, Huesped, LogSincronizacion, Reserva, TipoArchivoHuesped,
)
from ..services import realizar_checkin, realizar_checkout

User = get_user_model()


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, "PNG")
    return buf.getvalue()


def huesped_completo(doc="11.111.111-1") -> Huesped:
    """Huésped con todo lo que exige el check-in salvo la firma (que va por reserva)."""
    h = Huesped(nombres="Ana", apellidos="Test", nacionalidad="Chile", email="a@b.cl")
    h.asignar_documento(doc, "RUT")
    h.registrar_consentimiento()
    h.save()
    DocumentoHuesped.crear(h, png(), TipoArchivoHuesped.DOCUMENTO_IDENTIDAD)
    return h


class BaseReserva(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hab = Habitacion.objects.create(numero="101", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=40000)
        cls.huesped = Huesped.objects.create(nombres="Juan", apellidos="Pérez", nacionalidad="Chile", email="j@p.cl")
        cls.ini = date.today() + timedelta(days=10)

    def reservar(self, desde=0, noches=3, hab=None, **extra):
        inicio = self.ini + timedelta(days=desde)
        return Reserva.objects.create(
            huesped=extra.pop("huesped", self.huesped), habitacion=hab or self.hab,
            fecha_inicio=inicio, fecha_fin=inicio + timedelta(days=noches), cantidad_huespedes=extra.pop("personas", 1),
            **extra,
        )


class MaquinaEstadosTests(BaseReserva):
    def test_nace_pendiente_y_confirma(self):
        r = self.reservar()
        self.assertEqual(r.estado_reserva, EstadoReserva.PENDIENTE)
        r.confirmar()
        r.refresh_from_db()
        self.assertEqual(r.estado_reserva, EstadoReserva.CONFIRMADA)

    def test_transiciones_invalidas_desde_estados_finales(self):
        r = self.reservar()
        r.cancelar()
        for destino in (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA, EstadoReserva.CHECKIN):
            r = Reserva.objects.get(pk=r.pk)
            r.estado_reserva = destino
            with self.subTest(destino=destino), self.assertRaisesMessage(ValidationError, "Transición inválida"):
                r.save()

    def test_confirmada_no_vuelve_a_pendiente(self):
        r = self.reservar()
        r.confirmar()
        r = Reserva.objects.get(pk=r.pk)
        r.estado_reserva = EstadoReserva.PENDIENTE
        with self.assertRaisesMessage(ValidationError, "Transición inválida"):
            r.save()

    def test_no_se_crea_directo_en_checkin(self):
        with self.assertRaises(ValidationError):
            self.reservar(estado_reserva=EstadoReserva.CHECKIN)

    def test_fechas_invertidas_o_iguales(self):
        for noches in (0, -2):
            with self.subTest(noches=noches), self.assertRaises(ValidationError):
                self.reservar(noches=noches)


class OverbookingTests(BaseReserva):
    def setUp(self):
        self.base = self.reservar(desde=0, noches=5)  # [día 0, día 5)

    def test_bordes_no_chocan(self):
        self.reservar(desde=5, noches=2)   # llega el día que el otro sale
        self.reservar(desde=-3, noches=3)  # sale el día que el otro llega

    def test_cruces_se_rechazan(self):
        for desde, noches in ((-1, 2), (4, 3), (1, 2), (-2, 10), (0, 5)):
            with self.subTest(desde=desde, noches=noches), self.assertRaisesMessage(ValidationError, "Overbooking"):
                self.reservar(desde=desde, noches=noches)

    def test_cancelar_libera_las_fechas(self):
        self.base.cancelar()
        self.reservar(desde=0, noches=5)

    def test_otra_habitacion_no_choca(self):
        otra = Habitacion.objects.create(numero="102", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=1)
        self.reservar(desde=0, noches=5, hab=otra)

    def test_modificar_fechas_hacia_un_choque(self):
        r = self.reservar(desde=10, noches=2)
        r.fecha_inicio, r.fecha_fin = self.ini + timedelta(days=3), self.ini + timedelta(days=6)
        with self.assertRaisesMessage(ValidationError, "Overbooking"):
            r.save()

    def test_habitacion_no_disponible(self):
        cerrada = Habitacion.objects.create(numero="103", tipo_habitacion="DOBLE", capacidad_plazas=2,
                                            precio_noche=1, disponible=False)
        with self.assertRaises(ValidationError):
            self.reservar(hab=cerrada)


class CapacidadTests(BaseReserva):
    def test_capacidad_maxima_y_excedida(self):
        self.reservar(personas=2)
        with self.assertRaisesMessage(ValidationError, "admite 2"):
            self.reservar(desde=20, personas=3)


class CheckinCheckoutTests(BaseReserva):
    def test_checkin_sin_requisitos_lista_lo_que_falta(self):
        r = self.reservar(desde=-10)  # llegada hoy
        with self.assertRaises(ValidationError) as ctx:
            r.registrar_checkin()
        texto = str(ctx.exception)
        for falta in ("consentimiento", "número de documento", "escaneo", "firma"):
            self.assertIn(falta, texto)

    def test_checkin_antes_de_la_fecha_de_llegada(self):
        r = self.reservar(desde=0, huesped=huesped_completo())
        with self.assertRaisesMessage(ValidationError, "fecha de llegada"):
            realizar_checkin(r, png(), None)

    def test_checkin_es_atomico_si_falla_no_queda_la_firma(self):
        r = self.reservar(desde=0, huesped=huesped_completo())  # llegada futura -> falla
        with self.assertRaises(ValidationError):
            realizar_checkin(r, png(), None)
        self.assertFalse(r.documentos.filter(tipo=TipoArchivoHuesped.FIRMA).exists())

    def test_flujo_completo_checkin_checkout_y_retencion(self):
        h = huesped_completo()
        r = self.reservar(desde=-10, noches=2, huesped=h)  # llega hoy
        realizar_checkin(r, png(), None)
        r.refresh_from_db()
        self.assertEqual(r.estado_reserva, EstadoReserva.CHECKIN)
        self.assertIsNotNone(r.fecha_checkin)

        realizar_checkout(Reserva.objects.get(pk=r.pk), None)
        r.refresh_from_db()
        h.refresh_from_db()
        self.assertEqual(r.estado_reserva, EstadoReserva.CHECKOUT)
        self.assertGreaterEqual(h.fecha_retencion_max, timezone.localdate() + timedelta(days=365))

    def test_checkout_deja_la_habitacion_sucia(self):
        r = self.reservar(desde=-10, noches=2, huesped=huesped_completo())
        realizar_checkin(r, png(), None)
        realizar_checkout(Reserva.objects.get(pk=r.pk), None)
        r.habitacion.refresh_from_db()
        self.assertEqual(r.habitacion.estado_limpieza, EstadoLimpieza.SUCIA)

    def test_checkout_no_pisa_el_mantenimiento(self):
        r = self.reservar(desde=-10, noches=2, huesped=huesped_completo())
        realizar_checkin(r, png(), None)
        Habitacion.objects.filter(pk=r.habitacion_id).update(estado_limpieza=EstadoLimpieza.MANTENIMIENTO)
        realizar_checkout(Reserva.objects.get(pk=r.pk), None)
        r.habitacion.refresh_from_db()
        self.assertEqual(r.habitacion.estado_limpieza, EstadoLimpieza.MANTENIMIENTO)

    def test_checkout_sin_checkin(self):
        r = self.reservar()
        with self.assertRaisesMessage(ValidationError, "Transición inválida"):
            r.registrar_checkout()


class ObserverBookingTests(BaseReserva):
    def test_crear_y_cancelar_notifican_a_booking(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.reservar()
        with self.captureOnCommitCallbacks(execute=True):
            r.cancelar()
        self.assertEqual(LogSincronizacion.objects.filter(reserva=r, direccion="SALIDA").count(), 2)

    def test_cambio_desde_booking_no_se_reenvia(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = Reserva(huesped=self.huesped, habitacion=self.hab, fecha_inicio=self.ini,
                        fecha_fin=self.ini + timedelta(days=1))
            r.omitir_sincronizacion = True
            r.save()
        self.assertFalse(LogSincronizacion.objects.filter(reserva=r, direccion="SALIDA").exists())

    def test_reserva_invalida_no_notifica(self):
        self.reservar()
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            with self.assertRaises(ValidationError):
                self.reservar()  # overbooking
        self.assertEqual(callbacks, [])
