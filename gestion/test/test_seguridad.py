"""
Pruebas de los controles de seguridad (RNF-SEG): cifrado AES-256-GCM, blind index, validación de
archivos por contenido, HMAC, IP detrás de proxy, CSV seguro, tablas inmutables y bloqueo de login.
Casos del plan: CP-SEG-01 a CP-SEG-16 (docs/plan_y_resultados_pruebas.md).
"""
import base64

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import RequestFactory, TestCase, override_settings

from .. import seguridad
from ..models import BitacoraAuditoria, Huesped
from ..reportes import _celda_segura
from .test_reservas import png

User = get_user_model()


class CifradoTests(TestCase):
    def test_ida_y_vuelta(self):
        self.assertEqual(seguridad.descifrar(seguridad.cifrar("12345678K")), "12345678K")

    def test_nonce_distinto_en_cada_llamada(self):
        self.assertNotEqual(seguridad.cifrar("12345678K"), seguridad.cifrar("12345678K"))

    def test_texto_alterado_se_detecta(self):
        token = bytearray(base64.urlsafe_b64decode(seguridad.cifrar("12345678K")))
        token[-1] ^= 1
        with self.assertRaises(Exception):
            seguridad.descifrar(base64.urlsafe_b64encode(bytes(token)).decode())

    def test_binario_con_contexto_distinto_falla(self):
        blob = seguridad.cifrar_bytes(b"datos", b"archivo:1")
        self.assertEqual(seguridad.descifrar_bytes(blob, b"archivo:1"), b"datos")
        with self.assertRaises(Exception):
            seguridad.descifrar_bytes(blob, b"archivo:2")  # no se puede mover el archivo a otro registro

    def test_documento_no_queda_en_texto_plano(self):
        h = Huesped(nombres="A", apellidos="B", nacionalidad="Chile", email="a@b.cl")
        h.asignar_documento("12.345.678-5", "RUT")
        h.save()
        h.refresh_from_db()
        self.assertNotIn("12345678", h.num_documento_cifrado)
        self.assertEqual(h.obtener_documento(), "123456785")
        self.assertEqual(h.documento_enmascarado, "******785")


class BlindIndexTests(TestCase):
    def test_deterministico_y_separado_por_tipo(self):
        a = seguridad.hash_documento("RUT", "123456785")
        self.assertEqual(a, seguridad.hash_documento("RUT", "123456785"))
        self.assertNotEqual(a, seguridad.hash_documento("PASAPORTE", "123456785"))
        self.assertEqual(len(a), 64)

    def test_documento_duplicado_se_rechaza(self):
        for n in range(2):
            h = Huesped(nombres="A", apellidos=str(n), nacionalidad="Chile", email="a@b.cl")
            h.asignar_documento("12.345.678-5", "RUT")
            if n == 0:
                h.save()
            else:
                with self.assertRaises(ValidationError):
                    h.save()


class ArchivoTests(TestCase):
    def test_png_valido(self):
        self.assertEqual(seguridad.validar_archivo(png(), (seguridad.MIME_PNG,)), "image/png")

    def test_rechaza_vacio_formato_no_permitido_y_corrupto(self):
        casos = {
            "vacío": b"",
            "ejecutable disfrazado": b"MZ\x90\x00" + b"\x00" * 100,
            "PNG truncado": png()[:20],
            "PDF sin %%EOF": b"%PDF-1.4 sin final",
        }
        for nombre, contenido in casos.items():
            with self.subTest(nombre), self.assertRaises(ValidationError):
                seguridad.validar_archivo(contenido, (seguridad.MIME_PNG, seguridad.MIME_PDF))

    @override_settings(ARCHIVO_MAX_BYTES=10)
    def test_tamano_maximo(self):
        with self.assertRaisesMessage(ValidationError, "supera el máximo"):
            seguridad.validar_archivo(png(), (seguridad.MIME_PNG,))


class HmacTests(TestCase):
    def test_firma_valida_alterada_y_sin_prefijo(self):
        cuerpo, secreto = b'{"a":1}', "s3cr3t"
        firma = "sha256=" + seguridad.firma_hmac(cuerpo, secreto)
        self.assertTrue(seguridad.verificar_firma_hmac(cuerpo, firma, secreto))
        self.assertFalse(seguridad.verificar_firma_hmac(cuerpo + b" ", firma, secreto))
        self.assertFalse(seguridad.verificar_firma_hmac(cuerpo, firma.removeprefix("sha256="), secreto))
        self.assertFalse(seguridad.verificar_firma_hmac(cuerpo, firma, ""))


class IpClienteTests(TestCase):
    def test_x_forwarded_for_falsificado(self):
        rf = RequestFactory()
        req = rf.get("/", HTTP_X_FORWARDED_FOR="1.1.1.1, 9.9.9.9", REMOTE_ADDR="10.0.0.1")
        with self.settings(NUM_PROXIES=1):
            self.assertEqual(seguridad.ip_cliente(req), "9.9.9.9")  # la que agregó el proxy, no la del cliente
        with self.settings(NUM_PROXIES=0):
            self.assertEqual(seguridad.ip_cliente(req), "10.0.0.1")


class CsvSeguroTests(TestCase):
    def test_formulas_se_neutralizan(self):
        for peligroso in ("=HYPERLINK(\"x\")", "+1", "-1+2", "@SUM(A1)"):
            self.assertTrue(_celda_segura(peligroso).startswith("'"))
        self.assertEqual(_celda_segura("Hostal"), "Hostal")
        self.assertEqual(_celda_segura(-5), -5)  # números negativos no se alteran


class InmutableTests(TestCase):
    def test_bitacora_no_se_modifica_ni_borra(self):
        u = User.objects.create_user("u", password="x")
        b = BitacoraAuditoria.objects.create(usuario=u, accion_realizada="X", tabla_afectada="t")
        b.accion_realizada = "Y"
        with self.assertRaises(PermissionDenied):
            b.save()
        with self.assertRaises(PermissionDenied):
            b.delete()


class BloqueoLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user("recep", password="clave-correcta-123")

    def login(self, clave):
        return self.client.post("/login/", {"username": "recep", "password": clave})

    def test_bloqueo_tras_cinco_intentos(self):
        for _ in range(5):
            self.assertEqual(self.login("mala").status_code, 200)  # formulario con error
        r = self.login("clave-correcta-123")
        self.assertNotEqual(r.status_code, 302)  # bloqueado aunque la clave sea correcta
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_correcto_reinicia_el_contador(self):
        for _ in range(4):
            self.login("mala")
        self.assertEqual(self.login("clave-correcta-123").status_code, 302)
