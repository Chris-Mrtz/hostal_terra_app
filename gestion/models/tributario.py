"""Datos de facturación, exención de IVA a turistas y documentos tributarios (SII).
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from .. import seguridad
from .choices import (
    TIPOS_EXPORTACION,
    TIPOS_NOTA_CREDITO,
    EstadoDocTributario,
    Moneda,
    TipoDocTributario,
)
from .base import ValidaAlGuardar
from .reservas import Reserva
from .pagos import Pago


# DatosTributariosReserva (facturación y exención de IVA a turistas)
class DatosTributariosReserva(ValidaAlGuardar):
    """
    Datos para emitir documentos tributarios de una reserva. La exención de IVA a turistas
    extranjeros solo la marca el personal autorizado, y su procedencia la define el contador
    (requiere inscripción en el Registro de Empresas Hoteleras del SII y pago en moneda extranjera).
    """

    reserva = models.OneToOneField(Reserva, on_delete=models.RESTRICT, related_name="datos_tributarios")
    razon_social = models.CharField("Nombre / razón social", max_length=200, blank=True)
    rut = models.CharField(max_length=12, blank=True)
    email = models.EmailField(blank=True)
    direccion = models.CharField(max_length=255, blank=True)
    pais_residencia = models.CharField("País de residencia (ISO alfa-2)", max_length=2, blank=True)
    es_turista_extranjero = models.BooleanField(default=False)
    aplica_exencion_iva = models.BooleanField(default=False)
    fecha_ingreso_pais = models.DateField(null=True, blank=True)
    observaciones = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "datos_tributarios_reserva"
        verbose_name = "datos tributarios de la reserva"
        verbose_name_plural = "datos tributarios de reservas"

    def clean(self):
        super().clean()
        errores = {}
        if self.rut:
            try:
                self.rut = seguridad.validar_rut(self.rut)
            except ValidationError as exc:
                errores["rut"] = exc
        self.pais_residencia = (self.pais_residencia or "").upper()
        if self.aplica_exencion_iva:
            if not self.es_turista_extranjero:
                errores["aplica_exencion_iva"] = "La exención solo aplica a turistas extranjeros."
            elif not self.pais_residencia:
                errores["pais_residencia"] = "Indique el país de residencia para aplicar la exención."
            elif self.pais_residencia == "CL":
                errores["pais_residencia"] = "Un residente en Chile no puede acogerse a la exención."
        if errores:
            raise ValidationError(errores)

    def __str__(self):
        return f"Datos tributarios de {self.reserva.codigo_reserva}"


# DocumentoTributario (boleta, factura, exportación, notas de crédito)
class DocumentoTributario(ValidaAlGuardar):
    """
    Una vez emitido (estado distinto de BORRADOR) los montos no cambian; solo avanzan
    estado, folio, track_id y archivos. Las anulaciones se hacen con nota de crédito.
    El XML va como texto y el PDF como URL del proveedor (sin FileField).
    """

    reserva = models.ForeignKey(Reserva, on_delete=models.RESTRICT, related_name="documentos_tributarios")
    pagos = models.ManyToManyField(Pago, blank=True, related_name="documentos_tributarios")
    tipo = models.PositiveSmallIntegerField(choices=TipoDocTributario.choices)
    estado = models.CharField(max_length=10, choices=EstadoDocTributario.choices, default=EstadoDocTributario.BORRADOR)
    folio_sii = models.PositiveIntegerField(null=True, blank=True)
    track_id = models.CharField(max_length=60, blank=True)
    proveedor_dte = models.CharField(max_length=60, blank=True)
    referencia_proveedor = models.CharField(max_length=120, blank=True)
    fecha_emision = models.DateTimeField(null=True, blank=True)

    moneda = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.CLP)
    tipo_cambio = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    monto_neto = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    monto_exento = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    monto_iva = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    monto_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    receptor_rut = models.CharField(max_length=12, blank=True)
    receptor_nombre = models.CharField(max_length=200, blank=True)
    receptor_direccion = models.CharField(max_length=255, blank=True)
    receptor_pais = models.CharField(max_length=2, blank=True)

    referencia = models.ForeignKey(
        "self", on_delete=models.RESTRICT, null=True, blank=True, related_name="referenciado_por"
    )
    motivo_referencia = models.CharField(max_length=255, blank=True)

    xml_dte = models.TextField(blank=True)
    url_pdf = models.URLField(max_length=500, blank=True)
    mensaje_error = models.TextField(blank=True)
    usuario_emite = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="documentos_tributarios_emitidos",
    )
    fecha_creacion = models.DateTimeField(default=timezone.now, editable=False)

    # (estado, tipo, reserva_id, moneda, tipo_cambio, neto, exento, iva, total)
    _CAMPOS_SNAPSHOT = (
        "estado", "tipo", "reserva_id", "moneda", "tipo_cambio",
        "monto_neto", "monto_exento", "monto_iva", "monto_total",
    )
    _snapshot = None

    class Meta:
        db_table = "documento_tributario"
        verbose_name = "documento tributario"
        verbose_name_plural = "documentos tributarios"
        ordering = ["-fecha_creacion"]
        indexes = [models.Index(fields=["reserva", "estado"], name="ix_dte_reserva_estado")]
        constraints = [
            models.UniqueConstraint(
                fields=["tipo", "folio_sii"],
                condition=Q(folio_sii__isnull=False),
                name="uq_dte_tipo_folio",
            ),
            models.CheckConstraint(condition=Q(tipo__in=TipoDocTributario.values), name="ck_dte_tipo"),
            models.CheckConstraint(condition=Q(estado__in=EstadoDocTributario.values), name="ck_dte_estado"),
            models.CheckConstraint(condition=Q(moneda__in=Moneda.values), name="ck_dte_moneda"),
            models.CheckConstraint(
                condition=Q(monto_total=F("monto_neto") + F("monto_exento") + F("monto_iva")),
                name="ck_dte_total",
            ),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        d = instancia.__dict__
        if set(cls._CAMPOS_SNAPSHOT) <= d.keys():
            instancia._snapshot = tuple(d[c] for c in cls._CAMPOS_SNAPSHOT)
        return instancia

    def _valores_actuales(self) -> tuple:
        return tuple(getattr(self, c) for c in self._CAMPOS_SNAPSHOT)

    @property
    def es_nota_credito(self) -> bool:
        return self.tipo in TIPOS_NOTA_CREDITO

    @property
    def es_exportacion(self) -> bool:
        return self.tipo in TIPOS_EXPORTACION

    def clean(self):
        super().clean()
        errores = {}
        original = None if self._state.adding or self._snapshot is None else self._snapshot[0]
        if self.es_nota_credito:
            if not self.referencia_id:
                errores["referencia"] = "Una nota de crédito debe referenciar el documento original."
            elif not self.motivo_referencia:
                errores["motivo_referencia"] = "Indique el motivo de la nota de crédito."
        if self.referencia_id and self.reserva_id and self.referencia.reserva_id != self.reserva_id:
            errores["referencia"] = "El documento referenciado pertenece a otra reserva."
        if self.moneda != Moneda.CLP and not self.tipo_cambio:
            errores["tipo_cambio"] = "Un documento en moneda extranjera requiere el tipo de cambio."
        if self.es_exportacion and self.moneda == Moneda.CLP:
            errores["moneda"] = "Un documento de exportación se emite en moneda extranjera."
        if (self.monto_neto + self.monto_exento + self.monto_iva) != self.monto_total:
            errores["monto_total"] = "El total debe ser neto + exento + IVA."
        if original and original != EstadoDocTributario.BORRADOR and self._valores_actuales()[1:] != self._snapshot[1:]:
            errores["monto_total"] = "Un documento emitido no modifica sus montos, tipo ni moneda."
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self._snapshot = self._valores_actuales()

    def __str__(self):
        return f"{self.get_tipo_display()} {self.folio_sii or 's/n'}"
