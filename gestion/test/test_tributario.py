"""Reglas tributarias: exención de IVA a turistas y documentos del SII (R-02)."""
from django.core.exceptions import ValidationError

from .test_api_reservas import BaseApi
from ..models import (
    DatosTributariosReserva,
    DocumentoTributario,
    EstadoDocTributario,
    Moneda,
    TipoDocTributario,
)


class TributarioBase(BaseApi):
    def assertErrorEn(self, campo, funcion):
        with self.assertRaises(ValidationError) as contexto:
            funcion()
        self.assertIn(campo, contexto.exception.message_dict)


class DatosTributariosTests(TributarioBase):
    def datos(self, **campos):
        return DatosTributariosReserva.objects.create(reserva=self.reserva(), **campos)

    def test_exencion_valida_normaliza_el_pais(self):
        datos = self.datos(aplica_exencion_iva=True, es_turista_extranjero=True, pais_residencia="ar")
        self.assertEqual(datos.pais_residencia, "AR")
        self.assertIn(datos.reserva.codigo_reserva, str(datos))

    def test_exencion_rechazada(self):
        casos = (
            ("aplica_exencion_iva", {"es_turista_extranjero": False, "pais_residencia": "AR"}),
            ("pais_residencia", {"es_turista_extranjero": True, "pais_residencia": ""}),
            ("pais_residencia", {"es_turista_extranjero": True, "pais_residencia": "CL"}),
        )
        reserva = self.reserva()
        for campo, valores in casos:
            with self.subTest(valores):
                self.assertErrorEn(campo, lambda: DatosTributariosReserva.objects.create(
                    reserva=reserva, aplica_exencion_iva=True, **valores))

    def test_rut_invalido(self):
        self.assertErrorEn("rut", lambda: self.datos(rut="11111111-2"))


class DocumentoTributarioTests(TributarioBase):
    def setUp(self):
        self.res = self.reserva()

    def documento(self, **campos):
        valores = {"reserva": self.res, "tipo": TipoDocTributario.BOLETA,
                   "monto_neto": 1000, "monto_iva": 190, "monto_total": 1190}
        valores.update(campos)
        return DocumentoTributario.objects.create(**valores)

    def test_boleta_valida(self):
        self.assertIn("s/n", str(self.documento()))

    def test_el_total_debe_cuadrar(self):
        self.assertErrorEn("monto_total", lambda: self.documento(monto_total=1000))

    def test_nota_de_credito_exige_referencia_y_motivo(self):
        original = self.documento()
        tipo = TipoDocTributario.NOTA_CREDITO
        self.assertErrorEn("referencia", lambda: self.documento(tipo=tipo))
        self.assertErrorEn("motivo_referencia", lambda: self.documento(tipo=tipo, referencia=original))
        nota = self.documento(tipo=tipo, referencia=original, motivo_referencia="Anulación")
        self.assertTrue(nota.es_nota_credito)

    def test_referencia_de_otra_reserva(self):
        original = self.documento()
        self.ini = self.ini.replace(year=self.ini.year + 1)
        self.res = self.reserva()
        self.assertErrorEn("referencia", lambda: self.documento(
            tipo=TipoDocTributario.NOTA_CREDITO, referencia=original, motivo_referencia="Error"))

    def test_moneda_extranjera_y_exportacion(self):
        self.assertErrorEn("tipo_cambio", lambda: self.documento(moneda=Moneda.USD))
        self.assertErrorEn("moneda", lambda: self.documento(tipo=TipoDocTributario.FACTURA_EXPORTACION))
        exportacion = self.documento(tipo=TipoDocTributario.FACTURA_EXPORTACION, moneda=Moneda.USD, tipo_cambio=950)
        self.assertTrue(exportacion.es_exportacion)

    def test_un_documento_emitido_no_cambia_sus_montos(self):
        doc = self.documento()
        doc.estado = EstadoDocTributario.ENVIADO
        doc.save()
        doc = DocumentoTributario.objects.get(pk=doc.pk)
        doc.estado, doc.folio_sii = EstadoDocTributario.ACEPTADO, 1
        doc.save()  # estado y folio sí avanzan
        doc.monto_neto, doc.monto_total = 2000, 2190
        self.assertErrorEn("monto_total", doc.save)
