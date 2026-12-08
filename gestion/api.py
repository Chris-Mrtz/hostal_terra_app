"""
API REST (Django REST Framework) que consume React. Todas las vistas son CBV.

- Personal (ADMIN y RECEPCIONISTA): sesión de Django + token CSRF.
- Solo ADMIN: usuarios, auditoría, catálogo, habitaciones y borrado físico.
- Público: portal del huésped (enlace firmado) y webhook de Booking.com (firma HMAC).
- Automatización: tareas diarias (token secreto TAREAS_TOKEN).
"""
import hmac
import json
import logging
from datetime import date, timedelta

import django_filters
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Prefetch, ProtectedError, Q, RestrictedError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework.views import exception_handler as manejador_drf

from . import reportes, seguridad, services, services_checkin, services_cobros
from .models import (
    BitacoraAuditoria,
    CheckinDigital,
    ConsumoServicio,
    DocumentoHuesped,
    EstadoConsumo,
    EstadoPago,
    ESTADOS_ACTIVOS,
    EstadoReserva,
    FotoHabitacion,
    FotoServicio,
    Habitacion,
    Huesped,
    LogSincronizacion,
    Pago,
    Reserva,
    ServicioSecundario,
    TipoDocumento,
    TipoOperacion,
)
from .permissions import EsAdmin, EsPersonal, PermisosPorAccionMixin, es_admin, rol_de
from .serializers import (
    BitacoraAuditoriaSerializer,
    CatalogoPublicoSerializer,
    CheckinSerializer,
    ConfirmarConsumoSerializer,
    ConsumoServicioSerializer,
    DocumentoHuespedSerializer,
    EstadoLimpiezaSerializer,
    FotoHabitacionSerializer,
    FotoServicioSerializer,
    HabitacionSerializer,
    HuespedSerializer,
    LogSincronizacionSerializer,
    PagoSerializer,
    PreRegistroSerializer,
    ReservaDetalleSerializer,
    ReservaSerializer,
    ServicioSecundarioSerializer,
    SolicitudPortalLecturaSerializer,
    SolicitudPortalSerializer,
    UsuarioSerializer,
)
from .serializers_cobros import AnularPagoSerializer, ReembolsoCrearSerializer, ReembolsoSerializer

logger = logging.getLogger(__name__)
User = get_user_model()


# ---------------------------------------------------------------------------
# Errores: las reglas de los modelos (ValidationError de Django) se devuelven como 400
# ---------------------------------------------------------------------------
class Conflicto(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "La operación no es posible en el estado actual."


def manejador_excepciones(exc, context):
    if isinstance(exc, DjangoValidationError):
        detalle = getattr(exc, "message_dict", None) or {"detail": exc.messages}
        if "__all__" in detalle:
            detalle["non_field_errors"] = detalle.pop("__all__")
        exc = serializers.ValidationError(detalle)
    elif isinstance(exc, DjangoPermissionDenied):
        exc = Conflicto(str(exc))
    return manejador_drf(exc, context)


# ---------------------------------------------------------------------------
# Borrado controlado: físico solo sin dependencias (sección 6 de las instrucciones)
# ---------------------------------------------------------------------------
class BorradoControladoMixin:
    alternativa_borrado = ""

    def validar_borrado(self, instancia) -> None:
        """Reglas previas propias de cada recurso (lanzar Conflicto si no procede)."""

    def ejecutar_borrado(self, instancia) -> None:
        instancia.delete()

    def destroy(self, request, *args, **kwargs):
        instancia = self.get_object()
        self.validar_borrado(instancia)
        tabla, pk = instancia._meta.db_table, instancia.pk
        try:
            with transaction.atomic():
                self.ejecutar_borrado(instancia)
        except (RestrictedError, ProtectedError):
            raise Conflicto(f"No se puede eliminar porque tiene registros asociados. {self.alternativa_borrado}".strip())
        services.auditar(request.user, f"ELIMINAR_{tabla.upper()}", tabla=tabla, id_registro=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _archivo(contenido: bytes, mime: str, nombre: str, adjunto: bool = True) -> HttpResponse:
    respuesta = HttpResponse(bytes(contenido), content_type=mime)
    disposicion = "attachment" if adjunto else "inline"
    respuesta["Content-Disposition"] = f'{disposicion}; filename="{nombre}"'
    return respuesta


_EXTENSION = {"image/jpeg": "jpg", "image/png": "png", "application/pdf": "pdf"}


# ---------------------------------------------------------------------------
# Sesión y panel del día
# ---------------------------------------------------------------------------
class SesionView(APIView):
    """Usuario y rol actuales, para que React muestre u oculte opciones del menú."""

    def get(self, request):
        u = request.user
        return Response({
            "usuario": u.username,
            "nombre": u.get_full_name() or u.username,
            "rol": rol_de(u),
            "es_admin": es_admin(u),
        })


class PanelDiaView(APIView):
    """Llegadas y salidas de hoy (RF-15) y huéspedes alojados."""

    def get(self, request):
        hoy = timezone.localdate()
        base = Reserva.objects.select_related("huesped", "habitacion")
        llegadas = base.filter(fecha_inicio=hoy, estado_reserva__in=(EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA))
        salidas = base.filter(fecha_fin__lte=hoy, estado_reserva=EstadoReserva.CHECKIN)
        alojados = base.filter(estado_reserva=EstadoReserva.CHECKIN)
        # Dos conteos en una sola consulta (sección 11: aggregate + Count con filtro).
        totales = Reserva.objects.aggregate(
            llegadas=Count("id", filter=Q(fecha_inicio=hoy, estado_reserva__in=(EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA))),
            salidas=Count("id", filter=Q(fecha_fin__lte=hoy, estado_reserva=EstadoReserva.CHECKIN)),
        )
        return Response({
            "fecha": hoy,
            "totales": totales,
            "llegadas": ReservaSerializer(llegadas, many=True).data,
            "salidas": ReservaSerializer(salidas, many=True).data,
            "alojados": ReservaSerializer(alojados, many=True).data,
        })


def _rango_fechas(request, max_dias=92):
    """Lee y valida ?desde=&hasta= (AAAA-MM-DD). Rango [desde, hasta): la salida no ocupa la noche."""
    try:
        desde = date.fromisoformat(request.query_params.get("desde", ""))
        hasta = date.fromisoformat(request.query_params.get("hasta", ""))
    except ValueError:
        raise serializers.ValidationError({"detail": "Indique 'desde' y 'hasta' con formato AAAA-MM-DD."})
    if hasta <= desde:
        raise serializers.ValidationError({"hasta": "La fecha de salida debe ser posterior a la de llegada."})
    if (hasta - desde).days > max_dias:
        raise serializers.ValidationError({"hasta": f"El rango máximo es de {max_dias} días."})
    return desde, hasta


class DisponibilidadView(APIView):
    """
    Disponibilidad por habitación para un rango (HU-01, RF-03).
    Usa la misma regla que Reserva._validar_disponibilidad: solapa si inicio < fin_b y fin > inicio_b,
    por lo que el día de salida queda libre. Solo lectura: la reserva real se vuelve a validar al guardar.
    """

    permission_classes = [EsPersonal]

    def get(self, request):
        desde, hasta = _rango_fechas(request, max_dias=60)
        try:
            huespedes = int(request.query_params.get("huespedes", 1))
        except ValueError:
            huespedes = 0
        if huespedes < 1 or huespedes > 50:
            raise serializers.ValidationError({"huespedes": "Indique una cantidad de huéspedes válida."})

        ocupadas = {
            r["habitacion_id"]: r
            for r in Reserva.objects.filter(
                estado_reserva__in=ESTADOS_ACTIVOS, fecha_inicio__lt=hasta, fecha_fin__gt=desde
            ).values("habitacion_id", "codigo_reserva", "fecha_inicio", "fecha_fin")
        }
        noches = (hasta - desde).days
        habitaciones = []
        for h in Habitacion.objects.order_by("numero"):
            choque = ocupadas.get(h.id)
            if not h.disponible:
                motivo = "No disponible para reservas."
            elif h.estado_limpieza == "MANTENIMIENTO":
                motivo = "En mantenimiento."
            elif huespedes > h.capacidad_plazas:
                motivo = f"Admite {h.capacidad_plazas} huésped(es)."
            elif choque:
                motivo = f"Ocupada ({choque['fecha_inicio']:%d-%m} a {choque['fecha_fin']:%d-%m})."
            else:
                motivo = ""
            habitaciones.append({
                "id": h.id, "numero": h.numero, "tipo_habitacion": h.tipo_habitacion,
                "capacidad_plazas": h.capacidad_plazas, "precio_noche": h.precio_noche,
                "libre": not motivo, "motivo": motivo, "total": h.precio_noche * noches,
            })
        return Response({
            "desde": desde, "hasta": hasta, "noches": noches, "huespedes": huespedes,
            "libres": sum(1 for h in habitaciones if h["libre"]),
            "habitaciones": habitaciones,
            "consultado": timezone.now(),
        })


class CalendarioView(APIView):
    """Reservas activas del rango, con canal de origen para colorear el calendario (RF-02)."""

    permission_classes = [EsPersonal]

    def get(self, request):
        desde, hasta = _rango_fechas(request, max_dias=92)
        reservas = (
            Reserva.objects.filter(estado_reserva__in=ESTADOS_ACTIVOS, fecha_inicio__lt=hasta, fecha_fin__gt=desde)
            .select_related("huesped", "habitacion")
            .order_by("habitacion__numero", "fecha_inicio")
        )
        return Response({
            "desde": desde, "hasta": hasta,
            "habitaciones": list(
                Habitacion.objects.order_by("numero").values(
                    "id", "numero", "tipo_habitacion", "capacidad_plazas", "precio_noche", "disponible"
                )
            ),
            "reservas": [
                {
                    "id": r.id, "codigo": r.codigo_reserva, "habitacion": r.habitacion_id,
                    "fecha_inicio": r.fecha_inicio, "fecha_fin": r.fecha_fin,
                    "estado": r.estado_reserva, "canal": r.canal_origen,
                    "huesped": r.huesped.nombre_completo, "cantidad_huespedes": r.cantidad_huespedes,
                }
                for r in reservas
            ],
            "consultado": timezone.now(),
        })


# ---------------------------------------------------------------------------
# Reportes (solo ADMIN: RNF-SEG-02, bloqueo en el servidor)
# ---------------------------------------------------------------------------
def _periodo(request, desde_k, hasta_k, obligatorio=True):
    try:
        d, h = request.query_params.get(desde_k), request.query_params.get(hasta_k)
        if not d and not h and not obligatorio:
            return None
        desde, hasta = date.fromisoformat(d or ""), date.fromisoformat(h or "")
    except ValueError:
        raise serializers.ValidationError({"detail": f"Indique '{desde_k}' y '{hasta_k}' con formato AAAA-MM-DD."})
    if hasta < desde:
        raise serializers.ValidationError({hasta_k: "La fecha final no puede ser anterior a la inicial."})
    if (hasta - desde).days + 1 > reportes.MAX_DIAS:
        raise serializers.ValidationError({hasta_k: f"El periodo máximo es de {reportes.MAX_DIAS} días."})
    return desde, hasta


def _datos_reporte(request):
    desde, hasta = _periodo(request, "desde", "hasta")
    actual = reportes.calcular(desde, hasta)
    comp = _periodo(request, "comparar_desde", "comparar_hasta", obligatorio=False)
    if comp is None:
        return actual, None, None
    anterior = reportes.calcular(*comp)
    return actual, anterior, reportes.comparar(actual, anterior)


class ReporteView(APIView):
    """Indicadores del periodo y, opcionalmente, su comparación con otro rango elegido a mano."""

    permission_classes = [EsAdmin]

    def get(self, request):
        actual, anterior, variaciones = _datos_reporte(request)
        return Response({"actual": actual, "comparado": anterior, "variaciones": variaciones})


class ReporteExportarView(APIView):
    """Descarga el mismo reporte en PDF o CSV (planilla). Queda en la bitácora."""

    permission_classes = [EsAdmin]

    def get(self, request):
        formato = request.query_params.get("formato", "")
        if formato not in ("pdf", "csv"):
            raise serializers.ValidationError({"formato": "Use 'pdf' o 'csv'."})
        actual, anterior, variaciones = _datos_reporte(request)
        p = actual["periodo"]
        nombre = f"reporte_hostal_terra_{p['desde']}_{p['hasta']}.{formato}"
        if formato == "pdf":
            cuerpo, tipo = reportes.exportar_pdf(actual, anterior, variaciones), "application/pdf"
        else:
            cuerpo, tipo = reportes.exportar_csv(actual, anterior, variaciones), "text/csv; charset=utf-8"
        services.auditar(request.user, f"EXPORTAR_REPORTE_{formato.upper()}", tabla="reporte")
        respuesta = HttpResponse(cuerpo, content_type=tipo)
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        respuesta["Cache-Control"] = "no-store"
        return respuesta


# ---------------------------------------------------------------------------
# Habitaciones
# ---------------------------------------------------------------------------
class HabitacionViewSet(PermisosPorAccionMixin, BorradoControladoMixin, viewsets.ModelViewSet):
    queryset = Habitacion.objects.prefetch_related(Prefetch("fotos", queryset=FotoHabitacion.objects.defer("contenido")))
    serializer_class = HabitacionSerializer
    permisos_por_accion = {
        "list": [EsPersonal], "retrieve": [EsPersonal], "estado_limpieza": [EsPersonal], "*": [EsAdmin],
    }
    filterset_fields = ("tipo_habitacion", "estado_limpieza", "disponible")
    ordering_fields = ("numero", "precio_noche")
    alternativa_borrado = "Márquela como no disponible."

    @action(detail=True, methods=["post"], url_path="estado-limpieza", serializer_class=EstadoLimpiezaSerializer)
    def estado_limpieza(self, request, pk=None):
        habitacion = self.get_object()
        datos = EstadoLimpiezaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        habitacion.estado_limpieza = datos.validated_data["estado_limpieza"]
        habitacion.save(update_fields=["estado_limpieza"])
        return Response(HabitacionSerializer(habitacion).data)

    # --- Fotos del sitio público (solo ADMIN: cae en el permiso "*") ---------------------------------
    @action(detail=True, methods=["post"], serializer_class=FotoHabitacionSerializer)
    def fotos(self, request, pk=None):
        habitacion = self.get_object()
        datos = FotoHabitacionSerializer(data=request.data, context={"request": request, "habitacion": habitacion})
        datos.is_valid(raise_exception=True)
        foto = datos.save()
        services.auditar(request.user, "SUBIR_FOTO_HABITACION", foto)
        return Response(FotoHabitacionSerializer(foto, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"fotos/(?P<foto_id>\d+)")
    def borrar_foto(self, request, pk=None, foto_id=None):
        foto = get_object_or_404(FotoHabitacion.objects.defer("contenido"), pk=foto_id, habitacion_id=pk)
        services.auditar(request.user, "BORRAR_FOTO_HABITACION", foto)
        foto.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path=r"fotos/(?P<foto_id>\d+)/principal")
    def foto_principal(self, request, pk=None, foto_id=None):
        """Deja la foto elegida en primer lugar (la que se ve en el sitio y en la lista de reservas)."""
        habitacion = self.get_object()
        with transaction.atomic():
            fotos = list(FotoHabitacion.objects.defer("contenido").filter(habitacion=habitacion).order_by("orden", "id"))
            elegida = next((f for f in fotos if f.pk == int(foto_id)), None)
            if elegida is None:
                raise Http404
            nuevo_orden = [elegida] + [f for f in fotos if f.pk != elegida.pk]
            # Dos pasos para no chocar con la restricción de orden único (habitación, orden).
            FotoHabitacion.objects.filter(habitacion=habitacion).update(orden=F("orden") + 1000)
            for posicion, foto in enumerate(nuevo_orden):
                FotoHabitacion.objects.filter(pk=foto.pk).update(orden=posicion)
        services.auditar(request.user, "FOTO_PRINCIPAL_HABITACION", elegida)
        habitacion = self.get_queryset().get(pk=habitacion.pk)
        return Response(HabitacionSerializer(habitacion, context={"request": request}).data)


# ---------------------------------------------------------------------------
# Huéspedes y documentos
# ---------------------------------------------------------------------------
class HuespedFilter(django_filters.FilterSet):
    documento = django_filters.CharFilter(method="por_documento", label="N° de documento (búsqueda exacta)")
    vencidos = django_filters.BooleanFilter(method="por_vencimiento", label="Retención vencida, sin reservas activas")

    class Meta:
        model = Huesped
        fields = ("tipo_documento", "anonimizado", "consentimiento_ley")

    def por_vencimiento(self, queryset, name, valor):
        pendientes = Huesped.pendientes_de_anonimizar().values("pk")
        return queryset.filter(pk__in=pendientes) if valor else queryset.exclude(pk__in=pendientes)

    def por_documento(self, queryset, name, valor):
        """Busca por el hash: el número nunca se compara en claro en la base de datos."""
        hashes = []
        for tipo in TipoDocumento.values:
            try:
                hashes.append(seguridad.hash_documento(tipo, seguridad.normalizar_documento(tipo, valor)))
            except DjangoValidationError:
                continue
        return queryset.filter(documento_hash__in=hashes)


class HuespedViewSet(PermisosPorAccionMixin, BorradoControladoMixin, viewsets.ModelViewSet):
    queryset = Huesped.objects.all()
    serializer_class = HuespedSerializer
    permisos_por_accion = {"destroy": [EsAdmin], "anonimizar": [EsAdmin], "*": [EsPersonal]}
    filterset_class = HuespedFilter
    search_fields = ("nombres", "apellidos", "email")
    ordering_fields = ("apellidos", "nombres", "fecha_retencion_max")
    alternativa_borrado = "Sus datos se anonimizarán al cumplirse 1 año desde su último check-out."

    def perform_create(self, serializer):
        services.auditar(self.request.user, "CREAR_HUESPED", serializer.save())

    def perform_update(self, serializer):
        services.auditar(self.request.user, "EDITAR_HUESPED", serializer.save())

    def ejecutar_borrado(self, instancia):
        if instancia.documentos.exists():
            raise RestrictedError("tiene documentos", set())
        instancia.delete()

    @action(detail=True, methods=["post"])
    def anonimizar(self, request, pk=None):
        huesped = self.get_object()
        if huesped.reservas.filter(estado_reserva__in=(EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA, EstadoReserva.CHECKIN)).exists():
            raise Conflicto("El huésped tiene reservas activas.")
        huesped.anonimizar()
        services.auditar(request.user, "ANONIMIZAR_HUESPED", huesped)
        return Response(HuespedSerializer(huesped).data)


class DocumentoHuespedViewSet(
    PermisosPorAccionMixin, BorradoControladoMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
    mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet,
):
    # El binario nunca se carga al listar: solo al descargar.
    queryset = DocumentoHuesped.objects.defer("contenido_cifrado").select_related("huesped", "reserva")
    serializer_class = DocumentoHuespedSerializer
    permisos_por_accion = {"destroy": [EsAdmin], "*": [EsPersonal]}
    filterset_fields = ("huesped", "reserva", "tipo")

    def perform_create(self, serializer):
        services.auditar(self.request.user, "CARGAR_DOCUMENTO", serializer.save())

    @action(detail=True, methods=["get"])
    def descargar(self, request, pk=None):
        documento = get_object_or_404(DocumentoHuesped, pk=pk)
        contenido = documento.obtener_contenido()
        services.auditar(request.user, "DESCARGAR_DOCUMENTO", documento)
        respuesta = _archivo(contenido, documento.tipo_mime, f"{documento.tipo.lower()}_{documento.pk}.{_EXTENSION[documento.tipo_mime]}")
        respuesta["Cache-Control"] = "no-store"
        return respuesta


# ---------------------------------------------------------------------------
# Reservas
# ---------------------------------------------------------------------------
class ReservaFilter(django_filters.FilterSet):
    desde = django_filters.DateFilter(field_name="fecha_fin", lookup_expr="gt", label="Estadías que terminan después de")
    hasta = django_filters.DateFilter(field_name="fecha_inicio", lookup_expr="lt", label="Estadías que empiezan antes de")

    class Meta:
        model = Reserva
        fields = ("estado_reserva", "canal_origen", "habitacion", "huesped")


class ReservaViewSet(PermisosPorAccionMixin, BorradoControladoMixin, viewsets.ModelViewSet):
    queryset = Reserva.objects.select_related("huesped", "habitacion", "usuario_crea")
    permisos_por_accion = {"destroy": [EsAdmin], "*": [EsPersonal]}
    filterset_class = ReservaFilter
    search_fields = ("codigo_reserva", "id_externo_booking", "huesped__nombres", "huesped__apellidos", "huesped__email")
    ordering_fields = ("fecha_inicio", "fecha_fin", "estado_reserva")
    alternativa_borrado = "Cancele la reserva."

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ReservaDetalleSerializer
        if self.action == "checkin":
            return CheckinSerializer
        return ReservaSerializer

    def get_queryset(self):
        return super().get_queryset().annotate(
            checkin_digital_completo=Exists(CheckinDigital.objects.filter(reserva=OuterRef("pk")))
        )

    def perform_create(self, serializer):
        services.auditar(self.request.user, "CREAR_RESERVA", serializer.save())

    def perform_update(self, serializer):
        services.auditar(self.request.user, "EDITAR_RESERVA", serializer.save())

    def validar_borrado(self, instancia):
        if instancia.estado_reserva != EstadoReserva.CANCELADA:
            raise Conflicto("Solo se elimina una reserva cancelada. Cancélela primero (libera las fechas en Booking.com).")

    def ejecutar_borrado(self, instancia):
        if instancia.pagos.exists() or instancia.consumos.exists() or instancia.documentos.exists():
            raise RestrictedError("tiene pagos, consumos o documentos", set())
        instancia.delete()

    def _transicion(self, request, metodo: str, accion: str):
        reserva = self.get_object()
        getattr(reserva, metodo)()
        services.auditar(request.user, accion, reserva)
        return Response(ReservaDetalleSerializer(reserva, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def confirmar(self, request, pk=None):
        return self._transicion(request, "confirmar", "CONFIRMAR_RESERVA")

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        return self._transicion(request, "cancelar", "CANCELAR_RESERVA")

    @action(detail=True, methods=["post"])
    def checkin(self, request, pk=None):
        reserva = self.get_object()
        datos = CheckinSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        services.realizar_checkin(reserva, datos.validated_data["firma"], request.user)
        return Response(ReservaDetalleSerializer(reserva, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def checkout(self, request, pk=None):
        reserva = self.get_object()
        services.realizar_checkout(reserva, request.user)
        return Response(ReservaDetalleSerializer(reserva, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="enlace-portal")
    def enlace_portal(self, request, pk=None):
        reserva = self.get_object()
        if reserva.estado_reserva not in (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA):
            raise Conflicto("El enlace de pre-registro solo se genera antes del check-in.")
        token = services.generar_token_portal(reserva)
        services.auditar(request.user, "GENERAR_ENLACE_PORTAL", reserva)
        return Response({
            "url": request.build_absolute_uri(reverse("portal", args=[token])),
            "valido_hasta": reserva.fecha_fin,
        })


# ---------------------------------------------------------------------------
# Pagos y comprobante
# ---------------------------------------------------------------------------
class PagoViewSet(PermisosPorAccionMixin, BorradoControladoMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """
    Consulta de pagos y acciones sobre ellos. Los pagos NO se crean ni se editan con POST/PUT directo
    (se saltarían las reglas de caja, saldo e idempotencia): se registran con los servicios de cobros
    (api_cobros: cuenta de la reserva). Anular y reembolsar pasan por `services_cobros`.
    """

    queryset = Pago.objects.select_related("reserva", "reserva__huesped", "reserva__habitacion")
    serializer_class = PagoSerializer
    permisos_por_accion = {"destroy": [EsAdmin], "reembolsar": [EsAdmin], "*": [EsPersonal]}
    filterset_fields = ("reserva", "estado_pago", "metodo_pago")
    search_fields = ("num_comprobante", "reserva__codigo_reserva")
    ordering_fields = ("fecha_pago", "monto_total")

    def validar_borrado(self, instancia):
        if instancia.estado_pago == EstadoPago.PAGADO:
            raise Conflicto("Un pago pagado no se elimina: anúlelo.")

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        pago = self.get_object()
        entrada = AnularPagoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services_cobros.anular_pago(pago, request.user, entrada.validated_data.get("motivo", ""))
        pago.refresh_from_db()
        return Response(PagoSerializer(pago).data)

    @action(detail=True, methods=["post"])
    def reembolsar(self, request, pk=None):
        """Reembolso total o parcial (solo administradora). Un cobro online se devuelve en la pasarela."""
        pago = self.get_object()
        entrada = ReembolsoCrearSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        reembolso = services_cobros.solicitar_reembolso(
            pago, d["monto"], d["motivo"], request.user, monto_moneda_original=d.get("monto_moneda_original")
        )
        return Response(ReembolsoSerializer(reembolso).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def comprobante(self, request, pk=None):
        pago = self.get_object()
        if pago.estado_pago == EstadoPago.PENDIENTE:
            raise Conflicto("El comprobante se emite cuando el pago está pagado.")
        services.auditar(request.user, "EMITIR_COMPROBANTE", pago)
        return _archivo(services.generar_comprobante_pdf(pago), "application/pdf", f"{pago.num_comprobante}.pdf")


# ---------------------------------------------------------------------------
# Catálogo y punto de venta
# ---------------------------------------------------------------------------
class ServicioSecundarioViewSet(PermisosPorAccionMixin, BorradoControladoMixin, viewsets.ModelViewSet):
    queryset = ServicioSecundario.objects.prefetch_related(
        Prefetch("fotos", queryset=FotoServicio.objects.defer("contenido"))
    )
    serializer_class = ServicioSecundarioSerializer
    permisos_por_accion = {"list": [EsPersonal], "retrieve": [EsPersonal], "*": [EsAdmin]}
    filterset_fields = ("categoria", "activo")
    search_fields = ("nombre_producto",)
    alternativa_borrado = "Desactívelo."

    def ejecutar_borrado(self, instancia):
        if instancia.consumos.exists():
            raise RestrictedError("tiene consumos", set())
        instancia.fotos.all().delete()  # las fotos son parte del producto
        instancia.delete()

    @action(detail=True, methods=["post"], serializer_class=FotoServicioSerializer)
    def fotos(self, request, pk=None):
        servicio = self.get_object()
        datos = FotoServicioSerializer(data=request.data, context={"request": request, "servicio": servicio})
        datos.is_valid(raise_exception=True)
        datos.save()
        return Response(datos.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"fotos/(?P<foto_id>\d+)")
    def borrar_foto(self, request, pk=None, foto_id=None):
        get_object_or_404(FotoServicio, pk=foto_id, servicio_id=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConsumoServicioViewSet(
    PermisosPorAccionMixin, BorradoControladoMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
    mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet,
):
    """Ventas, arriendos y solicitudes. El estado solo cambia con las acciones."""

    queryset = ConsumoServicio.objects.select_related("servicio", "reserva")
    serializer_class = ConsumoServicioSerializer
    permisos_por_accion = {"destroy": [EsAdmin], "*": [EsPersonal]}
    filterset_fields = ("estado", "tipo_operacion", "reserva", "servicio", "servicio__categoria")
    ordering_fields = ("fecha_solicitud",)

    def perform_create(self, serializer):
        services.auditar(self.request.user, "REGISTRAR_CONSUMO", serializer.save())

    def validar_borrado(self, instancia):
        if instancia.estado in (EstadoConsumo.CONFIRMADO, EstadoConsumo.DEVUELTO):
            raise Conflicto("Una venta o arriendo concretado no se elimina.")

    def _accion(self, request, metodo: str, accion: str, **kwargs):
        consumo = self.get_object()
        getattr(consumo, metodo)(**kwargs)
        services.auditar(request.user, accion, consumo)
        return Response(ConsumoServicioSerializer(consumo).data)

    @action(detail=True, methods=["post"], serializer_class=ConfirmarConsumoSerializer)
    def confirmar(self, request, pk=None):
        datos = ConfirmarConsumoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        return self._accion(request, "confirmar", "CONFIRMAR_CONSUMO", tipo_operacion=datos.validated_data.get("tipo_operacion"))

    @action(detail=True, methods=["post"])
    def rechazar(self, request, pk=None):
        return self._accion(request, "rechazar", "RECHAZAR_CONSUMO")

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        return self._accion(request, "registrar_devolucion", "DEVOLVER_ARRIENDO")


class FotoPublicaView(APIView):
    """Foto del catálogo (pública solo si el producto está activo)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, pk):
        foto = get_object_or_404(FotoServicio, pk=pk, servicio__activo=True)
        respuesta = _archivo(foto.contenido, foto.tipo_mime, f"foto_{foto.pk}.{_EXTENSION[foto.tipo_mime]}", adjunto=False)
        respuesta["Cache-Control"] = "public, max-age=3600"
        return respuesta


# ---------------------------------------------------------------------------
# Trazabilidad y usuarios
# ---------------------------------------------------------------------------
class LogSincronizacionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LogSincronizacion.objects.select_related("reserva")
    serializer_class = LogSincronizacionSerializer
    filterset_fields = ("estado_sync", "direccion", "reserva")


class BitacoraFilter(django_filters.FilterSet):
    desde = django_filters.DateFilter(field_name="fecha_hora", lookup_expr="date__gte")
    hasta = django_filters.DateFilter(field_name="fecha_hora", lookup_expr="date__lte")

    class Meta:
        model = BitacoraAuditoria
        fields = ("usuario", "tabla_afectada", "accion_realizada")


class BitacoraAuditoriaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = BitacoraAuditoria.objects.select_related("usuario")
    serializer_class = BitacoraAuditoriaSerializer
    permission_classes = [EsAdmin]
    filterset_class = BitacoraFilter


class UsuarioViewSet(viewsets.ModelViewSet):
    queryset = User.objects.select_related("perfil").order_by("username")
    serializer_class = UsuarioSerializer
    permission_classes = [EsAdmin]
    filterset_fields = ("is_active", "perfil__rol")
    search_fields = ("username", "first_name", "last_name", "email")

    def get_queryset(self):
        """
        Marca con `solicitud_registro` las cuentas que nacieron en /registro/ (dejan el evento
        REGISTRO_USUARIO en la bitácora). `?pendientes=true` lista solo las solicitudes sin resolver:
        inactivas y que nunca iniciaron sesión.
        """
        consulta = super().get_queryset().annotate(
            solicitud_registro=Exists(
                BitacoraAuditoria.objects.filter(usuario=OuterRef("pk"), accion_realizada="REGISTRO_USUARIO")
            )
        )
        if self.request.query_params.get("pendientes") == "true":
            consulta = consulta.filter(is_active=False, solicitud_registro=True, last_login__isnull=True)
        return consulta

    def perform_create(self, serializer):
        services.auditar(self.request.user, "CREAR_USUARIO", serializer.save())

    def perform_update(self, serializer):
        services.auditar(self.request.user, "EDITAR_USUARIO", serializer.save())

    def destroy(self, request, *args, **kwargs):
        """Los usuarios no se borran (la bitácora los referencia): se desactivan."""
        usuario = self.get_object()
        if usuario.pk == request.user.pk:
            raise Conflicto("No puede desactivar su propia cuenta.")
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])
        services.auditar(request.user, "DESACTIVAR_USUARIO", usuario)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Portal del huésped (público, con enlace firmado)
# ---------------------------------------------------------------------------
class PortalBaseView(APIView):
    authentication_classes = []  # sin sesión: no hay cookie que robar ni CSRF que aplicar
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "portal"

    def reserva(self, token: str) -> Reserva:
        try:
            return services.reserva_desde_token(token)
        except services.EnlaceInvalido as exc:
            raise Http404(str(exc))


class PortalResumenView(PortalBaseView):
    def get(self, request, token):
        r = self.reserva(token)
        from . import services_checkin

        return Response({
            "codigo_reserva": r.codigo_reserva,
            "huesped": r.huesped.nombres,
            "habitacion": r.habitacion.numero,
            "fecha_inicio": r.fecha_inicio,
            "fecha_fin": r.fecha_fin,
            "preregistro_abierto": r.estado_reserva in (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA),
            "preregistro_completo": r.huesped.consentimiento_ley and r.huesped.tiene_documento,
            "checkin_digital_completo": CheckinDigital.objects.filter(reserva=r).exists(),
            "pide_firma": services_checkin.firma_en_portal(),
            "puede_pedir": services.puede_pedir_servicios(r),
            "nombres": r.huesped.nombres,
            "apellidos": r.huesped.apellidos,
            "nacionalidad": r.huesped.nacionalidad,
            "consentimiento": services_checkin.texto_consentimiento(),
            "archivo_max_mb": settings.ARCHIVO_MAX_BYTES // (1024 * 1024),
            "establecimiento": services_checkin.nombre_establecimiento(),
        })


class PortalPreRegistroView(PortalBaseView):
    def post(self, request, token):
        reserva = self.reserva(token)
        datos = PreRegistroSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        services.aplicar_preregistro(reserva, datos.validated_data)
        return Response({"detalle": "Pre-registro completado. Al llegar solo deberá firmar."}, status=status.HTTP_201_CREATED)


class PortalCatalogoView(PortalBaseView):
    def get(self, request, token):
        self.reserva(token)
        servicios = ServicioSecundario.objects.filter(activo=True).prefetch_related(
            Prefetch("fotos", queryset=FotoServicio.objects.only("id", "servicio_id", "orden"))
        )
        return Response(CatalogoPublicoSerializer(servicios, many=True).data)


class PortalSolicitudesView(PortalBaseView):
    def get(self, request, token):
        reserva = self.reserva(token)
        solicitudes = reserva.consumos.select_related("servicio").order_by("-fecha_solicitud")
        return Response(SolicitudPortalLecturaSerializer(solicitudes, many=True).data)

    def post(self, request, token):
        reserva = self.reserva(token)
        if not services.puede_pedir_servicios(reserva):
            raise Conflicto("Podrá pedir servicios cuando recepción registre su llegada.")
        datos = SolicitudPortalSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        if reserva.consumos.filter(estado=EstadoConsumo.PENDIENTE).count() >= 10:
            raise Conflicto("Tiene 10 solicitudes pendientes; recepción las atenderá pronto.")
        consumo = ConsumoServicio(
            reserva=reserva, servicio=datos.validated_data["servicio"], cantidad=datos.validated_data["cantidad"],
            tipo_operacion=TipoOperacion.SOLICITUD_HUESPED,
        )
        consumo.save()
        return Response(SolicitudPortalLecturaSerializer(consumo).data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Tareas diarias (RF-22 y envío de enlaces de check-in)
# ---------------------------------------------------------------------------
class TareasDiariasView(APIView):
    """
    La llama una vez al día la automatización (.github/workflows/tareas-diarias.yml) con la cabecera
    "Authorization: Bearer <TAREAS_TOKEN>". Sin "?aplicar=1" solo simula: no modifica ni envía nada.
    Responde 500 si algo falló, para que la automatización avise.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "tareas"

    def post(self, request):
        if not settings.TAREAS_TOKEN:
            return Response({"detalle": "Tareas no configuradas."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        recibido = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if not hmac.compare_digest(recibido.encode(), settings.TAREAS_TOKEN.encode()):
            logger.warning("Tareas diarias con token inválido desde %s", seguridad.ip_cliente(request))
            return Response({"detalle": "Token inválido."}, status=status.HTTP_401_UNAUTHORIZED)

        aplicar = request.query_params.get("aplicar") == "1"
        anonimizacion = services.anonimizar_vencidos(simular=not aplicar)
        enlaces, fallo = None, anonimizacion["con_error"] > 0
        if aplicar:
            try:
                enlaces = services_checkin.enviar_enlaces_pendientes()
                fallo = fallo or enlaces["con_error"] > 0
            except ImproperlyConfigured as exc:
                enlaces, fallo = {"detalle": str(exc)}, True
        logger.info("Tareas diarias (aplicar=%s): anonimización %s, enlaces %s", aplicar, anonimizacion, enlaces)
        return Response(
            {"aplicado": aplicar, "anonimizacion": anonimizacion, "enlaces": enlaces},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR if fallo else status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# Webhook de Booking.com (RF-04, RNF-SEG-09)
# ---------------------------------------------------------------------------
class WebhookBookingView(APIView):
    """
    Recibe avisos firmados: cabecera X-Booking-Firma = "sha256=" + HMAC-SHA256(cuerpo, BOOKING_WEBHOOK_SECRET).
    Sin firma válida se rechaza (401) sin tocar la base de datos.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "webhook"
    MAX_BYTES = 64 * 1024

    def post(self, request):
        if not settings.BOOKING_WEBHOOK_SECRET:
            logger.error("Webhook de Booking.com recibido sin BOOKING_WEBHOOK_SECRET configurado.")
            return Response({"detalle": "Webhook no configurado."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        cuerpo = request.body
        if len(cuerpo) > self.MAX_BYTES:
            return Response({"detalle": "Aviso demasiado grande."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        if not seguridad.verificar_firma_hmac(cuerpo, request.headers.get("X-Booking-Firma", ""), settings.BOOKING_WEBHOOK_SECRET):
            logger.warning("Webhook de Booking.com con firma inválida desde %s", seguridad.ip_cliente(request))
            return Response({"detalle": "Firma inválida."}, status=status.HTTP_401_UNAUTHORIZED)
        try:
            aviso = json.loads(cuerpo)
            if not isinstance(aviso, dict):
                raise ValueError
        except ValueError:
            return Response({"detalle": "JSON inválido."}, status=status.HTTP_400_BAD_REQUEST)
        codigo, mensaje = services.procesar_aviso_booking(aviso)
        return Response({"detalle": mensaje}, status=codigo)
