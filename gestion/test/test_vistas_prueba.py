"""OWASP A02: las vistas de prueba (errores 5xx y 300) deben venir apagadas."""
from django.test import TestCase


class VistasDePruebaApagadasTests(TestCase):
    def test_un_anonimo_no_puede_provocar_errores(self):
        for url in ("/api/pruebas/error/500/", "/api/pruebas/error/503/", "/api/pruebas/multiples-opciones/"):
            with self.subTest(url=url):
                self.client.raise_request_exception = False
                self.assertEqual(self.client.get(url).status_code, 404)
