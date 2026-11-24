"""Habitaciones del hostal y sus fotos.
"""
import io

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Max, Q
from PIL import Image, ImageOps

from .base import ArchivoBinario
from .choices import EstadoLimpieza, TipoHabitacion, TipoMime


# Habitacion
class Habitacion(models.Model):
    numero = models.CharField(max_length=10, unique=True)
    tipo_habitacion = models.CharField(
        max_length=15, choices=TipoHabitacion.choices, default=TipoHabitacion.DOBLE
    )
    capacidad_plazas = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # CLP no tiene decimales.
    precio_noche = models.DecimalField(max_digits=10, decimal_places=0, validators=[MinValueValidator(0)])
    estado_limpieza = models.CharField(
        max_length=15, choices=EstadoLimpieza.choices, default=EstadoLimpieza.LIMPIA
    )
    disponible = models.BooleanField(default=True)

    class Meta:
        db_table = "habitacion"
        verbose_name = "habitación"
        verbose_name_plural = "habitaciones"
        ordering = ["numero"]
        constraints = [
            models.CheckConstraint(condition=Q(capacidad_plazas__gt=0), name="ck_hab_capacidad"),
            models.CheckConstraint(condition=Q(precio_noche__gte=0), name="ck_hab_precio"),
        ]

    def __str__(self):
        return f"Hab. {self.numero} ({self.get_tipo_habitacion_display()})"


# FotoHabitacion (fotos para el sitio público; sin cifrar, como las del catálogo de servicios)
MAX_FOTOS_HABITACION = 12
LADO_MAX_FOTO = 1600  # px; suficiente para pantalla completa y liviano para el sitio


def _optimizar_foto(contenido: bytes) -> bytes:
    """
    Devuelve un JPEG de hasta 1600 px por lado. Corrige la orientación (fotos de celular) y descarta todos los
    metadatos EXIF, incluida la ubicación GPS: una foto subida desde el celular no debe filtrar dónde se tomó.
    """
    with Image.open(io.BytesIO(contenido)) as original:
        img = ImageOps.exif_transpose(original)
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            img = img.convert("RGBA")
            fondo = Image.new("RGB", img.size, "white")  # una PNG con transparencia no debe quedar con fondo negro
            fondo.paste(img, mask=img.split()[-1])
            img = fondo
        else:
            img = img.convert("RGB")
        img.thumbnail((LADO_MAX_FOTO, LADO_MAX_FOTO))
        salida = io.BytesIO()
        img.save(salida, "JPEG", quality=82, optimize=True, progressive=True)
    return salida.getvalue()


class FotoHabitacion(ArchivoBinario):
    # CASCADE: las fotos son parte de la habitación (si no tiene reservas y se elimina, se van con ella).
    habitacion = models.ForeignKey(Habitacion, on_delete=models.CASCADE, related_name="fotos")
    contenido = models.BinaryField(editable=False)
    orden = models.PositiveSmallIntegerField(default=0)  # la de menor orden es la foto principal
    descripcion = models.CharField(
        max_length=120, blank=True, help_text="Texto alternativo para lectores de pantalla. Ej.: 'Cama matrimonial y ventana al jardín'."
    )

    FORMATOS_ENTRADA = (TipoMime.JPEG, TipoMime.PNG)

    class Meta:
        db_table = "foto_habitacion"
        verbose_name = "foto de habitación"
        verbose_name_plural = "fotos de habitaciones"
        ordering = ["habitacion", "orden"]
        constraints = [
            models.UniqueConstraint(fields=["habitacion", "orden"], name="uq_foto_hab_orden"),
            models.CheckConstraint(condition=Q(tamano_bytes__gt=0), name="ck_foto_hab_tamano"),
            models.CheckConstraint(condition=Q(tipo_mime=TipoMime.JPEG), name="ck_foto_hab_mime"),
        ]

    def cargar(self, contenido: bytes) -> None:
        validado = self._cargar(contenido, self.FORMATOS_ENTRADA)  # valida por contenido (JPG o PNG)
        self.contenido = self._cargar(_optimizar_foto(validado), (TipoMime.JPEG,))  # y guarda el JPEG optimizado

    @classmethod
    def crear(cls, habitacion, contenido: bytes, orden: int | None = None, descripcion: str = "") -> "FotoHabitacion":
        if orden is None:
            maximo = habitacion.fotos.aggregate(m=Max("orden"))["m"]
            orden = 0 if maximo is None else maximo + 1
        foto = cls(habitacion=habitacion, orden=orden, descripcion=descripcion)
        foto.cargar(contenido)
        foto.save()
        return foto

    def clean(self):
        super().clean()
        if not self.contenido:
            raise ValidationError("Falta el contenido de la foto: use cargar() o crear().")
        if self._state.adding and self.habitacion_id and self.habitacion.fotos.count() >= MAX_FOTOS_HABITACION:
            raise ValidationError(f"Cada habitación admite hasta {MAX_FOTOS_HABITACION} fotos. Elimine alguna para subir otra.")

    def __str__(self):
        return f"Foto {self.orden} de {self.habitacion}"
