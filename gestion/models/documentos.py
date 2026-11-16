"""Escaneos de identidad y firmas de huéspedes (binarios cifrados).

Va separado de `huespedes` para evitar un import circular con `reservas`.
"""
import hashlib

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from .. import seguridad
from .choices import TipoArchivoHuesped, TipoMime
from .base import ArchivoBinario
from .huespedes import Huesped
from .reservas import Reserva


# DocumentoHuesped (escaneo de identidad y firma, cifrados)
class DocumentoHuesped(ArchivoBinario):
    huesped = models.ForeignKey(Huesped, on_delete=models.RESTRICT, related_name="documentos")
    reserva = models.ForeignKey(
        Reserva, on_delete=models.SET_NULL, null=True, blank=True, related_name="documentos"
    )
    tipo = models.CharField(max_length=20, choices=TipoArchivoHuesped.choices)
    # nonce || ciphertext || tag (AES-256-GCM). Nunca se guarda el archivo en claro.
    contenido_cifrado = models.BinaryField(editable=False)

    FORMATOS = {
        TipoArchivoHuesped.DOCUMENTO_IDENTIDAD: (TipoMime.JPEG, TipoMime.PNG, TipoMime.PDF),
        TipoArchivoHuesped.FIRMA: (TipoMime.PNG, TipoMime.JPEG),
    }

    class Meta:
        db_table = "documento_huesped"
        verbose_name = "documento del huésped"
        verbose_name_plural = "documentos del huésped"
        ordering = ["-fecha_carga"]
        constraints = [
            models.CheckConstraint(condition=Q(tamano_bytes__gt=0), name="ck_doc_tamano"),
            models.CheckConstraint(condition=Q(tipo__in=TipoArchivoHuesped.values), name="ck_doc_tipo"),
            models.CheckConstraint(condition=Q(tipo_mime__in=TipoMime.values), name="ck_doc_mime"),
        ]

    def _contexto(self) -> bytes:
        # Datos asociados autenticados: el cifrado queda atado a este archivo concreto.
        return f"documento_huesped:{self.hash_sha256}".encode()

    def cargar(self, contenido: bytes) -> None:
        """Valida (formato real y tamaño), calcula metadatos y cifra el contenido."""
        if not self.tipo:
            raise ValidationError({"tipo": "Indique si es documento de identidad o firma."})
        datos = self._cargar(contenido, self.FORMATOS[self.tipo])
        self.contenido_cifrado = seguridad.cifrar_bytes(datos, self._contexto())

    @classmethod
    def crear(cls, huesped, contenido: bytes, tipo, reserva=None) -> "DocumentoHuesped":
        doc = cls(huesped=huesped, reserva=reserva, tipo=tipo)
        doc.cargar(contenido)
        doc.save()
        return doc

    def obtener_contenido(self) -> bytes:
        """Descifra y verifica la integridad (SHA-256) antes de entregar el archivo."""
        datos = seguridad.descifrar_bytes(self.contenido_cifrado, self._contexto())
        if hashlib.sha256(datos).hexdigest() != self.hash_sha256:
            raise ValidationError("El archivo no pasó la verificación de integridad.")
        return datos

    def clean(self):
        super().clean()
        if not self.contenido_cifrado:
            raise ValidationError("Falta el contenido del archivo: use cargar() o crear().")
        if self.huesped_id and self.huesped.anonimizado:
            raise ValidationError({"huesped": "No se cargan archivos de un huésped anonimizado."})
        if self.tipo == TipoArchivoHuesped.FIRMA and not self.reserva_id:
            raise ValidationError({"reserva": "La firma se registra en el check-in de una reserva."})
        if self.reserva_id and self.huesped_id and self.reserva.huesped_id != self.huesped_id:
            raise ValidationError({"reserva": "La reserva pertenece a otro huésped."})

    def __str__(self):
        return f"{self.get_tipo_display()} de {self.huesped} ({self.tamano_bytes // 1024} KB)"
