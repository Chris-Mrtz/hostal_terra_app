"""
API del check-in digital.

- Público (enlace firmado, igual que el resto del portal): `POST /api/portal/<token>/checkin/` procesa el formulario.
- Personal (sesión de Django): estado del check-in digital de una reserva y envío manual del enlace por correo.

Las reglas de negocio están en services_checkin.py; aquí solo se valida la entrada y se autoriza.
"""
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services_checkin
from .api import Conflicto, PortalBaseView
from .models import MotivoEnvio, Reserva
from .permissions import EsPersonal
from .serializers_checkin import CheckinDigitalSerializer


class PortalCheckinView(PortalBaseView):
    """
    Procesa el formulario de check-in digital (multipart: los archivos van como archivos, no en base64).
    Sin sesión ni CSRF (la autorización es el enlace firmado); limitado por el throttle del portal.
    """

    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, token):
        reserva = self.reserva(token)
        datos = CheckinDigitalSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        try:
            registro = services_checkin.procesar_checkin_digital(reserva, datos.validated_data)
        except services_checkin.CheckinYaCompletado as exc:
            raise Conflicto(str(exc))
        reserva.huesped.refresh_from_db()  # la copia cargada con el enlace es anterior a lo recién guardado
        pendientes = reserva.huesped.requisitos_checkin(reserva)
        return Response(
            {
                "detalle": "¡Listo! Su check-in en línea quedó registrado.",
                "completado_en": registro.completado_en,
                "pendiente_en_recepcion": pendientes,  # p. ej. ["firma"] si la firma se toma al llegar
            },
            status=status.HTTP_201_CREATED,
        )


class CheckinDigitalEstadoView(APIView):
    permission_classes = [EsPersonal]

    def get(self, request, pk):
        reserva = get_object_or_404(Reserva.objects.select_related("huesped"), pk=pk)
        return Response(services_checkin.estado_para_personal(reserva))


class EnviarEnlaceCheckinView(APIView):
    """Envía el enlace por correo ahora (recepción). Devuelve el estado actualizado, con el envío en la bitácora."""

    permission_classes = [EsPersonal]

    def post(self, request, pk):
        reserva = get_object_or_404(Reserva.objects.select_related("huesped"), pk=pk)
        services_checkin.enviar_enlace_checkin(reserva, motivo=MotivoEnvio.MANUAL, usuario=request.user, request=request)
        return Response(services_checkin.estado_para_personal(reserva), status=status.HTTP_201_CREATED)
