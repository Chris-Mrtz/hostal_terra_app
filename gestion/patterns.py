"""
Patrones de diseño GoF de Hostal Terra.

- Singleton: ConexionBookingAPI (una única conexión mock REST a la extranet de Booking.com).
- Observer:  ReservaSubject / IReservaObserver / SincronizadorBookingObserver.

Flujo: Reserva.save() -> (on_commit) -> reserva_subject.notificar(reserva, evento)
       -> SincronizadorBookingObserver -> ConexionBookingAPI + registro en LogSincronizacion.
"""
from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from django.conf import settings

from .models import DireccionSync, EstadoSync, LogSincronizacion

logger = logging.getLogger(__name__)


class EventoReserva(StrEnum):
    CREADA = "CREADA"
    CONFIRMADA = "CONFIRMADA"
    CANCELADA = "CANCELADA"


# ===========================================================================
# SINGLETON
# ===========================================================================
@dataclass(frozen=True)
class RespuestaAPI:
    """Respuesta simulada de la API REST de Booking.com."""

    status_code: int
    mensaje: str

    @property
    def exitosa(self) -> bool:
        return 200 <= self.status_code < 300


class ConexionBookingAPI:
    """Singleton thread-safe (double-checked locking): una sola instancia por proceso."""

    _instancia: "ConexionBookingAPI | None" = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instancia is None:
            with cls._lock:
                if cls._instancia is None:
                    instancia = super().__new__(cls)
                    instancia._inicializar()
                    cls._instancia = instancia
        return cls._instancia

    def _inicializar(self) -> None:
        self.base_url: str = settings.BOOKING_API_BASE_URL
        # Últimas llamadas realizadas (útil para depurar/demostrar el mock).
        self.historial: deque = deque(maxlen=100)
        # Mock de GET {base_url}/reservations: avisos que Booking.com "tiene" para
        # la conciliación periódica (por proceso; en producción vendría de la API real).
        self.bandeja_entrada: deque = deque(maxlen=500)
        self._lock_bandeja = threading.Lock()

    def simular_aviso(self, aviso: dict) -> None:
        """Solo mock/demo: deja un aviso de Booking.com para la próxima conciliación."""
        with self._lock_bandeja:
            self.bandeja_entrada.append(aviso)

    def obtener_avisos_pendientes(self) -> list[dict]:
        """Simula la consulta periódica de reservas nuevas/modificadas en Booking.com."""
        with self._lock_bandeja:
            avisos = list(self.bandeja_entrada)
            self.bandeja_entrada.clear()
        return avisos

    @classmethod
    def obtener_instancia(cls) -> "ConexionBookingAPI":
        return cls()

    @classmethod
    def _reiniciar(cls) -> None:
        """Solo para pruebas: descarta la instancia actual."""
        with cls._lock:
            cls._instancia = None

    def actualizar_disponibilidad(
        self, habitacion: str, fecha_inicio: date, fecha_fin: date, disponible: bool
    ) -> RespuestaAPI:
        """Simula PUT {base_url}/availability. `disponible=False` bloquea las fechas."""
        if settings.BOOKING_API_MOCK_FORZAR_ERROR:
            respuesta = RespuestaAPI(503, "Extranet de Booking.com no disponible (simulado).")
        else:
            accion = "liberadas" if disponible else "bloqueadas"
            respuesta = RespuestaAPI(
                200,
                f"Hab. {habitacion}: fechas {accion} "
                f"({fecha_inicio:%d-%m-%Y} a {fecha_fin:%d-%m-%Y}).",
            )
        self.historial.append((habitacion, fecha_inicio, fecha_fin, disponible, respuesta.status_code))
        return respuesta


# ===========================================================================
# OBSERVER
# ===========================================================================
class IReservaObserver(ABC):
    """Interfaz que deben implementar los observadores de reservas."""

    @abstractmethod
    def actualizar(self, reserva, evento: EventoReserva) -> None: ...


class ReservaSubject:
    """Sujeto: mantiene la lista de observadores y los notifica ante cada evento."""

    def __init__(self) -> None:
        self._observadores: list[IReservaObserver] = []

    @property
    def observadores(self) -> tuple[IReservaObserver, ...]:
        return tuple(self._observadores)

    def adjuntar(self, observador: IReservaObserver) -> None:
        if observador not in self._observadores:
            self._observadores.append(observador)

    def desadjuntar(self, observador: IReservaObserver) -> None:
        if observador in self._observadores:
            self._observadores.remove(observador)

    def notificar(self, reserva, evento: EventoReserva) -> None:
        for observador in list(self._observadores):
            try:
                observador.actualizar(reserva, evento)
            except Exception:  # un observador defectuoso no debe afectar a la reserva
                logger.exception("Observador %s falló con el evento %s", type(observador).__name__, evento)


class SincronizadorBookingObserver(IReservaObserver):
    """Actualiza la disponibilidad en Booking.com y deja trazabilidad en LogSincronizacion."""

    def __init__(self, conexion: ConexionBookingAPI | None = None) -> None:
        self._conexion = conexion

    @property
    def conexion(self) -> ConexionBookingAPI:
        return self._conexion or ConexionBookingAPI.obtener_instancia()

    def actualizar(self, reserva, evento: EventoReserva) -> None:
        # CREADA / CONFIRMADA bloquean las fechas; CANCELADA las libera.
        self.enviar(reserva, str(evento), disponible=evento == EventoReserva.CANCELADA)

    def enviar(self, reserva, etiqueta: str, disponible: bool) -> bool:
        """Envía la disponibilidad y registra el resultado. Lo reutilizan los reintentos (RF-21)."""
        try:
            respuesta = self.conexion.actualizar_disponibilidad(
                reserva.habitacion.numero, reserva.fecha_inicio, reserva.fecha_fin, disponible
            )
            codigo = respuesta.status_code
            estado = EstadoSync.EXITO if respuesta.exitosa else EstadoSync.ERROR
            detalle = f"[{etiqueta}] {respuesta.mensaje}"
        except Exception as exc:  # fallo de red / timeout
            codigo, estado = 0, EstadoSync.ERROR
            detalle = f"[{etiqueta}] Fallo de conexión: {exc}"

        LogSincronizacion.objects.create(
            reserva=reserva,
            direccion=DireccionSync.SALIDA,
            codigo_http=codigo,
            estado_sync=estado,
            mensaje_detalle=detalle[:255],
        )
        if estado == EstadoSync.ERROR:
            logger.warning("Sincronización fallida con Booking.com (%s): %s", reserva.codigo_reserva, detalle)
        return estado == EstadoSync.EXITO


class EnlaceCheckinObserver(IReservaObserver):
    """Envía el enlace al confirmar una reserva cuya llegada ya está dentro del plazo configurado."""

    def actualizar(self, reserva, evento: EventoReserva) -> None:
        if evento != EventoReserva.CONFIRMADA:
            return
        from .services_checkin import enviar_enlace_automatico

        enviar_enlace_automatico(reserva)


# Sujeto global de la aplicación; los observadores se registran en GestionConfig.ready().
reserva_subject = ReservaSubject()


def registrar_observadores_por_defecto() -> None:
    if not any(isinstance(o, SincronizadorBookingObserver) for o in reserva_subject.observadores):
        reserva_subject.adjuntar(SincronizadorBookingObserver())
    if not any(isinstance(o, EnlaceCheckinObserver) for o in reserva_subject.observadores):
        reserva_subject.adjuntar(EnlaceCheckinObserver())
