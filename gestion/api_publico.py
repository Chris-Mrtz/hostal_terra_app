"""
API pública del sitio web (sin sesión): catálogo de habitaciones, disponibilidad y solicitud de reserva.

Principios:
- La regla anti-overbooking NO se reimplementa aquí: la reserva se guarda con `Reserva.save()`, que
  bloquea la habitación (select_for_update), valida capacidad y solapamiento y recién entonces inserta.
  La consulta de disponibilidad es solo informativa; la verdad es el guardado (puede responder 409).
- Solo se expone lo mínimo: nunca códigos de otras reservas, estado de limpieza ni datos de huéspedes.
- Límite de uso por IP (ScopedRateThrottle) y por correo para que nadie bloquee fechas con solicitudes falsas.
- La reserva queda PENDIENTE (canal WEB): el personal la confirma y puede enviar el enlace del portal
  (pre-registro) desde el panel. Aquí no se entrega ese enlace: el portal del huésped aún no está integrado.
"""
import io
import re
from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Prefetch
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import seguridad
from .api import Conflicto, _rango_fechas
from .models import (
    ESTADOS_ACTIVOS,
    CanalOrigen,
    EstadoLimpieza,
    EstadoReserva,
    FotoHabitacion,
    Habitacion,
    Huesped,
    Reserva,
    TipoDocumento,
)
from .paises import PAISES
from .serializers import _CONTROL, validar_nombre, validar_telefono

MAX_NOCHES_WEB = 30          # estadías más largas se coordinan directamente con el hostal
MAX_ANTICIPACION_DIAS = 540  # ~18 meses
MAX_HUESPEDES_WEB = 10
MAX_PENDIENTES_POR_CORREO = 3

MENSAJE_OCUPADA = (
    "Esa habitación acaba de ser reservada para esas fechas. "
    "Elija otra habitación o cambie las fechas."
)


class PublicoBaseView(APIView):
    authentication_classes = []  # sin sesión: no hay cookie que robar ni CSRF que aplicar
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "publico"


def _con_fotos(queryset):
    """Precarga las fotos SIN el binario (solo id, orden y descripción): el listado no mueve imágenes."""
    return queryset.prefetch_related(Prefetch("fotos", queryset=FotoHabitacion.objects.defer("contenido")))


def _fotos_de(h):
    fotos = getattr(h, "_prefetched_objects_cache", {}).get("fotos")
    if fotos is None:
        fotos = h.fotos.defer("contenido")
    return [
        {"id": f.pk, "url": reverse("foto-habitacion-publica", args=[f.pk]), "descripcion": f.descripcion}
        for f in fotos
    ]


def _habitaciones_libres(desde, hasta, huespedes):
    """Mismas condiciones que DisponibilidadView (personal) pero devuelve solo las libres."""
    ocupadas = Reserva.objects.filter(
        estado_reserva__in=ESTADOS_ACTIVOS, fecha_inicio__lt=hasta, fecha_fin__gt=desde
    ).values_list("habitacion_id", flat=True)
    return (
        _con_fotos(Habitacion.objects.filter(disponible=True, capacidad_plazas__gte=huespedes))
        .exclude(estado_limpieza=EstadoLimpieza.MANTENIMIENTO)
        .exclude(id__in=ocupadas)
        .order_by("numero")
    )


def _datos_habitacion(h):
    return {
        "id": h.id,
        "numero": h.numero,
        "tipo_habitacion": h.tipo_habitacion,
        "tipo_nombre": h.get_tipo_habitacion_display(),
        "capacidad_plazas": h.capacidad_plazas,
        "precio_noche": int(h.precio_noche),
        "fotos": _fotos_de(h),
    }


class PaisesPublicosView(PublicoBaseView):
    """Lista de países para el selector de nacionalidad (la misma que valida la reserva)."""

    def get(self, request):
        respuesta = Response(list(PAISES))
        respuesta["Cache-Control"] = "public, max-age=86400"
        return respuesta


class HabitacionesPublicasView(PublicoBaseView):
    """Catálogo: habitaciones habilitadas para la venta, con precio y capacidad."""

    def get(self, request):
        habitaciones = _con_fotos(Habitacion.objects.filter(disponible=True)).order_by("numero")
        return Response([_datos_habitacion(h) for h in habitaciones])


ANCHOS_FOTO = {480, 960}  # variantes reducidas permitidas (?w=480 miniaturas, ?w=960 galería); sin ?w va a 1600 px


def _reducir(contenido: bytes, lado: int) -> bytes:
    with Image.open(io.BytesIO(bytes(contenido))) as img:
        img = img.convert("RGB")
        img.thumbnail((lado, lado))
        salida = io.BytesIO()
        img.save(salida, "JPEG", quality=78, optimize=True, progressive=True)
    return salida.getvalue()


class FotoHabitacionPublicaView(PublicoBaseView):
    """
    Foto de una habitación publicada. El archivo no cambia nunca (si se reemplaza, nace otra con otro id), así que
    se puede guardar en caché con ETag: el navegador no vuelve a pedir la imagen y el servidor ni la lee de la BD.
    `?w=480` o `?w=960` entrega una versión reducida: las miniaturas no descargan la foto completa (valores
    distintos se ignoran, para que nadie pueda pedir miles de tamaños y recargar el servidor).
    """

    throttle_scope = "publico_fotos"

    def get(self, request, pk):
        meta = get_object_or_404(FotoHabitacion.objects.defer("contenido"), pk=pk, habitacion__disponible=True)
        ancho = request.query_params.get("w", "")
        lado = int(ancho) if ancho.isdigit() and int(ancho) in ANCHOS_FOTO else None
        etag = f'"{meta.hash_sha256}-{lado}"' if lado else f'"{meta.hash_sha256}"'
        if request.META.get("HTTP_IF_NONE_MATCH") == etag:
            respuesta = HttpResponse(status=304)
        else:
            contenido = FotoHabitacion.objects.filter(pk=pk).values_list("contenido", flat=True).first()
            if contenido is None:
                raise Http404
            if lado:
                contenido = _reducir(contenido, lado)
            respuesta = HttpResponse(bytes(contenido), content_type=meta.tipo_mime)
            respuesta["Content-Disposition"] = f'inline; filename="habitacion_{meta.pk}.jpg"'
        respuesta["ETag"] = etag
        respuesta["Cache-Control"] = "public, max-age=86400"
        return respuesta


class DisponibilidadPublicaView(PublicoBaseView):
    """Habitaciones libres para [desde, hasta) y la cantidad de huéspedes indicada."""

    def get(self, request):
        desde, hasta = _rango_fechas(request, max_dias=MAX_NOCHES_WEB)
        if desde < timezone.localdate():
            raise serializers.ValidationError({"desde": "La llegada no puede ser anterior a hoy."})
        try:
            huespedes = int(request.query_params.get("huespedes", 1))
        except ValueError:
            huespedes = 0
        if not 1 <= huespedes <= MAX_HUESPEDES_WEB:
            raise serializers.ValidationError({"huespedes": "Indique una cantidad de huéspedes válida."})

        noches = (hasta - desde).days
        libres = []
        for h in _habitaciones_libres(desde, hasta, huespedes):
            datos = _datos_habitacion(h)
            datos["total"] = datos["precio_noche"] * noches
            libres.append(datos)
        return Response({
            "desde": desde, "hasta": hasta, "noches": noches, "huespedes": huespedes,
            "libres": len(libres), "habitaciones": libres, "consultado": timezone.now(),
        })


class ReservaPublicaSerializer(serializers.Serializer):
    habitacion = serializers.PrimaryKeyRelatedField(queryset=Habitacion.objects.filter(disponible=True))
    fecha_inicio = serializers.DateField()
    fecha_fin = serializers.DateField()
    cantidad_huespedes = serializers.IntegerField(min_value=1, max_value=MAX_HUESPEDES_WEB)
    nombres = serializers.CharField(max_length=100, validators=[validar_nombre])
    apellidos = serializers.CharField(max_length=100, validators=[validar_nombre])
    nacionalidad = serializers.ChoiceField(choices=PAISES, error_messages={"invalid_choice": "Elija un país de la lista."})
    tipo_documento = serializers.ChoiceField(choices=TipoDocumento.choices)
    numero_documento = serializers.CharField(max_length=30)
    email = serializers.EmailField(max_length=254)
    telefono = serializers.CharField(max_length=20, required=False, allow_blank=True, validators=[validar_telefono])
    consentimiento = serializers.BooleanField(
        help_text="Acepto el tratamiento de mis datos personales según las Leyes N° 19.628 y N° 21.719."
    )

    def validate_consentimiento(self, valor):
        if valor is not True:
            raise serializers.ValidationError("Debe aceptar el tratamiento de sus datos para reservar.")
        return valor

    def validate_email(self, valor):
        return valor.strip().lower()

    def validate(self, attrs):
        for campo, valor in attrs.items():
            if isinstance(valor, str) and _CONTROL.search(valor):
                raise serializers.ValidationError({campo: "Contiene caracteres no permitidos."})

        try:
            # Mismas reglas del resto del sistema: RUT con módulo 11, pasaporte/DNI de 5 a 20 caracteres alfanuméricos.
            attrs["numero_documento"] = seguridad.normalizar_documento(attrs["tipo_documento"], attrs["numero_documento"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"numero_documento": exc.messages})

        hoy = timezone.localdate()
        inicio, fin, hab = attrs["fecha_inicio"], attrs["fecha_fin"], attrs["habitacion"]
        if inicio < hoy:
            raise serializers.ValidationError({"fecha_inicio": "La llegada no puede ser anterior a hoy."})
        if fin <= inicio:
            raise serializers.ValidationError({"fecha_fin": "La salida debe ser posterior a la llegada."})
        if (fin - inicio).days > MAX_NOCHES_WEB:
            raise serializers.ValidationError(
                {"fecha_fin": f"Por web se reservan hasta {MAX_NOCHES_WEB} noches. Para estadías más largas, contáctenos."}
            )
        if inicio > hoy + timedelta(days=MAX_ANTICIPACION_DIAS):
            raise serializers.ValidationError({"fecha_inicio": "Aún no recibimos reservas para una fecha tan lejana."})
        if hab.estado_limpieza == EstadoLimpieza.MANTENIMIENTO:
            raise serializers.ValidationError({"habitacion": "Esa habitación no está disponible por ahora."})
        if attrs["cantidad_huespedes"] > hab.capacidad_plazas:
            raise serializers.ValidationError(
                {"cantidad_huespedes": f"Esa habitación admite hasta {hab.capacidad_plazas} huésped(es)."}
            )
        pendientes = Reserva.objects.filter(
            canal_origen=CanalOrigen.WEB, estado_reserva=EstadoReserva.PENDIENTE,
            huesped__email__iexact=attrs["email"],
        ).count()
        if pendientes >= MAX_PENDIENTES_POR_CORREO:
            raise serializers.ValidationError(
                {"email": "Ya tiene reservas pendientes de confirmación con este correo. Espere nuestra respuesta o contáctenos."}
            )
        return attrs


class ReservaPublicaView(PublicoBaseView):
    """Solicitud de reserva desde el sitio. Queda PENDIENTE hasta que el personal la confirme."""

    throttle_scope = "publico_reserva"

    def post(self, request):
        datos = ReservaPublicaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        try:
            with transaction.atomic():
                huesped = Huesped(
                    nombres=d["nombres"].strip(), apellidos=d["apellidos"].strip(),
                    nacionalidad=d["nacionalidad"].strip(), email=d["email"], telefono=d.get("telefono", ""),
                )
                huesped.registrar_consentimiento()
                huesped.asignar_documento(d["numero_documento"], d["tipo_documento"])  # cifrado + hash
                if Huesped.objects.filter(documento_hash=huesped.documento_hash).exists():
                    # Ese documento ya pertenece a otro huésped. Igual que en el pre-registro del portal, no se vincula
                    # ni se revela nada a quien llega desde internet sin verificar: la reserva sigue y recepción
                    # completa el documento a la llegada.
                    huesped.num_documento_cifrado = ""
                    huesped.documento_hash = None
                huesped.save()
                reserva = Reserva(
                    huesped=huesped, habitacion=d["habitacion"], fecha_inicio=d["fecha_inicio"],
                    fecha_fin=d["fecha_fin"], cantidad_huespedes=d["cantidad_huespedes"],
                    canal_origen=CanalOrigen.WEB, estado_reserva=EstadoReserva.PENDIENTE,
                )
                reserva.save()  # bloqueo de la habitación + validación anti-overbooking (un solo lugar)
        except DjangoValidationError as exc:
            texto = " ".join(exc.messages)
            if re.search(r"overbooking|ya está reservada|no está disponible", texto, re.IGNORECASE):
                # No se reenvía el texto original: trae el código y las fechas de OTRA reserva.
                raise Conflicto(MENSAJE_OCUPADA)
            raise serializers.ValidationError(getattr(exc, "message_dict", None) or {"detail": exc.messages})

        return Response(
            {
                "codigo_reserva": reserva.codigo_reserva,
                "estado_reserva": reserva.estado_reserva,
                "habitacion": _datos_habitacion(reserva.habitacion),
                "fecha_inicio": reserva.fecha_inicio,
                "fecha_fin": reserva.fecha_fin,
                "noches": reserva.noches,
                "cantidad_huespedes": reserva.cantidad_huespedes,
                "total": int(reserva.total_alojamiento),
            },
            status=status.HTTP_201_CREATED,
        )
