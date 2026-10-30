"""
Modelos relacionales de Hostal Terra (3FN).

Reglas del proyecto: 100% relacional; sin JSONField, FileField ni ImageField.
La verificación de identidad y los logs de sincronización usan solo columnas tipadas.
"""
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q
from django.utils import timezone

from . import seguridad


# ---------------------------------------------------------------------------
# Catálogos (a nivel de módulo para poder usarlos en Meta.constraints y en vistas)
# ---------------------------------------------------------------------------
class RolUsuario(models.TextChoices):
    ADMIN = "ADMIN", "Administradora / Gerente"
    RECEPCIONISTA = "RECEPCIONISTA", "Recepcionista"


class TipoHabitacion(models.TextChoices):
    DOBLE = "DOBLE", "Doble con baño privado"
    MATRIMONIAL = "MATRIMONIAL", "Matrimonial con baño privado"


class EstadoLimpieza(models.TextChoices):
    LIMPIA = "LIMPIA", "Limpia"
    SUCIA = "SUCIA", "Sucia"
    MANTENIMIENTO = "MANTENIMIENTO", "Mantenimiento"


class TipoDocumento(models.TextChoices):
    RUT = "RUT", "RUT"
    PASAPORTE = "PASAPORTE", "Pasaporte"
    DNI = "DNI", "DNI"


class CanalOrigen(models.TextChoices):
    BOOKING = "BOOKING", "Booking.com"
    DIRECTA = "DIRECTA", "Directa"
    WEB = "WEB", "Pre-registro web"


class EstadoReserva(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    CONFIRMADA = "CONFIRMADA", "Confirmada"
    CHECKIN = "CHECKIN", "Check-in"
    CHECKOUT = "CHECKOUT", "Check-out"
    CANCELADA = "CANCELADA", "Cancelada"


# Estados que ocupan la habitación (base de la validación anti-overbooking).
ESTADOS_ACTIVOS = (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA, EstadoReserva.CHECKIN)

# Transiciones de estado permitidas (máquina de estados de la reserva).
TRANSICIONES_RESERVA = {
    EstadoReserva.PENDIENTE: {EstadoReserva.CONFIRMADA, EstadoReserva.CHECKIN, EstadoReserva.CANCELADA},
    EstadoReserva.CONFIRMADA: {EstadoReserva.CHECKIN, EstadoReserva.CANCELADA},
    EstadoReserva.CHECKIN: {EstadoReserva.CHECKOUT},
    EstadoReserva.CHECKOUT: set(),
    EstadoReserva.CANCELADA: set(),
}


class MetodoPago(models.TextChoices):
    EFECTIVO = "EFECTIVO", "Efectivo"
    TARJETA = "TARJETA", "Tarjeta"
    TRANSFERENCIA = "TRANSFERENCIA", "Transferencia"


class EstadoPago(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    PAGADO = "PAGADO", "Pagado"
    ANULADO = "ANULADO", "Anulado"


class CategoriaServicio(models.TextChoices):
    ARTESANIA = "ARTESANIA", "Artesanía"
    CAMPING = "CAMPING", "Camping"
    CAFETERIA = "CAFETERIA", "Cafetería"


class TipoOperacion(models.TextChoices):
    VENTA = "VENTA", "Venta"
    ARRIENDO = "ARRIENDO", "Arriendo"
    SOLICITUD_HUESPED = "SOLICITUD_HUESPED", "Solicitud del huésped"


# Operaciones que confirman la entrega y descuentan stock.
TIPOS_CON_DESCUENTO = (TipoOperacion.VENTA, TipoOperacion.ARRIENDO)


class EstadoSync(models.TextChoices):
    EXITO = "EXITO", "Éxito"
    ERROR = "ERROR", "Error"


# ---------------------------------------------------------------------------
# Generadores de valores por defecto
# ---------------------------------------------------------------------------
def generar_codigo_reserva() -> str:
    return f"HT-{secrets.token_hex(4).upper()}"


def generar_num_comprobante() -> str:
    return f"CP-{timezone.localdate():%Y%m%d}-{secrets.token_hex(3).upper()}"


def fecha_retencion_por_defecto():
    return timezone.localdate() + timedelta(days=settings.HUESPED_RETENCION_DIAS)


class ValidaAlGuardar(models.Model):
    """Aplica clean()/validadores también al guardar fuera de formularios (shell, seed, API)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class RegistroInmutable(models.Model):
    """Base abstracta para tablas de trazabilidad: solo se insertan."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied(f"{self._meta.verbose_name} es inmutable: no puede modificarse.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied(f"{self._meta.verbose_name} es inmutable: no puede eliminarse.")


# ---------------------------------------------------------------------------
# 1. PerfilUsuario (extiende django.contrib.auth.User)
# ---------------------------------------------------------------------------
class PerfilUsuario(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil"
    )
    rol = models.CharField(max_length=15, choices=RolUsuario.choices, default=RolUsuario.RECEPCIONISTA)

    class Meta:
        db_table = "perfil_usuario"
        verbose_name = "perfil de usuario"
        verbose_name_plural = "perfiles de usuario"
        constraints = [
            models.CheckConstraint(condition=Q(rol__in=RolUsuario.values), name="ck_perfil_rol"),
        ]

    @property
    def es_admin(self) -> bool:
        return self.rol == RolUsuario.ADMIN

    def __str__(self):
        return f"{self.usuario} ({self.get_rol_display()})"


# ---------------------------------------------------------------------------
# 2. Habitacion
# ---------------------------------------------------------------------------
class Habitacion(models.Model):
    numero = models.CharField(max_length=10, unique=True)
    tipo_habitacion = models.CharField(
        max_length=15, choices=TipoHabitacion.choices, default=TipoHabitacion.DOBLE
    )
    capacidad_plazas = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # CLP no tiene decimales.
    precio_noche = models.DecimalField(max_digits=10, decimal_places=0, validators=[MinValueValidator(0)])
    estado_limpieza = models.CharField(
        max_length=15, choices=EstadoLimpieza.choices, default=EstadoLimpieza.LIMPIA
    )
    disponible = models.BooleanField(default=True)

    class Meta:
        db_table = "habitacion"
        verbose_name = "habitación"
        verbose_name_plural = "habitaciones"
        ordering = ["numero"]
        constraints = [
            models.CheckConstraint(condition=Q(capacidad_plazas__gt=0), name="ck_hab_capacidad"),
            models.CheckConstraint(condition=Q(precio_noche__gte=0), name="ck_hab_precio"),
        ]

    def __str__(self):
        return f"Hab. {self.numero} ({self.get_tipo_habitacion_display()})"


# ---------------------------------------------------------------------------
# 3. Huesped (documento cifrado con AES-256-GCM)
# ---------------------------------------------------------------------------
class Huesped(ValidaAlGuardar):
    nombres = models.CharField(max_length=100)
    apellidos = models.CharField(max_length=100)
    tipo_documento = models.CharField(
        max_length=10, choices=TipoDocumento.choices, default=TipoDocumento.RUT
    )
    # Valor cifrado (AES-256-GCM); jamás se guarda en texto plano.
    num_documento_cifrado = models.CharField(max_length=255)
    # Blind index (HMAC-SHA256): unicidad y búsqueda sin descifrar.
    documento_hash = models.CharField(max_length=64, unique=True, editable=False)
    fec_vencimiento_doc = models.DateField(null=True, blank=True)
    nacionalidad = models.CharField(max_length=60)
    email = models.EmailField()
    telefono = models.CharField(max_length=20, blank=True)
    consentimiento_ley = models.BooleanField(
        default=False,
        help_text="Consentimiento informado (Leyes N° 19.628 y N° 21.719). Obligatorio.",
    )
    fecha_retencion_max = models.DateField(
        default=fecha_retencion_por_defecto,
        help_text="Fecha límite legal para conservar los datos; luego se eliminan.",
    )

    class Meta:
        db_table = "huesped"
        verbose_name = "huésped"
        verbose_name_plural = "huéspedes"
        ordering = ["apellidos", "nombres"]
        indexes = [models.Index(fields=["email"], name="ix_huesped_email")]

    # -- Manejo del documento ------------------------------------------------
    def asignar_documento(self, numero: str, tipo: str | None = None) -> None:
        """Normaliza, valida, cifra y calcula el hash. Lanza ValidationError si es inválido."""
        tipo = tipo or self.tipo_documento
        normalizado = seguridad.normalizar_documento(tipo, numero)
        self.tipo_documento = tipo
        self.num_documento_cifrado = seguridad.cifrar(normalizado)
        self.documento_hash = seguridad.hash_documento(tipo, normalizado)

    def obtener_documento(self) -> str:
        """Descifra el documento (usar solo cuando sea estrictamente necesario)."""
        return seguridad.descifrar(self.num_documento_cifrado)

    @property
    def documento_enmascarado(self) -> str:
        if not self.num_documento_cifrado:
            return ""
        try:
            doc = self.obtener_documento()
        except Exception:
            return "******"
        return "*" * max(len(doc) - 3, 0) + doc[-3:]

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombres} {self.apellidos}"

    def clean(self):
        super().clean()
        errores = {}
        if not self.consentimiento_ley:
            errores["consentimiento_ley"] = "Debe registrarse el consentimiento informado del huésped."
        if self._state.adding and self.fec_vencimiento_doc and self.fec_vencimiento_doc < timezone.localdate():
            errores["fec_vencimiento_doc"] = "El documento de identidad está vencido."
        if errores:
            raise ValidationError(errores)

    def __str__(self):
        return self.nombre_completo


# ---------------------------------------------------------------------------
# 4. Reserva (validación anti-overbooking)
# ---------------------------------------------------------------------------
class Reserva(models.Model):
    huesped = models.ForeignKey(Huesped, on_delete=models.RESTRICT, related_name="reservas")
    habitacion = models.ForeignKey(Habitacion, on_delete=models.RESTRICT, related_name="reservas")
    usuario_crea = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,  # pre-registro web: no hay usuario autenticado
        related_name="reservas_creadas",
    )
    codigo_reserva = models.CharField(
        max_length=20, unique=True, default=generar_codigo_reserva, editable=False
    )
    fecha_inicio = models.DateField(help_text="Fecha de llegada (check-in).")
    fecha_fin = models.DateField(help_text="Fecha de salida (check-out).")
    canal_origen = models.CharField(max_length=10, choices=CanalOrigen.choices, default=CanalOrigen.DIRECTA)
    estado_reserva = models.CharField(
        max_length=10, choices=EstadoReserva.choices, default=EstadoReserva.PENDIENTE
    )
    fecha_checkin = models.DateTimeField(null=True, blank=True)
    fecha_checkout = models.DateTimeField(null=True, blank=True)

    _estado_original = None  # se carga en from_db para detectar transiciones

    class Meta:
        db_table = "reserva"
        ordering = ["-fecha_inicio"]
        indexes = [
            models.Index(fields=["habitacion", "fecha_inicio", "fecha_fin"], name="ix_reserva_hab_fechas"),
            models.Index(fields=["estado_reserva"], name="ix_reserva_estado"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(fecha_fin__gt=F("fecha_inicio")), name="ck_reserva_fechas"),
            models.CheckConstraint(
                condition=Q(estado_reserva__in=EstadoReserva.values), name="ck_reserva_estado"
            ),
            models.CheckConstraint(condition=Q(canal_origen__in=CanalOrigen.values), name="ck_reserva_canal"),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        instancia._estado_original = instancia.__dict__.get("estado_reserva")
        return instancia

    # -- Propiedades ---------------------------------------------------------
    @property
    def noches(self) -> int:
        return (self.fecha_fin - self.fecha_inicio).days if self.fecha_inicio and self.fecha_fin else 0

    @property
    def total_alojamiento(self):
        return self.noches * self.habitacion.precio_noche

    # -- Validaciones --------------------------------------------------------
    def clean(self):
        super().clean()
        if self.fecha_inicio and self.fecha_fin and self.fecha_fin <= self.fecha_inicio:
            raise ValidationError({"fecha_fin": "La fecha de salida debe ser posterior a la de llegada."})

        if self.fecha_checkin and self.fecha_checkout and self.fecha_checkout <= self.fecha_checkin:
            raise ValidationError({"fecha_checkout": "El check-out debe ser posterior al check-in."})

        if (
            not self._state.adding
            and self._estado_original
            and self._estado_original != self.estado_reserva
            and self.estado_reserva not in TRANSICIONES_RESERVA.get(self._estado_original, set())
        ):
            raise ValidationError(
                {"estado_reserva": f"Transición inválida: {self._estado_original} → {self.estado_reserva}."}
            )

        if (
            self.estado_reserva in ESTADOS_ACTIVOS
            and self.habitacion_id
            and self.fecha_inicio
            and self.fecha_fin
        ):
            self._validar_disponibilidad()

    def _validar_disponibilidad(self):
        """Anti-overbooking: ninguna otra reserva activa puede solapar el rango en la habitación."""
        if self._state.adding and not self.habitacion.disponible:
            raise ValidationError({"habitacion": "La habitación no está disponible para reservas."})
        # Un rango [inicio, fin) solapa si inicio_a < fin_b y fin_a > inicio_b.
        # El día de salida queda libre para una nueva llegada.
        conflictos = Reserva.objects.filter(
            habitacion_id=self.habitacion_id,
            estado_reserva__in=ESTADOS_ACTIVOS,
            fecha_inicio__lt=self.fecha_fin,
            fecha_fin__gt=self.fecha_inicio,
        )
        if self.pk:
            conflictos = conflictos.exclude(pk=self.pk)
        choque = conflictos.first()
        if choque:
            raise ValidationError(
                f"Overbooking: la habitación {self.habitacion.numero} ya está reservada "
                f"({choque.codigo_reserva}: {choque.fecha_inicio:%d-%m-%Y} a {choque.fecha_fin:%d-%m-%Y})."
            )

    # -- Persistencia atómica + patrón Observer -----------------------------
    def _evento_a_notificar(self):
        from .patterns import EventoReserva

        if self._state.adding:
            return EventoReserva.CREADA
        if self._estado_original and self._estado_original != self.estado_reserva:
            if self.estado_reserva == EstadoReserva.CONFIRMADA:
                return EventoReserva.CONFIRMADA
            if self.estado_reserva == EstadoReserva.CANCELADA:
                return EventoReserva.CANCELADA
        return None

    def save(self, *args, **kwargs):
        evento = self._evento_a_notificar()
        with transaction.atomic():
            if self.habitacion_id:
                # Bloqueo pesimista de la habitación: serializa reservas concurrentes (PostgreSQL).
                Habitacion.objects.select_for_update().get(pk=self.habitacion_id)
            self.full_clean()
            super().save(*args, **kwargs)
            self._estado_original = self.estado_reserva
            if evento:
                # Se notifica al confirmar la transacción: la API externa nunca ve datos revertidos.
                transaction.on_commit(lambda: _notificar_observadores(self, evento))

    # -- Transiciones de negocio --------------------------------------------
    def confirmar(self):
        self.estado_reserva = EstadoReserva.CONFIRMADA
        self.save()

    def cancelar(self):
        self.estado_reserva = EstadoReserva.CANCELADA
        self.save()

    def registrar_checkin(self):
        self.estado_reserva = EstadoReserva.CHECKIN
        self.fecha_checkin = timezone.now()
        self.save()

    def registrar_checkout(self):
        self.estado_reserva = EstadoReserva.CHECKOUT
        self.fecha_checkout = timezone.now()
        self.save()

    def __str__(self):
        return f"{self.codigo_reserva} · {self.huesped} · {self.habitacion}"


def _notificar_observadores(reserva, evento):
    from .patterns import reserva_subject  # import tardío: evita ciclo models <-> patterns

    reserva_subject.notificar(reserva, evento)


# ---------------------------------------------------------------------------
# 5. Pago
# ---------------------------------------------------------------------------
class Pago(ValidaAlGuardar):
    reserva = models.ForeignKey(Reserva, on_delete=models.RESTRICT, related_name="pagos")
    monto_total = models.DecimalField(max_digits=10, decimal_places=0, validators=[MinValueValidator(0)])
    metodo_pago = models.CharField(max_length=15, choices=MetodoPago.choices, default=MetodoPago.EFECTIVO)
    estado_pago = models.CharField(max_length=10, choices=EstadoPago.choices, default=EstadoPago.PAGADO)
    num_comprobante = models.CharField(max_length=30, unique=True, default=generar_num_comprobante)
    fecha_pago = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pago"
        ordering = ["-fecha_pago"]
        constraints = [
            models.CheckConstraint(condition=Q(monto_total__gte=0), name="ck_pago_monto"),
        ]

    def clean(self):
        super().clean()
        if (
            self.reserva_id
            and self.reserva.estado_reserva == EstadoReserva.CANCELADA
            and self.estado_pago == EstadoPago.PAGADO
        ):
            raise ValidationError({"reserva": "No se pueden registrar pagos sobre una reserva cancelada."})

    def __str__(self):
        return f"{self.num_comprobante} · ${self.monto_total}"


# ---------------------------------------------------------------------------
# 6. ServicioSecundario (catálogo POS)
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# 7. ConsumoServicio (descuento automático de stock)
# ---------------------------------------------------------------------------
class ConsumoServicio(models.Model):
    reserva = models.ForeignKey(
        Reserva, on_delete=models.RESTRICT, null=True, blank=True, related_name="consumos"
    )  # null = venta a público sin reserva
    servicio = models.ForeignKey(ServicioSecundario, on_delete=models.RESTRICT, related_name="consumos")
    tipo_operacion = models.CharField(max_length=20, choices=TipoOperacion.choices, default=TipoOperacion.VENTA)
    cantidad = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    subtotal = models.DecimalField(max_digits=12, decimal_places=0, default=0, editable=False)
    fecha_solicitud = models.DateTimeField(default=timezone.now)

    _snapshot = None  # (tipo_operacion, cantidad, servicio_id) tal como está en la BD

    class Meta:
        db_table = "consumo_servicio"
        verbose_name = "consumo de servicio"
        verbose_name_plural = "consumos de servicios"
        ordering = ["-fecha_solicitud"]
        constraints = [
            models.CheckConstraint(condition=Q(cantidad__gt=0), name="ck_consumo_cantidad"),
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="ck_consumo_subtotal"),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        d = instancia.__dict__
        if {"tipo_operacion", "cantidad", "servicio_id"} <= d.keys():
            instancia._snapshot = (d["tipo_operacion"], d["cantidad"], d["servicio_id"])
        return instancia

    # -- Lógica de stock -----------------------------------------------------
    def _ya_confirmado(self) -> bool:
        """True si la fila ya descontó stock en la BD."""
        return (not self._state.adding) and self._snapshot is not None and self._snapshot[0] in TIPOS_CON_DESCUENTO

    def _requiere_descuento(self) -> bool:
        return self.tipo_operacion in TIPOS_CON_DESCUENTO and not self._ya_confirmado()

    def clean(self):
        super().clean()
        if not self.servicio_id:
            return
        if self._ya_confirmado():
            if (self.cantidad, self.servicio_id) != self._snapshot[1:]:
                raise ValidationError("Un consumo confirmado no puede modificarse; registre uno nuevo.")
            return
        if self._state.adding and not self.servicio.activo:
            raise ValidationError({"servicio": "El servicio está inactivo."})
        if (
            self._state.adding
            and self.reserva_id
            and self.reserva.estado_reserva in (EstadoReserva.CANCELADA, EstadoReserva.CHECKOUT)
        ):
            raise ValidationError({"reserva": "La reserva ya no admite consumos."})
        if self._requiere_descuento() and self.cantidad and self.servicio.stock_disponible < self.cantidad:
            raise ValidationError(
                {"cantidad": f"Stock insuficiente: quedan {self.servicio.stock_disponible} unidades."}
            )

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.servicio_id:
                # Bloqueo de la fila del servicio: evita descuentos concurrentes sobre el mismo stock.
                self.servicio = ServicioSecundario.objects.select_for_update().get(pk=self.servicio_id)
                if not self._ya_confirmado() and self.cantidad:
                    self.subtotal = self.servicio.precio_unitario * self.cantidad
            self.full_clean()
            if self._requiere_descuento():
                self.servicio.stock_disponible -= self.cantidad
                self.servicio.save(update_fields=["stock_disponible"])
            super().save(*args, **kwargs)
            self._snapshot = (self.tipo_operacion, self.cantidad, self.servicio_id)

    def __str__(self):
        return f"{self.get_tipo_operacion_display()} · {self.servicio.nombre_producto} x{self.cantidad}"


# ---------------------------------------------------------------------------
# 8. LogSincronizacion (trazabilidad de la API de Booking.com)
# ---------------------------------------------------------------------------
class LogSincronizacion(RegistroInmutable):
    reserva = models.ForeignKey(
        Reserva, on_delete=models.SET_NULL, null=True, blank=True, related_name="logs_sync"
    )
    fecha_hora = models.DateTimeField(default=timezone.now)
    canal_externo = models.CharField(max_length=40, default="Booking.com")
    codigo_http = models.IntegerField(help_text="Código HTTP de la respuesta (0 = sin conexión).")
    estado_sync = models.CharField(max_length=10, choices=EstadoSync.choices)
    mensaje_detalle = models.CharField(max_length=255)

    class Meta:
        db_table = "log_sincronizacion"
        verbose_name = "log de sincronización"
        verbose_name_plural = "logs de sincronización"
        ordering = ["-fecha_hora"]

    def __str__(self):
        return f"[{self.estado_sync}] {self.canal_externo} HTTP {self.codigo_http}"


# ---------------------------------------------------------------------------
# 9. BitacoraAuditoria (inmutable)
# ---------------------------------------------------------------------------
class BitacoraAuditoria(RegistroInmutable):
    # RESTRICT: un usuario con historial se desactiva, no se elimina.
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.RESTRICT, related_name="auditorias")
    accion_realizada = models.CharField(max_length=100)
    tabla_afectada = models.CharField(max_length=60)
    id_registro_afectado = models.PositiveBigIntegerField(null=True, blank=True)
    fecha_hora = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "bitacora_auditoria"
        verbose_name = "bitácora de auditoría"
        verbose_name_plural = "bitácora de auditoría"
        ordering = ["-fecha_hora"]

    @classmethod
    def registrar(cls, usuario, accion: str, instancia=None, tabla: str | None = None):
        """Atajo: BitacoraAuditoria.registrar(request.user, 'CREAR_RESERVA', reserva)."""
        return cls.objects.create(
            usuario=usuario,
            accion_realizada=accion[:100],
            tabla_afectada=tabla or (instancia._meta.db_table if instancia is not None else ""),
            id_registro_afectado=getattr(instancia, "pk", None),
        )

    def __str__(self):
        return f"{self.fecha_hora:%d-%m-%Y %H:%M} {self.usuario} {self.accion_realizada}"
