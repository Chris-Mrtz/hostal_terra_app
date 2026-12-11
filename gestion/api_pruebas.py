from django.conf import settings
from django.http import Http404
from django.urls import reverse
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class MultiplesOpcionesView(APIView):
    """Vista SOLO para pruebas: responde 300 Multiple Choices."""
    permission_classes = [AllowAny]

    def get(self, request):
        # Interruptor: si no se activa por variable de entorno, la ruta no existe.
        if not getattr(settings, "HABILITAR_VISTAS_PRUEBA", False):
            raise Http404

        opciones = [
            {"nombre": "Habitaciones", "url": request.build_absolute_uri(reverse("api-publico-habitaciones"))},
            {"nombre": "Países", "url": request.build_absolute_uri(reverse("api-publico-paises"))},
        ]
        respuesta = Response(
            {"detail": "Hay varias representaciones disponibles.", "opciones": opciones},
            status=status.HTTP_300_MULTIPLE_CHOICES,
        )
        respuesta["Location"] = opciones[0]["url"]  # opción preferida (opcional según el RFC)
        return respuesta