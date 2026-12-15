"""Cabeceras de seguridad que Django 5.2 no incluye."""

# Solo se permiten recursos propios; las excepciones son las tipografías de Google y el mapa de OpenStreetMap.
POLITICA_CONTENIDO = "; ".join((
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' data: https://fonts.gstatic.com",
    "img-src 'self' data: blob:",
    "frame-src https://www.openstreetmap.org",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
))


def content_security_policy(get_response):
    """Agrega Content-Security-Policy a las páginas HTML (OWASP A02, mitiga XSS)."""
    def middleware(request):
        response = get_response(request)
        if response.get("Content-Type", "").startswith("text/html"):
            response.setdefault("Content-Security-Policy", POLITICA_CONTENIDO)
        return response
    return middleware
