"""
Vistas de Django (CBV) y navegación de la SPA (React) del hostal.:

- LoginHostalView / LogoutView: autenticación nativa de django.contrib.auth.
- SpaView: carga React (PASO 3) con LoginRequiredMixin y entrega el usuario y su rol
  (contexto de sesión: el menú se arma según el rol).
- PortalView: página pública del portal del huésped (enlace firmado).
"""
import hashlib

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.core.cache import cache
from django.views.generic import RedirectView, TemplateView

from . import seguridad
from .permissions import es_admin, rol_de


class LoginHostalView(LoginView):
    """Login con límite de intentos fallidos por IP y usuario (RNF-SEG-01)."""

    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def _clave(self) -> str:
        usuario = (self.request.POST.get("username") or "").strip().lower()[:150]
        bruto = f"{seguridad.ip_cliente(self.request)}|{usuario}"
        return "login-fallos:" + hashlib.sha256(bruto.encode()).hexdigest()

    def _bloqueado(self) -> bool:
        return cache.get(self._clave(), 0) >= settings.LOGIN_MAX_INTENTOS

    def post(self, request, *args, **kwargs):
        if self._bloqueado():
            form = self.get_form()
            form.is_valid()  # deja form.cleaned_data/errores listos para la plantilla
            form.errors.clear()
            form.add_error(None, "Demasiados intentos fallidos. Espere 15 minutos e intente de nuevo.")
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        clave = self._clave()
        cache.add(clave, 0, settings.LOGIN_BLOQUEO_SEGUNDOS)
        try:
            cache.incr(clave)
        except ValueError:  # expiró entre add e incr
            cache.set(clave, 1, settings.LOGIN_BLOQUEO_SEGUNDOS)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._clave())
        return super().form_valid(form)


class LogoutHostalView(LogoutView):
    """Cierre de sesión (solo POST, con token CSRF)."""


class InicioView(RedirectView):
    pattern_name = "app"


class SpaView(LoginRequiredMixin, TemplateView):
    """Página que carga React. Requiere sesión iniciada."""

    template_name = "gestion/spa.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        u = self.request.user
        contexto["datos_sesion"] = {
            "usuario": u.username,
            "nombre": u.get_full_name() or u.username,
            "rol": rol_de(u),
            "es_admin": es_admin(u),
        }
        contexto["es_admin"] = es_admin(u)
        return contexto


class PortalView(TemplateView):
    """Portal público del huésped. La validez del enlace la comprueba la API."""

    template_name = "gestion/portal.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["datos_portal"] = {"token": kwargs["token"]}
        return contexto
