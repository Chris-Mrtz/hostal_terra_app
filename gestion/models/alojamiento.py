"""Habitaciones del hostal.
"""
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from .choices import EstadoLimpieza, TipoHabitacion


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
