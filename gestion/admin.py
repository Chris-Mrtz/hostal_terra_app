"""Admin de Django: permite verificar el modelo desde ya (las vistas llegan en el PASO 2-3)."""
from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.core.exceptions import ValidationError

from .models import (
    BitacoraAuditoria,
    ConsumoServicio,
    Habitacion,
    Huesped,
    LogSincronizacion,
    Pago,
    PerfilUsuario,
    Reserva,
    ServicioSecundario,
)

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
    numero_documento = forms.CharField(
        label="N° de documento",
        max_length=30,
        required=False,
        help_text="Se almacena cifrado (AES-256-GCM). En edición, déjelo vacío para no cambiarlo.",
    )

    class Meta:
        model = Huesped
        exclude = ("num_documento_cifrado", "documento_hash")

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
        elif not self.instance.pk:
            self.add_error("numero_documento", "Este campo es obligatorio.")
        elif tipo and tipo != self.instance.tipo_documento:
            self.add_error("numero_documento", "Ingrese el número al cambiar el tipo de documento.")
        return cleaned


@admin.register(Huesped)
class HuespedAdmin(admin.ModelAdmin):
    form = HuespedAdminForm
    list_display = ("nombre_completo", "tipo_documento", "documento_enmascarado", "nacionalidad", "consentimiento_ley")
    search_fields = ("nombres", "apellidos", "email")
    list_filter = ("tipo_documento", "consentimiento_ley")


# --- Reservas ---------------------------------------------------------------
@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = ("codigo_reserva", "huesped", "habitacion", "fecha_inicio", "fecha_fin", "canal_origen", "estado_reserva")
    list_filter = ("estado_reserva", "canal_origen", "habitacion")
    search_fields = ("codigo_reserva", "huesped__nombres", "huesped__apellidos")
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
    list_display = ("servicio", "tipo_operacion", "cantidad", "subtotal", "reserva", "fecha_solicitud")
    list_filter = ("tipo_operacion", "servicio__categoria")
    readonly_fields = ("subtotal",)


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
    list_display = ("fecha_hora", "canal_externo", "codigo_http", "estado_sync", "reserva", "mensaje_detalle")
    list_filter = ("estado_sync", "canal_externo")


@admin.register(BitacoraAuditoria)
class BitacoraAuditoriaAdmin(SoloLecturaAdmin):
    list_display = ("fecha_hora", "usuario", "accion_realizada", "tabla_afectada", "id_registro_afectado")
    list_filter = ("tabla_afectada",)
