"""Catálogos (TextChoices), máquinas de estado y constantes de dominio.

Van a nivel de módulo para poder usarse en Meta.constraints, vistas y serializers.
Este módulo no importa ningún otro módulo de `models`.
"""
from django.db import models

from .. import seguridad


# Catálogos (a nivel de módulo para poder usarlos en Meta.constraints y en vistas)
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
    FALLIDO = "FALLIDO", "Fallido"  # cobro online rechazado o abandonado


TRANSICIONES_PAGO = {
    EstadoPago.PENDIENTE: {EstadoPago.PAGADO, EstadoPago.ANULADO, EstadoPago.FALLIDO},
    EstadoPago.PAGADO: {EstadoPago.ANULADO},
    EstadoPago.ANULADO: set(),
    EstadoPago.FALLIDO: set(),
}


# --- Módulo de cobros y pagos ------------------------------------------------
class Moneda(models.TextChoices):
    CLP = "CLP", "Peso chileno"
    USD = "USD", "Dólar estadounidense"
    EUR = "EUR", "Euro"
    ARS = "ARS", "Peso argentino"
    BRL = "BRL", "Real brasileño"


class CanalCobro(models.TextChoices):
    RECEPCION = "RECEPCION", "Recepción"
    TERMINAL = "TERMINAL", "Terminal físico (POS)"
    ONLINE = "ONLINE", "Online"


class TipoTarjeta(models.TextChoices):
    DEBITO = "DEBITO", "Débito"
    CREDITO = "CREDITO", "Crédito"


class ProveedorPago(models.TextChoices):
    MANUAL = "MANUAL", "Registro manual"
    WEBPAY_PLUS = "WEBPAY_PLUS", "Transbank Webpay Plus"
    WEBPAY_ONECLICK = "WEBPAY_ONECLICK", "Transbank Oneclick"
    FLOW = "FLOW", "Flow"
    KHIPU = "KHIPU", "Khipu"
    MERCADOPAGO = "MERCADOPAGO", "Mercado Pago"
    POS_INTEGRADO = "POS_INTEGRADO", "Terminal integrado"


class EstadoSesionCaja(models.TextChoices):
    ABIERTA = "ABIERTA", "Abierta"
    CERRADA = "CERRADA", "Cerrada"


class EstadoReembolso(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    COMPLETADO = "COMPLETADO", "Completado"
    FALLIDO = "FALLIDO", "Fallido"


TRANSICIONES_REEMBOLSO = {
    EstadoReembolso.PENDIENTE: {EstadoReembolso.COMPLETADO, EstadoReembolso.FALLIDO},
    EstadoReembolso.COMPLETADO: set(),
    EstadoReembolso.FALLIDO: set(),
}


class OperacionPasarela(models.TextChoices):
    CREAR = "CREAR", "Crear transacción"
    CONFIRMAR = "CONFIRMAR", "Confirmar"
    ESTADO = "ESTADO", "Consultar estado"
    REEMBOLSO = "REEMBOLSO", "Reembolso"
    OTRA = "OTRA", "Otra"


class TipoDocTributario(models.IntegerChoices):
    # Códigos del SII. Verificar los de exportación (110-112) con el proveedor de DTE.
    FACTURA = 33, "Factura electrónica"
    FACTURA_EXENTA = 34, "Factura no afecta o exenta electrónica"
    BOLETA = 39, "Boleta electrónica"
    BOLETA_EXENTA = 41, "Boleta no afecta o exenta electrónica"
    NOTA_DEBITO = 56, "Nota de débito electrónica"
    NOTA_CREDITO = 61, "Nota de crédito electrónica"
    FACTURA_EXPORTACION = 110, "Factura de exportación electrónica"
    NOTA_DEBITO_EXPORTACION = 111, "Nota de débito de exportación electrónica"
    NOTA_CREDITO_EXPORTACION = 112, "Nota de crédito de exportación electrónica"


TIPOS_NOTA_CREDITO = (TipoDocTributario.NOTA_CREDITO, TipoDocTributario.NOTA_CREDITO_EXPORTACION)


TIPOS_EXPORTACION = (
    TipoDocTributario.FACTURA_EXPORTACION,
    TipoDocTributario.NOTA_DEBITO_EXPORTACION,
    TipoDocTributario.NOTA_CREDITO_EXPORTACION,
)


class EstadoDocTributario(models.TextChoices):
    BORRADOR = "BORRADOR", "Borrador"
    ENVIADO = "ENVIADO", "Enviado al SII"
    ACEPTADO = "ACEPTADO", "Aceptado"
    RECHAZADO = "RECHAZADO", "Rechazado"
    ANULADO = "ANULADO", "Anulado (con nota de crédito)"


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

# --- Check-in digital -------------------------------------------------------
class CanalEnvio(models.TextChoices):
    EMAIL = "EMAIL", "Correo electrónico"


class MotivoEnvio(models.TextChoices):
    AUTOMATICO = "AUTOMATICO", "Automático"
    MANUAL = "MANUAL", "Manual (recepción)"


class EstadoEnvio(models.TextChoices):
    ENVIADO = "ENVIADO", "Enviado"
    ERROR = "ERROR", "Error"
