"""Integración con pasarelas de pago: bitácora de llamadas y webhooks idempotentes.
"""
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .choices import OperacionPasarela, ProveedorPago
from .base import RegistroInmutable
from .pagos import Pago


# TransaccionPasarela (bitácora inmutable de cada llamada a una pasarela)
class TransaccionPasarela(RegistroInmutable):
    """
    Los campos *_resumen son TEXTO ya saneado (sin número de tarjeta ni CVV) y truncado:
    se evita JSONField por la regla de 100% relacional del proyecto.
    """

    pago = models.ForeignKey(Pago, on_delete=models.RESTRICT, null=True, blank=True, related_name="transacciones")
    proveedor = models.CharField(max_length=16, choices=ProveedorPago.choices)
    operacion = models.CharField(max_length=10, choices=OperacionPasarela.choices)
    token = models.CharField(max_length=255, blank=True)
    orden_compra = models.CharField(max_length=64, blank=True)
    solicitud_resumen = models.TextField(blank=True)
    respuesta_resumen = models.TextField(blank=True)
    codigo_http = models.PositiveSmallIntegerField(null=True, blank=True)
    codigo_respuesta = models.CharField(max_length=30, blank=True)
    exitosa = models.BooleanField(null=True)
    error = models.TextField(blank=True)
    fecha_hora = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "transaccion_pasarela"
        verbose_name = "transacción de pasarela"
        verbose_name_plural = "transacciones de pasarela"
        ordering = ["-fecha_hora"]
        indexes = [
            models.Index(fields=["proveedor", "token"], name="ix_trx_proveedor_token"),
            models.Index(fields=["orden_compra"], name="ix_trx_orden_compra"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(operacion__in=OperacionPasarela.values), name="ck_trx_operacion"),
        ]

    def __str__(self):
        return f"{self.proveedor} {self.operacion} ({'ok' if self.exitosa else 'error'})"


# EventoWebhookPago (procesamiento idempotente de avisos de pasarelas)
class EventoWebhookPago(models.Model):
    proveedor = models.CharField(max_length=16, choices=ProveedorPago.choices)
    id_evento = models.CharField(max_length=120)
    cuerpo = models.TextField(help_text="Cuerpo recibido, sin datos de tarjeta.")
    firma_valida = models.BooleanField(default=False)
    recibido_en = models.DateTimeField(default=timezone.now)
    procesado_en = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        db_table = "evento_webhook_pago"
        verbose_name = "evento webhook de pago"
        verbose_name_plural = "eventos webhook de pago"
        ordering = ["-recibido_en"]
        constraints = [
            models.UniqueConstraint(fields=["proveedor", "id_evento"], name="uq_webhook_pago_evento"),
        ]

    def __str__(self):
        return f"{self.proveedor} {self.id_evento}"
