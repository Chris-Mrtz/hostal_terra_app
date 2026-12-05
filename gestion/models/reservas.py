"""Reservas: estados, validación de disponibilidad y notificación a observadores.
"""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q
from django.utils import timezone

from .choices import ESTADOS_ACTIVOS, TRANSICIONES_RESERVA, CanalOrigen, EstadoLimpieza, EstadoReserva
from .base import generar_codigo_reserva
from .alojamiento import Habitacion
from .huespedes import Huesped


# Reserva (anti-overbooking + capacidad por habitación)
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
        from ..patterns import EventoReserva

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
            # La habitación queda por limpiar (D-14/R-10); no se pisa un bloqueo por mantenimiento.
            Habitacion.objects.filter(pk=self.habitacion_id).exclude(
                estado_limpieza=EstadoLimpieza.MANTENIMIENTO
            ).update(estado_limpieza=EstadoLimpieza.SUCIA)

    def __str__(self):
        return f"{self.codigo_reserva} · {self.huesped} · {self.habitacion}"


def _notificar_observadores(reserva, evento):
    from ..patterns import reserva_subject  # import tardío: evita ciclo models <-> patterns

    reserva_subject.notificar(reserva, evento)
