"""Pruebas de la anonimización por retención vencida (RF-22) y del filtro de huéspedes vencidos."""
from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError

from .test_api_reservas import BaseApi
from ..models import Huesped


class AnonimizacionVencidosTests(BaseApi):
    def vencer(self, huesped, dias=1):
        # update() evita las reglas de save(): simula el paso del tiempo.
        Huesped.objects.filter(pk=huesped.pk).update(fecha_retencion_max=date.today() - timedelta(days=dias))

    def nuevo(self, email):
        return Huesped.objects.create(nombres="Ana", apellidos="Soto", nacionalidad="Chile", email=email)

    def comando(self, *args):
        salida = StringIO()
        call_command("anonimizar_huespedes", *args, stdout=salida)
        return salida.getvalue()

    def test_anonimiza_solo_a_los_vencidos(self):
        vigente = self.nuevo("vigente@p.cl")
        self.vencer(self.huesped)
        self.assertIn("anonimizados: 1 de 1", self.comando())
        self.huesped.refresh_from_db()
        vigente.refresh_from_db()
        self.assertTrue(self.huesped.anonimizado)
        self.assertNotEqual(self.huesped.email, "j@p.cl")
        self.assertFalse(vigente.anonimizado)

    def test_el_dia_del_vencimiento_todavia_no_se_anonimiza(self):
        self.vencer(self.huesped, dias=0)
        self.assertIn("anonimizados: 0 de 0", self.comando())

    def test_una_reserva_activa_protege_los_datos(self):
        self.reserva()
        self.vencer(self.huesped)
        self.assertIn("anonimizados: 0 de 0", self.comando())

    def test_simular_no_modifica_nada(self):
        self.vencer(self.huesped)
        self.assertIn("vencida: 1", self.comando("--simular"))
        self.huesped.refresh_from_db()
        self.assertFalse(self.huesped.anonimizado)

    def test_ejecutarlo_dos_veces_no_repite(self):
        self.vencer(self.huesped)
        self.comando()
        self.assertIn("anonimizados: 0 de 0", self.comando())

    def test_un_error_no_detiene_a_los_demas(self):
        otro = self.nuevo("otro@p.cl")
        self.vencer(self.huesped)
        self.vencer(otro)
        original = Huesped.anonimizar

        def fallar_con_uno(huesped):
            if huesped.pk == self.huesped.pk:
                raise RuntimeError("fallo simulado")
            original(huesped)

        with mock.patch.object(Huesped, "anonimizar", fallar_con_uno), self.assertLogs("gestion.services", "ERROR"):
            with self.assertRaises(CommandError):
                self.comando()
        otro.refresh_from_db()
        self.assertTrue(otro.anonimizado)

    def test_filtro_de_vencidos_en_la_api(self):
        self.nuevo("vigente@p.cl")
        self.vencer(self.huesped)
        respuesta = self.cliente(self.admin).get("/api/huespedes/", {"vencidos": "true"})
        self.assertEqual([h["id"] for h in respuesta.json()["results"]], [self.huesped.pk])
