"""Serializadores del módulo de cobros: panel de cuenta de la reserva, caja y reembolsos."""
from decimal import Decimal

from django.urls import reverse
from rest_framework import serializers

from . import services_cobros
from .models import (
    EstadoPago,
    EstadoReembolso,
    EstadoSesionCaja,
    MetodoPago,
    Moneda,
    Pago,
    ProveedorPago,
    Reembolso,
    SesionCaja,
    TipoTarjeta,
)
from .serializers import _CONTROL


# ---------------------------------------------------------------------------
# Salida
# ---------------------------------------------------------------------------
class PagoCuentaSerializer(serializers.ModelSerializer):
    """Un pago tal como lo muestra el panel de cuenta (usa los reembolsos ya cargados con prefetch)."""

    usuario_registra = serializers.CharField(source="usuario_registra.username", read_only=True, default=None)
    url_comprobante = serializers.SerializerMethodField()
    monto_reembolsado = serializers.SerializerMethodField()
    monto_reembolsable = serializers.SerializerMethodField()
    puede_anular = serializers.SerializerMethodField()
    puede_reembolsar = serializers.SerializerMethodField()

    class Meta:
        model = Pago
        fields = (
            "id", "num_comprobante", "fecha_pago", "metodo_pago", "estado_pago", "canal_cobro", "proveedor",
            "monto_total", "moneda", "monto_moneda_original", "tipo_cambio",
            "tipo_tarjeta", "marca_tarjeta", "ultimos_4", "codigo_autorizacion", "cuotas", "num_voucher_pos",
            "banco", "num_operacion", "usuario_registra", "url_comprobante",
            "monto_reembolsado", "monto_reembolsable", "puede_anular", "puede_reembolsar",
        )
        read_only_fields = fields

    def _reembolsos(self, obj):
        return list(obj.reembolsos.all())

    def _sumas(self, obj) -> tuple[Decimal, Decimal]:
        rs = self._reembolsos(obj)
        completados = sum((r.monto for r in rs if r.estado == EstadoReembolso.COMPLETADO), Decimal(0))
        pendientes = sum((r.monto for r in rs if r.estado == EstadoReembolso.PENDIENTE), Decimal(0))
        return completados, pendientes

    def get_url_comprobante(self, obj) -> str | None:
        return reverse("pago-comprobante", args=[obj.pk]) if obj.estado_pago != EstadoPago.PENDIENTE else None

    def get_monto_reembolsado(self, obj) -> str:
        return str(self._sumas(obj)[0])

    def get_monto_reembolsable(self, obj) -> str:
        if obj.estado_pago != EstadoPago.PAGADO:
            return "0"
        completados, pendientes = self._sumas(obj)
        return str(max(obj.monto_total - completados - pendientes, Decimal(0)))

    def get_puede_anular(self, obj) -> bool:
        """Espejo de las reglas de `anular_pago` para ocultar el botón; el servidor decide."""
        if obj.estado_pago == EstadoPago.PENDIENTE:
            return True
        if obj.estado_pago != EstadoPago.PAGADO or obj.proveedor != ProveedorPago.MANUAL:
            return False
        if any(r.estado != EstadoReembolso.FALLIDO for r in self._reembolsos(obj)):
            return False
        return not (obj.sesion_caja_id and obj.sesion_caja.estado == EstadoSesionCaja.CERRADA)

    def get_puede_reembolsar(self, obj) -> bool:
        return Decimal(self.get_monto_reembolsable(obj)) > 0


class ReembolsoSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True, default=None)
    num_comprobante = serializers.CharField(source="pago.num_comprobante", read_only=True)
    moneda = serializers.CharField(source="pago.moneda", read_only=True)

    class Meta:
        model = Reembolso
        fields = (
            "id", "pago", "num_comprobante", "monto", "monto_moneda_original", "moneda", "estado", "motivo",
            "referencia_proveedor", "usuario", "fecha_solicitud", "fecha_completado",
        )
        read_only_fields = fields


class SesionCajaSerializer(serializers.ModelSerializer):
    usuario_apertura = serializers.CharField(source="usuario_apertura.username", read_only=True)
    usuario_cierre = serializers.CharField(source="usuario_cierre.username", read_only=True, default=None)
    resumen = serializers.SerializerMethodField()

    class Meta:
        model = SesionCaja
        fields = (
            "id", "moneda", "estado", "usuario_apertura", "usuario_cierre", "fecha_apertura", "fecha_cierre",
            "fondo_inicial", "efectivo_esperado", "efectivo_contado", "diferencia", "observaciones", "resumen",
        )
        read_only_fields = fields

    def get_resumen(self, obj) -> dict:
        return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in services_cobros.resumen_caja(obj).items()}


# ---------------------------------------------------------------------------
# Entrada
# ---------------------------------------------------------------------------
class _EntradaSegura(serializers.Serializer):
    """Rechaza caracteres de control en cualquier texto recibido (igual que SerializerSeguro)."""

    def validate(self, attrs):
        for campo, valor in attrs.items():
            if isinstance(valor, str) and _CONTROL.search(valor):
                raise serializers.ValidationError({campo: "Contiene caracteres no permitidos."})
        return super().validate(attrs)


class RegistrarPagoSerializer(_EntradaSegura):
    metodo_pago = serializers.ChoiceField(choices=MetodoPago.choices)
    monto = serializers.IntegerField(min_value=1, required=False, help_text="CLP; solo si moneda = CLP.")
    moneda = serializers.ChoiceField(choices=Moneda.choices, default=Moneda.CLP)
    monto_moneda_original = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False)
    tipo_cambio = serializers.DecimalField(max_digits=12, decimal_places=4, min_value=Decimal("0.0001"), required=False)
    tipo_tarjeta = serializers.ChoiceField(choices=TipoTarjeta.choices, required=False, allow_blank=True)
    marca_tarjeta = serializers.CharField(max_length=20, required=False, allow_blank=True)
    ultimos_4 = serializers.RegexField(r"^\d{4}$", required=False, allow_blank=True, error_messages={"invalid": "Deben ser 4 dígitos."})
    codigo_autorizacion = serializers.CharField(max_length=30, required=False, allow_blank=True)
    cuotas = serializers.IntegerField(min_value=1, max_value=48, default=1)
    num_voucher_pos = serializers.CharField(max_length=30, required=False, allow_blank=True)
    banco = serializers.CharField(max_length=60, required=False, allow_blank=True)
    num_operacion = serializers.CharField(max_length=40, required=False, allow_blank=True)
    clave_idempotencia = serializers.CharField(max_length=64, required=False)
    permitir_sobrepago = serializers.BooleanField(default=False)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs["moneda"] == Moneda.CLP:
            if "monto" not in attrs:
                raise serializers.ValidationError({"monto": "Indique el monto."})
        else:
            faltan = {c: "Obligatorio en moneda extranjera." for c in ("monto_moneda_original", "tipo_cambio") if c not in attrs}
            if faltan:
                raise serializers.ValidationError(faltan)
        return attrs


class CobroOnlineSerializer(_EntradaSegura):
    monto = serializers.IntegerField(min_value=1)
    clave_idempotencia = serializers.CharField(max_length=64, required=False)


class ReembolsoCrearSerializer(_EntradaSegura):
    monto = serializers.IntegerField(min_value=1)
    motivo = serializers.CharField(max_length=255)
    monto_moneda_original = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False)


class AnularPagoSerializer(_EntradaSegura):
    motivo = serializers.CharField(max_length=60, required=False, allow_blank=True)


class AbrirCajaSerializer(_EntradaSegura):
    moneda = serializers.ChoiceField(choices=Moneda.choices, default=Moneda.CLP)
    fondo_inicial = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"), default=Decimal("0"))
    observaciones = serializers.CharField(max_length=500, required=False, allow_blank=True)


class CerrarCajaSerializer(_EntradaSegura):
    efectivo_contado = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))
    observaciones = serializers.CharField(max_length=500, required=False, allow_blank=True)
