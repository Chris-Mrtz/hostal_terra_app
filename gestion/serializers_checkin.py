"""Serializadores del check-in digital (formulario del huésped)."""
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from . import seguridad, services_checkin
from .models import DocumentoHuesped, TipoArchivoHuesped
from .serializers import ArchivoCargadoField, PreRegistroSerializer


def _validar_contenido(contenido: bytes, tipo) -> bytes:
    """Valida el archivo por su CONTENIDO (no por su nombre) y lo reporta en el campo que corresponde."""
    try:
        seguridad.validar_archivo(contenido, DocumentoHuesped.FORMATOS[tipo])
    except DjangoValidationError as exc:
        raise serializers.ValidationError(exc.messages)
    return contenido


class CheckinDigitalSerializer(PreRegistroSerializer):
    """
    Todo lo que el huésped completa en el formulario paso a paso. Hereda las validaciones del pre-registro
    (nombres, documento por tipo, vencimiento, consentimiento obligatorio, documento escaneado) y agrega
    la hora estimada de llegada y la firma (obligatoria solo si CHECKIN_FIRMA_EN_PORTAL = True).
    """

    firma = ArchivoCargadoField(required=False, help_text="Imagen PNG o JPEG de la firma dibujada en pantalla.")
    hora_llegada_estimada = serializers.TimeField(required=False, allow_null=True, help_text="HH:MM")

    def validate_documento(self, contenido):
        return _validar_contenido(contenido, TipoArchivoHuesped.DOCUMENTO_IDENTIDAD)

    def validate_firma(self, contenido):
        return _validar_contenido(contenido, TipoArchivoHuesped.FIRMA)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if services_checkin.firma_en_portal() and not attrs.get("firma"):
            raise serializers.ValidationError({"firma": "Dibuje su firma para continuar."})
        return attrs
