"""Admin de Django: puede realizar todas las operaciones CRUD sobre los modelos de la app `gestion`."""
from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.core.exceptions import ValidationError

from .models import (
    BitacoraAuditoria,
    ConsumoServicio,
    DocumentoHuesped,
    FotoHabitacion,
    FotoServicio,
    Habitacion,
    Huesped,
    LogSincronizacion,
    Pago,
    PerfilUsuario,
    Reserva,
    ServicioSecundario,
)
from .paises import PAISES

User = get_user_model()


# --- Usuarios + rol ---------------------------------------------------------
class PerfilInline(admin.StackedInline):
    model = PerfilUsuario
    can_delete = False


class UserAdmin(BaseUserAdmin):
    inlines = [PerfilInline]

    def get_inline_instances(self, request, obj=None):
        # En "agregar usuario" el perfil lo crea una señal; el rol se edita después.
        return super().get_inline_instances(request, obj) if obj else []


admin.site.unregister(User)
admin.site.register(User, UserAdmin)


# --- Habitaciones -----------------------------------------------------------
@admin.register(Habitacion)
class HabitacionAdmin(admin.ModelAdmin):
    list_display = ("numero", "tipo_habitacion", "capacidad_plazas", "precio_noche", "estado_limpieza", "disponible")
    list_filter = ("tipo_habitacion", "estado_limpieza", "disponible")


# --- Huéspedes (documento en claro solo en el formulario; se guarda cifrado) ----
class HuespedAdminForm(forms.ModelForm):
    nacionalidad = forms.ChoiceField(
        label="Nacionalidad",
        choices=[("", "Elija un país"), *((pais, pais) for pais in PAISES)],
    )
    numero_documento = forms.CharField(
        label="N° de documento",
        max_length=30,
        required=False,
        help_text="Se almacena cifrado (AES-256-GCM). Opcional al crear; obligatorio para el check-in. "
        "En edición, déjelo vacío para no cambiarlo.",
    )

    class Meta:
        model = Huesped
        exclude = ("num_documento_cifrado",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        nacionalidad_actual = self.instance.nacionalidad
        if nacionalidad_actual and nacionalidad_actual not in PAISES:
            self.fields["nacionalidad"].choices = [
                *self.fields["nacionalidad"].choices,
                (nacionalidad_actual, f"{nacionalidad_actual} (actual)"),
            ]

    def clean(self):
        cleaned = super().clean()
        numero, tipo = cleaned.get("numero_documento"), cleaned.get("tipo_documento")
        if numero and tipo:
            try:
                self.instance.asignar_documento(numero, tipo)
            except ValidationError as exc:
                self.add_error("numero_documento", exc)
            else:
                duplicado = (
                    Huesped.objects.filter(documento_hash=self.instance.documento_hash)
                    .exclude(pk=self.instance.pk)
                    .exists()
                )
                if duplicado:
                    self.add_error("numero_documento", "Ya existe un huésped con este documento.")
        elif self.instance.pk and self.instance.documento_hash and tipo and tipo != self.instance.tipo_documento:
            self.add_error("numero_documento", "Ingrese el número al cambiar el tipo de documento.")
        return cleaned


@admin.register(Huesped)
class HuespedAdmin(admin.ModelAdmin):
    form = HuespedAdminForm
    list_display = (
        "nombre_completo", "tipo_documento", "documento_enmascarado",
        "nacionalidad", "fecha_retencion_max", "anonimizado",
    )
    search_fields = ("nombres", "apellidos", "email")
    list_filter = ("tipo_documento", "anonimizado")
    readonly_fields = ("fecha_consentimiento", "anonimizado", "fecha_anonimizacion")


# --- Archivos binarios: el archivo se sube con un campo de FORMULARIO ----------
# (forms.FileField solo transporta el upload; en la BD se guarda como BinaryField).
class CargaArchivoForm(forms.ModelForm):
    archivo = forms.FileField(label="Archivo")

    def clean(self):
        cleaned = super().clean()
        archivo = cleaned.get("archivo")
        if archivo:
            if archivo.size > settings.ARCHIVO_MAX_BYTES:
                self.add_error("archivo", f"Máximo {settings.ARCHIVO_MAX_BYTES // (1024 * 1024)} MB.")
                return cleaned
            for campo, valor in cleaned.items():
                if campo != "archivo":
                    setattr(self.instance, campo, valor)
            try:
                self.instance.cargar(archivo.read())
            except ValidationError as exc:
                self.add_error("archivo", exc)
        return cleaned


class DocumentoHuespedForm(CargaArchivoForm):
    class Meta:
        model = DocumentoHuesped
        fields = ("huesped", "reserva", "tipo")


class FotoHabitacionForm(CargaArchivoForm):
    class Meta:
        model = FotoHabitacion
        fields = ("habitacion", "orden", "descripcion")


class FotoServicioForm(CargaArchivoForm):
    class Meta:
        model = FotoServicio
        fields = ("servicio", "orden")


class ArchivoAdmin(admin.ModelAdmin):
    """Alta con carga de archivo; luego solo lectura (los archivos no se editan)."""

    readonly_fields = ("tipo_mime", "tamano_bytes", "hash_sha256", "fecha_carga")
    columna_binaria = ""

    def get_queryset(self, request):
        # No traer el binario al listar: solo se lee al descargarlo.
        return super().get_queryset(request).defer(self.columna_binaria)

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request, obj)


@admin.register(DocumentoHuesped)
class DocumentoHuespedAdmin(ArchivoAdmin):
    form = DocumentoHuespedForm
    columna_binaria = "contenido_cifrado"
    list_display = ("huesped", "tipo", "reserva", "tipo_mime", "tamano_bytes", "fecha_carga")
    list_filter = ("tipo", "tipo_mime")
    autocomplete_fields = ("huesped",)


@admin.register(FotoHabitacion)
class FotoHabitacionAdmin(ArchivoAdmin):
    form = FotoHabitacionForm
    columna_binaria = "contenido"
    list_display = ("habitacion", "orden", "descripcion", "tipo_mime", "tamano_bytes", "fecha_carga")


@admin.register(FotoServicio)
class FotoServicioAdmin(ArchivoAdmin):
    form = FotoServicioForm
    columna_binaria = "contenido"
    list_display = ("servicio", "orden", "tipo_mime", "tamano_bytes", "fecha_carga")


# --- Reservas ---------------------------------------------------------------
@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = (
        "codigo_reserva", "huesped", "habitacion", "fecha_inicio", "fecha_fin",
        "cantidad_huespedes", "canal_origen", "estado_reserva",
    )
    list_filter = ("estado_reserva", "canal_origen", "habitacion")
    list_select_related = ("huesped", "habitacion")
    search_fields = ("codigo_reserva", "id_externo_booking", "huesped__nombres", "huesped__apellidos")
    readonly_fields = ("codigo_reserva", "usuario_crea")
    date_hierarchy = "fecha_inicio"

    def save_model(self, request, obj, form, change):
        if not change:
            obj.usuario_crea = request.user
        super().save_model(request, obj, form, change)


@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ("num_comprobante", "reserva", "monto_total", "metodo_pago", "estado_pago", "fecha_pago")
    list_filter = ("metodo_pago", "estado_pago")
    readonly_fields = ("num_comprobante",)


@admin.register(ServicioSecundario)
class ServicioSecundarioAdmin(admin.ModelAdmin):
    list_display = ("nombre_producto", "categoria", "precio_unitario", "stock_disponible", "activo")
    list_filter = ("categoria", "activo")


@admin.register(ConsumoServicio)
class ConsumoServicioAdmin(admin.ModelAdmin):
    list_display = ("servicio", "tipo_operacion", "estado", "cantidad", "subtotal", "reserva", "fecha_solicitud")
    list_filter = ("estado", "tipo_operacion", "servicio__categoria")
    list_select_related = ("servicio", "reserva")
    readonly_fields = ("subtotal", "fecha_devolucion")


# --- Tablas de trazabilidad: solo lectura ------------------------------------
class SoloLecturaAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LogSincronizacion)
class LogSincronizacionAdmin(SoloLecturaAdmin):
    list_display = ("fecha_hora", "direccion", "codigo_http", "estado_sync", "reserva", "mensaje_detalle")
    list_filter = ("estado_sync", "direccion")


@admin.register(BitacoraAuditoria)
class BitacoraAuditoriaAdmin(SoloLecturaAdmin):
    list_display = ("fecha_hora", "usuario", "accion_realizada", "tabla_afectada", "id_registro_afectado")
    list_filter = ("tabla_afectada",)
