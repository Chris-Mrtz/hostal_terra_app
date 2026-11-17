"""Validación de RUT chileno (módulo 11, formato y rango)."""
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from gestion.seguridad import normalizar_documento, validar_rut


class ValidarRutTests(SimpleTestCase):
    def test_formatos_validos_se_normalizan(self):
        for entrada in ("12.345.678-5", "12345678-5", "123456785", " 12.345.678-5 "):
            self.assertEqual(validar_rut(entrada), "123456785", entrada)

    def test_digito_verificador_k_y_cero(self):
        self.assertEqual(validar_rut("14.000.006-k"), "14000006K")  # dígito K, en mayúscula o minúscula
        self.assertEqual(validar_rut("14.000.000-0"), "140000000")  # dígito 0
        self.assertEqual(validar_rut("11.111.111-1"), "111111111")

    def test_digito_verificador_incorrecto(self):
        with self.assertRaisesMessage(ValidationError, "dígito verificador"):
            validar_rut("12.345.678-9")

    def test_rechaza_caracteres_extranos(self):
        for malo in ("ab12345678-5", "12345678-5abc", "12.345.678-5 ;DROP", "12345678-5-7", "１２３４５６７８-５", "K", ""):
            with self.assertRaises(ValidationError, msg=malo):
                validar_rut(malo)

    def test_rechaza_puntos_mal_ubicados(self):
        for malo in ("1.2.3.4.5.6.7-4", "12.34.5678-5", "12..345.678-5"):
            with self.assertRaises(ValidationError, msg=malo):
                validar_rut(malo)

    def test_rechaza_rangos_absurdos(self):
        for malo in ("0-0", "1-9", "00000000-0", "999999-0", "100.000.000-0"):
            with self.assertRaises(ValidationError, msg=malo):
                validar_rut(malo)

    def test_normalizar_documento_usa_la_validacion_solo_para_rut(self):
        self.assertEqual(normalizar_documento("RUT", "12.345.678-5"), "123456785")
        self.assertEqual(normalizar_documento("PASAPORTE", "ab-123 45"), "AB12345")
        with self.assertRaises(ValidationError):
            normalizar_documento("RUT", "ab12345678-5")
