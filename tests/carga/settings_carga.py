# Configuración SOLO para la prueba de carga (no usar en producción).
# Sube el throttling para medir el servidor y no el limitador, y permite HTTP local sin TLS.
from config.settings import *  # noqa: F401,F403
from config.settings import REST_FRAMEWORK

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {
        **REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "user": "1000000/hour", "anon": "1000000/hour",
    },
}
LOGIN_MAX_INTENTOS = 10**6  # 150 usuarios simulados comparten IP: sin esto se bloquearían entre sí

# Las cookies Secure no viajan por http://127.0.0.1.
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
SECURE_HSTS_SECONDS = 0
