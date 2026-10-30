"""URLs raíz. Las rutas de la aplicación `gestion` se agregan en el PASO 3."""
from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("admin/", admin.site.urls),
]
