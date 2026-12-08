"""Pruebas del endpoint de tareas diarias y del comando de envío de enlaces de check-in."""
from datetime import date, timedelta
from io import StringIO

from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from .test_api_reservas import BaseApi
from ..models import EstadoReserva, Huesped, Reserva

URL = "/api/tareas/diarias/"


@override_settings(
    TAREAS_TOKEN="token-de-prueba",
    PORTAL_BASE_URL="https://hostal.test",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class TareasDiariasTests(BaseApi):
    def setUp(self):
        cache.clear()  # el límite de llamadas se guarda en caché

    def llamar(self, consulta="", token="token-de-prueba"):
        return self.cliente().post(URL + consulta, HTTP_AUTHORIZATION=f"Bearer {token}")

    def preparar(self):
        """Un huésped con la retención vencida y una reserva confirmada que llega mañana."""
        vencido = Huesped.objects.create(nombres="Ana", apellidos="Soto", nacionalidad="Chile", email="a@p.cl")
        Huesped.objects.filter(pk=vencido.pk).update(fecha_retencion_max=date.today() - timedelta(days=1))
        # Sin captureOnCommitCallbacks no corre el observador: el envío queda para la tarea diaria.
        Reserva.objects.create(
            huesped=self.huesped, habitacion=self.hab, estado_reserva=EstadoReserva.CONFIRMADA,
            fecha_inicio=date.today() + timedelta(days=1), fecha_fin=date.today() + timedelta(days=3),
        )
        return vencido

    def test_sin_token_configurado_queda_desactivado(self):
        with override_settings(TAREAS_TOKEN=""):
            self.assertEqual(self.llamar(token="").status_code, 503)

    def test_un_token_incorrecto_no_hace_nada(self):
        vencido = self.preparar()
        self.assertEqual(self.llamar("?aplicar=1", token="otro-ñ").status_code, 401)
        vencido.refresh_from_db()
        self.assertFalse(vencido.anonimizado)
        self.assertEqual(len(mail.outbox), 0)

    def test_por_defecto_solo_simula(self):
        vencido = self.preparar()
        respuesta = self.llamar()
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["anonimizacion"], {"vencidos": 1, "anonimizados": 0, "con_error": 0})
        self.assertIsNone(respuesta.json()["enlaces"])
        vencido.refresh_from_db()
        self.assertFalse(vencido.anonimizado)
        self.assertEqual(len(mail.outbox), 0)

    def test_aplicar_anonimiza_y_envia(self):
        vencido = self.preparar()
        respuesta = self.llamar("?aplicar=1")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["enlaces"], {"enviados": 1, "omitidos": 0, "con_error": 0})
        vencido.refresh_from_db()
        self.assertTrue(vencido.anonimizado)
        self.assertEqual(len(mail.outbox), 1)

    def test_responde_500_si_falta_la_url_del_portal(self):
        self.preparar()
        with override_settings(PORTAL_BASE_URL=""):
            self.assertEqual(self.llamar("?aplicar=1").status_code, 500)

    def test_comando_de_enlaces(self):
        self.preparar()
        salida = StringIO()
        call_command("enviar_enlaces_checkin", stdout=salida)
        self.assertIn("enviados: 1", salida.getvalue())

    def test_comando_de_enlaces_sin_url_del_portal(self):
        self.preparar()
        with override_settings(PORTAL_BASE_URL=""), self.assertRaises(CommandError):
            call_command("enviar_enlaces_checkin", stdout=StringIO())
