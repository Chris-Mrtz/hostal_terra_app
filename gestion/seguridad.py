"""
Utilidades de seguridad para datos personales (Leyes N° 19.628 y N° 21.719).

- Cifrado simétrico AES-256-GCM (autenticado) para el número de documento.
- "Blind index" (HMAC-SHA256) para buscar/evitar duplicados sin descifrar.
- Normalización y validación de RUT (módulo 11), Pasaporte y DNI.

Nota: Fernet usa AES-128; por eso se emplea AES-256-GCM directamente.
"""
import base64
import hashlib
import hmac
import os
import re
from itertools import cycle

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


def hash_documento(tipo: str, numero_normalizado: str) -> str:
    """HMAC-SHA256 determinista (clave derivada) para unicidad y búsqueda."""
    subclave = hashlib.sha256(b"blind-index|" + _clave()).digest()
    return hmac.new(subclave, f"{tipo}:{numero_normalizado}".encode(), hashlib.sha256).hexdigest()


def validar_rut(rut: str) -> str:
    """Valida RUT chileno (módulo 11) y lo devuelve normalizado: '12345678K'."""
    limpio = re.sub(r"[^0-9kK]", "", rut or "").upper()
    if len(limpio) < 2 or not limpio[:-1].isdigit():
        raise ValidationError("RUT inválido.")
    cuerpo, dv = limpio[:-1], limpio[-1]
    suma = sum(int(d) * f for d, f in zip(reversed(cuerpo), cycle(range(2, 8))))
    resto = 11 - (suma % 11)
    esperado = "K" if resto == 10 else "0" if resto == 11 else str(resto)
    if dv != esperado:
        raise ValidationError("RUT inválido: el dígito verificador no coincide.")
    return limpio


def normalizar_documento(tipo: str, numero: str) -> str:
    """Normaliza y valida según el tipo de documento (RUT / PASAPORTE / DNI)."""
    if tipo == "RUT":
        return validar_rut(numero)
    limpio = re.sub(r"[\s.\-]", "", numero or "").upper()
    if not re.fullmatch(r"[A-Z0-9]{5,20}", limpio):
        raise ValidationError("Documento inválido: use 5 a 20 caracteres alfanuméricos.")
    return limpio
