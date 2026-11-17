"""
Utilidades de seguridad para datos personales (Leyes N° 19.628 y N° 21.719).

- Cifrado simétrico AES-256-GCM (autenticado) para el número de documento,
  los escaneos de identidad y las firmas (RNF-SEG-03).
- "Blind index" (HMAC-SHA256) para buscar/evitar duplicados sin descifrar.
- Normalización y validación de RUT (módulo 11), Pasaporte y DNI.
- Validación de archivos cargados por su contenido y tamaño (RNF-SEG-08).

Nota: Fernet usa AES-128; por eso se emplea AES-256-GCM directamente.
"""
import base64
import hashlib
import hmac
import io
import os
import re
from itertools import cycle

from PIL import Image

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError

_CONTEXTO_CIFRADO = b"huesped.documento"  # datos asociados autenticados (AAD)


def _clave() -> bytes:
    try:
        clave = base64.urlsafe_b64decode(settings.FIELD_ENCRYPTION_KEY.encode())
    except Exception as exc:  # base64 inválido
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY no es base64 válido.") from exc
    if len(clave) != 32:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY debe decodificar a 32 bytes (AES-256).")
    return clave


def cifrar(texto: str) -> str:
    """Devuelve base64(nonce || ciphertext || tag), listo para un CharField."""
    nonce = os.urandom(12)
    cifrado = AESGCM(_clave()).encrypt(nonce, texto.encode(), _CONTEXTO_CIFRADO)
    return base64.urlsafe_b64encode(nonce + cifrado).decode()


def descifrar(token: str) -> str:
    datos = base64.urlsafe_b64decode(token.encode())
    nonce, cifrado = datos[:12], datos[12:]
    return AESGCM(_clave()).decrypt(nonce, cifrado, _CONTEXTO_CIFRADO).decode()


def cifrar_bytes(datos: bytes, contexto: bytes) -> bytes:
    """Cifra un binario. Devuelve nonce (12 bytes) || ciphertext || tag."""
    nonce = os.urandom(12)
    return nonce + AESGCM(_clave()).encrypt(nonce, datos, contexto)


def descifrar_bytes(blob: bytes, contexto: bytes) -> bytes:
    blob = bytes(blob)  # PostgreSQL entrega memoryview
    return AESGCM(_clave()).decrypt(blob[:12], blob[12:], contexto)


# ---------------------------------------------------------------------------
# Archivos cargados (escaneos, firmas y fotos)
# ---------------------------------------------------------------------------
MIME_JPEG, MIME_PNG, MIME_PDF = "image/jpeg", "image/png", "application/pdf"
_FIRMAS_BINARIAS = (
    (b"\xff\xd8\xff", MIME_JPEG),
    (b"\x89PNG\r\n\x1a\n", MIME_PNG),
    (b"%PDF-", MIME_PDF),
)
_FORMATO_PILLOW = {MIME_JPEG: "JPEG", MIME_PNG: "PNG"}


def validar_archivo(contenido: bytes, permitidos: tuple[str, ...]) -> str:
    """
    Valida un archivo por su CONTENIDO (no por su nombre ni por el Content-Type
    que envía el navegador) y devuelve su tipo MIME real.
    """
    if not contenido:
        raise ValidationError("El archivo está vacío.")
    maximo = settings.ARCHIVO_MAX_BYTES
    if len(contenido) > maximo:
        raise ValidationError(f"El archivo supera el máximo de {maximo // (1024 * 1024)} MB.")

    mime = next((m for firma, m in _FIRMAS_BINARIAS if contenido.startswith(firma)), None)
    if mime not in permitidos:
        nombres = ", ".join(m.split("/")[1].upper() for m in permitidos)
        raise ValidationError(f"Formato no permitido. Use: {nombres}.")

    if mime in _FORMATO_PILLOW:
        try:
            with Image.open(io.BytesIO(contenido)) as img:
                formato = img.format
                img.verify()  # detecta imágenes truncadas o corruptas
        except Exception as exc:  # incluye DecompressionBombError
            raise ValidationError("La imagen está dañada o no es válida.") from exc
        if formato != _FORMATO_PILLOW[mime]:
            raise ValidationError("El contenido de la imagen no coincide con su formato.")
    elif b"%%EOF" not in contenido[-2048:]:
        raise ValidationError("El PDF está incompleto o dañado.")
    return mime


def ip_cliente(request) -> str:
    """
    IP real del cliente. Detrás de N proxies de confianza (Render = 1) se toma la
    N-ésima IP desde la derecha de X-Forwarded-For: las de la izquierda las puede
    falsificar el cliente.
    """
    n = settings.NUM_PROXIES
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if n and xff:
        ips = [ip.strip() for ip in xff.split(",") if ip.strip()]
        if len(ips) >= n:
            return ips[-n]
    return request.META.get("REMOTE_ADDR", "")


def firma_hmac(cuerpo: bytes, secreto: str) -> str:
    return hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()


def verificar_firma_hmac(cuerpo: bytes, firma_recibida: str, secreto: str) -> bool:
    """Compara en tiempo constante. Formato esperado de la cabecera: 'sha256=<hex>'."""
    if not secreto or not firma_recibida.startswith("sha256="):
        return False
    return hmac.compare_digest(firma_hmac(cuerpo, secreto), firma_recibida.removeprefix("sha256="))


def hash_documento(tipo: str, numero_normalizado: str) -> str:
    """HMAC-SHA256 determinista (clave derivada) para unicidad y búsqueda."""
    subclave = hashlib.sha256(b"blind-index|" + _clave()).digest()
    return hmac.new(subclave, f"{tipo}:{numero_normalizado}".encode(), hashlib.sha256).hexdigest()


# Formatos aceptados: 12.345.678-5, 12345678-5 y 123456785 (guion opcional, puntos solo como separador de miles).
_RUT_CON_PUNTOS = re.compile(r"\d{1,2}(\.\d{3})+-?[\dK]")
_RUT_SIMPLE = re.compile(r"\d+-?[\dK]")
RUT_MIN, RUT_MAX = 1_000_000, 99_999_999  # rango de cuerpos asignados a personas y empresas


def validar_rut(rut: str) -> str:
    """Valida un RUT chileno (formato y módulo 11) y lo devuelve normalizado: '12345678K'.

    Rechaza cualquier carácter fuera de dígitos, puntos, guion y K final (antes se descartaban en silencio),
    y los cuerpos fuera de [1.000.000, 99.999.999], como '0-0' o '1-9'.
    """
    texto = (rut or "").strip().upper()
    if not (_RUT_CON_PUNTOS.fullmatch(texto) or _RUT_SIMPLE.fullmatch(texto)):
        raise ValidationError("RUT inválido: use el formato 12.345.678-5 o 12345678-5.")
    limpio = re.sub(r"[.\-]", "", texto)
    cuerpo, dv = limpio[:-1], limpio[-1]
    if not RUT_MIN <= int(cuerpo) <= RUT_MAX:
        raise ValidationError("RUT inválido: el número está fuera del rango permitido.")
    suma = sum(int(d) * f for d, f in zip(reversed(cuerpo), cycle(range(2, 8))))
    resto = 11 - (suma % 11)
    esperado = "K" if resto == 10 else "0" if resto == 11 else str(resto)
    if dv != esperado:
        raise ValidationError("RUT inválido: el dígito verificador no coincide.")
    return f"{int(cuerpo)}{dv}"


def normalizar_documento(tipo: str, numero: str) -> str:
    """Normaliza y valida según el tipo de documento (RUT / PASAPORTE / DNI)."""
    if tipo == "RUT":
        return validar_rut(numero)
    limpio = re.sub(r"[\s.\-]", "", numero or "").upper()
    if not re.fullmatch(r"[A-Z0-9]{5,20}", limpio):
        raise ValidationError("Documento inválido: use 5 a 20 caracteres alfanuméricos.")
    return limpio
