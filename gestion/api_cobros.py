"""
API de cobros que consume el panel de cuenta de React (misma sesión de Django + CSRF).

- Cuenta de una reserva: saldo, consumos, pagos y reembolsos (GET), registrar pago y cobrar online (POST).
- Caja: abrir, cerrar y consultar los turnos de efectivo.
- Reembolsos: reintentar uno pendiente (solo administradora).
- Retorno de la pasarela: vista de Django (no API) a la que vuelve el cliente tras pagar.

La anulación y la solicitud de reembolso de un pago viven en `PagoViewSet` (api.py).
Las reglas de negocio están en services_cobros.py; aquí solo se valida la entrada y se autoriza.
"""
from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services_cobros as sc
from .models import EstadoReserva, EstadoSesionCaja, Reembolso, Reserva, SesionCaja
from .permissions import EsAdmin, EsPersonal, es_admin
from .serializers import ConsumoServicioSerializer
from .serializers_cobros import (
    AbrirCajaSerializer,
    CerrarCajaSerializer,
    CobroOnlineSerializer,
    PagoCuentaSerializer,
    ReembolsoSerializer,
    RegistrarPagoSerializer,
    SesionCajaSerializer,
)


def _pasarela() -> str:
    return getattr(settings, "PASARELA_ONLINE", "SIMULADA")


def _reserva(pk) -> Reserva:
    return get_object_or_404(Reserva.objects.select_related("huesped", "habitacion"), pk=pk)


def _cajas_abiertas(usuario) -> dict:
    """Cajas abiertas del usuario, por moneda: {"CLP": {...}, "USD": {...}}."""
    sesiones = SesionCaja.objects.filter(usuario_apertura=usuario, estado=EstadoSesionCaja.ABIERTA).select_related(
        "usuario_apertura", "usuario_cierre"
    )
    return {s.moneda: SesionCajaSerializer(s).data for s in sesiones}


def payload_cuenta(reserva: Reserva, request) -> dict:
    """Todo lo que necesita el panel de cuenta en una sola respuesta."""
    estado = sc.estado_cuenta(reserva)
    contexto = {"request": request}
    consumos = reserva.consumos.select_related("servicio", "reserva").order_by("fecha_solicitud")
    return {
        "reserva": {
            "id": reserva.pk,
            "codigo_reserva": reserva.codigo_reserva,
            "estado_reserva": reserva.estado_reserva,
            "huesped_nombre": reserva.huesped.nombre_completo,
            "habitacion_numero": reserva.habitacion.numero,
            "fecha_inicio": reserva.fecha_inicio,
            "fecha_fin": reserva.fecha_fin,
            "noches": reserva.noches,
            "precio_noche": str(reserva.habitacion.precio_noche),
        },
        "saldo": {k: str(v) for k, v in estado["saldo"].items()},
        "consumos": ConsumoServicioSerializer(consumos, many=True, context=contexto).data,
        "pagos": PagoCuentaSerializer(estado["pagos"], many=True, context=contexto).data,
        "reembolsos": ReembolsoSerializer(estado["reembolsos"], many=True, context=contexto).data,
        "cajas": _cajas_abiertas(request.user),
        "puede_cobrar": reserva.estado_reserva != EstadoReserva.CANCELADA,
        "pasarela": _pasarela(),
    }


# ---------------------------------------------------------------------------
# Cuenta de la reserva
# ---------------------------------------------------------------------------
class CuentaReservaView(APIView):
    permission_classes = [EsPersonal]

    def get(self, request, pk):
        return Response(payload_cuenta(_reserva(pk), request))


class RegistrarPagoView(APIView):
    """Registra un pago ya cobrado (efectivo, transferencia o tarjeta en terminal físico)."""

    permission_classes = [EsPersonal]

    def post(self, request, pk):
        reserva = _reserva(pk)
        entrada = RegistrarPagoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        if d["permitir_sobrepago"] and not es_admin(request.user):
            raise PermissionDenied("Solo la administradora puede registrar un pago mayor al saldo.")
        medio = {c: d[c] for c in sc.CAMPOS_MEDIO_PAGO if d.get(c) not in (None, "")}
        sc.registrar_pago_manual(
            reserva, metodo=d["metodo_pago"], usuario=request.user, monto=d.get("monto"), moneda=d["moneda"],
            monto_moneda_original=d.get("monto_moneda_original"), tipo_cambio=d.get("tipo_cambio"),
            clave_idempotencia=d.get("clave_idempotencia"), permitir_sobrepago=d["permitir_sobrepago"], **medio,
        )
        return Response(payload_cuenta(reserva, request), status=status.HTTP_201_CREATED)


class CobroOnlineView(APIView):
    """Inicia un cobro con tarjeta en la pasarela. Devuelve la URL a la que se redirige al cliente."""

    permission_classes = [EsPersonal]

    def post(self, request, pk):
        reserva = _reserva(pk)
        entrada = CobroOnlineSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        cobro = sc.iniciar_cobro_online(
            reserva, d["monto"], request.user, request.build_absolute_uri(reverse("pago-retorno")),
            clave_idempotencia=d.get("clave_idempotencia"),
        )
        return Response(
            {"url": cobro.url, "token": cobro.token, "pago": cobro.pago.pk, "simulada": _pasarela() == "SIMULADA"},
            status=status.HTTP_201_CREATED,
        )


class ReintentarReembolsoView(APIView):
    """Reintenta un reembolso online que quedó pendiente por una falla de comunicación."""

    permission_classes = [EsAdmin]

    def post(self, request, pk):
        reembolso = get_object_or_404(Reembolso.objects.select_related("pago", "usuario"), pk=pk)
        sc.reintentar_reembolso(reembolso, request.user)
        reembolso.refresh_from_db()
        return Response(ReembolsoSerializer(reembolso).data)


# ---------------------------------------------------------------------------
# Caja
# ---------------------------------------------------------------------------
class CajaView(APIView):
    """Turnos de caja del usuario: abiertos y los últimos cerrados (la administradora ve todos)."""

    permission_classes = [EsPersonal]

    def get(self, request):
        base = SesionCaja.objects.select_related("usuario_apertura", "usuario_cierre")
        propias = base if es_admin(request.user) else base.filter(usuario_apertura=request.user)
        abiertas = base.filter(usuario_apertura=request.user, estado=EstadoSesionCaja.ABIERTA)
        recientes = propias.filter(estado=EstadoSesionCaja.CERRADA).order_by("-fecha_cierre")[:10]
        return Response({
            "abiertas": SesionCajaSerializer(abiertas, many=True).data,
            "recientes": SesionCajaSerializer(recientes, many=True).data,
        })


class AbrirCajaView(APIView):
    permission_classes = [EsPersonal]

    def post(self, request):
        entrada = AbrirCajaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        sesion = sc.abrir_caja(request.user, d["moneda"], d["fondo_inicial"], d.get("observaciones", ""))
        return Response(SesionCajaSerializer(sesion).data, status=status.HTTP_201_CREATED)


class CerrarCajaView(APIView):
    permission_classes = [EsPersonal]

    def post(self, request, pk):
        sesion = get_object_or_404(SesionCaja.objects.select_related("usuario_apertura", "usuario_cierre"), pk=pk)
        if sesion.usuario_apertura_id != request.user.pk and not es_admin(request.user):
            raise PermissionDenied("Solo quien abrió la caja (o la administradora) puede cerrarla.")
        entrada = CerrarCajaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        sc.cerrar_caja(sesion, request.user, d["efectivo_contado"], d.get("observaciones", ""))
        sesion.refresh_from_db()
        return Response(SesionCajaSerializer(sesion).data)


# ---------------------------------------------------------------------------
# Retorno desde la pasarela (el navegador del cliente vuelve aquí; no es API)
# ---------------------------------------------------------------------------
@method_decorator(csrf_exempt, name="dispatch")
class RetornoPagoView(View):
    """
    Webpay devuelve al cliente a esta URL (GET o POST). Es seguro dejarla pública: el resultado
    siempre se confirma con la pasarela (no se confía en los parámetros) y el proceso es idempotente.
    Redirige a la SPA con el resultado para que muestre el aviso y reabra la cuenta de la reserva.
    """

    http_method_names = ["get", "post"]

    def _procesar(self, request):
        params = {**request.GET.dict(), **request.POST.dict()}
        try:
            pago = sc.procesar_retorno_cobro_online(params, request.user)
            consulta = {"cobro": pago.estado_pago, "reserva": pago.reserva_id, "pago": pago.pk}
        except DjangoValidationError as exc:
            consulta = {"cobro": "ERROR", "detalle": "; ".join(exc.messages)[:200]}
        return redirect(f"{reverse('app')}?{urlencode(consulta)}")

    get = post = _procesar
