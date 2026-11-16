"""Catálogo de servicios secundarios, sus fotos y los consumos de cada reserva.
"""
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

from .choices import (
    TRANSICIONES_CONSUMO,
    CategoriaServicio,
    EstadoConsumo,
    EstadoReserva,
    TipoMime,
    TipoOperacion,
)
from .base import ArchivoBinario
from .reservas import Reserva


# ServicioSecundario (catálogo POS)
class ServicioSecundario(models.Model):
    nombre_producto = models.CharField(max_length=120)
    categoria = models.CharField(max_length=10, choices=CategoriaServicio.choices)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=0, validators=[MinValueValidator(0)])
    stock_disponible = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "servicio_secundario"
        verbose_name = "servicio secundario"
        verbose_name_plural = "servicios secundarios"
        ordering = ["categoria", "nombre_producto"]
        constraints = [
            models.CheckConstraint(condition=Q(precio_unitario__gte=0), name="ck_serv_precio"),
        ]

    def __str__(self):
        return f"{self.nombre_producto} ({self.get_categoria_display()})"


# FotoServicio (fotos del catálogo; públicas, sin cifrar)
class FotoServicio(ArchivoBinario):
    servicio = models.ForeignKey(ServicioSecundario, on_delete=models.RESTRICT, related_name="fotos")
    contenido = models.BinaryField(editable=False)
    orden = models.PositiveSmallIntegerField(default=0)

    FORMATOS = (TipoMime.JPEG, TipoMime.PNG)

    class Meta:
        db_table = "foto_servicio"
        verbose_name = "foto de servicio"
        verbose_name_plural = "fotos de servicios"
        ordering = ["servicio", "orden"]
        constraints = [
            models.UniqueConstraint(fields=["servicio", "orden"], name="uq_foto_servicio_orden"),
            models.CheckConstraint(condition=Q(tamano_bytes__gt=0), name="ck_foto_tamano"),
            models.CheckConstraint(condition=Q(tipo_mime__in=[TipoMime.JPEG, TipoMime.PNG]), name="ck_foto_mime"),
        ]

    def cargar(self, contenido: bytes) -> None:
        self.contenido = self._cargar(contenido, self.FORMATOS)

    @classmethod
    def crear(cls, servicio, contenido: bytes, orden: int = 0) -> "FotoServicio":
        foto = cls(servicio=servicio, orden=orden)
        foto.cargar(contenido)
        foto.save()
        return foto

    def clean(self):
        super().clean()
        if not self.contenido:
            raise ValidationError("Falta el contenido de la foto: use cargar() o crear().")

    def __str__(self):
        return f"Foto {self.orden} de {self.servicio.nombre_producto}"


# ConsumoServicio (venta, arriendo y solicitudes; stock con devolución)
class ConsumoServicio(models.Model):
    reserva = models.ForeignKey(
        Reserva, on_delete=models.RESTRICT, null=True, blank=True, related_name="consumos"
    )  # null = venta a público sin reserva
    servicio = models.ForeignKey(ServicioSecundario, on_delete=models.RESTRICT, related_name="consumos")
    tipo_operacion = models.CharField(max_length=20, choices=TipoOperacion.choices, default=TipoOperacion.VENTA)
    estado = models.CharField(max_length=10, choices=EstadoConsumo.choices, default=EstadoConsumo.PENDIENTE)
    cantidad = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    subtotal = models.DecimalField(max_digits=12, decimal_places=0, default=0, editable=False)
    fecha_solicitud = models.DateTimeField(default=timezone.now)
    fecha_devolucion = models.DateTimeField(null=True, blank=True, editable=False)

    _snapshot = None  # (estado, tipo_operacion, cantidad, servicio_id) tal como está en la BD

    class Meta:
        db_table = "consumo_servicio"
        verbose_name = "consumo de servicio"
        verbose_name_plural = "consumos de servicios"
        ordering = ["-fecha_solicitud"]
        indexes = [models.Index(fields=["estado", "tipo_operacion"], name="ix_consumo_estado")]
        constraints = [
            models.CheckConstraint(condition=Q(cantidad__gt=0), name="ck_consumo_cantidad"),
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="ck_consumo_subtotal"),
            models.CheckConstraint(condition=Q(estado__in=EstadoConsumo.values), name="ck_consumo_estado"),
            # Solo un arriendo puede quedar DEVUELTO.
            models.CheckConstraint(
                condition=~Q(estado=EstadoConsumo.DEVUELTO) | Q(tipo_operacion=TipoOperacion.ARRIENDO),
                name="ck_consumo_devolucion",
            ),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        d = instancia.__dict__
        if {"estado", "tipo_operacion", "cantidad", "servicio_id"} <= d.keys():
            instancia._snapshot = (d["estado"], d["tipo_operacion"], d["cantidad"], d["servicio_id"])
        return instancia

    # -- Estado ---------------------------------------------------------------
    @property
    def _estado_original(self):
        return None if self._state.adding or self._snapshot is None else self._snapshot[0]

    def _entra_a_confirmado(self) -> bool:
        """True si este guardado confirma la operación (y debe descontar stock)."""
        return self.estado == EstadoConsumo.CONFIRMADO and self._estado_original in (None, EstadoConsumo.PENDIENTE)

    def _registra_devolucion(self) -> bool:
        return self.estado == EstadoConsumo.DEVUELTO and self._estado_original == EstadoConsumo.CONFIRMADO

    def clean(self):
        super().clean()
        if not self.servicio_id:
            return
        original = self._estado_original
        errores = {}

        if original is None:
            if self.estado not in (EstadoConsumo.PENDIENTE, EstadoConsumo.CONFIRMADO):
                errores["estado"] = "Una operación nueva solo puede quedar pendiente o confirmada."
            if not self.servicio.activo:
                errores["servicio"] = "El servicio está inactivo."
            if self.reserva_id and self.reserva.estado_reserva in (EstadoReserva.CANCELADA, EstadoReserva.CHECKOUT):
                errores["reserva"] = "La reserva ya no admite consumos."
        else:
            if self.estado != original and self.estado not in TRANSICIONES_CONSUMO.get(original, set()):
                errores["estado"] = f"Transición inválida: {original} → {self.estado}."
            if original != EstadoConsumo.PENDIENTE and (
                (self.tipo_operacion, self.cantidad, self.servicio_id) != self._snapshot[1:]
            ):
                errores["cantidad"] = "Una operación cerrada no puede modificarse; registre una nueva."

        if self.tipo_operacion == TipoOperacion.SOLICITUD_HUESPED and self.estado == EstadoConsumo.CONFIRMADO:
            errores["tipo_operacion"] = "Para confirmar una solicitud, indique si es venta o arriendo."
        if self.estado == EstadoConsumo.DEVUELTO and self.tipo_operacion != TipoOperacion.ARRIENDO:
            errores["estado"] = "Solo un arriendo puede devolverse."
        if (
            self._entra_a_confirmado()
            and self.cantidad
            and self.servicio.stock_disponible < self.cantidad
        ):
            errores["cantidad"] = f"Stock insuficiente: quedan {self.servicio.stock_disponible} unidades."
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.servicio_id:
                # Bloqueo de la fila del servicio: evita descuentos concurrentes sobre el mismo stock.
                self.servicio = ServicioSecundario.objects.select_for_update().get(pk=self.servicio_id)
                if self._estado_original in (None, EstadoConsumo.PENDIENTE) and self.cantidad:
                    self.subtotal = self.servicio.precio_unitario * self.cantidad
            self.full_clean()
            if self._entra_a_confirmado():
                self.servicio.stock_disponible -= self.cantidad
                self.servicio.save(update_fields=["stock_disponible"])
            elif self._registra_devolucion():
                self.servicio.stock_disponible += self.cantidad
                self.servicio.save(update_fields=["stock_disponible"])
                self.fecha_devolucion = timezone.now()
            super().save(*args, **kwargs)
            self._snapshot = (self.estado, self.tipo_operacion, self.cantidad, self.servicio_id)

    # -- Transiciones de negocio --------------------------------------------
    def confirmar(self, tipo_operacion: str | None = None):
        """Concreta la venta o el arriendo (descuenta stock). Una solicitud debe indicar el tipo."""
        if tipo_operacion:
            self.tipo_operacion = tipo_operacion
        self.estado = EstadoConsumo.CONFIRMADO
        self.save()

    def rechazar(self):
        self.estado = EstadoConsumo.RECHAZADO
        self.save()

    def registrar_devolucion(self):
        """Devuelve un equipo arrendado (repone stock)."""
        self.estado = EstadoConsumo.DEVUELTO
        self.save()

    def __str__(self):
        return f"{self.get_tipo_operacion_display()} · {self.servicio.nombre_producto} x{self.cantidad}"
