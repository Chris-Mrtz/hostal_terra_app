"""Catálogo y pedidos del portal del huésped (RF-13)."""
from datetime import date

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from .test_api_reservas import BaseApi
from .. import services
from ..models import ConsumoServicio, Habitacion, Huesped, Reserva, ServicioSecundario


class PortalServiciosTests(BaseApi):
    def setUp(self):
        cache.clear()  # el límite de peticiones del portal vive en el caché
        self.cafe = ServicioSecundario.objects.create(nombre_producto="Café", categoria="CAFETERIA", precio_unitario=2000, stock_disponible=5)
        self.oculto = ServicioSecundario.objects.create(nombre_producto="Retirado", categoria="CAFETERIA", precio_unitario=1, stock_disponible=5, activo=False)

    def alojada(self):
        r = self.reserva()
        # update() fija el estado sin repetir los requisitos del check-in, que tienen sus propias pruebas.
        Reserva.objects.filter(pk=r.pk).update(estado_reserva="CHECKIN", fecha_inicio=date.today())
        r.refresh_from_db()
        return r

    def url(self, reserva, sufijo=""):
        return f"/api/portal/{services.generar_token_portal(reserva)}/{sufijo}"

    def pedir(self, reserva, servicio, cantidad=1):
        return self.cliente().post(self.url(reserva, "solicitudes/"), {"servicio": servicio.pk, "cantidad": cantidad}, format="json")

    def test_antes_de_llegar_ve_el_catalogo_pero_no_pide(self):
        r = self.reserva()
        self.assertFalse(self.cliente().get(self.url(r)).json()["puede_pedir"])
        nombres = [p["nombre_producto"] for p in self.cliente().get(self.url(r, "catalogo/")).json()]
        self.assertEqual(nombres, ["Café"])
        self.assertEqual(self.pedir(r, self.cafe).status_code, 409)
        self.assertFalse(ConsumoServicio.objects.exists())

    def test_alojado_pide_y_no_descuenta_stock(self):
        r = self.alojada()
        self.assertTrue(self.cliente().get(self.url(r)).json()["puede_pedir"])
        respuesta = self.pedir(r, self.cafe, 2)
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        self.assertEqual(respuesta.json()["estado"], "PENDIENTE")
        self.cafe.refresh_from_db()
        self.assertEqual(self.cafe.stock_disponible, 5)

    def test_rechaza_producto_inactivo_y_cantidad_fuera_de_rango(self):
        r = self.alojada()
        self.assertEqual(self.pedir(r, self.oculto).status_code, 400)
        for cantidad in (0, 11):
            self.assertEqual(self.pedir(r, self.cafe, cantidad).status_code, 400)

    def test_limite_de_diez_pendientes(self):
        r = self.alojada()
        for _ in range(10):
            self.assertEqual(self.pedir(r, self.cafe).status_code, 201)
        self.assertEqual(self.pedir(r, self.cafe).status_code, 409)

    def test_cada_enlace_ve_solo_sus_pedidos(self):
        r = self.alojada()
        self.pedir(r, self.cafe)
        otra_hab = Habitacion.objects.create(numero="102", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=1)
        otro = Huesped.objects.create(nombres="Ana", apellidos="Soto", nacionalidad="Chile", email="ana@p.cl")
        ajena = Reserva.objects.create(huesped=otro, habitacion=otra_hab, fecha_inicio=r.fecha_inicio, fecha_fin=r.fecha_fin)
        self.assertEqual(self.cliente().get(self.url(ajena, "solicitudes/")).json(), [])
        self.assertEqual(len(self.cliente().get(self.url(r, "solicitudes/")).json()), 1)

    def test_enlace_de_reserva_cancelada_no_sirve(self):
        r = self.reserva()
        url = self.url(r, "catalogo/")
        r.cancelar()
        self.assertEqual(self.cliente().get(url).status_code, 404)

    def test_el_catalogo_no_crece_en_consultas_con_mas_productos(self):
        r = self.reserva()

        def consultas():
            cache.clear()
            with CaptureQueriesContext(connection) as contexto:
                self.cliente().get(self.url(r, "catalogo/"))
            return len(contexto)

        antes = consultas()
        ServicioSecundario.objects.create(nombre_producto="Té", categoria="CAFETERIA", precio_unitario=1, stock_disponible=1)
        self.assertEqual(consultas(), antes)
