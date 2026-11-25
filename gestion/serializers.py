"""
Serializers de la API con validaciones de entrada (OWASP):

- Campos explícitos en cada serializer (nunca "__all__"): evita la asignación masiva.
- Datos sensibles nunca se exponen: el documento se escribe en claro solo de entrada
  (write_only) y se devuelve enmascarado; jamás el valor cifrado ni su hash.
- Texto sin caracteres de control y con largos máximos; nombres y teléfonos con patrón.
- Archivos: tamaño máximo antes de leerlos; el tipo real lo valida el modelo (RNF-SEG-08).
- Las reglas de negocio viven en los modelos (clean/full_clean); aquí solo se validan
  formato, campos permitidos y transiciones que dependen del usuario.
"""
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import RegexValidator
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers

from . import seguridad
from .models import (
    BitacoraAuditoria,
    ConsumoServicio,
    DocumentoHuesped,
    EstadoConsumo,
    EstadoPago,
    EstadoReserva,
    FotoHabitacion,
    FotoServicio,
    Habitacion,
    Huesped,
    LogSincronizacion,
    Pago,
    PerfilUsuario,
    Reserva,
    RolUsuario,
    ServicioSecundario,
    TipoDocumento,
    TipoOperacion,
)

User = get_user_model()

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
validar_nombre = RegexValidator(
    r"^[^\W\d_]+(?:[ '.\-]+[^\W\d_]+)*\.?$",
    "Use solo letras, espacios, apóstrofos, puntos o guiones.",
)
validar_telefono = RegexValidator(r"^\+?[0-9 ()\-]{6,20}$", "Teléfono inválido: use dígitos, +, espacios o guiones.")


def _a_error_drf(exc: DjangoValidationError) -> serializers.ValidationError:
    return serializers.ValidationError(getattr(exc, "message_dict", None) or {"detail": exc.messages})


class SerializerSeguro(serializers.ModelSerializer):
    """Rechaza caracteres de control en cualquier texto recibido."""

    def validate(self, attrs):
        for campo, valor in attrs.items():
            if isinstance(valor, str) and _CONTROL.search(valor):
                raise serializers.ValidationError({campo: "Contiene caracteres no permitidos."})
        return super().validate(attrs)


class ArchivoCargadoField(serializers.FileField):
    """Archivo de entrada con tamaño máximo verificado ANTES de leerlo en memoria."""

    def to_internal_value(self, data):
        archivo = super().to_internal_value(data)
        if archivo.size > settings.ARCHIVO_MAX_BYTES:
            raise serializers.ValidationError(f"El archivo supera el máximo de {settings.ARCHIVO_MAX_BYTES // (1024 * 1024)} MB.")
        return archivo.read()


# ---------------------------------------------------------------------------
# Habitaciones
# ---------------------------------------------------------------------------
class FotoHabitacionSerializer(serializers.ModelSerializer):
    archivo = ArchivoCargadoField(write_only=True)
    url = serializers.SerializerMethodField()

    class Meta:
        model = FotoHabitacion
        fields = ("id", "orden", "descripcion", "archivo", "tipo_mime", "tamano_bytes", "url")
        read_only_fields = ("orden", "tipo_mime", "tamano_bytes")  # el orden lo asigna el servidor (la nueva va al final)

    def get_url(self, obj) -> str:
        return reverse("foto-habitacion-publica", args=[obj.pk])

    def validate_descripcion(self, valor):
        if _CONTROL.search(valor):
            raise serializers.ValidationError("Contiene caracteres no permitidos.")
        return valor.strip()

    def create(self, validated_data):
        contenido = validated_data.pop("archivo")
        return FotoHabitacion.crear(self.context["habitacion"], contenido, descripcion=validated_data.get("descripcion", ""))


class HabitacionSerializer(SerializerSeguro):
    fotos = serializers.SerializerMethodField()

    class Meta:
        model = Habitacion
        fields = ("id", "numero", "tipo_habitacion", "capacidad_plazas", "precio_noche", "estado_limpieza", "disponible", "fotos")

    def get_fotos(self, obj) -> list:
        # Nunca se trae el binario para listar: si no vino precargado, se pide sin la columna `contenido`.
        fotos = getattr(obj, "_prefetched_objects_cache", {}).get("fotos")
        if fotos is None:
            fotos = obj.fotos.defer("contenido")
        return FotoHabitacionSerializer(fotos, many=True, context=self.context).data


class EstadoLimpiezaSerializer(serializers.Serializer):
    estado_limpieza = serializers.ChoiceField(choices=Habitacion._meta.get_field("estado_limpieza").choices)


# ---------------------------------------------------------------------------
# Huéspedes
# ---------------------------------------------------------------------------
class HuespedSerializer(SerializerSeguro):
    numero_documento = serializers.CharField(write_only=True, required=False, allow_blank=False, max_length=30)
    documento_enmascarado = serializers.CharField(read_only=True)
    requisitos_checkin = serializers.SerializerMethodField()

    class Meta:
        model = Huesped
        fields = (
            "id", "nombres", "apellidos", "tipo_documento", "numero_documento", "documento_enmascarado",
            "fec_vencimiento_doc", "nacionalidad", "email", "telefono", "consentimiento_ley",
            "fecha_consentimiento", "fecha_retencion_max", "anonimizado", "requisitos_checkin",
        )
        read_only_fields = ("fecha_consentimiento", "fecha_retencion_max", "anonimizado")
        extra_kwargs = {
            "nombres": {"validators": [validar_nombre]},
            "apellidos": {"validators": [validar_nombre]},
            "nacionalidad": {"validators": [validar_nombre]},
            "telefono": {"validators": [validar_telefono]},
        }

    def get_requisitos_checkin(self, obj) -> list[str]:
        return obj.requisitos_checkin()

    def validate_fec_vencimiento_doc(self, valor):
        if valor and valor < timezone.localdate():
            raise serializers.ValidationError("El documento de identidad está vencido.")
        return valor

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is not None and self.instance.anonimizado:
            raise serializers.ValidationError("El huésped fue anonimizado: sus datos no se pueden editar.")
        tipo_nuevo = attrs.get("tipo_documento")
        if (
            self.instance is not None
            and self.instance.documento_hash
            and tipo_nuevo
            and tipo_nuevo != self.instance.tipo_documento
            and "numero_documento" not in attrs
        ):
            raise serializers.ValidationError({"numero_documento": "Ingrese el número al cambiar el tipo de documento."})
        return attrs

    def _guardar(self, instancia: Huesped, datos: dict) -> Huesped:
        numero = datos.pop("numero_documento", None)
        for campo, valor in datos.items():
            setattr(instancia, campo, valor)
        if numero:
            try:
                instancia.asignar_documento(numero, instancia.tipo_documento)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"numero_documento": exc.messages})
            duplicado = Huesped.objects.filter(documento_hash=instancia.documento_hash).exclude(pk=instancia.pk).first()
            if duplicado:
                raise serializers.ValidationError(
                    {"numero_documento": f"Ya existe un huésped con este documento (id {duplicado.pk}). Use ese registro."}
                )
        instancia.save()
        return instancia

    def create(self, validated_data):
        return self._guardar(Huesped(), validated_data)

    def update(self, instance, validated_data):
        return self._guardar(instance, validated_data)


# ---------------------------------------------------------------------------
# Documentos del huésped (escaneo de identidad y firma, cifrados)
# ---------------------------------------------------------------------------
class DocumentoHuespedSerializer(serializers.ModelSerializer):
    archivo = ArchivoCargadoField(write_only=True)
    url_descarga = serializers.SerializerMethodField()

    class Meta:
        model = DocumentoHuesped
        fields = ("id", "huesped", "reserva", "tipo", "archivo", "tipo_mime", "tamano_bytes", "fecha_carga", "url_descarga")
        read_only_fields = ("tipo_mime", "tamano_bytes", "fecha_carga")

    def get_url_descarga(self, obj) -> str:
        return reverse("documento-descargar", args=[obj.pk])

    def create(self, validated_data):
        contenido = validated_data.pop("archivo")
        return DocumentoHuesped.crear(contenido=contenido, **validated_data)


# ---------------------------------------------------------------------------
# Reservas
# ---------------------------------------------------------------------------
class ReservaSerializer(SerializerSeguro):
    huesped_nombre = serializers.CharField(source="huesped.nombre_completo", read_only=True)
    habitacion_numero = serializers.CharField(source="habitacion.numero", read_only=True)
    usuario_crea = serializers.CharField(source="usuario_crea.username", read_only=True, default=None)
    noches = serializers.IntegerField(read_only=True)
    checkin_digital = serializers.BooleanField(source="checkin_digital_completo", read_only=True, default=False)

    class Meta:
        model = Reserva
        fields = (
            "id", "codigo_reserva", "huesped", "huesped_nombre", "habitacion", "habitacion_numero",
            "fecha_inicio", "fecha_fin", "noches", "cantidad_huespedes", "canal_origen", "estado_reserva",
            "id_externo_booking", "fecha_checkin", "fecha_checkout", "usuario_crea", "checkin_digital",
        )
        # El estado solo cambia con las acciones confirmar, cancelar, check-in y check-out.
        read_only_fields = ("codigo_reserva", "estado_reserva", "fecha_checkin", "fecha_checkout")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        r = self.instance
        if r is None:
            return attrs
        if r.estado_reserva in (EstadoReserva.CHECKOUT, EstadoReserva.CANCELADA):
            raise serializers.ValidationError("La reserva está cerrada y no se puede modificar.")
        if r.estado_reserva == EstadoReserva.CHECKIN:
            bloqueados = {"huesped", "habitacion", "fecha_inicio", "canal_origen"} & {
                k for k, v in attrs.items() if v != getattr(r, k)
            }
            if bloqueados:
                raise serializers.ValidationError(
                    "Con el huésped alojado solo se puede cambiar la fecha de salida o la cantidad de huéspedes."
                )
        if "id_externo_booking" in attrs and r.id_externo_booking and attrs["id_externo_booking"] != r.id_externo_booking:
            raise serializers.ValidationError({"id_externo_booking": "El ID de Booking.com no se puede cambiar."})
        return attrs

    def _guardar(self, instancia, datos):
        for campo, valor in datos.items():
            setattr(instancia, campo, valor)
        instancia.save()
        return instancia

    def create(self, validated_data):
        return self._guardar(Reserva(usuario_crea=self.context["request"].user), validated_data)

    def update(self, instance, validated_data):
        return self._guardar(instance, validated_data)


class ReservaDetalleSerializer(ReservaSerializer):
    saldo = serializers.SerializerMethodField()
    requisitos_checkin = serializers.SerializerMethodField()

    class Meta(ReservaSerializer.Meta):
        fields = ReservaSerializer.Meta.fields + ("saldo", "requisitos_checkin")

    def get_saldo(self, obj) -> dict:
        from .services import saldo_reserva

        return {k: str(v) for k, v in saldo_reserva(obj).items()}

    def get_requisitos_checkin(self, obj) -> list[str]:
        if obj.estado_reserva not in (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA):
            return []
        return obj.huesped.requisitos_checkin(obj)


class CheckinSerializer(serializers.Serializer):
    firma = ArchivoCargadoField(help_text="Imagen PNG o JPEG de la firma capturada en la tablet.")


# ---------------------------------------------------------------------------
# Pagos
# ---------------------------------------------------------------------------
class PagoSerializer(SerializerSeguro):
    reserva_codigo = serializers.CharField(source="reserva.codigo_reserva", read_only=True)
    url_comprobante = serializers.SerializerMethodField()

    class Meta:
        model = Pago
        fields = (
            "id", "reserva", "reserva_codigo", "monto_total", "metodo_pago", "estado_pago",
            "num_comprobante", "fecha_pago", "url_comprobante",
        )
        read_only_fields = ("num_comprobante", "fecha_pago")
        extra_kwargs = {"estado_pago": {"choices": [EstadoPago.PAGADO, EstadoPago.PENDIENTE]}}

    def get_url_comprobante(self, obj) -> str | None:
        return reverse("pago-comprobante", args=[obj.pk]) if obj.estado_pago != EstadoPago.PENDIENTE else None

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is not None and self.instance.estado_pago != EstadoPago.PENDIENTE:
            raise serializers.ValidationError("Solo un pago pendiente se edita; un pago cerrado se anula.")
        if self.instance is not None and "reserva" in attrs and attrs["reserva"] != self.instance.reserva:
            raise serializers.ValidationError({"reserva": "Un pago no se cambia de reserva."})
        return attrs


# ---------------------------------------------------------------------------
# Catálogo (servicios secundarios y fotos)
# ---------------------------------------------------------------------------
class FotoServicioSerializer(serializers.ModelSerializer):
    archivo = ArchivoCargadoField(write_only=True)
    url = serializers.SerializerMethodField()

    class Meta:
        model = FotoServicio
        fields = ("id", "orden", "archivo", "tipo_mime", "tamano_bytes", "url")
        read_only_fields = ("tipo_mime", "tamano_bytes")

    def get_url(self, obj) -> str:
        return reverse("foto-publica", args=[obj.pk])

    def create(self, validated_data):
        contenido = validated_data.pop("archivo")
        return FotoServicio.crear(self.context["servicio"], contenido, validated_data.get("orden", 0))


class ServicioSecundarioSerializer(SerializerSeguro):
    fotos = FotoServicioSerializer(many=True, read_only=True)

    class Meta:
        model = ServicioSecundario
        fields = ("id", "nombre_producto", "categoria", "precio_unitario", "stock_disponible", "activo", "fotos")


class ConsumoServicioSerializer(SerializerSeguro):
    servicio_nombre = serializers.CharField(source="servicio.nombre_producto", read_only=True)
    reserva_codigo = serializers.CharField(source="reserva.codigo_reserva", read_only=True, default=None)
    confirmar = serializers.BooleanField(
        write_only=True, default=True, help_text="Venta o arriendo en caja: se confirma y descuenta stock al instante."
    )

    class Meta:
        model = ConsumoServicio
        fields = (
            "id", "reserva", "reserva_codigo", "servicio", "servicio_nombre", "tipo_operacion", "estado",
            "cantidad", "subtotal", "fecha_solicitud", "fecha_devolucion", "confirmar",
        )
        read_only_fields = ("estado", "subtotal", "fecha_solicitud", "fecha_devolucion")
        extra_kwargs = {"cantidad": {"max_value": 100}}

    def create(self, validated_data):
        confirmar = validated_data.pop("confirmar", True)
        consumo = ConsumoServicio(**validated_data)
        if confirmar and consumo.tipo_operacion != TipoOperacion.SOLICITUD_HUESPED:
            consumo.estado = EstadoConsumo.CONFIRMADO
        consumo.save()
        return consumo


class ConfirmarConsumoSerializer(serializers.Serializer):
    tipo_operacion = serializers.ChoiceField(
        choices=[TipoOperacion.VENTA, TipoOperacion.ARRIENDO], required=False,
        help_text="Obligatorio al confirmar una solicitud del huésped.",
    )


# ---------------------------------------------------------------------------
# Trazabilidad (solo lectura)
# ---------------------------------------------------------------------------
class LogSincronizacionSerializer(serializers.ModelSerializer):
    reserva_codigo = serializers.CharField(source="reserva.codigo_reserva", read_only=True, default=None)

    class Meta:
        model = LogSincronizacion
        fields = ("id", "fecha_hora", "canal_externo", "direccion", "codigo_http", "estado_sync",
                  "mensaje_detalle", "reserva", "reserva_codigo")
        read_only_fields = fields


class BitacoraAuditoriaSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True)

    class Meta:
        model = BitacoraAuditoria
        fields = ("id", "fecha_hora", "usuario", "accion_realizada", "tabla_afectada", "id_registro_afectado")
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Usuarios (solo ADMIN)
# ---------------------------------------------------------------------------
class UsuarioSerializer(SerializerSeguro):
    rol = serializers.ChoiceField(choices=RolUsuario.choices, source="perfil.rol")
    password = serializers.CharField(write_only=True, required=False, style={"input_type": "password"}, max_length=128)
    # La anota UsuarioViewSet.get_queryset; en respuestas de crear/editar no existe y vale False.
    solicitud_registro = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = User
        fields = (
            "id", "username", "first_name", "last_name", "email", "rol", "is_active", "password", "last_login",
            "solicitud_registro",
        )
        read_only_fields = ("last_login",)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is None and not attrs.get("password"):
            raise serializers.ValidationError({"password": "La contraseña es obligatoria al crear un usuario."})
        if attrs.get("password"):
            candidato = self.instance or User(username=attrs.get("username"), email=attrs.get("email", ""))
            try:
                validate_password(attrs["password"], candidato)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"password": exc.messages})
        actual = self.context["request"].user
        if self.instance is not None and self.instance.pk == actual.pk:
            if attrs.get("is_active") is False:
                raise serializers.ValidationError({"is_active": "No puede desactivar su propia cuenta."})
            if attrs.get("perfil", {}).get("rol", RolUsuario.ADMIN) != RolUsuario.ADMIN:
                raise serializers.ValidationError({"rol": "No puede quitarse a sí misma el rol de administradora."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        rol = validated_data.pop("perfil", {}).get("rol", RolUsuario.RECEPCIONISTA)
        password = validated_data.pop("password")
        usuario = User.objects.create_user(password=password, **validated_data)
        PerfilUsuario.objects.update_or_create(usuario=usuario, defaults={"rol": rol})
        return usuario

    @transaction.atomic
    def update(self, instance, validated_data):
        rol = validated_data.pop("perfil", {}).get("rol")
        password = validated_data.pop("password", None)
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        if password:
            instance.set_password(password)
        instance.save()
        if rol:
            PerfilUsuario.objects.update_or_create(usuario=instance, defaults={"rol": rol})
        return instance


# ---------------------------------------------------------------------------
# Portal del huésped (público, con enlace firmado)
# ---------------------------------------------------------------------------
class PreRegistroSerializer(serializers.Serializer):
    nombres = serializers.CharField(max_length=100, validators=[validar_nombre])
    apellidos = serializers.CharField(max_length=100, validators=[validar_nombre])
    tipo_documento = serializers.ChoiceField(choices=TipoDocumento.choices)
    numero_documento = serializers.CharField(max_length=30)
    fec_vencimiento_doc = serializers.DateField(required=False, allow_null=True)
    nacionalidad = serializers.CharField(max_length=60, validators=[validar_nombre])
    email = serializers.EmailField(max_length=254)
    telefono = serializers.CharField(max_length=20, required=False, allow_blank=True, validators=[validar_telefono])
    consentimiento = serializers.BooleanField(
        help_text="Acepto el tratamiento de mis datos personales según las Leyes N° 19.628 y N° 21.719."
    )
    documento = ArchivoCargadoField(help_text="Foto o PDF del documento de identidad.")

    def validate_consentimiento(self, valor):
        if valor is not True:
            raise serializers.ValidationError("Debe aceptar el consentimiento informado para continuar.")
        return valor

    def validate_fec_vencimiento_doc(self, valor):
        if valor and valor < timezone.localdate():
            raise serializers.ValidationError("El documento de identidad está vencido.")
        return valor

    def validate(self, attrs):
        for campo, valor in attrs.items():
            if isinstance(valor, str) and _CONTROL.search(valor):
                raise serializers.ValidationError({campo: "Contiene caracteres no permitidos."})
        try:
            attrs["numero_normalizado"] = seguridad.normalizar_documento(attrs["tipo_documento"], attrs["numero_documento"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"numero_documento": exc.messages})
        return attrs


class CatalogoPublicoSerializer(serializers.ModelSerializer):
    fotos = serializers.SerializerMethodField()
    disponible = serializers.SerializerMethodField()

    class Meta:
        model = ServicioSecundario
        fields = ("id", "nombre_producto", "categoria", "precio_unitario", "disponible", "fotos")

    def get_fotos(self, obj) -> list[str]:
        return [reverse("foto-publica", args=[f.pk]) for f in obj.fotos.all()]

    def get_disponible(self, obj) -> bool:
        return obj.stock_disponible > 0


class SolicitudPortalSerializer(serializers.Serializer):
    servicio = serializers.PrimaryKeyRelatedField(queryset=ServicioSecundario.objects.filter(activo=True))
    cantidad = serializers.IntegerField(min_value=1, max_value=10)


class SolicitudPortalLecturaSerializer(serializers.ModelSerializer):
    servicio_nombre = serializers.CharField(source="servicio.nombre_producto", read_only=True)

    class Meta:
        model = ConsumoServicio
        fields = ("id", "servicio_nombre", "cantidad", "subtotal", "estado", "fecha_solicitud")
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Webhook de Booking.com (estructura del aviso simulado)
# ---------------------------------------------------------------------------
class HuespedBookingSerializer(serializers.Serializer):
    nombres = serializers.CharField(max_length=100)
    apellidos = serializers.CharField(max_length=100)
    email = serializers.EmailField(max_length=254)
    telefono = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    nacionalidad = serializers.CharField(max_length=60, required=False, allow_blank=True, default="No informada")


class AvisoBookingSerializer(serializers.Serializer):
    EVENTOS = ("RESERVA_CREADA", "RESERVA_MODIFICADA", "RESERVA_CANCELADA")

    evento = serializers.ChoiceField(choices=EVENTOS)
    id_reserva = serializers.RegexField(r"^[A-Za-z0-9\-]{3,50}$")
    habitacion = serializers.CharField(max_length=10, required=False)
    fecha_inicio = serializers.DateField(required=False)
    fecha_fin = serializers.DateField(required=False)
    cantidad_huespedes = serializers.IntegerField(min_value=1, max_value=20, required=False)
    huesped = HuespedBookingSerializer(required=False)

    def validate(self, attrs):
        if attrs["evento"] == "RESERVA_CREADA":
            faltan = [c for c in ("habitacion", "fecha_inicio", "fecha_fin", "huesped") if c not in attrs]
            if faltan:
                raise serializers.ValidationError(f"Faltan campos para crear la reserva: {', '.join(faltan)}.")
        return attrs