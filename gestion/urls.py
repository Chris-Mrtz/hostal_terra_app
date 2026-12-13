from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter
from django.views.generic.base import RedirectView
from django.contrib.staticfiles.storage import staticfiles_storage

from . import api, api_checkin, api_cobros, api_publico, views, api_pruebas

router = DefaultRouter()
router.register("habitaciones", api.HabitacionViewSet, basename="habitacion")
router.register("huespedes", api.HuespedViewSet, basename="huesped")
router.register("documentos", api.DocumentoHuespedViewSet, basename="documento")
router.register("reservas", api.ReservaViewSet, basename="reserva")
router.register("pagos", api.PagoViewSet, basename="pago")
router.register("servicios", api.ServicioSecundarioViewSet, basename="servicio")
router.register("consumos", api.ConsumoServicioViewSet, basename="consumo")
router.register("sincronizacion", api.LogSincronizacionViewSet, basename="sincronizacion")
router.register("auditoria", api.BitacoraAuditoriaViewSet, basename="auditoria")
router.register("usuarios", api.UsuarioViewSet, basename="usuario")

api_urls = [
    path("", include(router.urls)),
    path("sesion/", api.SesionView.as_view(), name="api-sesion"),
    path("disponibilidad/", api.DisponibilidadView.as_view(), name="api-disponibilidad"),
    path("calendario/", api.CalendarioView.as_view(), name="api-calendario"),
    path("reportes/", api.ReporteView.as_view(), name="api-reportes"),
    path("reportes/exportar/", api.ReporteExportarView.as_view(), name="api-reportes-exportar"),
    path("panel-dia/", api.PanelDiaView.as_view(), name="api-panel-dia"),
    path("publico/fotos/<int:pk>/", api.FotoPublicaView.as_view(), name="foto-publica"),
    # Sitio web público (sin sesión): catálogo, disponibilidad y solicitud de reserva
    path("publico/paises/", api_publico.PaisesPublicosView.as_view(), name="api-publico-paises"),
    path("publico/habitaciones/", api_publico.HabitacionesPublicasView.as_view(), name="api-publico-habitaciones"),
    path("publico/disponibilidad/", api_publico.DisponibilidadPublicaView.as_view(), name="api-publico-disponibilidad"),
    path("publico/reservas/", api_publico.ReservaPublicaView.as_view(), name="api-publico-reservas"),
    path("publico/fotos-habitaciones/<int:pk>/", api_publico.FotoHabitacionPublicaView.as_view(), name="foto-habitacion-publica"),
    path("portal/<str:token>/", api.PortalResumenView.as_view(), name="api-portal"),
    path("portal/<str:token>/preregistro/", api.PortalPreRegistroView.as_view(), name="api-portal-preregistro"),
    path("portal/<str:token>/catalogo/", api.PortalCatalogoView.as_view(), name="api-portal-catalogo"),
    path("portal/<str:token>/solicitudes/", api.PortalSolicitudesView.as_view(), name="api-portal-solicitudes"),
    path("portal/<str:token>/checkin/", api_checkin.PortalCheckinView.as_view(), name="api-portal-checkin"),
    path("reservas/<int:pk>/checkin-digital/", api_checkin.CheckinDigitalEstadoView.as_view(), name="api-checkin-digital"),
    path("reservas/<int:pk>/checkin-digital/enviar/", api_checkin.EnviarEnlaceCheckinView.as_view(), name="api-checkin-digital-enviar"),
    path("booking/webhook/", api.WebhookBookingView.as_view(), name="api-booking-webhook"),
    path("tareas/diarias/", api.TareasDiariasView.as_view(), name="api-tareas-diarias"),
    # Cobros: panel de cuenta de la reserva, caja y reembolsos
    path("reservas/<int:pk>/cuenta/", api_cobros.CuentaReservaView.as_view(), name="api-cuenta"),
    path("reservas/<int:pk>/cuenta/pagos/", api_cobros.RegistrarPagoView.as_view(), name="api-cuenta-pagos"),
    path("reservas/<int:pk>/cuenta/cobro-online/", api_cobros.CobroOnlineView.as_view(), name="api-cuenta-cobro-online"),
    path("reembolsos/<int:pk>/reintentar/", api_cobros.ReintentarReembolsoView.as_view(), name="api-reembolso-reintentar"),
    path("caja/", api_cobros.CajaView.as_view(), name="api-caja"),
    path("caja/abrir/", api_cobros.AbrirCajaView.as_view(), name="api-caja-abrir"),
    path("caja/<int:pk>/cerrar/", api_cobros.CerrarCajaView.as_view(), name="api-caja-cerrar"),
    path("pruebas/multiples-opciones/", api_pruebas.MultiplesOpcionesView.as_view(), name="api-pruebas-300"),
    path("pruebas/error/<int:codigo>/", api_pruebas.ErrorServidorView.as_view(), name="api-pruebas-5xx"),
]

urlpatterns = [
    path(
        "favicon.ico",
        RedirectView.as_view(url=staticfiles_storage.url("favicon.png")),
    ),
    path("", views.PublicoView.as_view(), name="inicio"),
    path("login/", views.LoginHostalView.as_view(), name="login"),
    path("logout/", views.LogoutHostalView.as_view(), name="logout"),
    path("registro/", views.RegistroView.as_view(), name="registro"),
    path("app/", views.SpaView.as_view(), name="app"),
    re_path(r"^app/.+$", views.SpaView.as_view()),  # rutas internas de React
    path("portal/", views.PortalSinEnlaceView.as_view(), name="portal-sin-enlace"),
    path("portal/<str:token>/", views.PortalView.as_view(), name="portal"),
    path("pagos/retorno/", api_cobros.RetornoPagoView.as_view(), name="pago-retorno"),  # vuelta desde la pasarela
    path("api/", include(api_urls)),
    # Sitio público: React Router resuelve /habitaciones, /reservar, /contacto, etc. Va al final para que
    # las rutas anteriores tengan prioridad. Se excluyen los prefijos del sistema (también sin barra final, para que
    # APPEND_SLASH siga redirigiendo /app → /app/) y las rutas con punto (favicon.ico, robots.txt) dan 404.
    re_path(r"^(?!(?:api|admin|static|app|login|logout|registro|portal|pagos)(?:/|$))[^.]*$", views.PublicoView.as_view()),
]
