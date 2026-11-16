"""Huéspedes y datos personales (documento cifrado, retención y anonimización).
"""
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from .. import seguridad
from .choices import ESTADOS_ACTIVOS, TipoArchivoHuesped, TipoDocumento
from .base import fecha_retencion_por_defecto, ValidaAlGuardar


# Huesped (documento cifrado con AES-256-GCM; anonimización al vencer la retención)
class Huesped(ValidaAlGuardar):
    nombres = models.CharField(max_length=100)
    apellidos = models.CharField(max_length=100)
    tipo_documento = models.CharField(
        max_length=10, choices=TipoDocumento.choices, default=TipoDocumento.RUT
    )
    # Valor cifrado (AES-256-GCM); jamás se guarda en texto plano.
    # Puede quedar vacío al crear (p. ej. reserva de Booking.com): se exige al
    # pre-registrarse o al hacer check-in (decisión 1 del PASO 2).
    num_documento_cifrado = models.CharField(max_length=255, blank=True)
    # Blind index (HMAC-SHA256): unicidad y búsqueda sin descifrar. NULL = sin documento.
    documento_hash = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    fec_vencimiento_doc = models.DateField(null=True, blank=True)
    nacionalidad = models.CharField(max_length=60)
    email = models.EmailField()
    telefono = models.CharField(max_length=20, blank=True)
    consentimiento_ley = models.BooleanField(
        default=False,
        help_text="Consentimiento informado (Leyes N° 19.628 y N° 21.719). "
        "Obligatorio para pre-registrarse y para el check-in.",
    )
    # Evidencia de cuándo se otorgó el consentimiento.
    fecha_consentimiento = models.DateTimeField(null=True, blank=True, editable=False)
    fecha_retencion_max = models.DateField(
        default=fecha_retencion_por_defecto,
        help_text="1 año desde el último check-out; al vencer, los datos se anonimizan.",
    )
    anonimizado = models.BooleanField(default=False, editable=False)
    fecha_anonimizacion = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "huesped"
        verbose_name = "huésped"
        verbose_name_plural = "huéspedes"
        ordering = ["apellidos", "nombres"]
        indexes = [
            models.Index(fields=["email"], name="ix_huesped_email"),
            models.Index(fields=["anonimizado", "fecha_retencion_max"], name="ix_huesped_retencion"),
        ]

    # -- Manejo del documento ------------------------------------------------
    def asignar_documento(self, numero: str, tipo: str | None = None) -> None:
        """Normaliza, valida, cifra y calcula el hash. Lanza ValidationError si es inválido."""
        tipo = tipo or self.tipo_documento
        normalizado = seguridad.normalizar_documento(tipo, numero)
        self.tipo_documento = tipo
        self.num_documento_cifrado = seguridad.cifrar(normalizado)
        self.documento_hash = seguridad.hash_documento(tipo, normalizado)

    def obtener_documento(self) -> str:
        """Descifra el documento (usar solo cuando sea estrictamente necesario)."""
        if not self.num_documento_cifrado:
            return ""
        return seguridad.descifrar(self.num_documento_cifrado)

    @property
    def tiene_documento(self) -> bool:
        return bool(self.documento_hash) and not self.anonimizado

    def registrar_consentimiento(self) -> None:
        if not self.consentimiento_ley:
            self.consentimiento_ley = True
            self.fecha_consentimiento = timezone.now()

    def requisitos_checkin(self, reserva=None) -> list[str]:
        """Lo que falta para el check-in (decisión 3 del PASO 2). Lista vacía = listo."""
        faltan = []
        if self.anonimizado:
            return ["el huésped fue anonimizado"]
        if not self.consentimiento_ley:
            faltan.append("consentimiento informado")
        if not self.documento_hash:
            faltan.append("número de documento")
        if self.pk is None or not self.documentos.filter(tipo=TipoArchivoHuesped.DOCUMENTO_IDENTIDAD).exists():
            faltan.append("escaneo del documento de identidad")
        if reserva is not None and not reserva.documentos.filter(tipo=TipoArchivoHuesped.FIRMA).exists():
            faltan.append("firma")
        return faltan

    @property
    def documento_enmascarado(self) -> str:
        if self.anonimizado or not self.num_documento_cifrado:
            return "—"
        try:
            doc = self.obtener_documento()
        except Exception:
            return "******"
        return "*" * max(len(doc) - 3, 0) + doc[-3:]

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombres} {self.apellidos}"

    # -- Retención y anonimización (RF-22) ----------------------------------
    @classmethod
    def pendientes_de_anonimizar(cls):
        """Retención vencida y sin reservas activas (una estadía futura protege los datos)."""
        return cls.objects.filter(
            anonimizado=False, fecha_retencion_max__lt=timezone.localdate()
        ).exclude(reservas__estado_reserva__in=ESTADOS_ACTIVOS)

    def anonimizar(self) -> None:
        """
        Elimina los datos personales y los archivos cargados. Las reservas y los pagos
        se conservan por contabilidad, por eso el huésped se anonimiza en vez de borrarse.
        """
        if self.anonimizado:
            return
        with transaction.atomic():
            self.documentos.all().delete()
            self.nombres = "Anonimizado"
            self.apellidos = f"N° {self.pk}"
            self.num_documento_cifrado = ""
            self.documento_hash = None
            self.fec_vencimiento_doc = None
            self.nacionalidad = "No informada"
            self.email = f"anonimizado-{self.pk}@hostal.invalid"
            self.telefono = ""
            self.anonimizado = True
            self.fecha_anonimizacion = timezone.now()
            self.save()

    def clean(self):
        super().clean()
        if self._state.adding and self.fec_vencimiento_doc and self.fec_vencimiento_doc < timezone.localdate():
            raise ValidationError({"fec_vencimiento_doc": "El documento de identidad está vencido."})
        if self.num_documento_cifrado and not self.documento_hash:
            raise ValidationError({"num_documento_cifrado": "Use asignar_documento() para registrar el documento."})

    def save(self, *args, **kwargs):
        if self.consentimiento_ley and not self.fecha_consentimiento:
            self.fecha_consentimiento = timezone.now()
        elif not self.consentimiento_ley:
            self.fecha_consentimiento = None
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre_completo
