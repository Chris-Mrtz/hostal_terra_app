"""
Modelos relacionales de Hostal Terra (3FN) — especificación consolidada v2.

Reglas del proyecto: 100% relacional; sin JSONField, FileField ni ImageField.
Excepción acordada: escaneos, firmas y fotos se guardan como BinaryField en tablas
propias, con metadatos tipados (MIME, tamaño, SHA-256, fecha). Escaneos y firmas, cifrados.
"""
import hashlib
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


TRANSICIONES_PAGO = {
    EstadoPago.PENDIENTE: {EstadoPago.PAGADO, EstadoPago.ANULADO},
    EstadoPago.PAGADO: {EstadoPago.ANULADO},
    EstadoPago.ANULADO: set(),
}


class CategoriaServicio(models.TextChoices):
    ARTESANIA = "ARTESANIA", "Artesanía"
    CAMPING = "CAMPING", "Camping"
    CAFETERIA = "CAFETERIA", "Cafetería"


class TipoOperacion(models.TextChoices):
    VENTA = "VENTA", "Venta"
    ARRIENDO = "ARRIENDO", "Arriendo"
    SOLICITUD_HUESPED = "SOLICITUD_HUESPED", "Solicitud del huésped"


class EstadoConsumo(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    CONFIRMADO = "CONFIRMADO", "Confirmado"
    DEVUELTO = "DEVUELTO", "Devuelto"
    RECHAZADO = "RECHAZADO", "Rechazado"


# PENDIENTE -> CONFIRMADO (descuenta stock) | RECHAZADO; CONFIRMADO -> DEVUELTO (repone, solo arriendos).
TRANSICIONES_CONSUMO = {
    EstadoConsumo.PENDIENTE: {EstadoConsumo.CONFIRMADO, EstadoConsumo.RECHAZADO},
    EstadoConsumo.CONFIRMADO: {EstadoConsumo.DEVUELTO},
    EstadoConsumo.DEVUELTO: set(),
    EstadoConsumo.RECHAZADO: set(),
}


class EstadoSync(models.TextChoices):
    EXITO = "EXITO", "Éxito"
    ERROR = "ERROR", "Error"


class DireccionSync(models.TextChoices):
    SALIDA = "SALIDA", "Hostal → Booking.com"
    ENTRADA = "ENTRADA", "Booking.com → Hostal"


class TipoArchivoHuesped(models.TextChoices):
    DOCUMENTO_IDENTIDAD = "DOCUMENTO_IDENTIDAD", "Documento de identidad"
    FIRMA = "FIRMA", "Firma"


class TipoMime(models.TextChoices):
    JPEG = seguridad.MIME_JPEG, "JPEG"
    PNG = seguridad.MIME_PNG, "PNG"
    PDF = seguridad.MIME_PDF, "PDF"


# ---------------------------------------------------------------------------
# Generadores de valores por defecto
# ---------------------------------------------------------------------------
def generar_codigo_reserva() -> str:
    return f"HT-{secrets.token_hex(4).upper()}"


def generar_num_comprobante() -> str:
    return f"CP-{timezone.localdate():%Y%m%d}-{secrets.token_hex(3).upper()}"


def fecha_retencion_por_defecto():
    """1 año desde el registro; se recalcula a 1 año desde el check-out (ver Reserva)."""
    return timezone.localdate() + timedelta(days=settings.HUESPED_RETENCION_DIAS)


# ---------------------------------------------------------------------------
# Bases abstractas
# ---------------------------------------------------------------------------
class ValidaAlGuardar(models.Model):
    """Aplica clean()/validadores también al guardar fuera de formularios (shell, seed, API)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class RegistroInmutable(models.Model):
    """Base abstracta para tablas de trazabilidad: solo se insertan (RNF-SEG-10)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied(f"{self._meta.verbose_name} es inmutable: no puede modificarse.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied(f"{self._meta.verbose_name} es inmutable: no puede eliminarse.")


class ArchivoBinario(models.Model):
    """
    Base abstracta para archivos guardados en la BD (sin FileField/ImageField).
    Los metadatos son columnas tipadas y no editables: solo los fija `_cargar()`.
    Una vez guardado, el archivo no se modifica; se reemplaza por otro.
    """

    tipo_mime = models.CharField(max_length=30, choices=TipoMime.choices, editable=False)
    tamano_bytes = models.PositiveIntegerField(editable=False)
    hash_sha256 = models.CharField(max_length=64, editable=False)
    fecha_carga = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        abstract = True

    def _cargar(self, contenido: bytes, permitidos: tuple[str, ...]) -> bytes:
        """Valida el contenido y fija los metadatos. Devuelve los bytes validados."""
        contenido = bytes(contenido)
        self.tipo_mime = seguridad.validar_archivo(contenido, permitidos)
        self.tamano_bytes = len(contenido)
        self.hash_sha256 = hashlib.sha256(contenido).hexdigest()
        return contenido

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("Un archivo cargado no se modifica; cargue uno nuevo.")
        self.full_clean()
        super().save(*args, **kwargs)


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
# 3. Huesped (documento cifrado con AES-256-GCM; anonimización al vencer la retención)
# ---------------------------------------------------------------------------
class Huesped(ValidaAlGuardar):
    nombres = models.CharField(max_length=100)
    apellidos = models.CharField(max_length=100)
    tipo_documento = models.CharField(
        max_length=10, choices=TipoDocumento.choices, default=TipoDocumento.RUT
    )
    # Valor cifrado (AES-256-GCM); jamás se guarda en texto plano.
    # Puede quedar vacío al crear (p. ej. reserva de Booking.com): se exige al
    # pre-registrarse o al hacer check-in (decisión 1 del PASO 2).
    num_documento_cifrado = models.CharField(max_length=255, blank=True)
    # Blind index (HMAC-SHA256): unicidad y búsqueda sin descifrar. NULL = sin documento.
    documento_hash = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    fec_vencimiento_doc = models.DateField(null=True, blank=True)
    nacionalidad = models.CharField(max_length=60)
    email = models.EmailField()
    telefono = models.CharField(max_length=20, blank=True)
    consentimiento_ley = models.BooleanField(
        default=False,
        help_text="Consentimiento informado (Leyes N° 19.628 y N° 21.719). "
        "Obligatorio para pre-registrarse y para el check-in.",
    )
    # Evidencia de cuándo se otorgó el consentimiento.
    fecha_consentimiento = models.DateTimeField(null=True, blank=True, editable=False)
    fecha_retencion_max = models.DateField(
        default=fecha_retencion_por_defecto,
        help_text="1 año desde el último check-out; al vencer, los datos se anonimizan.",
    )
    anonimizado = models.BooleanField(default=False, editable=False)
    fecha_anonimizacion = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "huesped"
        verbose_name = "huésped"
        verbose_name_plural = "huéspedes"
        ordering = ["apellidos", "nombres"]
        indexes = [
            models.Index(fields=["email"], name="ix_huesped_email"),
            models.Index(fields=["anonimizado", "fecha_retencion_max"], name="ix_huesped_retencion"),
        ]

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
        if not self.num_documento_cifrado:
            return ""
        return seguridad.descifrar(self.num_documento_cifrado)

    @property
    def tiene_documento(self) -> bool:
        return bool(self.documento_hash) and not self.anonimizado

    def registrar_consentimiento(self) -> None:
        if not self.consentimiento_ley:
            self.consentimiento_ley = True
            self.fecha_consentimiento = timezone.now()

    def requisitos_checkin(self, reserva=None) -> list[str]:
        """Lo que falta para el check-in (decisión 3 del PASO 2). Lista vacía = listo."""
        faltan = []
        if self.anonimizado:
            return ["el huésped fue anonimizado"]
        if not self.consentimiento_ley:
            faltan.append("consentimiento informado")
        if not self.documento_hash:
            faltan.append("número de documento")
        if self.pk is None or not self.documentos.filter(tipo=TipoArchivoHuesped.DOCUMENTO_IDENTIDAD).exists():
            faltan.append("escaneo del documento de identidad")
        if reserva is not None and not reserva.documentos.filter(tipo=TipoArchivoHuesped.FIRMA).exists():
            faltan.append("firma")
        return faltan

    @property
    def documento_enmascarado(self) -> str:
        if self.anonimizado or not self.num_documento_cifrado:
            return "—"
        try:
            doc = self.obtener_documento()
        except Exception:
            return "******"
        return "*" * max(len(doc) - 3, 0) + doc[-3:]

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombres} {self.apellidos}"

    # -- Retención y anonimización (RF-22) ----------------------------------
    @classmethod
    def pendientes_de_anonimizar(cls):
        """Retención vencida y sin reservas activas (una estadía futura protege los datos)."""
        return cls.objects.filter(
            anonimizado=False, fecha_retencion_max__lt=timezone.localdate()
        ).exclude(reservas__estado_reserva__in=ESTADOS_ACTIVOS)

    def anonimizar(self) -> None:
        """
        Elimina los datos personales y los archivos cargados. Las reservas y los pagos
        se conservan por contabilidad, por eso el huésped se anonimiza en vez de borrarse.
        """
        if self.anonimizado:
            return
        with transaction.atomic():
            self.documentos.all().delete()
            self.nombres = "Anonimizado"
            self.apellidos = f"N° {self.pk}"
            self.num_documento_cifrado = ""
            self.documento_hash = None
            self.fec_vencimiento_doc = None
            self.nacionalidad = "No informada"
            self.email = f"anonimizado-{self.pk}@hostal.invalid"
            self.telefono = ""
            self.anonimizado = True
            self.fecha_anonimizacion = timezone.now()
            self.save()

    def clean(self):
        super().clean()
        if self._state.adding and self.fec_vencimiento_doc and self.fec_vencimiento_doc < timezone.localdate():
            raise ValidationError({"fec_vencimiento_doc": "El documento de identidad está vencido."})
        if self.num_documento_cifrado and not self.documento_hash:
            raise ValidationError({"num_documento_cifrado": "Use asignar_documento() para registrar el documento."})

    def save(self, *args, **kwargs):
        if self.consentimiento_ley and not self.fecha_consentimiento:
            self.fecha_consentimiento = timezone.now()
        elif not self.consentimiento_ley:
            self.fecha_consentimiento = None
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre_completo


# ---------------------------------------------------------------------------
# 4. Reserva (anti-overbooking + capacidad por habitación)
# ---------------------------------------------------------------------------
class Reserva(models.Model):
    huesped = models.ForeignKey(Huesped, on_delete=models.RESTRICT, related_name="reservas")
    habitacion = models.ForeignKey(Habitacion, on_delete=models.RESTRICT, related_name="reservas")
    usuario_crea = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,  # pre-registro web y webhook: no hay usuario autenticado
        related_name="reservas_creadas",
    )
    codigo_reserva = models.CharField(
        max_length=20, unique=True, default=generar_codigo_reserva, editable=False
    )
    # ID de la reserva en Booking.com: evita procesar dos veces el mismo aviso del webhook.
    id_externo_booking = models.CharField(max_length=50, unique=True, null=True, blank=True)
    fecha_inicio = models.DateField(help_text="Fecha de llegada (check-in).")
    fecha_fin = models.DateField(help_text="Fecha de salida (check-out).")
    cantidad_huespedes = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    canal_origen = models.CharField(max_length=10, choices=CanalOrigen.choices, default=CanalOrigen.DIRECTA)
    estado_reserva = models.CharField(
        max_length=10, choices=EstadoReserva.choices, default=EstadoReserva.PENDIENTE
    )
    fecha_checkin = models.DateTimeField(null=True, blank=True)
    fecha_checkout = models.DateTimeField(null=True, blank=True)

    _estado_original = None  # se carga en from_db para detectar transiciones
    # True cuando el cambio viene DESDE Booking.com (webhook/conciliación):
    # no se le devuelve el mismo aviso (evita el bucle de sincronización).
    omitir_sincronizacion = False

    class Meta:
        db_table = "reserva"
        ordering = ["-fecha_inicio"]
        indexes = [
            models.Index(fields=["habitacion", "fecha_inicio", "fecha_fin"], name="ix_reserva_hab_fechas"),
            models.Index(fields=["estado_reserva"], name="ix_reserva_estado"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(fecha_fin__gt=F("fecha_inicio")), name="ck_reserva_fechas"),
            models.CheckConstraint(condition=Q(cantidad_huespedes__gt=0), name="ck_reserva_huespedes"),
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

        if self._state.adding and self.huesped_id and self.huesped.anonimizado:
            raise ValidationError({"huesped": "El huésped fue anonimizado; registre sus datos nuevamente."})

        if self._state.adding and self.estado_reserva in (EstadoReserva.CHECKIN, EstadoReserva.CHECKOUT):
            raise ValidationError({"estado_reserva": "Cree la reserva y luego registre el check-in."})

        if (
            self.estado_reserva == EstadoReserva.CHECKIN
            and self._estado_original != EstadoReserva.CHECKIN
            and self.huesped_id
        ):
            faltan = self.huesped.requisitos_checkin(self)
            if self.fecha_inicio and timezone.localdate() < self.fecha_inicio:
                faltan.append(f"la fecha de llegada ({self.fecha_inicio:%d-%m-%Y})")
            if faltan:
                raise ValidationError({"estado_reserva": "Falta para el check-in: " + ", ".join(faltan) + "."})

        if self.estado_reserva in ESTADOS_ACTIVOS and self.habitacion_id:
            self._validar_capacidad()
            if self.fecha_inicio and self.fecha_fin:
                self._validar_disponibilidad()

    def _validar_capacidad(self):
        """Capacidad por habitación: se bloquea, no solo se advierte (RF-03)."""
        capacidad = self.habitacion.capacidad_plazas
        if self.cantidad_huespedes and self.cantidad_huespedes > capacidad:
            raise ValidationError(
                {
                    "cantidad_huespedes": (
                        f"La habitación {self.habitacion.numero} admite {capacidad} "
                        f"huésped(es); se indicaron {self.cantidad_huespedes}."
                    )
                }
            )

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
            if evento and not self.omitir_sincronizacion:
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
        with transaction.atomic():
            self.estado_reserva = EstadoReserva.CHECKOUT
            self.fecha_checkout = timezone.now()
            self.save()
            # La retención de datos personales corre desde el check-out (1 año).
            nueva = timezone.localdate(self.fecha_checkout) + timedelta(days=settings.HUESPED_RETENCION_DIAS)
            Huesped.objects.filter(pk=self.huesped_id, fecha_retencion_max__lt=nueva).update(
                fecha_retencion_max=nueva
            )

    def __str__(self):
        return f"{self.codigo_reserva} · {self.huesped} · {self.habitacion}"


def _notificar_observadores(reserva, evento):
    from .patterns import reserva_subject  # import tardío: evita ciclo models <-> patterns

    reserva_subject.notificar(reserva, evento)


# ---------------------------------------------------------------------------
# 5. DocumentoHuesped (escaneo de identidad y firma, cifrados) — NUEVA
# ---------------------------------------------------------------------------
class DocumentoHuesped(ArchivoBinario):
    huesped = models.ForeignKey(Huesped, on_delete=models.RESTRICT, related_name="documentos")
    reserva = models.ForeignKey(
        Reserva, on_delete=models.SET_NULL, null=True, blank=True, related_name="documentos"
    )
    tipo = models.CharField(max_length=20, choices=TipoArchivoHuesped.choices)
    # nonce || ciphertext || tag (AES-256-GCM). Nunca se guarda el archivo en claro.
    contenido_cifrado = models.BinaryField(editable=False)

    FORMATOS = {
        TipoArchivoHuesped.DOCUMENTO_IDENTIDAD: (TipoMime.JPEG, TipoMime.PNG, TipoMime.PDF),
        TipoArchivoHuesped.FIRMA: (TipoMime.PNG, TipoMime.JPEG),
    }

    class Meta:
        db_table = "documento_huesped"
        verbose_name = "documento del huésped"
        verbose_name_plural = "documentos del huésped"
        ordering = ["-fecha_carga"]
        constraints = [
            models.CheckConstraint(condition=Q(tamano_bytes__gt=0), name="ck_doc_tamano"),
            models.CheckConstraint(condition=Q(tipo__in=TipoArchivoHuesped.values), name="ck_doc_tipo"),
            models.CheckConstraint(condition=Q(tipo_mime__in=TipoMime.values), name="ck_doc_mime"),
        ]

    def _contexto(self) -> bytes:
        # Datos asociados autenticados: el cifrado queda atado a este archivo concreto.
        return f"documento_huesped:{self.hash_sha256}".encode()

    def cargar(self, contenido: bytes) -> None:
        """Valida (formato real y tamaño), calcula metadatos y cifra el contenido."""
        if not self.tipo:
            raise ValidationError({"tipo": "Indique si es documento de identidad o firma."})
        datos = self._cargar(contenido, self.FORMATOS[self.tipo])
        self.contenido_cifrado = seguridad.cifrar_bytes(datos, self._contexto())

    @classmethod
    def crear(cls, huesped, contenido: bytes, tipo, reserva=None) -> "DocumentoHuesped":
        doc = cls(huesped=huesped, reserva=reserva, tipo=tipo)
        doc.cargar(contenido)
        doc.save()
        return doc

    def obtener_contenido(self) -> bytes:
        """Descifra y verifica la integridad (SHA-256) antes de entregar el archivo."""
        datos = seguridad.descifrar_bytes(self.contenido_cifrado, self._contexto())
        if hashlib.sha256(datos).hexdigest() != self.hash_sha256:
            raise ValidationError("El archivo no pasó la verificación de integridad.")
        return datos

    def clean(self):
        super().clean()
        if not self.contenido_cifrado:
            raise ValidationError("Falta el contenido del archivo: use cargar() o crear().")
        if self.huesped_id and self.huesped.anonimizado:
            raise ValidationError({"huesped": "No se cargan archivos de un huésped anonimizado."})
        if self.tipo == TipoArchivoHuesped.FIRMA and not self.reserva_id:
            raise ValidationError({"reserva": "La firma se registra en el check-in de una reserva."})
        if self.reserva_id and self.huesped_id and self.reserva.huesped_id != self.huesped_id:
            raise ValidationError({"reserva": "La reserva pertenece a otro huésped."})

    def __str__(self):
        return f"{self.get_tipo_display()} de {self.huesped} ({self.tamano_bytes // 1024} KB)"


# ---------------------------------------------------------------------------
# 6. Pago
# ---------------------------------------------------------------------------
class Pago(ValidaAlGuardar):
    reserva = models.ForeignKey(Reserva, on_delete=models.RESTRICT, related_name="pagos")
    monto_total = models.DecimalField(max_digits=10, decimal_places=0, validators=[MinValueValidator(0)])
    metodo_pago = models.CharField(max_length=15, choices=MetodoPago.choices, default=MetodoPago.EFECTIVO)
    estado_pago = models.CharField(max_length=10, choices=EstadoPago.choices, default=EstadoPago.PAGADO)
    num_comprobante = models.CharField(max_length=30, unique=True, default=generar_num_comprobante)
    fecha_pago = models.DateTimeField(default=timezone.now)

    _snapshot = None  # (estado_pago, monto_total, metodo_pago, reserva_id) tal como está en la BD

    class Meta:
        db_table = "pago"
        ordering = ["-fecha_pago"]
        constraints = [
            models.CheckConstraint(condition=Q(monto_total__gte=0), name="ck_pago_monto"),
            models.CheckConstraint(condition=Q(estado_pago__in=EstadoPago.values), name="ck_pago_estado"),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        d = instancia.__dict__
        if {"estado_pago", "monto_total", "metodo_pago", "reserva_id"} <= d.keys():
            instancia._snapshot = (d["estado_pago"], d["monto_total"], d["metodo_pago"], d["reserva_id"])
        return instancia

    def clean(self):
        super().clean()
        original = None if self._state.adding or self._snapshot is None else self._snapshot[0]
        if original is None and self.estado_pago == EstadoPago.ANULADO:
            raise ValidationError({"estado_pago": "Un pago nuevo no puede nacer anulado."})
        if original and self.estado_pago != original and self.estado_pago not in TRANSICIONES_PAGO[original]:
            raise ValidationError({"estado_pago": f"Transición inválida: {original} → {self.estado_pago}."})
        if original in (EstadoPago.PAGADO, EstadoPago.ANULADO) and (
            (self.monto_total, self.metodo_pago, self.reserva_id) != self._snapshot[1:]
        ):
            raise ValidationError("Un pago cerrado no se modifica: anúlelo y registre uno nuevo.")
        if (
            self.reserva_id
            and self.reserva.estado_reserva == EstadoReserva.CANCELADA
            and self.estado_pago == EstadoPago.PAGADO
            and original != EstadoPago.PAGADO
        ):
            raise ValidationError({"reserva": "No se pueden registrar pagos sobre una reserva cancelada."})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self._snapshot = (self.estado_pago, self.monto_total, self.metodo_pago, self.reserva_id)

    def anular(self):
        self.estado_pago = EstadoPago.ANULADO
        self.save()

    def __str__(self):
        return f"{self.num_comprobante} · ${self.monto_total}"


# ---------------------------------------------------------------------------
# 7. ServicioSecundario (catálogo POS)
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
# 8. FotoServicio (fotos del catálogo; públicas, sin cifrar) — NUEVA
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# 9. ConsumoServicio (venta, arriendo y solicitudes; stock con devolución)
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# 10. LogSincronizacion (trazabilidad de Booking.com en ambos sentidos)
# ---------------------------------------------------------------------------
class LogSincronizacion(RegistroInmutable):
    reserva = models.ForeignKey(
        Reserva, on_delete=models.SET_NULL, null=True, blank=True, related_name="logs_sync"
    )
    fecha_hora = models.DateTimeField(default=timezone.now)
    canal_externo = models.CharField(max_length=40, default="Booking.com")
    direccion = models.CharField(max_length=10, choices=DireccionSync.choices, default=DireccionSync.SALIDA)
    codigo_http = models.IntegerField(help_text="Código HTTP de la respuesta (0 = sin conexión).")
    estado_sync = models.CharField(max_length=10, choices=EstadoSync.choices)
    mensaje_detalle = models.CharField(max_length=255)

    class Meta:
        db_table = "log_sincronizacion"
        verbose_name = "log de sincronización"
        verbose_name_plural = "logs de sincronización"
        ordering = ["-fecha_hora"]
        indexes = [models.Index(fields=["estado_sync", "fecha_hora"], name="ix_log_estado_fecha")]

    def __str__(self):
        return f"[{self.estado_sync}] {self.get_direccion_display()} HTTP {self.codigo_http}"


# ---------------------------------------------------------------------------
# 11. BitacoraAuditoria (inmutable)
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
