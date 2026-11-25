"""URLs raíz: admin de Django + rutas de la app `gestion` (páginas y API)."""
from django.contrib import admin
from django.urls import include, path
from django.views.generic.base import RedirectView
from django.contrib.staticfiles.storage import staticfiles_storage

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("gestion.urls")),
]
