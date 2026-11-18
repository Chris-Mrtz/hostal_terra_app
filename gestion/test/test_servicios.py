"""
Pruebas de servicios secundarios y stock (CU-05): descuento atómico al confirmar, stock insuficiente,
devolución de arriendos, máquina de estados del consumo e inmutabilidad de un consumo cerrado.
Casos del plan: CP-SRV-01 a CP-SRV-10 (docs/plan_y_resultados_pruebas.md).
"""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import ConsumoServicio, EstadoConsumo, Habitacion, Huesped, Reserva, ServicioSecundario

User = get_user_model()


class BaseServicio(TestCase):
    def setUp(self):
        self.servicio = ServicioSecundario.objects.create(
            nombre_producto="Carpa 2p", categoria="CAMPING", precio_unitario=8000, stock_disponible=3,
        )

    def consumo(self, cantidad=1, tipo="VENTA", estado=EstadoConsumo.PENDIENTE, **extra):
        return ConsumoServicio.objects.create(servicio=self.servicio, cantidad=cantidad, tipo_operacion=tipo,
                                              estado=estado, **extra)

    def stock(self):
        self.servicio.refresh_from_db()
        return self.servicio.stock_disponible


class StockTests(BaseServicio):
    def test_pendiente_no_descuenta_y_confirmar_si(self):
        c = self.consumo(cantidad=2)
        self.assertEqual(self.stock(), 3)
        c.confirmar()
        self.assertEqual(self.stock(), 1)
        self.assertEqual(c.subtotal, 16000)  # precio × cantidad, calculado en el servidor

    def test_confirmar_dos_veces_no_descuenta_dos_veces(self):
        c = self.consumo(cantidad=1, estado=EstadoConsumo.CONFIRMADO)
        c = ConsumoServicio.objects.get(pk=c.pk)
        c.save()  # guardar de nuevo un consumo ya confirmado
        self.assertEqual(self.stock(), 2)

    def test_stock_exacto_y_stock_insuficiente(self):
        self.consumo(cantidad=3, estado=EstadoConsumo.CONFIRMADO)  # deja el stock en 0 (borde)
        self.assertEqual(self.stock(), 0)
        with self.assertRaisesMessage(ValidationError, "Stock insuficiente"):
            self.consumo(cantidad=1, estado=EstadoConsumo.CONFIRMADO)
        self.assertEqual(self.stock(), 0)  # el intento fallido no altera el stock

    def test_devolucion_de_arriendo_repone_stock(self):
        c = self.consumo(cantidad=2, tipo="ARRIENDO", estado=EstadoConsumo.CONFIRMADO)
        c = ConsumoServicio.objects.get(pk=c.pk)
        c.registrar_devolucion()
        self.assertEqual(self.stock(), 3)
        self.assertIsNotNone(c.fecha_devolucion)

    def test_una_venta_no_se_devuelve(self):
        c = self.consumo(estado=EstadoConsumo.CONFIRMADO)
        c = ConsumoServicio.objects.get(pk=c.pk)
        with self.assertRaises(ValidationError):
            c.registrar_devolucion()

    def test_rechazar_no_toca_el_stock_y_es_final(self):
        c = self.consumo()
        c.rechazar()
        self.assertEqual(self.stock(), 3)
        c = ConsumoServicio.objects.get(pk=c.pk)
        with self.assertRaisesMessage(ValidationError, "Transición inválida"):
            c.confirmar()

    def test_consumo_cerrado_no_se_modifica(self):
        c = self.consumo(estado=EstadoConsumo.CONFIRMADO)
        c = ConsumoServicio.objects.get(pk=c.pk)
        c.cantidad = 2
        with self.assertRaisesMessage(ValidationError, "no puede modificarse"):
            c.save()

    def test_solicitud_del_huesped_debe_indicar_venta_o_arriendo(self):
        c = self.consumo(tipo="SOLICITUD_HUESPED")
        with self.assertRaises(ValidationError):
            c.confirmar()
        c = ConsumoServicio.objects.get(pk=c.pk)
        c.confirmar(tipo_operacion="ARRIENDO")
        self.assertEqual(self.stock(), 2)

    def test_servicio_inactivo_y_reserva_cerrada(self):
        self.servicio.activo = False
        self.servicio.save()
        with self.assertRaisesMessage(ValidationError, "inactivo"):
            self.consumo()
        self.servicio.activo = True
        self.servicio.save()
        hab = Habitacion.objects.create(numero="1", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=1)
        h = Huesped.objects.create(nombres="A", apellidos="B", nacionalidad="Chile", email="a@b.cl")
        ini = date.today() + timedelta(days=5)
        r = Reserva.objects.create(huesped=h, habitacion=hab, fecha_inicio=ini, fecha_fin=ini + timedelta(days=1))
        r.cancelar()
        with self.assertRaisesMessage(ValidationError, "ya no admite consumos"):
            self.consumo(reserva=r)


class ServiciosApiTests(BaseServicio):
    def test_catalogo_solo_lo_edita_la_administradora(self):
        recep = User.objects.create_user("recep", password="x")
        admin = User.objects.create_superuser("admin", password="x")
        c = APIClient()
        c.force_login(recep)
        self.assertEqual(c.get("/api/servicios/").status_code, 200)
        self.assertEqual(c.patch(f"/api/servicios/{self.servicio.pk}/", {"precio_unitario": 1}, format="json").status_code, 403)
        c.force_login(admin)
        self.assertEqual(c.patch(f"/api/servicios/{self.servicio.pk}/", {"precio_unitario": 9000}, format="json").status_code, 200)
