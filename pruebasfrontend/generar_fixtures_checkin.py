"""Genera respuestas REALES de la API del check-in digital como fixtures JSON para las pruebas de contrato del frontend."""
import io, json, sys
import django; django.setup()
from datetime import date, timedelta
from unittest import mock
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test.utils import override_settings
from PIL import Image
from rest_framework.test import APIClient
from gestion import services, services_checkin as sci
from gestion.models import *

out = sys.argv[1]
guardar = lambda nombre, datos: json.dump(datos, open(out + nombre, "w"), ensure_ascii=False, indent=1, default=str)
png = lambda: (lambda b: (Image.new("RGB", (20, 20), "white").save(b, "PNG"), b.getvalue())[1])(io.BytesIO())
subir = lambda n, c: SimpleUploadedFile(n, c, content_type="image/png")

with override_settings(ALLOWED_HOSTS=["testserver"], PORTAL_BASE_URL="https://hostal.test", EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", CHECKIN_DIAS_ANTICIPACION=3):
    User = get_user_model()
    recep = User.objects.create_user("recep", password="x")
    hab = Habitacion.objects.create(numero="1", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=40000)
    h = Huesped.objects.create(nombres="Ana María", apellidos="Pérez Soto", nacionalidad="Chilena", email="ana@correo.cl", tipo_documento="RUT")
    ini = date.today() + timedelta(days=2)
    r = Reserva.objects.create(huesped=h, habitacion=hab, fecha_inicio=ini, fecha_fin=ini + timedelta(days=2), cantidad_huespedes=2, canal_origen="DIRECTA")
    r.confirmar()
    token = services.generar_token_portal(r)
    publico, personal = APIClient(), APIClient()
    personal.force_login(recep)

    # Recepción: un envío automático fallido y uno manual exitoso
    with mock.patch("gestion.services_checkin.EmailMultiAlternatives.send", side_effect=OSError("SMTP caído")):
        sci.enviar_enlace_automatico(r)
    guardar("checkin_estado_inicial_real.json", personal.get(f"/api/reservas/{r.pk}/checkin-digital/").json())
    guardar("checkin_enviar_real.json", personal.post(f"/api/reservas/{r.pk}/checkin-digital/enviar/").json())
    guardar("checkin_enlace_portal_real.json", personal.post(f"/api/reservas/{r.pk}/enlace-portal/").json())
    guardar("checkin_lista_reservas_real.json", personal.get("/api/reservas/").json())

    # Portal del huésped
    guardar("portal_resumen_real.json", publico.get(f"/api/portal/{token}/").json())
    with override_settings(CHECKIN_FIRMA_EN_PORTAL=True):
        guardar("portal_resumen_firma_real.json", publico.get(f"/api/portal/{token}/").json())
    base = dict(nombres="Ana María", apellidos="Pérez Soto", nacionalidad="Chilena", email="ana@correo.cl", telefono="", tipo_documento="RUT",
                numero_documento="11.111.111-1", fec_vencimiento_doc="", consentimiento="true", hora_llegada_estimada="15:30")
    post = lambda **extra: publico.post(f"/api/portal/{token}/checkin/", {**base, "documento": subir("c.png", png()), **extra}, format="multipart")
    for nombre, extra in {
        "portal_error_rut_real.json": {"numero_documento": "11.111.111-9"},
        "portal_error_archivo_real.json": {"documento": subir("c.png", b"texto")},
        "portal_error_consentimiento_real.json": {"consentimiento": "false"},
        "portal_error_email_real.json": {"email": "no-es-correo"},
    }.items():
        resp = post(**extra); guardar(nombre, {"estado": resp.status_code, "cuerpo": resp.json()})
    with override_settings(CHECKIN_FIRMA_EN_PORTAL=True):
        resp = post(); guardar("portal_error_firma_real.json", {"estado": resp.status_code, "cuerpo": resp.json()})
    resp = post(); guardar("portal_ok_real.json", {"estado": resp.status_code, "cuerpo": resp.json()})
    resp = post(); guardar("portal_conflicto_real.json", {"estado": resp.status_code, "cuerpo": resp.json()})
    guardar("portal_resumen_completo_real.json", publico.get(f"/api/portal/{token}/").json())
    guardar("checkin_estado_completado_real.json", personal.get(f"/api/reservas/{r.pk}/checkin-digital/").json())
    resp = publico.post("/api/portal/token-falso/checkin/", {**base, "documento": subir("c.png", png())}, format="multipart")
    guardar("portal_404_real.json", {"estado": resp.status_code, "cuerpo": resp.json()})
print("fixtures de check-in generados")
