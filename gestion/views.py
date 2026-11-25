"""
Vistas de Django (CBV) y navegación de la SPA (React) del hostal.:

- LoginHostalView / LogoutView: autenticación nativa de django.contrib.auth.
- SpaView: carga React (PASO 3) con LoginRequiredMixin y entrega el usuario y su rol
  (contexto de sesión: el menú se arma según el rol).
- PortalView: página pública del portal del huésped (enlace firmado).
- PublicoView: sitio web público; carga la misma app React pero sin sesión (rutas públicas).
"""
import hashlib

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView

from . import seguridad
from .forms import RegistroForm
from .permissions import es_admin, rol_de
from .services import auditar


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


class RegistroView(CreateView):
    """
    Registro público de personal. la administradora debe activar la cuenta desde la gestión de
    usuarios. Límite de registros por IP para frenar el abuso.
    """

    form_class = RegistroForm
    template_name = "registration/registro.html"
    success_url = reverse_lazy("login")

    def _clave(self) -> str:
        return "registro:" + hashlib.sha256(seguridad.ip_cliente(self.request).encode()).hexdigest()

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("app")
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        if cache.get(self._clave(), 0) >= settings.REGISTRO_MAX_POR_IP:
            self.object = None  # CreateView lo exige para renderizar la plantilla
            form = self.get_form()
            form.add_error(None, "Demasiados registros desde su conexión. Intente de nuevo más tarde.")
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        usuario = form.save(commit=False)
        usuario.is_active = False
        usuario.save()
        auditar(usuario, "REGISTRO_USUARIO", tabla="auth_user", id_registro=usuario.pk)
        clave = self._clave()
        cache.add(clave, 0, settings.REGISTRO_VENTANA_SEGUNDOS)
        try:
            cache.incr(clave)
        except ValueError:  # expiró entre add e incr
            cache.set(clave, 1, settings.REGISTRO_VENTANA_SEGUNDOS)
        messages.success(
            self.request,
            "Registro recibido. La administradora debe activar su cuenta antes de que pueda ingresar.",
        )
        return redirect(self.success_url)


class PublicoView(TemplateView):
    """Sitio web público (landing, habitaciones, reservas). Sin sesión: no entrega datos del usuario."""

    template_name = "gestion/publico.html"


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


class PortalSinEnlaceView(TemplateView):
    """Explica cómo acceder al portal cuando se abre sin el enlace personal."""

    template_name = "gestion/portal.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["datos_portal"] = {"token": ""}
        return contexto
