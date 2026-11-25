"""
Pruebas del sitio público: catálogo, disponibilidad, solicitud de reserva web (anti-overbooking, privacidad,
límites) y separación de rutas público / panel del personal.
"""
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from ..models import CanalOrigen, EstadoLimpieza, EstadoReserva, FotoHabitacion, Habitacion, Huesped, Reserva

User = get_user_model()


def imagen(ancho=3000, alto=2000, formato="JPEG", modo="RGB", **opciones):
    buf = io.BytesIO()
    Image.new(modo, (ancho, alto), "navy").save(buf, formato, **opciones)
    return buf.getvalue()


class BasePublico(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hab = Habitacion.objects.create(numero="101", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=40000)
        cls.hab2 = Habitacion.objects.create(numero="102", tipo_habitacion="MATRIMONIAL", capacidad_plazas=2, precio_noche=45000)
        cls.ini = timezone.localdate() + timedelta(days=10)
        cls.fin = cls.ini + timedelta(days=3)
        cls.otro = Huesped.objects.create(nombres="Juan", apellidos="Pérez", nacionalidad="Chile", email="j@p.cl")

    def setUp(self):
        cache.clear()  # los límites de uso viven en el caché
        self.c = APIClient()  # anónimo

    def ocupar(self, hab, ini, fin, estado=EstadoReserva.CONFIRMADA):
        return Reserva.objects.create(huesped=self.otro, habitacion=hab, fecha_inicio=ini, fecha_fin=fin, estado_reserva=estado)

    def cuerpo(self, **extra):
        datos = {
            "habitacion": self.hab.pk, "fecha_inicio": str(self.ini), "fecha_fin": str(self.fin), "cantidad_huespedes": 2,
            "nombres": "Ana", "apellidos": "Soto", "nacionalidad": "Chile", "tipo_documento": "RUT",
            "numero_documento": "12.345.678-5", "email": "Ana@Correo.cl",
            "telefono": "+56 9 1234 5678", "consentimiento": True,
        }
        datos.update(extra)
        return datos

    def consultar(self, desde=None, hasta=None, huespedes=2):
        return self.c.get("/api/publico/disponibilidad/", {"desde": desde or self.ini, "hasta": hasta or self.fin, "huespedes": huespedes})


class CatalogoPublicoTests(BasePublico):
    def test_catalogo_sin_sesion_y_sin_datos_internos(self):
        Habitacion.objects.create(numero="103", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=1, disponible=False)
        r = self.c.get("/api/publico/habitaciones/")
        self.assertEqual(r.status_code, 200)
        numeros = [h["numero"] for h in r.json()]
        self.assertEqual(numeros, ["101", "102"])  # la deshabilitada no se publica
        self.assertNotIn("estado_limpieza", r.json()[0])


class DisponibilidadPublicaTests(BasePublico):
    def numeros(self, r):
        return [h["numero"] for h in r.json()["habitaciones"]]

    def test_lista_solo_libres_con_total(self):
        r = self.consultar()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.numeros(r), ["101", "102"])
        self.assertEqual(r.json()["habitaciones"][0]["total"], 40000 * 3)

    def test_excluye_ocupada_y_no_filtra_datos_de_la_reserva(self):
        reserva = self.ocupar(self.hab, self.ini, self.fin)
        r = self.consultar()
        self.assertEqual(self.numeros(r), ["102"])
        self.assertNotIn(reserva.codigo_reserva, r.content.decode())

    def test_el_dia_de_salida_queda_libre(self):
        self.ocupar(self.hab, self.ini - timedelta(days=3), self.ini)  # sale el día que llega el nuevo huésped
        self.assertIn("101", self.numeros(self.consultar()))

    def test_reserva_cancelada_no_ocupa(self):
        self.ocupar(self.hab, self.ini, self.fin, estado=EstadoReserva.CANCELADA)
        self.assertIn("101", self.numeros(self.consultar()))

    def test_excluye_mantenimiento_y_capacidad(self):
        Habitacion.objects.filter(pk=self.hab2.pk).update(estado_limpieza=EstadoLimpieza.MANTENIMIENTO)
        self.assertEqual(self.numeros(self.consultar()), ["101"])
        self.assertEqual(self.numeros(self.consultar(huespedes=3)), [])

    def test_validaciones_de_fechas(self):
        ayer = timezone.localdate() - timedelta(days=1)
        self.assertEqual(self.consultar(desde=ayer, hasta=self.fin).status_code, 400)
        self.assertEqual(self.consultar(desde=self.fin, hasta=self.ini).status_code, 400)
        self.assertEqual(self.consultar(hasta=self.ini + timedelta(days=31)).status_code, 400)
        self.assertEqual(self.consultar(huespedes=0).status_code, 400)


class ReservaPublicaTests(BasePublico):
    def reservar(self, **extra):
        return self.c.post("/api/publico/reservas/", self.cuerpo(**extra), format="json")

    def test_crea_reserva_pendiente_canal_web(self):
        r = self.reservar()
        self.assertEqual(r.status_code, 201, r.content)
        datos = r.json()
        self.assertEqual(datos["estado_reserva"], "PENDIENTE")
        self.assertEqual(datos["total"], 120000)
        self.assertEqual(datos["noches"], 3)
        reserva = Reserva.objects.get(codigo_reserva=datos["codigo_reserva"])
        self.assertEqual(reserva.canal_origen, CanalOrigen.WEB)
        self.assertIsNone(reserva.usuario_crea)
        self.assertEqual(reserva.huesped.email, "ana@correo.cl")
        self.assertTrue(reserva.huesped.consentimiento_ley)
        self.assertIsNotNone(reserva.huesped.fecha_consentimiento)

    def test_la_reserva_creada_bloquea_las_fechas(self):
        self.assertEqual(self.reservar().status_code, 201)
        self.assertEqual([h["numero"] for h in self.consultar().json()["habitaciones"]], ["102"])

    def test_overbooking_responde_409_sin_filtrar_datos_ni_dejar_huerfanos(self):
        ocupante = self.ocupar(self.hab, self.ini + timedelta(days=1), self.ini + timedelta(days=2))
        huespedes_antes = Huesped.objects.count()
        r = self.reservar()
        self.assertEqual(r.status_code, 409, r.content)
        self.assertNotIn(ocupante.codigo_reserva, r.content.decode())
        self.assertNotIn("Overbooking", r.content.decode())
        self.assertEqual(Huesped.objects.count(), huespedes_antes)  # la transacción se revirtió completa
        self.assertEqual(Reserva.objects.filter(habitacion=self.hab).count(), 1)

    def test_dos_solicitudes_seguidas_a_la_misma_habitacion_solo_una_gana(self):
        self.assertEqual(self.reservar().status_code, 201)
        self.assertEqual(self.reservar(email="otra@correo.cl").status_code, 409)

    def test_guarda_el_documento_cifrado_y_normalizado(self):
        r = self.reservar()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotIn("123456785", r.content.decode())  # el documento nunca vuelve en la respuesta
        huesped = Reserva.objects.get(codigo_reserva=r.json()["codigo_reserva"]).huesped
        self.assertEqual((huesped.tipo_documento, huesped.nacionalidad), ("RUT", "Chile"))
        self.assertTrue(huesped.tiene_documento)
        self.assertEqual(huesped.obtener_documento(), "123456785")
        self.assertNotIn("123456785", huesped.num_documento_cifrado)  # en la BD está cifrado

    def test_valida_el_rut_con_digito_verificador(self):
        for malo in ("12.345.678-9", "1-9", "abc", "12345678", "12.345.67-5"):
            with self.subTest(malo):
                r = self.reservar(numero_documento=malo)
                self.assertEqual(r.status_code, 400, r.content)
                self.assertIn("numero_documento", r.json())
        self.assertEqual(Reserva.objects.count(), 0)
        self.assertEqual(self.reservar(numero_documento="12345678-5").status_code, 201)  # sin puntos también vale

    def test_pasaporte_y_dni_se_validan_por_formato(self):
        ok = self.reservar(tipo_documento="PASAPORTE", numero_documento="ab 123-456", nacionalidad="Argentina")
        self.assertEqual(ok.status_code, 201, ok.content)
        huesped = Reserva.objects.get(codigo_reserva=ok.json()["codigo_reserva"]).huesped
        self.assertEqual(huesped.obtener_documento(), "AB123456")
        for malo in ("123", "ABC$%&12345", "A" * 21):
            with self.subTest(malo):
                self.assertEqual(self.reservar(tipo_documento="DNI", numero_documento=malo, email="x@y.cl").status_code, 400)

    def test_el_documento_es_obligatorio_y_el_tipo_debe_existir(self):
        sin_doc = self.cuerpo()
        del sin_doc["numero_documento"]
        r = self.c.post("/api/publico/reservas/", sin_doc, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("numero_documento", r.json())
        self.assertEqual(self.reservar(tipo_documento="LICENCIA").status_code, 400)

    def test_documento_de_otro_huesped_no_se_vincula_ni_se_revela(self):
        existente = Huesped(nombres="Pedro", apellidos="Rojas", nacionalidad="Chile", email="pedro@correo.cl")
        existente.asignar_documento("12.345.678-5")
        existente.save()
        r = self.reservar()
        self.assertEqual(r.status_code, 201, r.content)  # la reserva sigue
        self.assertNotIn("Pedro", r.content.decode())  # y no se filtra nada del otro huésped
        nuevo = Reserva.objects.get(codigo_reserva=r.json()["codigo_reserva"]).huesped
        self.assertNotEqual(nuevo.pk, existente.pk)  # no se asoció a la ficha ajena
        self.assertFalse(nuevo.tiene_documento)  # recepción lo completa a la llegada
        existente.refresh_from_db()
        self.assertEqual((existente.nombres, existente.email), ("Pedro", "pedro@correo.cl"))  # y la ficha ajena no cambió

    def test_la_nacionalidad_debe_ser_un_pais_de_la_lista(self):
        self.assertEqual(self.reservar(nacionalidad="Chilena").status_code, 400)  # gentilicio: no es país
        self.assertEqual(self.reservar(nacionalidad="Narnia").status_code, 400)
        r = self.reservar(nacionalidad="Alemania")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.reservar(nacionalidad="Otra", email="b@c.cl", fecha_inicio=str(self.ini + timedelta(days=20)),
                                       fecha_fin=str(self.ini + timedelta(days=21))).status_code, 201)

    def test_requiere_consentimiento(self):
        r = self.reservar(consentimiento=False)
        self.assertEqual(r.status_code, 400)
        self.assertIn("consentimiento", r.json())
        self.assertEqual(Reserva.objects.count(), 0)

    def test_valida_capacidad_fechas_y_habitacion(self):
        self.assertEqual(self.reservar(cantidad_huespedes=3).status_code, 400)
        self.assertEqual(self.reservar(fecha_inicio=str(timezone.localdate() - timedelta(days=1))).status_code, 400)
        self.assertEqual(self.reservar(fecha_fin=str(self.ini)).status_code, 400)
        self.assertEqual(self.reservar(fecha_fin=str(self.ini + timedelta(days=31))).status_code, 400)
        self.assertEqual(self.reservar(habitacion=99999).status_code, 400)
        Habitacion.objects.filter(pk=self.hab.pk).update(estado_limpieza=EstadoLimpieza.MANTENIMIENTO)
        self.assertEqual(self.reservar().status_code, 400)

    def test_habitacion_deshabilitada_no_se_reserva(self):
        Habitacion.objects.filter(pk=self.hab.pk).update(disponible=False)
        self.assertEqual(self.reservar().status_code, 400)

    def test_rechaza_caracteres_de_control(self):
        self.assertEqual(self.reservar(nombres="Ana\x00").status_code, 400)

    def test_limite_de_pendientes_por_correo(self):
        for i in range(3):
            d = self.ini + timedelta(days=10 * i)
            self.assertEqual(self.reservar(fecha_inicio=str(d), fecha_fin=str(d + timedelta(days=1))).status_code, 201)
        d = self.ini + timedelta(days=60)
        r = self.reservar(fecha_inicio=str(d), fecha_fin=str(d + timedelta(days=1)))
        self.assertEqual(r.status_code, 400)
        self.assertIn("email", r.json())

    def test_no_acepta_get_ni_modificar_estado(self):
        self.assertEqual(self.c.get("/api/publico/reservas/").status_code, 405)
        r = self.reservar(estado_reserva="CONFIRMADA", canal_origen="BOOKING")  # campos extra se ignoran
        self.assertEqual(r.status_code, 201)
        reserva = Reserva.objects.get(codigo_reserva=r.json()["codigo_reserva"])
        self.assertEqual((reserva.estado_reserva, reserva.canal_origen), ("PENDIENTE", "WEB"))


class PaisesPublicosTests(BasePublico):
    def test_lista_de_paises_sin_sesion(self):
        r = self.c.get("/api/publico/paises/")
        self.assertEqual(r.status_code, 200)
        paises = r.json()
        self.assertEqual((paises[0], paises[-1]), ("Chile", "Otra"))
        self.assertEqual(len(paises), len(set(paises)))
        self.assertIn("Argentina", paises)
        self.assertIn("Estados Unidos", paises)
        self.assertIn("max-age", r["Cache-Control"])

    def test_todos_los_paises_sirven_para_que_el_personal_edite_al_huesped(self):
        from ..paises import PAISES
        from ..serializers import validar_nombre

        for pais in PAISES:
            validar_nombre(pais)  # si falla, el panel no podría guardar cambios de un huésped de ese país


class RutasPublicoYPanelTests(BasePublico):
    def test_sitio_publico_sin_sesion(self):
        for ruta in ("/", "/habitaciones", "/habitaciones/", "/reservar", "/contacto", "/ruta-que-no-existe"):
            with self.subTest(ruta):
                r = self.client.get(ruta)
                self.assertEqual(r.status_code, 200)
                self.assertTemplateUsed(r, "gestion/publico.html")
                self.assertNotContains(r, "datos-sesion")  # el sitio público no recibe datos de usuario

    def test_rutas_con_punto_y_api_desconocida_dan_404(self):
        self.assertEqual(self.client.get("/robots.txt").status_code, 404)
        self.assertEqual(self.client.get("/api/no-existe/").status_code, 404)

    def test_panel_exige_sesion_y_conserva_sus_rutas(self):
        for ruta in ("/app/", "/app/reservas", "/app/caja"):
            with self.subTest(ruta):
                r = self.client.get(ruta)
                self.assertEqual(r.status_code, 302)
                self.assertIn("/login/", r["Location"])
        self.assertEqual(self.client.get("/app").status_code, 301)  # APPEND_SLASH sigue funcionando
        self.assertEqual(self.client.get("/login/").status_code, 200)

    def test_endpoints_del_personal_siguen_cerrados(self):
        for ruta in ("/api/disponibilidad/?desde=2030-01-01&hasta=2030-01-03", "/api/habitaciones/", "/api/reservas/"):
            with self.subTest(ruta):
                self.assertIn(self.c.get(ruta).status_code, (401, 403))


class FotosHabitacionTests(BasePublico):
    """Fotos de habitaciones: subida (solo ADMIN), optimización, caché y publicación en el sitio."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.admin = User.objects.create_superuser("admin", password="x")
        cls.recep = User.objects.create_user("recep", password="x")

    def setUp(self):
        super().setUp()
        self.a = APIClient()
        self.a.force_login(self.admin)

    def subir(self, datos=None, cliente=None, hab=None, mime="image/jpeg", descripcion="Cama matrimonial"):
        return (cliente or self.a).post(
            f"/api/habitaciones/{(hab or self.hab).pk}/fotos/",
            {"archivo": SimpleUploadedFile("foto.jpg", datos if datos is not None else imagen(), content_type=mime), "descripcion": descripcion},
            format="multipart",
        )

    def test_admin_sube_y_la_foto_queda_optimizada_y_publica(self):
        r = self.subir()
        self.assertEqual(r.status_code, 201, r.content)
        datos = r.json()
        self.assertEqual((datos["orden"], datos["descripcion"], datos["tipo_mime"]), (0, "Cama matrimonial", "image/jpeg"))
        self.assertNotIn("archivo", datos)
        publica = self.c.get(datos["url"])  # sin sesión
        self.assertEqual(publica.status_code, 200)
        self.assertEqual(publica["Content-Type"], "image/jpeg")
        self.assertIn("max-age", publica["Cache-Control"])
        ancho, alto = Image.open(io.BytesIO(publica.content)).size
        self.assertEqual(max(ancho, alto), 1600)  # 3000x2000 se reduce, conservando la proporción
        self.assertLess(len(publica.content), 200_000)

    def test_corrige_orientacion_y_elimina_exif(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # girada 90°: así guardan las fotos los celulares
        exif[0x010F] = "MarcaDelCelular"
        r = self.subir(imagen(300, 200, exif=exif.tobytes()))
        self.assertEqual(r.status_code, 201, r.content)
        resultado = Image.open(io.BytesIO(self.c.get(r.json()["url"]).content))
        self.assertEqual(resultado.size, (200, 300))  # se giró físicamente
        self.assertNotIn(0x010F, resultado.getexif())  # y ya no quedan metadatos (ni GPS)

    def test_png_con_transparencia_se_guarda_como_jpeg(self):
        r = self.subir(imagen(50, 50, "PNG", "RGBA"), mime="image/png")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["tipo_mime"], "image/jpeg")

    def test_etag_evita_reenviar_la_imagen(self):
        url = self.subir().json()["url"]
        primera = self.c.get(url)
        segunda = self.c.get(url, HTTP_IF_NONE_MATCH=primera["ETag"])
        self.assertEqual(segunda.status_code, 304)
        self.assertEqual(segunda.content, b"")

    def test_variantes_reducidas_para_miniaturas(self):
        url = self.subir().json()["url"]
        completa = self.c.get(url)
        chica = self.c.get(url, {"w": 480})
        media = self.c.get(url, {"w": 960})
        self.assertEqual(max(Image.open(io.BytesIO(chica.content)).size), 480)
        self.assertEqual(max(Image.open(io.BytesIO(media.content)).size), 960)
        self.assertNotEqual(chica["ETag"], completa["ETag"])  # cada variante tiene su propio ETag
        self.assertEqual(self.c.get(url, {"w": 480}, HTTP_IF_NONE_MATCH=chica["ETag"]).status_code, 304)
        # Un tamaño no permitido se ignora (no se generan variantes arbitrarias): devuelve la foto completa.
        self.assertEqual(self.c.get(url, {"w": 123}).content, completa.content)

    def test_solo_la_administradora_gestiona_fotos(self):
        self.assertIn(self.subir(cliente=self.c).status_code, (401, 403))
        recep = APIClient()
        recep.force_login(self.recep)
        self.assertEqual(self.subir(cliente=recep).status_code, 403)
        self.assertEqual(FotoHabitacion.objects.count(), 0)

    def test_rechaza_lo_que_no_es_una_imagen(self):
        self.assertEqual(self.subir(b"esto no es una imagen").status_code, 400)
        self.assertEqual(self.subir(b"%PDF-1.4 ... %%EOF", mime="application/pdf").status_code, 400)
        self.assertEqual(FotoHabitacion.objects.count(), 0)

    def test_limite_de_fotos_por_habitacion(self):
        for _ in range(12):
            FotoHabitacion.crear(self.hab, imagen(40, 30))
        r = self.subir()
        self.assertEqual(r.status_code, 400)
        self.assertEqual(FotoHabitacion.objects.filter(habitacion=self.hab).count(), 12)

    def test_el_orden_se_asigna_solo(self):
        self.assertEqual([self.subir().json()["orden"] for _ in range(3)], [0, 1, 2])

    def test_borrar_foto(self):
        foto = self.subir().json()
        self.assertEqual(self.a.delete(f"/api/habitaciones/{self.hab.pk}/fotos/{foto['id']}/").status_code, 204)
        self.assertEqual(self.c.get(foto["url"]).status_code, 404)
        otra = FotoHabitacion.crear(self.hab2, imagen(40, 30))
        # No se puede borrar la foto de otra habitación usando la ruta de esta.
        self.assertEqual(self.a.delete(f"/api/habitaciones/{self.hab.pk}/fotos/{otra.pk}/").status_code, 404)

    def test_foto_principal_reordena_sin_chocar(self):
        f1, f2, f3 = (FotoHabitacion.crear(self.hab, imagen(40, 30)) for _ in range(3))
        r = self.a.post(f"/api/habitaciones/{self.hab.pk}/fotos/{f3.pk}/principal/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual([f["id"] for f in r.json()["fotos"]], [f3.pk, f1.pk, f2.pk])
        self.assertEqual(list(FotoHabitacion.objects.filter(habitacion=self.hab).values_list("orden", flat=True)), [0, 1, 2])
        self.assertEqual(self.a.post(f"/api/habitaciones/{self.hab.pk}/fotos/999999/principal/").status_code, 404)

    def test_foto_de_habitacion_no_publicada_no_se_ve(self):
        url = self.subir().json()["url"]
        Habitacion.objects.filter(pk=self.hab.pk).update(disponible=False)
        self.assertEqual(self.c.get(url).status_code, 404)

    def test_catalogo_y_disponibilidad_publican_las_fotos(self):
        foto = FotoHabitacion.crear(self.hab, imagen(40, 30), descripcion="Ventana al jardín")
        catalogo = {h["numero"]: h for h in self.c.get("/api/publico/habitaciones/").json()}
        self.assertEqual(catalogo["102"]["fotos"], [])
        self.assertEqual(catalogo["101"]["fotos"][0]["id"], foto.pk)
        self.assertEqual(catalogo["101"]["fotos"][0]["descripcion"], "Ventana al jardín")
        self.assertTrue(catalogo["101"]["fotos"][0]["url"].startswith("/api/publico/fotos-habitaciones/"))
        libres = {h["numero"]: h for h in self.consultar().json()["habitaciones"]}
        self.assertEqual(len(libres["101"]["fotos"]), 1)
        self.assertNotIn("contenido", self.c.get("/api/publico/habitaciones/").content.decode())

    def test_el_panel_lista_las_fotos_sin_el_binario(self):
        FotoHabitacion.crear(self.hab, imagen(40, 30))
        r = self.a.get("/api/habitaciones/")
        self.assertEqual(r.status_code, 200)
        fila = next(h for h in r.json()["results"] if h["numero"] == "101")
        self.assertEqual(len(fila["fotos"]), 1)
        self.assertNotIn("contenido", fila["fotos"][0])

    def test_eliminar_una_habitacion_elimina_sus_fotos(self):
        nueva = Habitacion.objects.create(numero="999", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=1)
        FotoHabitacion.crear(nueva, imagen(40, 30))
        nueva.delete()
        self.assertEqual(FotoHabitacion.objects.count(), 0)
