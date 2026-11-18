"""
Pruebas de la API: control de acceso por rol (RBAC), borrado controlado, auditoría, webhook firmado
de Booking.com (CU-02) y portal del huésped por enlace firmado.
Casos del plan: CP-API-01 a CP-API-16 (docs/plan_y_resultados_pruebas.md).
"""
import json
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .. import seguridad, services
from ..models import BitacoraAuditoria, EstadoReserva, Habitacion, Huesped, LogSincronizacion, Reserva

User = get_user_model()
SECRETO = "secreto-de-prueba"


class BaseApi(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin", password="x")
        cls.recep = User.objects.create_user("recep", password="x")
        cls.hab = Habitacion.objects.create(numero="101", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=40000)
        cls.huesped = Huesped.objects.create(nombres="Juan", apellidos="Pérez", nacionalidad="Chile", email="j@p.cl")
        cls.ini = date.today() + timedelta(days=10)

    def cliente(self, usuario=None):
        c = APIClient()
        if usuario:
            c.force_login(usuario)
        return c

    def reserva(self, **extra):
        return Reserva.objects.create(huesped=self.huesped, habitacion=self.hab, fecha_inicio=self.ini,
                                      fecha_fin=self.ini + timedelta(days=2), **extra)


class PermisosTests(BaseApi):
    SOLO_ADMIN = ("/api/reportes/?desde={d}&hasta={h}", "/api/usuarios/", "/api/auditoria/")
    # El log de sincronización es visible para todo el personal (panel diario, diseño Paso 2).
    PERSONAL = ("/api/reservas/", "/api/huespedes/", "/api/habitaciones/", "/api/pagos/", "/api/sincronizacion/",
                "/api/calendario/?desde={d}&hasta={h}")

    def url(self, plantilla):
        return plantilla.format(d=self.ini, h=self.ini + timedelta(days=7))

    def test_anonimo_sin_acceso(self):
        for url in self.SOLO_ADMIN + self.PERSONAL:
            with self.subTest(url):
                self.assertIn(self.cliente().get(self.url(url)).status_code, (401, 403))

    def test_recepcionista_no_accede_a_lo_administrativo(self):
        c = self.cliente(self.recep)
        for url in self.SOLO_ADMIN:
            with self.subTest(url):
                self.assertEqual(c.get(self.url(url)).status_code, 403)
        for url in self.PERSONAL:
            with self.subTest(url):
                self.assertEqual(c.get(self.url(url)).status_code, 200)

    def test_admin_accede_a_todo(self):
        c = self.cliente(self.admin)
        for url in self.SOLO_ADMIN + self.PERSONAL:
            with self.subTest(url):
                self.assertEqual(c.get(self.url(url)).status_code, 200)

    def test_recepcionista_no_crea_habitaciones_ni_borra(self):
        c = self.cliente(self.recep)
        r = c.post("/api/habitaciones/", {"numero": "9", "tipo_habitacion": "DOBLE", "capacidad_plazas": 2,
                                          "precio_noche": 1}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(c.delete(f"/api/reservas/{self.reserva().pk}/").status_code, 403)

    def test_usuario_inactivo_o_sin_rol_de_personal(self):
        inactivo = User.objects.create_user("pend", password="x", is_active=False)
        self.assertIn(self.cliente(inactivo).get("/api/reservas/").status_code, (401, 403))


class FlujoReservaApiTests(BaseApi):
    def test_crear_confirmar_cancelar_y_borrar_con_auditoria(self):
        c = self.cliente(self.admin)
        r = c.post("/api/reservas/", {"huesped": self.huesped.pk, "habitacion": self.hab.pk,
                                      "fecha_inicio": str(self.ini), "fecha_fin": str(self.ini + timedelta(days=2)),
                                      "cantidad_huespedes": 2, "canal_origen": "DIRECTA"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        pk = r.json()["id"]

        self.assertEqual(c.delete(f"/api/reservas/{pk}/").status_code, 409)  # aún activa
        self.assertEqual(c.post(f"/api/reservas/{pk}/confirmar/").status_code, 200)
        self.assertEqual(c.post(f"/api/reservas/{pk}/cancelar/").status_code, 200)
        self.assertEqual(c.delete(f"/api/reservas/{pk}/").status_code, 204)

        acciones = set(BitacoraAuditoria.objects.values_list("accion_realizada", flat=True))
        self.assertTrue({"CONFIRMAR_RESERVA", "CANCELAR_RESERVA", "ELIMINAR_RESERVA"} <= acciones)

    def test_overbooking_por_api_responde_400(self):
        self.reserva()
        r = self.cliente(self.recep).post("/api/reservas/", {
            "huesped": self.huesped.pk, "habitacion": self.hab.pk, "fecha_inicio": str(self.ini + timedelta(days=1)),
            "fecha_fin": str(self.ini + timedelta(days=3)), "cantidad_huespedes": 1, "canal_origen": "DIRECTA"},
            format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Overbooking", r.content.decode())

    def test_estado_no_se_cambia_por_patch(self):
        res = self.reserva()
        self.cliente(self.recep).patch(f"/api/reservas/{res.pk}/", {"estado_reserva": "CHECKOUT"}, format="json")
        res.refresh_from_db()
        self.assertEqual(res.estado_reserva, EstadoReserva.PENDIENTE)  # campo de solo lectura

    def test_habitacion_con_reservas_no_se_borra(self):
        self.reserva()
        self.assertEqual(self.cliente(self.admin).delete(f"/api/habitaciones/{self.hab.pk}/").status_code, 409)

    def test_rango_de_fechas_invalido(self):
        c = self.cliente(self.recep)
        for q in ("desde=2026-01-10&hasta=2026-01-01", "desde=x&hasta=y", "desde=2026-01-01&hasta=2026-12-31"):
            with self.subTest(q):
                self.assertEqual(c.get(f"/api/disponibilidad/?{q}&huespedes=1").status_code, 400)


class RecepcionApiTests(BaseApi):
    """Flujo que usa la pantalla Panel del día: escaneo (multipart), check-in con firma PNG y check-out."""

    def test_panel_escaneo_checkin_y_checkout(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from .test_reservas import png

        self.huesped.asignar_documento("12.345.678-5", "RUT")
        self.huesped.registrar_consentimiento()
        self.huesped.save()
        hoy = date.today()
        r = Reserva.objects.create(huesped=self.huesped, habitacion=self.hab, fecha_inicio=hoy,
                                   fecha_fin=hoy + timedelta(days=2), cantidad_huespedes=1)
        c = self.cliente(self.recep)

        panel = c.get("/api/panel-dia/").json()
        self.assertEqual([x["id"] for x in panel["llegadas"]], [r.pk])
        self.assertIn("escaneo del documento de identidad", c.get(f"/api/reservas/{r.pk}/").json()["requisitos_checkin"])

        # Sin firma el check-in se rechaza.
        self.assertEqual(c.post(f"/api/reservas/{r.pk}/checkin/", {}, format="multipart").status_code, 400)

        subida = c.post("/api/documentos/", {"huesped": self.huesped.pk, "reserva": r.pk, "tipo": "DOCUMENTO_IDENTIDAD",
                                             "archivo": SimpleUploadedFile("doc.png", png(), "image/png")}, format="multipart")
        self.assertEqual(subida.status_code, 201, subida.content)
        self.assertEqual(c.get(f"/api/reservas/{r.pk}/").json()["requisitos_checkin"], ["firma"])

        ck = c.post(f"/api/reservas/{r.pk}/checkin/", {"firma": SimpleUploadedFile("firma.png", png(), "image/png")},
                    format="multipart")
        self.assertEqual(ck.status_code, 200, ck.content)
        self.assertEqual(ck.json()["estado_reserva"], "CHECKIN")
        self.assertEqual([x["id"] for x in c.get("/api/panel-dia/").json()["alojados"]], [r.pk])

        co = c.post(f"/api/reservas/{r.pk}/checkout/")
        self.assertEqual((co.status_code, co.json()["estado_reserva"]), (200, "CHECKOUT"))
        acciones = set(BitacoraAuditoria.objects.values_list("accion_realizada", flat=True))
        self.assertTrue({"CARGAR_DOCUMENTO", "CHECKIN", "CHECKOUT"} <= acciones)

    def test_firma_que_no_es_imagen_se_rechaza(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        r = self.reserva()
        falsa = SimpleUploadedFile("firma.png", b"MZ ejecutable", "image/png")
        resp = self.cliente(self.recep).post(f"/api/reservas/{r.pk}/checkin/", {"firma": falsa}, format="multipart")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Formato no permitido", resp.content.decode())  # rechazada por contenido, no por requisitos


@override_settings(BOOKING_WEBHOOK_SECRET=SECRETO)
class WebhookBookingTests(BaseApi):
    URL = "/api/booking/webhook/"

    def aviso(self, evento="RESERVA_CREADA", id_reserva="BK-1", **extra):
        datos = {"evento": evento, "id_reserva": id_reserva, "habitacion": "101",
                 "fecha_inicio": str(self.ini), "fecha_fin": str(self.ini + timedelta(days=2)),
                 "huesped": {"nombres": "Eva", "apellidos": "Booking", "email": "e@b.com"}}
        datos.update(extra)
        return datos

    def enviar(self, datos, firma=None):
        cuerpo = json.dumps(datos).encode()
        firma = firma if firma is not None else "sha256=" + seguridad.firma_hmac(cuerpo, SECRETO)
        return self.cliente().post(self.URL, cuerpo, content_type="application/json", HTTP_X_BOOKING_FIRMA=firma)

    def test_sin_firma_o_firma_mala_401_sin_tocar_la_bd(self):
        for firma in ("", "sha256=00", "md5=abc"):
            with self.subTest(firma=firma):
                self.assertEqual(self.enviar(self.aviso(), firma=firma).status_code, 401)
        self.assertFalse(Reserva.objects.exists())

    def test_crea_y_es_idempotente(self):
        self.assertEqual(self.enviar(self.aviso()).status_code, 201)
        self.assertEqual(self.enviar(self.aviso()).status_code, 200)  # aviso repetido
        r = Reserva.objects.get(id_externo_booking="BK-1")
        self.assertEqual((r.canal_origen, r.estado_reserva), ("BOOKING", EstadoReserva.CONFIRMADA))
        self.assertEqual(Reserva.objects.count(), 1)

    def test_overbooking_desde_booking_queda_como_error(self):
        self.reserva()
        self.assertEqual(self.enviar(self.aviso()).status_code, 409)
        self.assertTrue(LogSincronizacion.objects.filter(direccion="ENTRADA", estado_sync="ERROR", codigo_http=409).exists())

    def test_cancelar_inexistente_y_existente(self):
        self.assertEqual(self.enviar(self.aviso("RESERVA_CANCELADA", "NO-EXISTE")).status_code, 404)
        self.enviar(self.aviso())
        self.assertEqual(self.enviar(self.aviso("RESERVA_CANCELADA")).status_code, 200)
        self.assertEqual(Reserva.objects.get(id_externo_booking="BK-1").estado_reserva, EstadoReserva.CANCELADA)

    def test_json_invalido_y_aviso_incompleto(self):
        cuerpo = b"no es json"
        firma = "sha256=" + seguridad.firma_hmac(cuerpo, SECRETO)
        r = self.cliente().post(self.URL, cuerpo, content_type="application/json", HTTP_X_BOOKING_FIRMA=firma)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.enviar({"evento": "RESERVA_CREADA"}).status_code, 400)

    @override_settings(BOOKING_WEBHOOK_SECRET="")
    def test_sin_secreto_configurado_503(self):
        self.assertEqual(self.enviar(self.aviso()).status_code, 503)


class PortalHuespedTests(BaseApi):
    def test_token_valido_alterado_y_de_reserva_cancelada(self):
        r = self.reserva()
        token = services.generar_token_portal(r)
        c = self.cliente()
        self.assertEqual(c.get(f"/api/portal/{token}/").status_code, 200)
        self.assertGreaterEqual(c.get(f"/api/portal/{token[:-2]}xx/").status_code, 400)
        r.cancelar()
        self.assertGreaterEqual(c.get(f"/api/portal/{token}/").status_code, 400)

    def test_portal_no_expone_el_documento(self):
        r = self.reserva()
        self.huesped.asignar_documento("12.345.678-5", "RUT")
        self.huesped.save()
        cuerpo = self.cliente().get(f"/api/portal/{services.generar_token_portal(r)}/").content.decode()
        self.assertNotIn("12345678", cuerpo)
        self.assertNotIn("cifrado", cuerpo)
