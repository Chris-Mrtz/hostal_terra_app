"""
Servicios de negocio que coordinan varios modelos (las reglas de cada tabla viven en models.py).

- Bitácora de acciones críticas (RF-18).
- Check-in con firma y check-out (RF-08).
- Saldo de una reserva.
- Enlace firmado del portal del huésped (RF-07, RF-13).
- Comprobante de pago en PDF (RF-11).
- Avisos de Booking.com: webhook y conciliación (RF-04), y reintentos (RF-21).
"""
import io
import logging
from decimal import Decimal

from django.core import signing
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import OuterRef, Q, Subquery, Sum
from django.utils import timezone

from .models import (
    ESTADOS_ACTIVOS,
    BitacoraAuditoria,
    CanalOrigen,
    DireccionSync,
    DocumentoHuesped,
    EstadoConsumo,
    EstadoPago,
    EstadoReembolso,
    EstadoReserva,
    EstadoSync,
    Habitacion,
    Huesped,
    LogSincronizacion,
    Reembolso,
    Reserva,
    TipoArchivoHuesped,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Bitácora (RF-18)
# ---------------------------------------------------------------------------
def auditar(usuario, accion: str, instancia=None, tabla: str = "", id_registro=None) -> None:
    """Registra una acción crítica. Nunca interrumpe la operación si falla el registro."""
    if usuario is None or not getattr(usuario, "is_authenticated", False):
        return
    try:
        BitacoraAuditoria.objects.create(
            usuario=usuario,
            accion_realizada=accion[:100],
            tabla_afectada=tabla or (instancia._meta.db_table if instancia is not None else ""),
            id_registro_afectado=id_registro if id_registro is not None else getattr(instancia, "pk", None),
        )
    except Exception:  # pragma: no cover
        logger.exception("No se pudo registrar en la bitácora: %s", accion)


# ---------------------------------------------------------------------------
# Retención de datos personales (RF-22)
# ---------------------------------------------------------------------------
def anonimizar_vencidos(simular: bool = False) -> dict:
    """
    Anonimiza a los huéspedes con la retención vencida y sin reservas activas. Cada uno va en su
    propia transacción: un error no deshace ni detiene a los demás.
    """
    ids = list(Huesped.pendientes_de_anonimizar().values_list("pk", flat=True))
    resumen = {"vencidos": len(ids), "anonimizados": 0, "con_error": 0}
    if simular:
        return resumen
    for pk in ids:
        try:
            with transaction.atomic():
                # Se vuelve a comprobar con la fila bloqueada: pudo entrar una reserva mientras tanto.
                huesped = Huesped.pendientes_de_anonimizar().select_for_update().filter(pk=pk).first()
                if huesped is None:
                    continue
                huesped.anonimizar()
            resumen["anonimizados"] += 1
            logger.info("Huésped %s anonimizado por retención vencida", pk)
        except Exception:
            logger.exception("No se pudo anonimizar al huésped %s", pk)
            resumen["con_error"] += 1
    return resumen


# ---------------------------------------------------------------------------
# Check-in y check-out (RF-08)
# ---------------------------------------------------------------------------
def realizar_checkin(reserva: Reserva, firma: bytes, usuario) -> Reserva:
    """Guarda la firma y registra el check-in en una sola transacción (si algo falla, no queda nada)."""
    with transaction.atomic():
        DocumentoHuesped.crear(reserva.huesped, firma, TipoArchivoHuesped.FIRMA, reserva=reserva)
        reserva.registrar_checkin()
    auditar(usuario, "CHECKIN", reserva)
    return reserva


def realizar_checkout(reserva: Reserva, usuario) -> Reserva:
    reserva.registrar_checkout()
    auditar(usuario, "CHECKOUT", reserva)
    return reserva


def saldo_reserva(reserva: Reserva) -> dict:
    """Alojamiento + consumos concretados - (pagos PAGADO - reembolsos completados)."""
    alojamiento = Decimal(reserva.total_alojamiento)
    consumos = reserva.consumos.filter(
        estado__in=(EstadoConsumo.CONFIRMADO, EstadoConsumo.DEVUELTO)
    ).aggregate(total=Sum("subtotal"))["total"] or Decimal(0)
    pagado = reserva.pagos.filter(estado_pago=EstadoPago.PAGADO).aggregate(total=Sum("monto_total"))["total"] or Decimal(0)
    reembolsado = Reembolso.objects.filter(
        pago__reserva=reserva, pago__estado_pago=EstadoPago.PAGADO, estado=EstadoReembolso.COMPLETADO
    ).aggregate(total=Sum("monto"))["total"] or Decimal(0)
    pagado -= reembolsado  # "pagado" es neto de reembolsos
    return {
        "alojamiento": alojamiento, "consumos": consumos, "pagado": pagado,
        "reembolsado": reembolsado, "saldo": alojamiento + consumos - pagado,
    }


# ---------------------------------------------------------------------------
# Portal del huésped: enlace firmado (sin tabla extra: la firma usa SECRET_KEY)
# ---------------------------------------------------------------------------
_SAL_PORTAL = "gestion.portal-huesped"


class EnlaceInvalido(Exception):
    pass


def generar_token_portal(reserva: Reserva) -> str:
    return signing.dumps({"r": reserva.pk, "c": reserva.codigo_reserva}, salt=_SAL_PORTAL, compress=True)


def reserva_desde_token(token: str) -> Reserva:
    """
    El enlace es válido mientras la reserva esté activa y hasta su fecha de salida.
    El pre-registro se cierra al hacer check-in; el catálogo sigue disponible durante la estadía.
    """
    try:
        datos = signing.loads(token, salt=_SAL_PORTAL)
    except signing.BadSignature:
        raise EnlaceInvalido("El enlace no es válido.")
    reserva = Reserva.objects.select_related("huesped", "habitacion").filter(pk=datos.get("r")).first()
    if reserva is None or reserva.codigo_reserva != datos.get("c"):
        raise EnlaceInvalido("El enlace no es válido.")
    if reserva.estado_reserva not in ESTADOS_ACTIVOS or timezone.localdate() > reserva.fecha_fin:
        raise EnlaceInvalido("El enlace ya no está vigente.")
    return reserva


def puede_pedir_servicios(reserva: Reserva) -> bool:
    """RF-13: el catálogo se puede mirar con el enlace; pedir, solo con la llegada registrada en recepción."""
    return reserva.estado_reserva == EstadoReserva.CHECKIN


def aplicar_preregistro(reserva: Reserva, datos: dict) -> Huesped:
    """Completa los datos del huésped desde el portal (consentimiento + documento + escaneo)."""
    if reserva.estado_reserva not in (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA):
        raise ValidationError("El pre-registro ya está cerrado para esta reserva.")
    huesped = reserva.huesped
    with transaction.atomic():
        huesped = Huesped.objects.select_for_update().get(pk=huesped.pk)
        for campo in ("nombres", "apellidos", "nacionalidad", "email", "telefono", "fec_vencimiento_doc"):
            if campo in datos:
                setattr(huesped, campo, datos[campo] if datos[campo] is not None else None)
        huesped.asignar_documento(datos["numero_documento"], datos["tipo_documento"])
        if Huesped.objects.filter(documento_hash=huesped.documento_hash).exclude(pk=huesped.pk).exists():
            # Mensaje genérico: no se revelan datos de otro huésped por un enlace público.
            raise ValidationError("No pudimos completar su registro en línea. Recepción lo terminará a su llegada.")
        huesped.registrar_consentimiento()
        huesped.save()
        DocumentoHuesped.crear(huesped, datos["documento"], TipoArchivoHuesped.DOCUMENTO_IDENTIDAD, reserva=reserva)
    return huesped


# ---------------------------------------------------------------------------
# Comprobante de pago en PDF (RF-11)
# ---------------------------------------------------------------------------
def generar_comprobante_pdf(pago) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A5
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    reserva = pago.reserva
    huesped = reserva.huesped
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A5)
    pdf.setTitle(f"Comprobante {pago.num_comprobante}")
    ancho, alto = A5
    x, y = 15 * mm, alto - 20 * mm

    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawString(x, y, "Hostal Terra")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(x, y - 5 * mm, "Puerto Natales, Chile")
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(x, y - 15 * mm, "Comprobante de pago")
    pdf.setFont("Helvetica", 10)
    pdf.drawString(x, y - 21 * mm, f"N° {pago.num_comprobante}")

    def clp(valor) -> str:
        return "$" + f"{int(valor):,}".replace(",", ".")

    filas = [
        ("Fecha de pago", timezone.localtime(pago.fecha_pago).strftime("%d-%m-%Y %H:%M")),
        ("Huésped", huesped.nombre_completo),
        ("Documento", huesped.documento_enmascarado),
        ("Reserva", reserva.codigo_reserva),
        ("Habitación", reserva.habitacion.numero),
        ("Estadía", f"{reserva.fecha_inicio:%d-%m-%Y} a {reserva.fecha_fin:%d-%m-%Y} ({reserva.noches} noches)"),
        ("Medio de pago", pago.get_metodo_pago_display()),
        ("Estado", pago.get_estado_pago_display()),
    ]
    fila_y = y - 32 * mm
    for etiqueta, valor in filas:
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(x, fila_y, etiqueta)
        pdf.setFont("Helvetica", 9)
        pdf.drawString(x + 32 * mm, fila_y, str(valor)[:60])
        fila_y -= 6 * mm

    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(x, fila_y - 6 * mm, f"Monto: {clp(pago.monto_total)}")

    if pago.estado_pago == EstadoPago.ANULADO:
        pdf.saveState()
        pdf.setFillColor(colors.red)
        pdf.setFont("Helvetica-Bold", 44)
        pdf.translate(ancho / 2, alto / 2)
        pdf.rotate(35)
        pdf.drawCentredString(0, 0, "ANULADO")
        pdf.restoreState()

    pdf.setFont("Helvetica-Oblique", 7)
    pdf.drawString(x, 12 * mm, "Comprobante interno. No reemplaza la boleta ni la factura electrónica del SII.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Booking.com: avisos entrantes (webhook y conciliación) — RF-04
# ---------------------------------------------------------------------------
def _log_entrada(reserva, codigo: int, exito: bool, mensaje: str) -> None:
    LogSincronizacion.objects.create(
        reserva=reserva,
        direccion=DireccionSync.ENTRADA,
        codigo_http=codigo,
        estado_sync=EstadoSync.EXITO if exito else EstadoSync.ERROR,
        mensaje_detalle=mensaje[:255],
    )


def _errores(exc: ValidationError) -> str:
    return " ".join(exc.messages)


def procesar_aviso_booking(aviso: dict) -> tuple[int, str]:
    """
    Aplica un aviso de Booking.com y devuelve (código HTTP, mensaje). Idempotente:
    un aviso repetido no duplica reservas. Los cambios que vienen DE Booking.com
    no se le reenvían (omitir_sincronizacion).
    """
    from .serializers import AvisoBookingSerializer

    datos = AvisoBookingSerializer(data=aviso)
    if not datos.is_valid():
        _log_entrada(None, 400, False, f"Aviso inválido: {datos.errors}")
        return 400, "Aviso inválido."
    d = datos.validated_data
    evento, id_ext = d["evento"], d["id_reserva"]
    existente = Reserva.objects.select_related("habitacion").filter(id_externo_booking=id_ext).first()

    try:
        with transaction.atomic():
            if evento == "RESERVA_CREADA":
                if existente:
                    _log_entrada(existente, 200, True, f"[{evento}] {id_ext} ya procesado: aviso repetido ignorado.")
                    return 200, "Aviso repetido: ya estaba registrado."
                habitacion = Habitacion.objects.filter(numero=d["habitacion"]).first()
                if habitacion is None:
                    raise ValidationError(f"La habitación {d['habitacion']} no existe.")
                h = d["huesped"]
                huesped = Huesped.objects.create(
                    nombres=h["nombres"], apellidos=h["apellidos"], email=h["email"],
                    telefono=h.get("telefono", ""), nacionalidad=h.get("nacionalidad") or "No informada",
                )
                reserva = Reserva(
                    huesped=huesped, habitacion=habitacion, fecha_inicio=d["fecha_inicio"], fecha_fin=d["fecha_fin"],
                    cantidad_huespedes=d.get("cantidad_huespedes", 1), canal_origen=CanalOrigen.BOOKING,
                    estado_reserva=EstadoReserva.CONFIRMADA, id_externo_booking=id_ext,
                )
                reserva.omitir_sincronizacion = True
                reserva.save()
                _log_entrada(reserva, 201, True, f"[{evento}] {id_ext} registrada como {reserva.codigo_reserva}.")
                return 201, f"Reserva {reserva.codigo_reserva} registrada."

            if existente is None:
                raise LookupError(f"No existe una reserva con ID de Booking.com {id_ext}.")

            if evento == "RESERVA_CANCELADA":
                if existente.estado_reserva == EstadoReserva.CANCELADA:
                    _log_entrada(existente, 200, True, f"[{evento}] {id_ext} ya estaba cancelada.")
                    return 200, "La reserva ya estaba cancelada."
                existente.omitir_sincronizacion = True
                existente.cancelar()
                _log_entrada(existente, 200, True, f"[{evento}] {existente.codigo_reserva} cancelada.")
                return 200, f"Reserva {existente.codigo_reserva} cancelada."

            # RESERVA_MODIFICADA
            if "habitacion" in d:
                habitacion = Habitacion.objects.filter(numero=d["habitacion"]).first()
                if habitacion is None:
                    raise ValidationError(f"La habitación {d['habitacion']} no existe.")
                existente.habitacion = habitacion
            for campo in ("fecha_inicio", "fecha_fin", "cantidad_huespedes"):
                if campo in d:
                    setattr(existente, campo, d[campo])
            existente.omitir_sincronizacion = True
            existente.save()
            _log_entrada(existente, 200, True, f"[{evento}] {existente.codigo_reserva} actualizada.")
            return 200, f"Reserva {existente.codigo_reserva} actualizada."

    except LookupError as exc:
        _log_entrada(None, 404, False, f"[{evento}] {exc}")
        return 404, str(exc)
    except (ValidationError, IntegrityError) as exc:
        # Ej.: overbooking. Queda registrado como ERROR para la alerta de RF-05.
        mensaje = _errores(exc) if isinstance(exc, ValidationError) else "Conflicto de datos."
        _log_entrada(existente, 409, False, f"[{evento}] {id_ext}: {mensaje}")
        return 409, mensaje


def conciliar_con_booking() -> dict:
    """Trae los avisos pendientes de Booking.com (mock) y los aplica con la misma lógica del webhook."""
    from .patterns import ConexionBookingAPI

    resumen = {"procesados": 0, "errores": 0}
    for aviso in ConexionBookingAPI.obtener_instancia().obtener_avisos_pendientes():
        codigo, _ = procesar_aviso_booking(aviso)
        resumen["procesados"] += 1
        resumen["errores"] += codigo >= 400
    return resumen


# ---------------------------------------------------------------------------
# Reintentos de sincronización saliente (RF-21)
# ---------------------------------------------------------------------------
MAX_REINTENTOS = 8  # 8 intentos cada 15 min = 2 horas; después queda para revisión manual


def reintentar_sincronizaciones() -> dict:
    """Reenvía la disponibilidad de las reservas cuyo último envío a Booking.com falló."""
    from .patterns import SincronizadorBookingObserver

    ultimo_estado = Subquery(
        LogSincronizacion.objects.filter(reserva=OuterRef("pk"), direccion=DireccionSync.SALIDA)
        .order_by("-fecha_hora", "-id")
        .values("estado_sync")[:1]
    )
    pendientes = (
        Reserva.objects.select_related("habitacion")
        .annotate(ultimo_estado=ultimo_estado)
        .filter(ultimo_estado=EstadoSync.ERROR)
    )
    observador = SincronizadorBookingObserver()
    resumen = {"reintentadas": 0, "exitosas": 0, "agotadas": 0}
    for reserva in pendientes:
        ultimo_exito = (
            LogSincronizacion.objects.filter(reserva=reserva, direccion=DireccionSync.SALIDA, estado_sync=EstadoSync.EXITO)
            .order_by("-fecha_hora", "-id").values_list("fecha_hora", flat=True).first()
        )
        fallos = LogSincronizacion.objects.filter(
            reserva=reserva, direccion=DireccionSync.SALIDA, estado_sync=EstadoSync.ERROR
        ).filter(Q(fecha_hora__gt=ultimo_exito) if ultimo_exito else Q())
        n = fallos.count()
        if n > MAX_REINTENTOS:
            resumen["agotadas"] += 1
            continue
        resumen["reintentadas"] += 1
        disponible = reserva.estado_reserva not in ESTADOS_ACTIVOS
        if observador.enviar(reserva, f"REINTENTO {n}", disponible=disponible):
            resumen["exitosas"] += 1
    return resumen
