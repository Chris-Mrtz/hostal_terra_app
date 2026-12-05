"""Búsqueda y filtros combinados de reservas: huésped, fecha, estado y canal (RF-20)."""
from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext

from .test_api_reservas import BaseApi
from ..models import Habitacion, Reserva


class FiltrosReservaTests(BaseApi):
    def setUp(self):
        otra = Habitacion.objects.create(numero="102", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=40000)
        self.directa = self.reserva()  # noches ini e ini+1; sale ini+2
        self.web = Reserva.objects.create(huesped=self.huesped, habitacion=otra, canal_origen="WEB",
                                          fecha_inicio=self.ini + timedelta(days=5), fecha_fin=self.ini + timedelta(days=7))

    def codigos(self, **params):
        respuesta = self.cliente(self.recep).get("/api/reservas/", params)
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        return {r["codigo_reserva"] for r in respuesta.json()["results"]}

    def dia(self, n):
        return (self.ini + timedelta(days=n)).isoformat()

    def test_por_canal(self):
        self.assertEqual(self.codigos(canal_origen="WEB"), {self.web.codigo_reserva})

    def test_por_rango_de_fechas_y_sus_bordes(self):
        # La pantalla envía hasta = último día elegido + 1.
        self.assertEqual(self.codigos(desde=self.dia(0), hasta=self.dia(1)), {self.directa.codigo_reserva})
        self.assertEqual(self.codigos(desde=self.dia(2), hasta=self.dia(5)), set())  # día de salida no cuenta
        self.assertEqual(self.codigos(desde=self.dia(1), hasta=self.dia(6)),
                         {self.directa.codigo_reserva, self.web.codigo_reserva})

    def test_se_combinan_con_busqueda_y_estado(self):
        filtros = {"search": "Pérez", "estado_reserva": "PENDIENTE", "canal_origen": "DIRECTA", "desde": self.dia(0)}
        self.assertEqual(self.codigos(**filtros), {self.directa.codigo_reserva})
        self.assertEqual(self.codigos(**{**filtros, "estado_reserva": "CANCELADA"}), set())

    def test_el_listado_no_crece_en_consultas_con_mas_reservas(self):
        cliente = self.cliente(self.recep)

        def consultas():
            with CaptureQueriesContext(connection) as contexto:
                cliente.get("/api/reservas/", {"canal_origen": "WEB"})
            return len(contexto)

        antes = consultas()
        Reserva.objects.create(huesped=self.huesped, habitacion=self.hab, canal_origen="WEB",
                               fecha_inicio=self.ini + timedelta(days=20), fecha_fin=self.ini + timedelta(days=21))
        self.assertEqual(consultas(), antes)
