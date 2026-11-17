"""Bitácoras inmutables: sincronización con Booking.com y auditoría de acciones.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone

from .choices import DireccionSync, EstadoSync
from .base import RegistroInmutable
from .reservas import Reserva


# LogSincronizacion (trazabilidad de Booking.com en ambos sentidos)
class LogSincronizacion(RegistroInmutable):
    reserva = models.ForeignKey(
        Reserva, on_delete=models.SET_NULL, null=True, blank=True, related_name="logs_sync"
    )
    fecha_hora = models.DateTimeField(default=timezone.now)
    canal_externo = models.CharField(max_length=40, default="Booking.com")
    direccion = models.CharField(max_length=10, choices=DireccionSync.choices, default=DireccionSync.SALIDA)
    codigo_http = models.IntegerField(help_text="Código HTTP de la respuesta (0 = sin conexión).")
    estado_sync = models.CharField(max_length=10, choices=EstadoSync.choices)
    mensaje_detalle = models.CharField(max_length=255)

    class Meta:
        db_table = "log_sincronizacion"
        verbose_name = "log de sincronización"
        verbose_name_plural = "logs de sincronización"
        ordering = ["-fecha_hora"]
        indexes = [models.Index(fields=["estado_sync", "fecha_hora"], name="ix_log_estado_fecha")]

    def __str__(self):
        return f"[{self.estado_sync}] {self.get_direccion_display()} HTTP {self.codigo_http}"


# BitacoraAuditoria (inmutable)
class BitacoraAuditoria(RegistroInmutable):
    # RESTRICT: un usuario con historial se desactiva, no se elimina.
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.RESTRICT, related_name="auditorias")
    accion_realizada = models.CharField(max_length=100)
    tabla_afectada = models.CharField(max_length=60)
    id_registro_afectado = models.PositiveBigIntegerField(null=True, blank=True)
    fecha_hora = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "bitacora_auditoria"
        verbose_name = "bitácora de auditoría"
        verbose_name_plural = "bitácora de auditoría"
        ordering = ["-fecha_hora"]

    @classmethod
    def registrar(cls, usuario, accion: str, instancia=None, tabla: str | None = None):
        """Atajo: BitacoraAuditoria.registrar(request.user, 'CREAR_RESERVA', reserva)."""
        return cls.objects.create(
            usuario=usuario,
            accion_realizada=accion[:100],
            tabla_afectada=tabla or (instancia._meta.db_table if instancia is not None else ""),
            id_registro_afectado=getattr(instancia, "pk", None),
        )

    def __str__(self):
        return f"{self.fecha_hora:%d-%m-%Y %H:%M} {self.usuario} {self.accion_realizada}"
