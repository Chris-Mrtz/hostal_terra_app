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

    def get(self, request, codigo):
        if not getattr(settings, "HABILITAR_VISTAS_PRUEBA", False):
            return Response({"detail": "Interruptor apagado: falta HABILITAR_VISTAS_PRUEBA=1"}, status=404)
        if codigo not in self.CODIGOS:
            return Response({"detail": f"Código {codigo} no soportado"}, status=404)
    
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

class ErrorServidorView(APIView):
    """Vista SOLO para pruebas: simula errores 5xx."""
    permission_classes = [AllowAny]
    CODIGOS = {
        500: "Error interno del servidor.",
        501: "Funcionalidad no implementada.",
        502: "Puerta de enlace incorrecta.",
        503: "Servicio no disponible temporalmente.",
        504: "Tiempo de espera agotado en la puerta de enlace.",
    }

    def get(self, request, codigo):
        if not getattr(settings, "HABILITAR_VISTAS_PRUEBA", False):
            return Response({"detail": "Interruptor apagado: falta HABILITAR_VISTAS_PRUEBA=1"}, status=404)
        if codigo not in self.CODIGOS:
            return Response({"detail": f"Código {codigo} no soportado"}, status=404)
        if codigo not in self.CODIGOS:
            raise Http404
        if codigo == 500:
            # Fallo real: una excepción sin capturar
            raise RuntimeError("Error 500 provocado a propósito para pruebas")
        respuesta = Response({"detail": self.CODIGOS[codigo]}, status=codigo)
        if codigo == 503:
            respuesta["Retry-After"] = "30"
        return respuesta