"""Cobros: pagos, sesiones de caja y reembolsos.

`Pago.monto_total` siempre está en CLP; en moneda extranjera se conservan el monto
original y el tipo de cambio.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .choices import (
    TRANSICIONES_PAGO,
    TRANSICIONES_REEMBOLSO,
    CanalCobro,
    EstadoPago,
    EstadoReembolso,
    EstadoReserva,
    EstadoSesionCaja,
    MetodoPago,
    Moneda,
    ProveedorPago,
    TipoTarjeta,
)
from .base import generar_num_comprobante, ValidaAlGuardar
from .reservas import Reserva


# Pago
class Pago(ValidaAlGuardar):
    """
    Pago de una reserva. `monto_total` siempre está en CLP (los reportes y el saldo dependen de eso).
    En un pago en moneda extranjera, `monto_total` es el equivalente en CLP y se conservan
    el monto original y el tipo de cambio.
    """

    reserva = models.ForeignKey(Reserva, on_delete=models.RESTRICT, related_name="pagos")
    monto_total = models.DecimalField(
        max_digits=10, decimal_places=0, validators=[MinValueValidator(0)],
        help_text="En pesos chilenos. En moneda extranjera: equivalente en CLP.",
    )
    metodo_pago = models.CharField(max_length=15, choices=MetodoPago.choices, default=MetodoPago.EFECTIVO)
    estado_pago = models.CharField(max_length=10, choices=EstadoPago.choices, default=EstadoPago.PAGADO)
    num_comprobante = models.CharField(max_length=30, unique=True, default=generar_num_comprobante)
    fecha_pago = models.DateTimeField(default=timezone.now)

    # --- Moneda (los pagos existentes quedan en CLP) ---
    moneda = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.CLP)
    monto_moneda_original = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
        help_text="Monto en la moneda pagada (solo si no es CLP).",
    )
    tipo_cambio = models.DecimalField(
        max_digits=12, decimal_places=4, null=True, blank=True,
        help_text="CLP por 1 unidad de la moneda pagada (solo si no es CLP).",
    )

    # --- Canal y pasarela ---
    canal_cobro = models.CharField(max_length=10, choices=CanalCobro.choices, default=CanalCobro.RECEPCION)
    proveedor = models.CharField(max_length=16, choices=ProveedorPago.choices, default=ProveedorPago.MANUAL)
    referencia_pasarela = models.CharField(max_length=120, blank=True, help_text="Token/ID en la pasarela.")
    # Evita doble cobro por reintentos o doble clic. NULL = pago manual sin clave.
    clave_idempotencia = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)

    # --- Tarjeta (jamás guardar número completo ni CVV) ---
    tipo_tarjeta = models.CharField(max_length=8, choices=TipoTarjeta.choices, blank=True)
    marca_tarjeta = models.CharField(max_length=20, blank=True)
    ultimos_4 = models.CharField(
        max_length=4, blank=True, validators=[RegexValidator(r"^\d{4}$", "Deben ser 4 dígitos.")]
    )
    codigo_autorizacion = models.CharField(max_length=30, blank=True)
    cuotas = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    num_voucher_pos = models.CharField("N° de voucher POS", max_length=30, blank=True)

    # --- Transferencia ---
    banco = models.CharField(max_length=60, blank=True)
    num_operacion = models.CharField("N° de operación", max_length=40, blank=True)

    # --- Trazabilidad ---
    sesion_caja = models.ForeignKey(
        "SesionCaja", on_delete=models.RESTRICT, null=True, blank=True, related_name="pagos"
    )
    usuario_registra = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="pagos_registrados",
    )

    # (estado_pago, monto_total, metodo_pago, reserva_id, moneda, monto_moneda_original, tipo_cambio)
    _CAMPOS_SNAPSHOT = (
        "estado_pago", "monto_total", "metodo_pago", "reserva_id",
        "moneda", "monto_moneda_original", "tipo_cambio",
    )
    _snapshot = None  # valores tal como están en la BD

    class Meta:
        db_table = "pago"
        ordering = ["-fecha_pago"]
        indexes = [
            models.Index(fields=["estado_pago", "fecha_pago"], name="ix_pago_estado_fecha"),
            models.Index(fields=["referencia_pasarela"], name="ix_pago_ref_pasarela"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(monto_total__gte=0), name="ck_pago_monto"),
            models.CheckConstraint(condition=Q(estado_pago__in=EstadoPago.values), name="ck_pago_estado"),
            models.CheckConstraint(condition=Q(moneda__in=Moneda.values), name="ck_pago_moneda"),
            models.CheckConstraint(condition=Q(cuotas__gte=1), name="ck_pago_cuotas"),
            models.CheckConstraint(
                condition=Q(moneda="CLP") | Q(monto_moneda_original__isnull=False, tipo_cambio__isnull=False),
                name="ck_pago_moneda_ext",
            ),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        d = instancia.__dict__
        if set(cls._CAMPOS_SNAPSHOT) <= d.keys():
            instancia._snapshot = tuple(d[c] for c in cls._CAMPOS_SNAPSHOT)
        return instancia

    def _valores_actuales(self) -> tuple:
        return tuple(getattr(self, c) for c in self._CAMPOS_SNAPSHOT)

    # -- Montos -----------------------------------------------------------------
    def calcular_monto_clp(self) -> Decimal:
        return (Decimal(self.monto_moneda_original) * Decimal(self.tipo_cambio)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )

    @property
    def monto_en_moneda_caja(self):
        """Monto en la moneda en que se pagó (lo que entra físicamente a la caja)."""
        return self.monto_total if self.moneda == Moneda.CLP else self.monto_moneda_original

    def monto_reembolsado(self, incluir_pendientes: bool = False) -> Decimal:
        estados = [EstadoReembolso.COMPLETADO]
        if incluir_pendientes:
            estados.append(EstadoReembolso.PENDIENTE)
        return self.reembolsos.filter(estado__in=estados).aggregate(t=Sum("monto"))["t"] or Decimal(0)

    def monto_reembolsable(self) -> Decimal:
        return self.monto_total - self.monto_reembolsado(incluir_pendientes=True)

    # -- Validaciones -------------------------------------------------------------
    def clean(self):
        super().clean()
        original = None if self._state.adding or self._snapshot is None else self._snapshot[0]
        if original is None and self.estado_pago == EstadoPago.ANULADO:
            raise ValidationError({"estado_pago": "Un pago nuevo no puede nacer anulado."})
        if original and self.estado_pago != original and self.estado_pago not in TRANSICIONES_PAGO[original]:
            raise ValidationError({"estado_pago": f"Transición inválida: {original} → {self.estado_pago}."})
        if original in (EstadoPago.PAGADO, EstadoPago.ANULADO) and (
            self._valores_actuales()[1:] != self._snapshot[1:]
        ):
            raise ValidationError("Un pago cerrado no se modifica: anúlelo y registre uno nuevo.")
        if (
            self.reserva_id
            and self.reserva.estado_reserva == EstadoReserva.CANCELADA
            and self.estado_pago == EstadoPago.PAGADO
            and original != EstadoPago.PAGADO
        ):
            raise ValidationError({"reserva": "No se pueden registrar pagos sobre una reserva cancelada."})

        errores = {}
        # Moneda
        if self.moneda == Moneda.CLP:
            if self.monto_moneda_original is not None or self.tipo_cambio is not None:
                errores["moneda"] = "Un pago en CLP no lleva monto original ni tipo de cambio."
        elif not self.monto_moneda_original or not self.tipo_cambio:
            errores["moneda"] = "Un pago en moneda extranjera requiere el monto original y el tipo de cambio."
        elif self.monto_total is not None and abs(self.calcular_monto_clp() - self.monto_total) > 1:
            errores["monto_total"] = (
                f"No coincide con {self.monto_moneda_original} {self.moneda} × {self.tipo_cambio} "
                f"= {self.calcular_monto_clp()} CLP."
            )
        # Canal y tarjeta
        if self.canal_cobro == CanalCobro.ONLINE and self.proveedor == ProveedorPago.MANUAL:
            errores["proveedor"] = "Un cobro online requiere una pasarela."
        if self.tipo_tarjeta:
            # TODO: cuando el front envíe tipo_tarjeta, exigirlo si metodo_pago == TARJETA.
            if self.metodo_pago != MetodoPago.TARJETA:
                errores["tipo_tarjeta"] = "Solo aplica a pagos con tarjeta."
            elif self.tipo_tarjeta == TipoTarjeta.DEBITO and self.cuotas != 1:
                errores["cuotas"] = "El débito no admite cuotas."
        # Caja
        if self.sesion_caja_id:
            if self.metodo_pago != MetodoPago.EFECTIVO:
                errores["sesion_caja"] = "Solo los pagos en efectivo van a una sesión de caja."
            elif self._state.adding:
                if self.sesion_caja.estado != EstadoSesionCaja.ABIERTA:
                    errores["sesion_caja"] = "La sesión de caja está cerrada."
                elif self.sesion_caja.moneda != self.moneda:
                    errores["sesion_caja"] = "La moneda del pago no coincide con la de la caja."
        elif (
            self._state.adding
            and self.metodo_pago == MetodoPago.EFECTIVO
            and self.estado_pago == EstadoPago.PAGADO
            and getattr(settings, "CAJA_OBLIGATORIA", False)
        ):
            errores["sesion_caja"] = "Un pago en efectivo requiere una sesión de caja abierta."
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self._snapshot = self._valores_actuales()

    def anular(self):
        self.estado_pago = EstadoPago.ANULADO
        self.save()

    def __str__(self):
        return f"{self.num_comprobante} · ${self.monto_total}"


# SesionCaja (turno de efectivo, una moneda por sesión)
class SesionCaja(ValidaAlGuardar):
    usuario_apertura = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.RESTRICT, related_name="sesiones_caja"
    )
    usuario_cierre = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.RESTRICT, null=True, blank=True, related_name="+",
        editable=False,
    )
    moneda = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.CLP)
    estado = models.CharField(max_length=10, choices=EstadoSesionCaja.choices, default=EstadoSesionCaja.ABIERTA)
    fecha_apertura = models.DateTimeField(default=timezone.now)
    fecha_cierre = models.DateTimeField(null=True, blank=True, editable=False)
    fondo_inicial = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    efectivo_esperado = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, editable=False)
    efectivo_contado = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, editable=False)
    diferencia = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, editable=False)
    observaciones = models.TextField(blank=True)

    _estado_original = None

    class Meta:
        db_table = "sesion_caja"
        verbose_name = "sesión de caja"
        verbose_name_plural = "sesiones de caja"
        ordering = ["-fecha_apertura"]
        constraints = [
            models.CheckConstraint(condition=Q(estado__in=EstadoSesionCaja.values), name="ck_caja_estado"),
            models.CheckConstraint(condition=Q(moneda__in=Moneda.values), name="ck_caja_moneda"),
            # Una sesión abierta por usuario y moneda.
            models.UniqueConstraint(
                fields=["usuario_apertura", "moneda"],
                condition=Q(estado="ABIERTA"),
                name="uq_caja_abierta_usuario_moneda",
            ),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        instancia._estado_original = instancia.__dict__.get("estado")
        return instancia

    def clean(self):
        super().clean()
        if not self._state.adding and self._estado_original == EstadoSesionCaja.CERRADA:
            raise ValidationError("Una sesión de caja cerrada no se modifica.")

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self._estado_original = self.estado

    def calcular_efectivo_esperado(self) -> Decimal:
        """Fondo inicial + efectivo cobrado − reembolsos en efectivo, en la moneda de la caja."""
        es_clp = self.moneda == Moneda.CLP
        entradas = self.pagos.filter(
            metodo_pago=MetodoPago.EFECTIVO, estado_pago=EstadoPago.PAGADO
        ).aggregate(t=Sum("monto_total" if es_clp else "monto_moneda_original"))["t"] or Decimal(0)
        salidas = self.reembolsos.filter(estado=EstadoReembolso.COMPLETADO).aggregate(
            t=Sum("monto" if es_clp else "monto_moneda_original")
        )["t"] or Decimal(0)
        return self.fondo_inicial + entradas - salidas

    def cerrar(self, usuario, efectivo_contado, observaciones: str = "") -> None:
        with transaction.atomic():
            sesion = SesionCaja.objects.select_for_update().get(pk=self.pk)
            if sesion.estado != EstadoSesionCaja.ABIERTA:
                raise ValidationError("La sesión de caja ya está cerrada.")
            contado = Decimal(efectivo_contado)
            esperado = sesion.calcular_efectivo_esperado()
            sesion.efectivo_esperado = esperado
            sesion.efectivo_contado = contado
            sesion.diferencia = contado - esperado
            sesion.estado = EstadoSesionCaja.CERRADA
            sesion.fecha_cierre = timezone.now()
            sesion.usuario_cierre = usuario
            sesion.observaciones = observaciones or sesion.observaciones
            sesion.save()
        self.refresh_from_db()

    def __str__(self):
        return f"Caja #{self.pk} {self.moneda} ({self.get_estado_display()})"


# Reembolso (total o parcial; el Pago original no se modifica)
class Reembolso(ValidaAlGuardar):
    pago = models.ForeignKey(Pago, on_delete=models.RESTRICT, related_name="reembolsos")
    monto = models.DecimalField(max_digits=10, decimal_places=0, validators=[MinValueValidator(1)])  # CLP
    monto_moneda_original = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    estado = models.CharField(max_length=10, choices=EstadoReembolso.choices, default=EstadoReembolso.PENDIENTE)
    motivo = models.CharField(max_length=255)
    referencia_proveedor = models.CharField(max_length=120, blank=True)
    sesion_caja = models.ForeignKey(
        SesionCaja, on_delete=models.RESTRICT, null=True, blank=True, related_name="reembolsos"
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="reembolsos_registrados",
    )
    fecha_solicitud = models.DateTimeField(default=timezone.now, editable=False)
    fecha_completado = models.DateTimeField(null=True, blank=True, editable=False)

    _snapshot = None  # (estado, monto, monto_moneda_original, pago_id)

    class Meta:
        db_table = "reembolso"
        ordering = ["-fecha_solicitud"]
        constraints = [
            models.CheckConstraint(condition=Q(monto__gt=0), name="ck_reembolso_monto"),
            models.CheckConstraint(condition=Q(estado__in=EstadoReembolso.values), name="ck_reembolso_estado"),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        d = instancia.__dict__
        if {"estado", "monto", "monto_moneda_original", "pago_id"} <= d.keys():
            instancia._snapshot = (d["estado"], d["monto"], d["monto_moneda_original"], d["pago_id"])
        return instancia

    def clean(self):
        super().clean()
        original = None if self._state.adding or self._snapshot is None else self._snapshot[0]
        errores = {}
        if original is None:
            if self.estado != EstadoReembolso.PENDIENTE:
                errores["estado"] = "Un reembolso nuevo nace pendiente."
            if self.pago_id:
                pago = self.pago
                if pago.estado_pago != EstadoPago.PAGADO:
                    errores["pago"] = "Solo se reembolsan pagos con estado Pagado."
                elif self.monto and self.monto > pago.monto_reembolsable():
                    errores["monto"] = f"Excede lo reembolsable de este pago (${pago.monto_reembolsable()})."
                if pago.moneda != Moneda.CLP and not self.monto_moneda_original:
                    errores["monto_moneda_original"] = "Indique el monto en la moneda original del pago."
                if self.sesion_caja_id:
                    if pago.metodo_pago != MetodoPago.EFECTIVO:
                        errores["sesion_caja"] = "Solo los reembolsos en efectivo van a una sesión de caja."
                    elif self.sesion_caja.estado != EstadoSesionCaja.ABIERTA:
                        errores["sesion_caja"] = "La sesión de caja está cerrada."
                    elif self.sesion_caja.moneda != pago.moneda:
                        errores["sesion_caja"] = "La moneda del reembolso no coincide con la de la caja."
                elif pago.metodo_pago == MetodoPago.EFECTIVO and getattr(settings, "CAJA_OBLIGATORIA", False):
                    errores["sesion_caja"] = "Un reembolso en efectivo requiere una sesión de caja abierta."
        else:
            if self.estado != original and self.estado not in TRANSICIONES_REEMBOLSO[original]:
                errores["estado"] = f"Transición inválida: {original} → {self.estado}."
            if (self.monto, self.monto_moneda_original, self.pago_id) != self._snapshot[1:]:
                errores["monto"] = "Un reembolso registrado no modifica sus montos."
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.pago_id:
                # Serializa reembolsos concurrentes sobre el mismo pago (evita reembolsar de más).
                Pago.objects.select_for_update().get(pk=self.pago_id)
            super().save(*args, **kwargs)
            self._snapshot = (self.estado, self.monto, self.monto_moneda_original, self.pago_id)

    def completar(self, referencia: str = "") -> None:
        self.estado = EstadoReembolso.COMPLETADO
        self.fecha_completado = timezone.now()
        if referencia:
            self.referencia_proveedor = referencia[:120]
        self.save()

    def fallar(self) -> None:
        self.estado = EstadoReembolso.FALLIDO
        self.save()

    def __str__(self):
        return f"Reembolso ${self.monto} de {self.pago.num_comprobante} ({self.get_estado_display()})"
