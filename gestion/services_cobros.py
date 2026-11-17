"""
Servicios de cobros y pagos (reglas que coordinan varios modelos; las reglas de cada tabla
viven en models/ y los adaptadores de pasarela en pasarelas_pago.py).

- Caja: abrir, cerrar y resumir el turno de efectivo.
- Pagos manuales: efectivo, transferencia y tarjeta cobrada en un terminal físico (POS).
- Anulación de pagos.
- Reembolsos: manuales (inmediatos) y en pasarela (se confirman con el proveedor).
- Cobro online (Webpay Plus): iniciar, procesar el retorno del cliente y expirar abandonados.
- Estado de cuenta de una reserva.

Convenciones del proyecto: las reglas de negocio se informan con ValidationError (la API las
convierte en HTTP 400); toda acción crítica se registra con `auditar`; las operaciones que
tocan dinero van en transacción y bloquean la fila (`select_for_update`) para evitar carreras.
La autorización por rol se hace en la API (permissions.py), no aquí.
"""
from __future__ import annotations

import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    CanalCobro,
    EstadoDocTributario,
    EstadoPago,
    EstadoReembolso,
    EstadoReserva,
    EstadoSesionCaja,
    MetodoPago,
    Moneda,
    OperacionPasarela,
    Pago,
    ProveedorPago,
    Reembolso,
    Reserva,
    SesionCaja,
    TipoTarjeta,
    TransaccionPasarela,
)
from .pasarelas_pago import PasarelaError, TipoRetorno, obtener_pasarela
from .services import auditar, saldo_reserva

logger = logging.getLogger(__name__)

# Campos del medio de pago que se pueden informar al registrar un pago manual.
CAMPOS_MEDIO_PAGO = frozenset({
    "tipo_tarjeta", "marca_tarjeta", "ultimos_4", "codigo_autorizacion", "cuotas",
    "num_voucher_pos", "banco", "num_operacion",
})
MINUTOS_EXPIRACION_COBRO = 30


def _responsable(usuario, pago: Pago):
    """
    Quién queda en la auditoría de un retorno de pasarela: el usuario de la sesión o, si el navegador no
    envió la cookie (la pasarela devuelve al cliente con un POST entre sitios), quien inició el cobro.
    """
    return usuario if getattr(usuario, "is_authenticated", False) else pago.usuario_registra


def _clp(valor) -> Decimal:
    return Decimal(valor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _registrar_transaccion(pago, proveedor, operacion, *, token="", orden_compra="", solicitud="",
                           respuesta="", exitosa=None, codigo_respuesta="", error="") -> None:
    """Bitácora de pasarela. Un fallo al registrar no debe interrumpir la operación."""
    try:
        TransaccionPasarela.objects.create(
            pago=pago, proveedor=proveedor, operacion=operacion, token=token, orden_compra=orden_compra,
            solicitud_resumen=solicitud, respuesta_resumen=respuesta, exitosa=exitosa,
            codigo_respuesta=codigo_respuesta[:30], error=error,
        )
    except Exception:  # pragma: no cover
        logger.exception("No se pudo registrar la transacción de pasarela (%s %s)", proveedor, operacion)


# ===========================================================================
# CAJA
# ===========================================================================
def caja_abierta_de(usuario, moneda: str = Moneda.CLP) -> SesionCaja | None:
    return SesionCaja.objects.filter(
        usuario_apertura=usuario, moneda=moneda, estado=EstadoSesionCaja.ABIERTA
    ).first()


def abrir_caja(usuario, moneda: str = Moneda.CLP, fondo_inicial=0, observaciones: str = "") -> SesionCaja:
    """Abre el turno de efectivo. Una caja abierta por usuario y moneda."""
    if caja_abierta_de(usuario, moneda):
        raise ValidationError(f"Ya tiene una caja abierta en {moneda}. Ciérrela antes de abrir otra.")
    try:
        with transaction.atomic():
            sesion = SesionCaja.objects.create(
                usuario_apertura=usuario, moneda=moneda,
                fondo_inicial=Decimal(fondo_inicial), observaciones=observaciones,
            )
    except IntegrityError:  # dos aperturas simultáneas
        raise ValidationError(f"Ya tiene una caja abierta en {moneda}.") from None
    auditar(usuario, "ABRIR_CAJA", sesion)
    return sesion


def cerrar_caja(sesion: SesionCaja, usuario, efectivo_contado, observaciones: str = "") -> SesionCaja:
    """Cierra el turno: calcula el efectivo esperado y la diferencia con lo contado."""
    contado = Decimal(efectivo_contado)
    if contado < 0:
        raise ValidationError({"efectivo_contado": "El efectivo contado no puede ser negativo."})
    sesion.cerrar(usuario, contado, observaciones)
    auditar(usuario, "CERRAR_CAJA", sesion)
    return sesion


def resumen_caja(sesion: SesionCaja) -> dict:
    """Desglose del turno (en la moneda de la caja) para mostrar en pantalla."""
    es_clp = sesion.moneda == Moneda.CLP
    entradas = sesion.pagos.filter(metodo_pago=MetodoPago.EFECTIVO, estado_pago=EstadoPago.PAGADO)
    salidas = sesion.reembolsos.filter(estado=EstadoReembolso.COMPLETADO)
    total_entradas = entradas.aggregate(t=Sum("monto_total" if es_clp else "monto_moneda_original"))["t"] or Decimal(0)
    total_salidas = salidas.aggregate(t=Sum("monto" if es_clp else "monto_moneda_original"))["t"] or Decimal(0)
    return {
        "moneda": sesion.moneda,
        "estado": sesion.estado,
        "fondo_inicial": sesion.fondo_inicial,
        "cobros_efectivo": total_entradas,
        "cantidad_cobros": entradas.count(),
        "reembolsos_efectivo": total_salidas,
        "efectivo_esperado": sesion.fondo_inicial + total_entradas - total_salidas,
        "efectivo_contado": sesion.efectivo_contado,
        "diferencia": sesion.diferencia,
    }


# ===========================================================================
# PAGOS MANUALES
# ===========================================================================
def _pago_por_clave(clave: str | None) -> Pago | None:
    return Pago.objects.filter(clave_idempotencia=clave).first() if clave else None


def registrar_pago_manual(
    reserva: Reserva,
    *,
    metodo: str,
    usuario,
    monto=None,
    moneda: str = Moneda.CLP,
    monto_moneda_original=None,
    tipo_cambio=None,
    canal: str | None = None,
    sesion_caja: SesionCaja | None = None,
    fecha_pago=None,
    clave_idempotencia: str | None = None,
    permitir_sobrepago: bool = False,
    **medio,
) -> Pago:
    """
    Registra un pago ya cobrado (efectivo, transferencia o tarjeta en terminal físico).

    - En CLP indique `monto`. En moneda extranjera indique `monto_moneda_original` y `tipo_cambio`
      (CLP por 1 unidad); el equivalente en CLP se calcula solo.
    - Efectivo: si no se indica `sesion_caja`, se usa la caja abierta del usuario en esa moneda.
    - `clave_idempotencia`: repetir la llamada con la misma clave devuelve el pago ya creado.
    - Por defecto no admite pagar más que el saldo pendiente.
    - `**medio`: tipo_tarjeta, marca_tarjeta, ultimos_4, codigo_autorizacion, cuotas,
      num_voucher_pos, banco, num_operacion.
    """
    desconocidos = set(medio) - CAMPOS_MEDIO_PAGO
    if desconocidos:
        raise TypeError(f"Campos no permitidos: {sorted(desconocidos)}")

    existente = _pago_por_clave(clave_idempotencia)
    if existente:
        if existente.reserva_id != reserva.pk:
            raise ValidationError("La clave de idempotencia ya fue usada en otra reserva.")
        return existente

    if moneda == Moneda.CLP:
        if monto is None:
            raise ValidationError({"monto_total": "Indique el monto."})
        monto_clp = _clp(monto)
        monto_moneda_original = tipo_cambio = None
    else:
        if not monto_moneda_original or not tipo_cambio:
            raise ValidationError("En moneda extranjera indique el monto original y el tipo de cambio.")
        monto_moneda_original = Decimal(monto_moneda_original)
        tipo_cambio = Decimal(tipo_cambio)
        monto_clp = _clp(monto_moneda_original * tipo_cambio)

    try:
        with transaction.atomic():
            # Serializa los pagos de una misma reserva: el saldo no puede cambiar mientras se valida.
            reserva = Reserva.objects.select_for_update().get(pk=reserva.pk)
            saldo = saldo_reserva(reserva)["saldo"]
            if not permitir_sobrepago and monto_clp > saldo:
                raise ValidationError(
                    {"monto_total": f"El monto (${monto_clp}) excede el saldo pendiente (${max(saldo, Decimal(0))})."}
                )
            if metodo == MetodoPago.EFECTIVO and sesion_caja is None:
                sesion_caja = caja_abierta_de(usuario, moneda)
            pago = Pago(
                reserva=reserva, monto_total=monto_clp, metodo_pago=metodo,
                estado_pago=EstadoPago.PAGADO, moneda=moneda,
                monto_moneda_original=monto_moneda_original, tipo_cambio=tipo_cambio,
                canal_cobro=canal or (CanalCobro.TERMINAL if metodo == MetodoPago.TARJETA else CanalCobro.RECEPCION),
                proveedor=ProveedorPago.MANUAL, sesion_caja=sesion_caja,
                usuario_registra=usuario, clave_idempotencia=clave_idempotencia, **medio,
            )
            if fecha_pago:
                pago.fecha_pago = fecha_pago
            pago.save()
    except (IntegrityError, ValidationError):
        # Dos solicitudes simultáneas con la misma clave: gana la primera.
        existente = _pago_por_clave(clave_idempotencia)
        if existente:
            return existente
        raise
    auditar(usuario, "REGISTRAR_PAGO", pago)
    return pago


def anular_pago(pago: Pago, usuario, motivo: str = "") -> Pago:
    """
    Anula un pago. No procede si el dinero ya se movió por otra vía:
    reembolsos, documento tributario emitido, caja cerrada o cobro online ya pagado.
    """
    with transaction.atomic():
        pago = Pago.objects.select_for_update().get(pk=pago.pk)
        if pago.estado_pago == EstadoPago.ANULADO:
            return pago  # idempotente
        if pago.estado_pago == EstadoPago.FALLIDO:
            raise ValidationError("Un pago fallido no se anula: nunca se cobró.")
        if pago.reembolsos.exclude(estado=EstadoReembolso.FALLIDO).exists():
            raise ValidationError("El pago tiene reembolsos registrados; no se puede anular.")
        if pago.documentos_tributarios.exclude(
            estado__in=(EstadoDocTributario.BORRADOR, EstadoDocTributario.RECHAZADO, EstadoDocTributario.ANULADO)
        ).exists():
            raise ValidationError("El pago tiene un documento tributario emitido: emita una nota de crédito.")
        if pago.estado_pago == EstadoPago.PAGADO:
            if pago.proveedor != ProveedorPago.MANUAL:
                raise ValidationError("Un cobro online pagado se devuelve con un reembolso, no se anula.")
            if pago.sesion_caja_id and pago.sesion_caja.estado == EstadoSesionCaja.CERRADA:
                raise ValidationError("El pago pertenece a una caja ya cerrada: registre un reembolso.")
        pago.anular()
    auditar(usuario, f"ANULAR_PAGO: {motivo}" if motivo else "ANULAR_PAGO", pago)
    return pago


# ===========================================================================
# REEMBOLSOS
# ===========================================================================
def _monto_moneda_proporcional(pago: Pago, monto: Decimal) -> Decimal:
    if monto == pago.monto_total:
        return pago.monto_moneda_original
    return (monto * pago.monto_moneda_original / pago.monto_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def solicitar_reembolso(
    pago: Pago, monto, motivo: str, usuario, *, monto_moneda_original=None, sesion_caja: SesionCaja | None = None
) -> Reembolso:
    """
    Reembolso total o parcial de un pago PAGADO.
    - Pago manual (efectivo, transferencia, POS): se completa de inmediato (el personal devuelve el dinero).
    - Cobro online: se pide a la pasarela; si ésta no responde queda PENDIENTE (ver `reintentar_reembolso`).
    """
    if not (motivo or "").strip():
        raise ValidationError({"motivo": "Indique el motivo del reembolso."})
    monto = _clp(monto)
    with transaction.atomic():
        pago = Pago.objects.select_for_update().get(pk=pago.pk)
        if pago.moneda != Moneda.CLP and monto_moneda_original is None:
            monto_moneda_original = _monto_moneda_proporcional(pago, monto)
        if sesion_caja is None and pago.metodo_pago == MetodoPago.EFECTIVO:
            sesion_caja = caja_abierta_de(usuario, pago.moneda)
        reembolso = Reembolso(
            pago=pago, monto=monto, monto_moneda_original=monto_moneda_original,
            motivo=motivo.strip(), sesion_caja=sesion_caja, usuario=usuario,
        )
        reembolso.save()
    auditar(usuario, "SOLICITAR_REEMBOLSO", reembolso)
    if pago.proveedor == ProveedorPago.MANUAL:
        return completar_reembolso(reembolso, usuario)
    return _ejecutar_reembolso_en_pasarela(reembolso, usuario)


def completar_reembolso(reembolso: Reembolso, usuario, referencia: str = "") -> Reembolso:
    """Confirma un reembolso pendiente (queda registrado como movimiento; no modifica el pago)."""
    # El Pago original sigue PAGADO: el reembolso es un movimiento aparte (lo descuenta saldo_reserva).
    reembolso.completar(referencia)
    auditar(usuario, "COMPLETAR_REEMBOLSO", reembolso)
    return reembolso


def _ejecutar_reembolso_en_pasarela(reembolso: Reembolso, usuario) -> Reembolso:
    pago = reembolso.pago
    pasarela = obtener_pasarela()
    if pasarela.proveedor != pago.proveedor:
        raise ValidationError("El pago se cobró con otra pasarela; no se puede reembolsar desde la actual.")
    try:
        res = pasarela.reembolsar(pago.referencia_pasarela, int(reembolso.monto))
    except PasarelaError as exc:
        _registrar_transaccion(pago, pasarela.proveedor, OperacionPasarela.REEMBOLSO, token=pago.referencia_pasarela,
                               solicitud=f"monto={reembolso.monto}", exitosa=False, codigo_respuesta=exc.codigo,
                               error=str(exc))
        raise ValidationError(
            f"No se pudo contactar a la pasarela: {exc}. El reembolso quedó pendiente; reintente más tarde."
        ) from exc
    _registrar_transaccion(pago, pasarela.proveedor, OperacionPasarela.REEMBOLSO, token=pago.referencia_pasarela,
                           solicitud=f"monto={reembolso.monto}", respuesta=res.resumen, exitosa=res.exitoso,
                           codigo_respuesta=res.codigo_respuesta)
    if res.exitoso:
        return completar_reembolso(reembolso, usuario, res.referencia)
    reembolso.fallar()
    auditar(usuario, "REEMBOLSO_RECHAZADO", reembolso)
    raise ValidationError("La pasarela rechazó el reembolso.")


def reintentar_reembolso(reembolso: Reembolso, usuario) -> Reembolso:
    """Reintenta un reembolso online que quedó PENDIENTE por una falla de comunicación."""
    if reembolso.estado != EstadoReembolso.PENDIENTE:
        raise ValidationError("Solo se reintentan reembolsos pendientes.")
    if reembolso.pago.proveedor == ProveedorPago.MANUAL:
        return completar_reembolso(reembolso, usuario)
    return _ejecutar_reembolso_en_pasarela(reembolso, usuario)


# ===========================================================================
# COBRO ONLINE (Webpay Plus)
# ===========================================================================
@dataclass(frozen=True)
class CobroIniciado:
    pago: Pago
    url: str     # a donde se redirige al cliente
    token: str


def _url_de_cobro(pago: Pago) -> str:
    """URL de pago guardada en la bitácora (permite repetir una solicitud idempotente)."""
    trx = pago.transacciones.filter(operacion=OperacionPasarela.CREAR, exitosa=True).first()
    for linea in (trx.respuesta_resumen.splitlines() if trx else []):
        if linea.startswith("url="):
            return linea.removeprefix("url=")
    return ""


def _marcar_fallido(pago: Pago) -> None:
    pago.estado_pago = EstadoPago.FALLIDO
    pago.save()


def iniciar_cobro_online(
    reserva: Reserva, monto, usuario, url_retorno: str, *, clave_idempotencia: str | None = None
) -> CobroIniciado:
    """
    Crea un pago PENDIENTE y la transacción en la pasarela. Devuelve la URL a la que se debe
    redirigir al cliente. El resultado se confirma en `procesar_retorno_cobro_online`.
    Solo CLP (Webpay Plus opera en pesos).
    """
    monto = _clp(monto)
    if monto <= 0:
        raise ValidationError({"monto_total": "El monto debe ser mayor a cero."})
    if reserva.estado_reserva == EstadoReserva.CANCELADA:
        raise ValidationError({"reserva": "No se pueden registrar cobros sobre una reserva cancelada."})
    pasarela = obtener_pasarela()

    existente = _pago_por_clave(clave_idempotencia)
    if existente:
        if existente.reserva_id != reserva.pk or existente.monto_total != monto:
            raise ValidationError("La clave de idempotencia ya fue usada con otros datos.")
        if existente.estado_pago == EstadoPago.PENDIENTE and existente.referencia_pasarela:
            return CobroIniciado(existente, _url_de_cobro(existente), existente.referencia_pasarela)
        raise ValidationError(f"Ese cobro ya fue procesado (estado: {existente.get_estado_pago_display()}).")

    with transaction.atomic():
        reserva = Reserva.objects.select_for_update().get(pk=reserva.pk)
        saldo = saldo_reserva(reserva)["saldo"]
        if monto > saldo:
            raise ValidationError(
                {"monto_total": f"El monto (${monto}) excede el saldo pendiente (${max(saldo, Decimal(0))})."}
            )
        pago = Pago(
            reserva=reserva, monto_total=monto, metodo_pago=MetodoPago.TARJETA, estado_pago=EstadoPago.PENDIENTE,
            canal_cobro=CanalCobro.ONLINE, proveedor=pasarela.proveedor, usuario_registra=usuario,
            clave_idempotencia=clave_idempotencia or uuid.uuid4().hex,
        )
        pago.save()

    # Webpay: buy_order máx. 26 caracteres. La llamada HTTP va FUERA de la transacción de BD.
    orden = f"HT{pago.pk}{secrets.token_hex(3)}"
    try:
        res = pasarela.crear(orden, f"S{pago.pk}", int(monto), url_retorno)
    except PasarelaError as exc:
        _registrar_transaccion(pago, pasarela.proveedor, OperacionPasarela.CREAR, orden_compra=orden,
                               solicitud=f"monto={monto}", exitosa=False, codigo_respuesta=exc.codigo, error=str(exc))
        _marcar_fallido(pago)
        raise ValidationError(f"No se pudo iniciar el cobro con la pasarela: {exc}") from exc

    pago.referencia_pasarela = res.token
    pago.save()
    _registrar_transaccion(pago, pasarela.proveedor, OperacionPasarela.CREAR, token=res.token, orden_compra=orden,
                           solicitud=f"monto={monto}", respuesta=f"{res.resumen}\nurl={res.url}", exitosa=True)
    auditar(usuario, "INICIAR_COBRO_ONLINE", pago)
    return CobroIniciado(pago, res.url, res.token)


def procesar_retorno_cobro_online(params: dict, usuario=None) -> Pago:
    """
    Procesa el retorno del cliente desde la pasarela (parámetros GET/POST de `url_retorno`):
    confirma el cobro si el cliente pagó, o lo marca FALLIDO si abandonó o venció el tiempo.
    Es idempotente: recargar la página de retorno no cobra ni falla dos veces.
    """
    pasarela = obtener_pasarela()
    try:
        retorno = pasarela.interpretar_retorno(params)
    except PasarelaError as exc:
        raise ValidationError(str(exc)) from exc

    if retorno.tipo == TipoRetorno.CONFIRMAR:
        return _confirmar_cobro(pasarela, retorno.token, usuario)

    # Abandono o timeout: el cobro no se concretó.
    pago = Pago.objects.filter(proveedor=pasarela.proveedor, referencia_pasarela=retorno.token).first() if retorno.token else None
    if pago is None and retorno.orden_compra:
        trx = TransaccionPasarela.objects.filter(
            proveedor=pasarela.proveedor, orden_compra=retorno.orden_compra, pago__isnull=False
        ).select_related("pago").first()
        pago = trx.pago if trx else None
    if pago is None:
        raise ValidationError("No se encontró el cobro asociado a este retorno.")
    with transaction.atomic():
        pago = Pago.objects.select_for_update().get(pk=pago.pk)
        if pago.estado_pago == EstadoPago.PENDIENTE:
            _registrar_transaccion(pago, pasarela.proveedor, OperacionPasarela.CONFIRMAR, token=retorno.token,
                                   orden_compra=retorno.orden_compra, exitosa=False,
                                   codigo_respuesta=str(retorno.tipo), error=f"El cliente no completó el pago ({retorno.tipo}).")
            _marcar_fallido(pago)
    auditar(_responsable(usuario, pago), f"COBRO_ONLINE_{retorno.tipo}", pago)
    return pago


def _confirmar_cobro(pasarela, token: str, usuario) -> Pago:
    error: str | None = None
    with transaction.atomic():
        pago = Pago.objects.select_for_update().filter(
            proveedor=pasarela.proveedor, referencia_pasarela=token
        ).first()
        if pago is None:
            raise ValidationError("No se encontró el cobro asociado a este retorno.")
        if pago.estado_pago != EstadoPago.PENDIENTE:
            return pago  # ya procesado (recarga de la página de retorno)
        try:
            # Se mantiene el bloqueo de la fila durante el commit: evita confirmar dos veces.
            res = pasarela.confirmar(token)
        except PasarelaError as exc:
            _registrar_transaccion(pago, pasarela.proveedor, OperacionPasarela.CONFIRMAR, token=token,
                                   exitosa=False, codigo_respuesta=exc.codigo, error=str(exc))
            res, error = None, (f"No se pudo confirmar el cobro con la pasarela: {exc}. "
                                "El cobro sigue pendiente; consulte su estado antes de reintentar.")
        if res is not None:
            _registrar_transaccion(pago, pasarela.proveedor, OperacionPasarela.CONFIRMAR, token=token,
                                   orden_compra=res.orden_compra, respuesta=res.resumen, exitosa=res.aprobado,
                                   codigo_respuesta=res.codigo_respuesta)
            if res.aprobado and res.monto is not None and Decimal(res.monto) != pago.monto_total:
                # El monto autorizado no coincide con lo esperado: se devuelve el dinero.
                try:
                    pasarela.reembolsar(token, res.monto)
                except PasarelaError:
                    logger.critical("Cobro %s aprobado por $%s distinto al esperado y NO se pudo revertir", pago.pk, res.monto)
                _marcar_fallido(pago)
                error = "El monto autorizado por la pasarela no coincide con el cobro; se revirtió la operación."
            elif res.aprobado:
                pago.estado_pago = EstadoPago.PAGADO
                pago.fecha_pago = timezone.now()
                pago.codigo_autorizacion = res.codigo_autorizacion
                pago.ultimos_4 = res.ultimos_4
                pago.cuotas = res.cuotas
                pago.tipo_tarjeta = res.tipo_tarjeta if res.tipo_tarjeta in TipoTarjeta.values else ""
                pago.save()
            else:
                _marcar_fallido(pago)
    if error:
        auditar(_responsable(usuario, pago), "COBRO_ONLINE_ERROR", pago)
        raise ValidationError(error)
    auditar(_responsable(usuario, pago), "COBRO_ONLINE_PAGADO" if pago.estado_pago == EstadoPago.PAGADO else "COBRO_ONLINE_RECHAZADO", pago)
    return pago


def expirar_cobros_pendientes(minutos: int = MINUTOS_EXPIRACION_COBRO) -> int:
    """
    Marca FALLIDOS los cobros online que llevan demasiado tiempo PENDIENTES (el cliente cerró el
    navegador). Es seguro: según la documentación de Transbank una autorización no confirmada a
    tiempo se revierte sola (verifique el plazo vigente). Pensado para ejecutarse periódicamente.
    """
    limite = timezone.now() - timedelta(minutes=minutos)
    pendientes = Pago.objects.filter(
        canal_cobro=CanalCobro.ONLINE, estado_pago=EstadoPago.PENDIENTE, fecha_pago__lt=limite
    ).values_list("pk", flat=True)
    cantidad = 0
    for pk in list(pendientes):
        with transaction.atomic():
            pago = Pago.objects.select_for_update().get(pk=pk)
            if pago.estado_pago != EstadoPago.PENDIENTE:
                continue
            _registrar_transaccion(pago, pago.proveedor, OperacionPasarela.ESTADO, token=pago.referencia_pasarela,
                                   exitosa=False, error=f"Cobro expirado tras {minutos} minutos sin confirmación.")
            _marcar_fallido(pago)
            cantidad += 1
    return cantidad


# ===========================================================================
# ESTADO DE CUENTA
# ===========================================================================
def estado_cuenta(reserva: Reserva) -> dict:
    """Saldo, pagos y reembolsos de la reserva (insumo del panel de cuenta)."""
    pagos = list(reserva.pagos.select_related("sesion_caja", "usuario_registra").prefetch_related("reembolsos").order_by("fecha_pago"))
    reembolsos = list(Reembolso.objects.filter(pago__reserva=reserva).select_related("pago", "usuario").order_by("fecha_solicitud"))
    return {"saldo": saldo_reserva(reserva), "pagos": pagos, "reembolsos": reembolsos}
