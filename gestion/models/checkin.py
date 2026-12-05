"""
Check-in digital: constancia de que el huésped completó el formulario en línea y bitácora de los
envíos automáticos o manuales del enlace.

Los datos personales (documento, firma, consentimiento) viven en `huespedes` y `documentos`; aquí solo
se guarda el hecho y su trazabilidad, sin datos personales en claro (el correo va enmascarado).
"""
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .base import RegistroInmutable
from .choices import CanalEnvio, EstadoEnvio, MotivoEnvio
from .reservas import Reserva


class CheckinDigital(RegistroInmutable):
    """Una fila por reserva: se crea cuando el huésped termina el formulario y no se modifica."""

    reserva = models.OneToOneField(Reserva, on_delete=models.CASCADE, related_name="checkin_digital")
    completado_en = models.DateTimeField(default=timezone.now)
    hora_llegada_estimada = models.TimeField(null=True, blank=True)
    firma_incluida = models.BooleanField(default=False)
    version_consentimiento = models.CharField(max_length=20)

    class Meta:
        db_table = "checkin_digital"
        verbose_name = "check-in digital"
        verbose_name_plural = "check-ins digitales"
        ordering = ["-completado_en"]

    def __str__(self):
        return f"Check-in digital de {self.reserva.codigo_reserva}"


class EnvioEnlaceCheckin(RegistroInmutable):
    """Cada intento de enviar el enlace de check-in. `destinatario` es el correo enmascarado (a***@dominio)."""

    reserva = models.ForeignKey(Reserva, on_delete=models.SET_NULL, null=True, blank=True, related_name="envios_checkin")
    canal = models.CharField(max_length=10, choices=CanalEnvio.choices, default=CanalEnvio.EMAIL)
    destinatario = models.CharField(max_length=120)
    motivo = models.CharField(max_length=12, choices=MotivoEnvio.choices)
    estado = models.CharField(max_length=10, choices=EstadoEnvio.choices)
    detalle_error = models.CharField(max_length=255, blank=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    fecha_hora = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "envio_enlace_checkin"
        verbose_name = "envío de enlace de check-in"
        verbose_name_plural = "envíos de enlace de check-in"
        ordering = ["-fecha_hora"]
        indexes = [models.Index(fields=["reserva", "estado"], name="ix_envio_reserva_estado")]
        constraints = [
            models.CheckConstraint(condition=Q(estado__in=EstadoEnvio.values), name="ck_envio_estado"),
            models.CheckConstraint(condition=Q(motivo__in=MotivoEnvio.values), name="ck_envio_motivo"),
            models.CheckConstraint(condition=Q(canal__in=CanalEnvio.values), name="ck_envio_canal"),
        ]

    def __str__(self):
        return f"{self.get_motivo_display()} · {self.get_estado_display()} · {self.destinatario}"
