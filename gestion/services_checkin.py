"""
Servicios del check-in digital.

- Enlace: se genera con el mecanismo firmado que ya existe (`services.generar_token_portal`) y se envía por
  correo en forma automática (observador de reservas + tarea programada) o manual (recepción).
- Procesamiento: `procesar_checkin_digital` recibe lo que el huésped completó en el formulario paso a paso
  (datos, documento, consentimiento y, si está habilitado, firma) y lo guarda en una sola transacción.

Configuración (settings):
    PORTAL_BASE_URL = "https://hostalterra.cl"   # obligatorio para enviar fuera de una petición web
    CHECKIN_DIAS_ANTICIPACION = 3                # el enlace se envía desde N días antes de la llegada
    CHECKIN_FIRMA_EN_PORTAL = False              # True: el huésped firma en el formulario (si no, firma en recepción)
    NOMBRE_ESTABLECIMIENTO = "Hostal Terra"
    CONTACTO_PRIVACIDAD = "recepcion@hostalterra.cl"
    DEFAULT_FROM_EMAIL y EMAIL_*                 # envío de correo de Django

La autorización por rol se hace en la API; aquí solo reglas de negocio (ValidationError -> HTTP 400).
"""
from __future__ import annotations

import logging
import re
from datetime import date, timedelta

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from . import services
from .models import (
    CheckinDigital,
    DocumentoHuesped,
    EnvioEnlaceCheckin,
    EstadoEnvio,
    EstadoReserva,
    MotivoEnvio,
    Reserva,
    TipoArchivoHuesped,
)

logger = logging.getLogger(__name__)

MAX_INTENTOS_AUTOMATICOS = 3
VERSION_CONSENTIMIENTO = "2026-1"
_PATRON_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


class CheckinYaCompletado(Exception):
    """El huésped ya completó el check-in digital de esta reserva (se informa como HTTP 409)."""


# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
def dias_anticipacion() -> int:
    return int(getattr(settings, "CHECKIN_DIAS_ANTICIPACION", 3))


def firma_en_portal() -> bool:
    return bool(getattr(settings, "CHECKIN_FIRMA_EN_PORTAL", False))


def _establecimiento() -> str:
    return getattr(settings, "NOMBRE_ESTABLECIMIENTO", "Hostal Terra")


nombre_establecimiento = _establecimiento  # nombre público para el portal


def texto_consentimiento() -> dict:
    """
    Texto del consentimiento informado que se muestra en el formulario. TEXTO BASE: debe revisarlo
    la asesoría legal del hostal (Leyes N° 19.628 y N° 21.719) antes de usarse en producción.
    La versión queda registrada en cada check-in digital.
    """
    nombre = _establecimiento()
    contacto = getattr(settings, "CONTACTO_PRIVACIDAD", "recepción del establecimiento")
    dias = int(getattr(settings, "HUESPED_RETENCION_DIAS", 365))
    return {
        "version": VERSION_CONSENTIMIENTO,
        "es": (
            f"{nombre} tratará sus datos personales (nombre, contacto, documento de identidad y, si corresponde, su firma) "
            "para gestionar su reserva y alojamiento y cumplir las obligaciones legales de registro de huéspedes. "
            f"No se usarán para otros fines. Se conservarán hasta {dias} días después de su estadía y luego se eliminarán "
            f"o anonimizarán. Puede solicitar acceso, rectificación, supresión u oposición escribiendo a {contacto}. "
            "Este tratamiento se rige por las Leyes N° 19.628 y N° 21.719."
        ),
        "en": (
            f"{nombre} will process your personal data (name, contact details, identity document and, where applicable, "
            "your signature) to manage your booking and stay and to meet the legal obligations to register guests. "
            f"It will not be used for any other purpose. It will be kept for up to {dias} days after your stay and then "
            f"deleted or anonymised. You may request access, correction, deletion or objection by writing to {contacto}. "
            "This processing is governed by Chilean Laws No. 19,628 and No. 21,719."
        ),
    }


def _base_url(request=None) -> str:
    """
    Dominio de los enlaces. Si está configurado PORTAL_BASE_URL se usa SIEMPRE ese: el host de la petición
    puede ser manipulado (cabecera Host) y el correo al huésped no debe apuntar a otro sitio.
    Sin PORTAL_BASE_URL solo se acepta el de una petición web (útil en desarrollo).
    """
    base = str(getattr(settings, "PORTAL_BASE_URL", "")).rstrip("/")
    if base:
        return base
    if request is not None:
        return request.build_absolute_uri("/").rstrip("/")
    raise ImproperlyConfigured(
        "Defina PORTAL_BASE_URL (por ejemplo https://hostalterra.cl) para generar enlaces fuera de una petición web."
    )


def url_enlace(reserva: Reserva, request=None) -> str:
    return _base_url(request) + reverse("portal", args=[services.generar_token_portal(reserva)])


def enmascarar_email(email: str) -> str:
    usuario, _, dominio = (email or "").partition("@")
    return f"{usuario[:1]}***@{dominio}" if dominio else "***"


# ---------------------------------------------------------------------------
# Correo
# ---------------------------------------------------------------------------
def _componer_correo(reserva: Reserva, url: str) -> tuple[str, str, str]:
    h = reserva.huesped
    nombre = _establecimiento()
    llegada, salida = f"{reserva.fecha_inicio:%d-%m-%Y}", f"{reserva.fecha_fin:%d-%m-%Y}"
    asunto = f"Complete su check-in en línea · Complete your online check-in — {nombre}"
    texto = (
        f"Hola {h.nombres}:\n\n"
        f"Su reserva {reserva.codigo_reserva} en {nombre} es del {llegada} al {salida}.\n"
        "Para agilizar su llegada, complete el check-in en línea (toma unos minutos, desde su teléfono):\n"
        f"{url}\n\n"
        f"El enlace es personal y estará vigente hasta el {salida}. No lo comparta.\n\n"
        "—\n"
        f"Hello {h.nombres},\n\n"
        f"Your booking {reserva.codigo_reserva} at {nombre} is from {llegada} to {salida}.\n"
        "To speed up your arrival, please complete the online check-in (it takes a few minutes, from your phone):\n"
        f"{url}\n\n"
        f"The link is personal and valid until {salida}. Please do not share it.\n"
    )
    html = (
        f"<p>Hola {escape(h.nombres)}:</p>"
        f"<p>Su reserva <strong>{escape(reserva.codigo_reserva)}</strong> en {escape(nombre)} es del {llegada} al {salida}.<br>"
        "Para agilizar su llegada, complete el check-in en línea (toma unos minutos, desde su teléfono).</p>"
        f'<p><a href="{escape(url)}" style="background:#0d6efd;color:#fff;padding:12px 20px;border-radius:6px;'
        'text-decoration:none;display:inline-block">Completar check-in / Complete check-in</a></p>'
        f"<p style='color:#555;font-size:13px'>El enlace es personal y estará vigente hasta el {salida}. No lo comparta.</p>"
        "<hr>"
        f"<p>Hello {escape(h.nombres)},<br>Your booking <strong>{escape(reserva.codigo_reserva)}</strong> at {escape(nombre)} "
        f"is from {llegada} to {salida}. Please complete the online check-in using the button above.</p>"
        f"<p style='color:#555;font-size:13px'>The link is personal and valid until {salida}. Please do not share it.</p>"
    )
    return asunto, texto, html


def _registrar_envio(reserva, motivo, estado, usuario=None, error="") -> EnvioEnlaceCheckin:
    return EnvioEnlaceCheckin.objects.create(
        reserva=reserva, destinatario=enmascarar_email(reserva.huesped.email), motivo=motivo, estado=estado,
        detalle_error=error[:255], usuario=usuario if getattr(usuario, "is_authenticated", False) else None,
    )


# ---------------------------------------------------------------------------
# Reglas de envío
# ---------------------------------------------------------------------------
def razon_no_enviable(reserva: Reserva) -> str | None:
    """Por qué NO se puede enviar el enlace (None = se puede)."""
    if reserva.estado_reserva not in (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA):
        return "La reserva ya no admite check-in digital."
    if timezone.localdate() > reserva.fecha_fin:
        return "La estadía ya terminó."
    huesped = reserva.huesped
    if huesped.anonimizado:
        return "El huésped fue anonimizado."
    if not huesped.email:
        return "El huésped no tiene correo registrado."
    if CheckinDigital.objects.filter(reserva=reserva).exists():
        return "El huésped ya completó el check-in digital."
    return None


def enviar_enlace_checkin(reserva: Reserva, *, motivo: str = MotivoEnvio.MANUAL, usuario=None, request=None) -> EnvioEnlaceCheckin:
    """
    Envía el enlace por correo y deja el resultado en la bitácora (también si falla).
    Lanza ValidationError si no se puede enviar o si el servidor de correo rechaza el mensaje.
    """
    razon = razon_no_enviable(reserva)
    if razon:
        raise ValidationError(razon)
    url = url_enlace(reserva, request)
    asunto, texto, html = _componer_correo(reserva, url)
    error = ""
    try:
        correo = EmailMultiAlternatives(asunto, texto, to=[reserva.huesped.email])
        correo.attach_alternative(html, "text/html")
        correo.send(fail_silently=False)
    except Exception as exc:  # SMTP caído, credenciales, destinatario rechazado…
        error = _PATRON_CORREO.sub("<correo>", str(exc))[:200] or exc.__class__.__name__
        logger.warning("No se pudo enviar el enlace de check-in de %s: %s", reserva.codigo_reserva, error)
    envio = _registrar_envio(reserva, motivo, EstadoEnvio.ERROR if error else EstadoEnvio.ENVIADO, usuario, error)
    if motivo == MotivoEnvio.MANUAL:
        services.auditar(usuario, "ENVIAR_ENLACE_CHECKIN", reserva)
    if error:
        raise ValidationError("No se pudo enviar el correo. Intente de nuevo o entregue el enlace al huésped.")
    return envio


def _pendiente_de_envio_automatico(reserva: Reserva, hoy: date) -> bool:
    if reserva.estado_reserva != EstadoReserva.CONFIRMADA:
        return False
    if not (hoy <= reserva.fecha_inicio <= hoy + timedelta(days=dias_anticipacion())):
        return False
    envios = EnvioEnlaceCheckin.objects.filter(reserva=reserva, motivo=MotivoEnvio.AUTOMATICO)
    if envios.filter(estado=EstadoEnvio.ENVIADO).exists():
        return False
    return envios.filter(estado=EstadoEnvio.ERROR).count() < MAX_INTENTOS_AUTOMATICOS


RESULTADO_ENVIADO, RESULTADO_ERROR, RESULTADO_OMITIDO = "ENVIADO", "ERROR", "OMITIDO"


def enviar_enlace_automatico(reserva: Reserva) -> str:
    """
    Envía el enlace si corresponde ahora: reserva confirmada, llegada dentro de la ventana de anticipación,
    sin envío automático previo exitoso y con menos de 3 fallos. Es idempotente y seguro de llamar muchas veces
    (el observador y la tarea programada pueden coincidir: se bloquea la reserva mientras se decide).
    Devuelve ENVIADO, ERROR (quedó en la bitácora y se reintenta) u OMITIDO (no correspondía enviar).
    """
    with transaction.atomic():
        bloqueada = Reserva.objects.select_for_update().select_related("huesped").get(pk=reserva.pk)
        if not _pendiente_de_envio_automatico(bloqueada, timezone.localdate()) or razon_no_enviable(bloqueada):
            return RESULTADO_OMITIDO
        try:
            enviar_enlace_checkin(bloqueada, motivo=MotivoEnvio.AUTOMATICO)
        except ValidationError:
            return RESULTADO_ERROR  # el fallo queda en la bitácora; la tarea programada reintenta
    return RESULTADO_ENVIADO


def enviar_enlaces_pendientes(hoy: date | None = None) -> dict:
    """Tarea diaria: envía el enlace a las reservas confirmadas que llegan en los próximos días."""
    hoy = hoy or timezone.localdate()
    candidatas = (
        Reserva.objects.filter(
            estado_reserva=EstadoReserva.CONFIRMADA, fecha_inicio__gte=hoy,
            fecha_inicio__lte=hoy + timedelta(days=dias_anticipacion()),
        )
        .exclude(checkin_digital__isnull=False)
        .exclude(Exists(EnvioEnlaceCheckin.objects.filter(  # subconsulta: ambas condiciones sobre la MISMA fila
            reserva=OuterRef("pk"), motivo=MotivoEnvio.AUTOMATICO, estado=EstadoEnvio.ENVIADO)))
        .annotate(fallos=Count("envios_checkin", filter=Q(envios_checkin__estado=EstadoEnvio.ERROR, envios_checkin__motivo=MotivoEnvio.AUTOMATICO)))
        .filter(fallos__lt=MAX_INTENTOS_AUTOMATICOS)
        .select_related("huesped")
    )
    resumen = {"enviados": 0, "omitidos": 0, "con_error": 0}
    for reserva in candidatas:
        try:
            resultado = enviar_enlace_automatico(reserva)
        except ImproperlyConfigured:
            raise  # falta PORTAL_BASE_URL: no tiene sentido seguir
        except Exception:  # una reserva con problemas no debe detener a las demás
            logger.exception("Falló el envío automático para %s", reserva.codigo_reserva)
            resultado = RESULTADO_ERROR
        clave = {RESULTADO_ENVIADO: "enviados", RESULTADO_ERROR: "con_error", RESULTADO_OMITIDO: "omitidos"}[resultado]
        resumen[clave] += 1
    return resumen


# ---------------------------------------------------------------------------
# Procesamiento del formulario
# ---------------------------------------------------------------------------
def procesar_checkin_digital(reserva: Reserva, datos: dict) -> CheckinDigital:
    """
    Guarda todo lo que el huésped completó en una sola transacción (si algo falla, no queda nada):
    datos personales, documento (número y escaneo), consentimiento y, si está habilitada, la firma.
    Se puede completar una sola vez por reserva; correcciones posteriores las hace recepción.
    """
    firma = datos.get("firma") if firma_en_portal() else None
    if firma_en_portal() and not firma:
        raise ValidationError({"firma": "Dibuje su firma para continuar."})
    with transaction.atomic():
        reserva = Reserva.objects.select_for_update().select_related("huesped").get(pk=reserva.pk)
        if CheckinDigital.objects.filter(reserva=reserva).exists():
            raise CheckinYaCompletado("Ya completó su check-in en línea. Si necesita corregir algo, avise a recepción.")
        huesped = services.aplicar_preregistro(reserva, datos)  # valida estado, consentimiento, documento y duplicados
        if firma:
            DocumentoHuesped.crear(huesped, firma, TipoArchivoHuesped.FIRMA, reserva=reserva)
        registro = CheckinDigital.objects.create(
            reserva=reserva, hora_llegada_estimada=datos.get("hora_llegada_estimada"),
            firma_incluida=bool(firma), version_consentimiento=VERSION_CONSENTIMIENTO,
        )
    return registro


# ---------------------------------------------------------------------------
# Estado para el portal y para el personal
# ---------------------------------------------------------------------------
def estado_para_personal(reserva: Reserva) -> dict:
    """Todo lo que recepción necesita ver del check-in digital de una reserva."""
    registro = CheckinDigital.objects.filter(reserva=reserva).first()
    envios = EnvioEnlaceCheckin.objects.filter(reserva=reserva).select_related("usuario")[:10]
    razon = razon_no_enviable(reserva)
    activa = reserva.estado_reserva in (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA)
    return {
        "completado": registro is not None,
        "completado_en": registro.completado_en if registro else None,
        "hora_llegada_estimada": registro.hora_llegada_estimada if registro else None,
        "firma_incluida": registro.firma_incluida if registro else False,
        "requisitos_pendientes": reserva.huesped.requisitos_checkin(reserva) if activa else [],
        "pide_firma": firma_en_portal(),
        "destinatario": enmascarar_email(reserva.huesped.email) if reserva.huesped.email else None,
        "puede_enviar": razon is None,
        "razon_no_enviable": razon,
        "dias_anticipacion": dias_anticipacion(),
        "envios": [
            {
                "fecha_hora": e.fecha_hora, "motivo": e.motivo, "estado": e.estado, "destinatario": e.destinatario,
                "usuario": e.usuario.username if e.usuario else None, "detalle_error": e.detalle_error,
            }
            for e in envios
        ],
    }
