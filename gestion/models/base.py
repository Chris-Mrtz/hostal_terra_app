"""Generadores de valores por defecto y modelos abstractos compartidos.

Los generadores se referencian desde las migraciones como `gestion.models.<nombre>`;
`gestion/models/__init__.py` los reexporta para que esas rutas sigan válidas.
"""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models
from django.utils import timezone

from .. import seguridad
from .choices import TipoMime


# Generadores de valores por defecto
def generar_codigo_reserva() -> str:
    return f"HT-{secrets.token_hex(4).upper()}"


def generar_num_comprobante() -> str:
    return f"CP-{timezone.localdate():%Y%m%d}-{secrets.token_hex(3).upper()}"


def fecha_retencion_por_defecto():
    """1 año desde el registro; se recalcula a 1 año desde el check-out (ver Reserva)."""
    return timezone.localdate() + timedelta(days=settings.HUESPED_RETENCION_DIAS)


# Bases abstractas
class ValidaAlGuardar(models.Model):
    """Aplica clean()/validadores también al guardar fuera de formularios (shell, seed, API)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class RegistroInmutable(models.Model):
    """Base abstracta para tablas de trazabilidad: solo se insertan (RNF-SEG-10)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied(f"{self._meta.verbose_name} es inmutable: no puede modificarse.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied(f"{self._meta.verbose_name} es inmutable: no puede eliminarse.")


class ArchivoBinario(models.Model):
    """
    Base abstracta para archivos guardados en la BD (sin FileField/ImageField).
    Los metadatos son columnas tipadas y no editables: solo los fija `_cargar()`.
    Una vez guardado, el archivo no se modifica; se reemplaza por otro.
    """

    tipo_mime = models.CharField(max_length=30, choices=TipoMime.choices, editable=False)
    tamano_bytes = models.PositiveIntegerField(editable=False)
    hash_sha256 = models.CharField(max_length=64, editable=False)
    fecha_carga = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        abstract = True

    def _cargar(self, contenido: bytes, permitidos: tuple[str, ...]) -> bytes:
        """Valida el contenido y fija los metadatos. Devuelve los bytes validados."""
        contenido = bytes(contenido)
        self.tipo_mime = seguridad.validar_archivo(contenido, permitidos)
        self.tamano_bytes = len(contenido)
        self.hash_sha256 = hashlib.sha256(contenido).hexdigest()
        return contenido

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("Un archivo cargado no se modifica; cargue uno nuevo.")
        self.full_clean()
        super().save(*args, **kwargs)
