"""
Adaptadores de pasarelas de pago. Esta capa SOLO habla con el proveedor: no toca la base de datos
(eso lo hace `services_cobros`). Así se puede cambiar de pasarela sin modificar el negocio.

- PasarelaSimulada: mock para desarrollo y pruebas (mismo patrón que la conexión mock a Booking.com).
- WebpayPlusPasarela: Transbank Webpay Plus REST, con el SDK oficial `transbank-sdk`.

Configuración (settings):
    PASARELA_ONLINE = "SIMULADA" | "WEBPAY_PLUS"       (por defecto SIMULADA)
    PASARELA_MOCK_FORZAR_RECHAZO = False               (la simulada rechaza los pagos)
    TBK_AMBIENTE = "integracion" | "produccion"        (por defecto integración)
    TBK_COMMERCE_CODE, TBK_API_KEY                     (obligatorios en producción)

Webpay Plus REST NO envía webhooks: el resultado se confirma cuando el cliente vuelve a
`return_url` (ver `interpretar_retorno`).
"""
from __future__ import annotations

import logging
import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .models import ProveedorPago, TipoTarjeta

logger = logging.getLogger(__name__)


class PasarelaError(Exception):
    """Fallo al comunicarse con la pasarela (red, credenciales, parámetros rechazados)."""

    def __init__(self, mensaje: str, codigo: str = ""):
        super().__init__(mensaje)
        self.codigo = codigo


# ---------------------------------------------------------------------------
# Resultados normalizados (iguales para cualquier proveedor)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ResultadoCreacion:
    token: str
    url: str
    resumen: str = ""  # texto saneado para la bitácora


@dataclass(frozen=True)
class ResultadoConfirmacion:
    aprobado: bool
    monto: int | None = None
    orden_compra: str = ""
    codigo_respuesta: str = ""
    codigo_autorizacion: str = ""
    ultimos_4: str = ""
    tipo_tarjeta: str = ""          # TipoTarjeta o "" si no se puede inferir (p. ej. prepago)
    cuotas: int = 1
    resumen: str = ""


@dataclass(frozen=True)
class ResultadoReembolso:
    exitoso: bool
    tipo: str = ""                  # REVERSED / NULLIFIED
    codigo_respuesta: str = ""
    referencia: str = ""
    resumen: str = ""


class TipoRetorno(StrEnum):
    CONFIRMAR = "CONFIRMAR"   # el cliente pagó (o intentó) y hay que confirmar con la pasarela
    ABANDONO = "ABANDONO"     # el cliente pulsó "anular" en el formulario de pago
    TIMEOUT = "TIMEOUT"       # el cliente no completó el pago a tiempo


@dataclass(frozen=True)
class Retorno:
    tipo: TipoRetorno
    token: str = ""
    orden_compra: str = ""


def _resumen(datos: dict, permitidos: tuple[str, ...]) -> str:
    """Texto 'clave=valor' SOLO con campos de una lista blanca (nunca datos de tarjeta)."""
    return "\n".join(f"{k}={datos[k]}" for k in permitidos if datos.get(k) not in (None, ""))[:2000]


# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------
class Pasarela(ABC):
    proveedor: str

    @abstractmethod
    def crear(self, orden_compra: str, sesion: str, monto: int, url_retorno: str) -> ResultadoCreacion: ...

    @abstractmethod
    def confirmar(self, token: str) -> ResultadoConfirmacion: ...

    @abstractmethod
    def reembolsar(self, token: str, monto: int) -> ResultadoReembolso: ...

    @staticmethod
    def interpretar_retorno(params: dict) -> Retorno:
        """
        Casos del retorno de Webpay Plus (params = GET/POST de return_url):
          - flujo normal:        llega `token_ws`.
          - cliente anula:       llegan `TBK_TOKEN`, `TBK_ORDEN_COMPRA`, `TBK_ID_SESION`.
          - timeout:             llegan solo `TBK_ORDEN_COMPRA` y `TBK_ID_SESION`.
          - error en formulario: llegan `token_ws` y `TBK_TOKEN` a la vez (se trata como abandono).
        """
        token_ws = params.get("token_ws", "")
        tbk_token = params.get("TBK_TOKEN", "")
        orden = params.get("TBK_ORDEN_COMPRA", "")
        if tbk_token:
            return Retorno(TipoRetorno.ABANDONO, token=tbk_token, orden_compra=orden)
        if token_ws:
            return Retorno(TipoRetorno.CONFIRMAR, token=token_ws)
        if orden:
            return Retorno(TipoRetorno.TIMEOUT, orden_compra=orden)
        raise PasarelaError("El retorno de la pasarela no trae ningún identificador reconocible.")


# ---------------------------------------------------------------------------
# Simulada (desarrollo y pruebas)
# ---------------------------------------------------------------------------
class PasarelaSimulada(Pasarela):
    proveedor = ProveedorPago.WEBPAY_PLUS
    URL = "https://pasarela-simulada.local/pagar"
    # Estado por proceso, como la bandeja del mock de Booking.com.
    _transacciones: dict[str, dict] = {}

    def crear(self, orden_compra, sesion, monto, url_retorno):
        token = "SIM" + secrets.token_hex(20)
        self._transacciones[token] = {"orden": orden_compra, "monto": int(monto), "reembolsado": 0}
        return ResultadoCreacion(token=token, url=self.URL, resumen=f"orden={orden_compra}\nmonto={monto}")

    def confirmar(self, token):
        trx = self._transacciones.get(token)
        if trx is None:
            raise PasarelaError("Token desconocido (simulado).", codigo="404")
        if getattr(settings, "PASARELA_MOCK_FORZAR_RECHAZO", False):
            return ResultadoConfirmacion(False, trx["monto"], trx["orden"], codigo_respuesta="-1",
                                         resumen="estado=FAILED")
        return ResultadoConfirmacion(
            True, trx["monto"], trx["orden"], codigo_respuesta="0", codigo_autorizacion="123456",
            ultimos_4="6623", tipo_tarjeta=TipoTarjeta.CREDITO, cuotas=1,
            resumen=f"estado=AUTHORIZED\nautorizacion=123456\nmonto={trx['monto']}",
        )

    def reembolsar(self, token, monto):
        trx = self._transacciones.get(token)
        if trx is None:
            raise PasarelaError("Token desconocido (simulado).", codigo="404")
        if trx["reembolsado"] + int(monto) > trx["monto"]:
            return ResultadoReembolso(False, codigo_respuesta="-1", resumen="excede el monto cobrado")
        trx["reembolsado"] += int(monto)
        return ResultadoReembolso(True, tipo="NULLIFIED", codigo_respuesta="0",
                                  referencia="SIMREF" + secrets.token_hex(4), resumen=f"monto={monto}")


# ---------------------------------------------------------------------------
# Webpay Plus REST (SDK oficial transbank-sdk >= 6)
# ---------------------------------------------------------------------------
class WebpayPlusPasarela(Pasarela):
    proveedor = ProveedorPago.WEBPAY_PLUS

    # payment_type_code de Webpay. VERIFICAR contra la documentación vigente de Transbank:
    # VD = Redcompra (débito); VN, VC, SI, S2, NC = crédito; VP = prepago (no se clasifica).
    _DEBITO = {"VD"}
    _CREDITO = {"VN", "VC", "SI", "S2", "NC"}

    def __init__(self):
        self._tx = None

    def _transaccion(self):
        if self._tx is None:
            try:
                from transbank.webpay.webpay_plus.transaction import Transaction
            except ImportError as exc:  # pragma: no cover
                raise ImproperlyConfigured("Instale 'transbank-sdk' para usar Webpay Plus.") from exc
            ambiente = getattr(settings, "TBK_AMBIENTE", "integracion")
            codigo = getattr(settings, "TBK_COMMERCE_CODE", "")
            clave = getattr(settings, "TBK_API_KEY", "")
            if ambiente == "produccion":
                if not (codigo and clave):
                    raise ImproperlyConfigured("Producción requiere TBK_COMMERCE_CODE y TBK_API_KEY.")
                self._tx = Transaction.build_for_production(codigo, clave)
            else:
                from transbank.common.integration_api_keys import IntegrationApiKeys
                from transbank.common.integration_commerce_codes import IntegrationCommerceCodes

                self._tx = Transaction.build_for_integration(
                    codigo or IntegrationCommerceCodes.WEBPAY_PLUS, clave or IntegrationApiKeys.WEBPAY
                )
        return self._tx

    @staticmethod
    def _error(exc) -> PasarelaError:
        return PasarelaError(getattr(exc, "message", str(exc)), codigo=str(getattr(exc, "code", "")))

    def crear(self, orden_compra, sesion, monto, url_retorno):
        from transbank.error.transbank_error import TransbankError

        try:
            r = self._transaccion().create(orden_compra, sesion, int(monto), url_retorno)
        except TransbankError as exc:
            raise self._error(exc) from exc
        except Exception as exc:
            raise PasarelaError(f"Fallo de comunicación con Webpay: {exc}") from exc
        return ResultadoCreacion(token=r["token"], url=r["url"], resumen=f"orden={orden_compra}\nmonto={monto}")

    def confirmar(self, token):
        from transbank.error.transbank_error import TransbankError

        try:
            r = self._transaccion().commit(token)
        except TransbankError as exc:
            raise self._error(exc) from exc
        except Exception as exc:
            raise PasarelaError(f"Fallo de comunicación con Webpay: {exc}") from exc
        tipo_pago = r.get("payment_type_code", "")
        tarjeta = ""
        if tipo_pago in self._DEBITO:
            tarjeta = TipoTarjeta.DEBITO
        elif tipo_pago in self._CREDITO:
            tarjeta = TipoTarjeta.CREDITO
        aprobado = r.get("response_code") == 0 and r.get("status") == "AUTHORIZED"
        return ResultadoConfirmacion(
            aprobado=aprobado,
            monto=int(r["amount"]) if r.get("amount") is not None else None,
            orden_compra=r.get("buy_order", ""),
            codigo_respuesta=str(r.get("response_code", "")),
            codigo_autorizacion=r.get("authorization_code") or "",
            ultimos_4=(r.get("card_detail") or {}).get("card_number", "")[-4:],
            tipo_tarjeta=tarjeta,
            cuotas=int(r.get("installments_number") or 1),
            # Lista blanca: jamás se registra card_detail completo.
            resumen=_resumen(r, ("status", "response_code", "buy_order", "amount", "authorization_code",
                                 "payment_type_code", "installments_number", "transaction_date")),
        )

    def reembolsar(self, token, monto):
        from transbank.error.transbank_error import TransbankError

        try:
            r = self._transaccion().refund(token, int(monto))
        except TransbankError as exc:
            raise self._error(exc) from exc
        except Exception as exc:
            raise PasarelaError(f"Fallo de comunicación con Webpay: {exc}") from exc
        tipo = r.get("type", "")
        # REVERSED no trae response_code; NULLIFIED trae response_code == 0 cuando resulta bien.
        exitoso = tipo == "REVERSED" or (tipo == "NULLIFIED" and r.get("response_code") == 0)
        return ResultadoReembolso(
            exitoso=exitoso, tipo=tipo, codigo_respuesta=str(r.get("response_code", "")),
            referencia=r.get("authorization_code") or "",
            resumen=_resumen(r, ("type", "authorization_code", "authorization_date", "nullified_amount",
                                 "balance", "response_code")),
        )


# ---------------------------------------------------------------------------
# Fábrica
# ---------------------------------------------------------------------------
_PASARELAS = {"SIMULADA": PasarelaSimulada, "WEBPAY_PLUS": WebpayPlusPasarela}


def obtener_pasarela(nombre: str | None = None) -> Pasarela:
    nombre = nombre or getattr(settings, "PASARELA_ONLINE", "SIMULADA")
    try:
        return _PASARELAS[nombre]()
    except KeyError as exc:
        raise ImproperlyConfigured(f"PASARELA_ONLINE inválida: {nombre!r} (use {sorted(_PASARELAS)}).") from exc
