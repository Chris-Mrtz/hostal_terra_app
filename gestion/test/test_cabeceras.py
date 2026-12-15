"""OWASP A02: las páginas HTML deben enviar Content-Security-Policy."""
from django.test import TestCase


class ContentSecurityPolicyTests(TestCase):
    def test_las_paginas_restringen_los_scripts_al_propio_sitio(self):
        for url in ("/", "/login/"):
            with self.subTest(url=url):
                politica = self.client.get(url).headers.get("Content-Security-Policy", "")
                self.assertIn("script-src 'self';", politica)
                self.assertIn("frame-ancestors 'none'", politica)
                self.assertIn("object-src 'none'", politica)
