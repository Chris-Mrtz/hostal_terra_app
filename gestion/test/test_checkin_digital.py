from datetime import date, timedelta

from django.core import mail
from django.test import override_settings

from .test_api_reservas import BaseApi
from .. import services
from ..models import CheckinDigital, EnvioEnlaceCheckin, EstadoReserva, Reserva


@override_settings(
    PORTAL_BASE_URL="https://hostal.test",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CHECKIN_DIAS_ANTICIPACION=3,
)
class CheckinDigitalTests(BaseApi):
    def test_portal_sin_token_y_con_enlace_personal_abre(self):
        cliente = self.cliente()
        self.assertEqual(cliente.get("/portal").status_code, 301)
        self.assertEqual(cliente.get("/portal/").status_code, 200)

        reserva = self.reserva()
        token = services.generar_token_portal(reserva)
        respuesta = cliente.get(f"/portal/{token}/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("datos-portal", respuesta.content.decode())

    def test_endpoint_publico_de_checkin_esta_enrutado(self):
        reserva = self.reserva()
        token = services.generar_token_portal(reserva)
        respuesta = self.cliente().get(f"/api/portal/{token}/checkin/")
        self.assertEqual(respuesta.status_code, 405)

    def test_api_de_personal_expone_estado_y_marca_reserva_completada(self):
        reserva = self.reserva()
        cliente = self.cliente(self.recep)
        estado = cliente.get(f"/api/reservas/{reserva.pk}/checkin-digital/")
        self.assertEqual(estado.status_code, 200)
        self.assertFalse(estado.json()["completado"])
        self.assertFalse(cliente.get("/api/reservas/").json()["results"][0]["checkin_digital"])

        CheckinDigital.objects.create(reserva=reserva, version_consentimiento="2026-1")

        self.assertTrue(cliente.get("/api/reservas/").json()["results"][0]["checkin_digital"])

    def test_confirmar_reserva_envia_el_enlace_si_llega_pronto(self):
        hoy = date.today()
        reserva = Reserva.objects.create(
            huesped=self.huesped,
            habitacion=self.hab,
            fecha_inicio=hoy + timedelta(days=2),
            fecha_fin=hoy + timedelta(days=4),
            estado_reserva=EstadoReserva.PENDIENTE,
        )

        with self.captureOnCommitCallbacks(execute=True):
            reserva.confirmar()

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/portal/", mail.outbox[0].body)
        self.assertEqual(EnvioEnlaceCheckin.objects.get(reserva=reserva).estado, "ENVIADO")
