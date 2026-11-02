from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter

from . import api, views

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
    path("portal/<str:token>/", api.PortalResumenView.as_view(), name="api-portal"),
    path("portal/<str:token>/preregistro/", api.PortalPreRegistroView.as_view(), name="api-portal-preregistro"),
    path("portal/<str:token>/catalogo/", api.PortalCatalogoView.as_view(), name="api-portal-catalogo"),
    path("portal/<str:token>/solicitudes/", api.PortalSolicitudesView.as_view(), name="api-portal-solicitudes"),
    path("booking/webhook/", api.WebhookBookingView.as_view(), name="api-booking-webhook"),
]

urlpatterns = [
    path("", views.InicioView.as_view(), name="inicio"),
    path("login/", views.LoginHostalView.as_view(), name="login"),
    path("logout/", views.LogoutHostalView.as_view(), name="logout"),
    path("registro/", views.RegistroView.as_view(), name="registro"),
    path("app/", views.SpaView.as_view(), name="app"),
    re_path(r"^app/.+$", views.SpaView.as_view()),  # rutas internas de React
    path("portal/<str:token>/", views.PortalView.as_view(), name="portal"),
    path("api/", include(api_urls)),
]
