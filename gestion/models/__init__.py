"""
Modelos relacionales de Hostal Terra (3FN) — especificación consolidada v2.

Reglas del proyecto: 100% relacional; sin JSONField, FileField ni ImageField.
Excepción acordada: escaneos, firmas y fotos se guardan como BinaryField en tablas
propias, con metadatos tipados (MIME, tamaño, SHA-256, fecha). Escaneos y firmas, cifrados.

El módulo `models.py` original se dividió en un paquete por dominio. Todo se reexporta
aquí, así que `from .models import Pago` (y las rutas `gestion.models.<nombre>` que usan
las migraciones) siguen funcionando igual.

Mapa y regla de dependencias (siempre en un solo sentido, sin ciclos):

    choices, base          <- no importan otros módulos de models
    usuarios, alojamiento  <- choices
    huespedes              <- base, choices
    reservas               <- huespedes, alojamiento
    documentos             <- huespedes, reservas
    servicios              <- reservas
    pagos                  <- reservas
    pasarelas, tributario  <- pagos, reservas
    trazabilidad           <- reservas

Para referirse "hacia atrás" use el nombre como texto en la relación ("gestion.Pago")
o un import dentro de la función. IMPORTANTE: todo modelo nuevo debe registrarse aquí;
si no, Django no lo detecta.
"""
from .choices import (
    ESTADOS_ACTIVOS,
    TIPOS_EXPORTACION,
    TIPOS_NOTA_CREDITO,
    TRANSICIONES_CONSUMO,
    TRANSICIONES_PAGO,
    TRANSICIONES_REEMBOLSO,
    TRANSICIONES_RESERVA,
    CanalCobro,
    CanalEnvio,
    CanalOrigen,
    CategoriaServicio,
    DireccionSync,
    EstadoConsumo,
    EstadoEnvio,
    EstadoDocTributario,
    EstadoLimpieza,
    EstadoPago,
    EstadoReembolso,
    EstadoReserva,
    EstadoSesionCaja,
    EstadoSync,
    MetodoPago,
    MotivoEnvio,
    Moneda,
    OperacionPasarela,
    ProveedorPago,
    RolUsuario,
    TipoArchivoHuesped,
    TipoDocTributario,
    TipoDocumento,
    TipoHabitacion,
    TipoMime,
    TipoOperacion,
    TipoTarjeta,
)
from .base import (
    ArchivoBinario,
    fecha_retencion_por_defecto,
    generar_codigo_reserva,
    generar_num_comprobante,
    RegistroInmutable,
    ValidaAlGuardar,
)
from .usuarios import PerfilUsuario
from .alojamiento import FotoHabitacion, Habitacion
from .huespedes import Huesped
from .reservas import Reserva, _notificar_observadores
from .documentos import DocumentoHuesped
from .servicios import ConsumoServicio, FotoServicio, ServicioSecundario
from .pagos import Pago, Reembolso, SesionCaja
from .pasarelas import EventoWebhookPago, TransaccionPasarela
from .tributario import DatosTributariosReserva, DocumentoTributario
from .trazabilidad import BitacoraAuditoria, LogSincronizacion
from .checkin import CheckinDigital, EnvioEnlaceCheckin

__all__ = [
    "RolUsuario",
    "TipoHabitacion",
    "EstadoLimpieza",
    "TipoDocumento",
    "CanalOrigen",
    "EstadoReserva",
    "ESTADOS_ACTIVOS",
    "TRANSICIONES_RESERVA",
    "MetodoPago",
    "EstadoPago",
    "TRANSICIONES_PAGO",
    "Moneda",
    "CanalCobro",
    "CanalEnvio",
    "MotivoEnvio",
    "EstadoEnvio",
    "TipoTarjeta",
    "ProveedorPago",
    "EstadoSesionCaja",
    "EstadoReembolso",
    "TRANSICIONES_REEMBOLSO",
    "OperacionPasarela",
    "TipoDocTributario",
    "TIPOS_NOTA_CREDITO",
    "TIPOS_EXPORTACION",
    "EstadoDocTributario",
    "CategoriaServicio",
    "TipoOperacion",
    "EstadoConsumo",
    "TRANSICIONES_CONSUMO",
    "EstadoSync",
    "DireccionSync",
    "TipoArchivoHuesped",
    "TipoMime",
    "generar_codigo_reserva",
    "generar_num_comprobante",
    "fecha_retencion_por_defecto",
    "ValidaAlGuardar",
    "RegistroInmutable",
    "ArchivoBinario",
    "PerfilUsuario",
    "Habitacion",
    "FotoHabitacion",
    "Huesped",
    "Reserva",
    "DocumentoHuesped",
    "ServicioSecundario",
    "FotoServicio",
    "ConsumoServicio",
    "Pago",
    "SesionCaja",
    "Reembolso",
    "TransaccionPasarela",
    "EventoWebhookPago",
    "DatosTributariosReserva",
    "DocumentoTributario",
    "LogSincronizacion",
    "BitacoraAuditoria",
    "CheckinDigital",
    "EnvioEnlaceCheckin",
]
