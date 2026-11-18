"""
Pruebas de los comandos de gestión: sincronizar_booking (reintentos y conciliación, CU-02),
cargar_demo (carga idempotente y borrado selectivo) y crear_usuarios_prueba.
Casos del plan: CP-CMD-01 a CP-CMD-07 (docs/plan_y_resultados_pruebas.md).
"""
from datetime import date, timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from ..models import Habitacion, Huesped, LogSincronizacion, Reserva, ServicioSecundario
from ..patterns import ConexionBookingAPI

User = get_user_model()


def comando(*args) -> str:
    salida = StringIO()
    call_command(*args, stdout=salida)
    return salida.getvalue()


class SincronizarBookingTests(TestCase):
    def setUp(self):
        ConexionBookingAPI._reiniciar()  # el Singleton guarda estado entre pruebas
        self.hab = Habitacion.objects.create(numero="101", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=1)
        self.huesped = Huesped.objects.create(nombres="A", apellidos="B", nacionalidad="Chile", email="a@b.cl")
        self.ini = date.today() + timedelta(days=10)

    def reservar(self):
        with self.captureOnCommitCallbacks(execute=True):
            return Reserva.objects.create(huesped=self.huesped, habitacion=self.hab, fecha_inicio=self.ini,
                                          fecha_fin=self.ini + timedelta(days=2))

    def salidas(self, reserva, estado):
        return LogSincronizacion.objects.filter(reserva=reserva, direccion="SALIDA", estado_sync=estado).count()

    def test_reintenta_lo_que_fallo_cuando_booking_vuelve(self):
        with override_settings(BOOKING_API_MOCK_FORZAR_ERROR=True):
            r = self.reservar()
        self.assertEqual(self.salidas(r, "ERROR"), 1)  # la caída quedó registrada

        texto = comando("sincronizar_booking", "--solo-reintentos")
        self.assertIn("1 reintentadas, 1 exitosas", texto)
        self.assertEqual(self.salidas(r, "EXITO"), 1)
        self.assertIn("0 reintentadas", comando("sincronizar_booking", "--solo-reintentos"))  # ya no está pendiente

    @override_settings(BOOKING_API_MOCK_FORZAR_ERROR=True)
    def test_reintentos_agotados_quedan_para_revision(self):
        r = self.reservar()
        for _ in range(9):
            comando("sincronizar_booking", "--solo-reintentos")
        self.assertIn("1 agotadas", comando("sincronizar_booking", "--solo-reintentos"))
        self.assertEqual(self.salidas(r, "EXITO"), 0)

    def test_conciliacion_aplica_avisos_pendientes(self):
        api = ConexionBookingAPI.obtener_instancia()
        aviso = {"evento": "RESERVA_CREADA", "id_reserva": "BK-77", "habitacion": "101",
                 "fecha_inicio": str(self.ini), "fecha_fin": str(self.ini + timedelta(days=1)),
                 "huesped": {"nombres": "Eva", "apellidos": "B", "email": "e@b.com"}}
        api.simular_aviso(aviso)
        api.simular_aviso(aviso)  # repetido: no debe duplicar
        self.assertIn("2 avisos procesados, 0 con error", comando("sincronizar_booking", "--solo-conciliacion"))
        self.assertEqual(Reserva.objects.filter(id_externo_booking="BK-77").count(), 1)
        self.assertIn("0 avisos procesados", comando("sincronizar_booking", "--solo-conciliacion"))  # cola vacía


class CargarDemoTests(TestCase):
    def test_carga_es_idempotente_y_el_borrado_es_selectivo(self):
        propia = Habitacion.objects.create(numero="501", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=1)
        comando("cargar_demo")
        demo = Habitacion.objects.filter(numero__startswith="D-").count()
        self.assertGreater(demo, 0)
        self.assertTrue(Huesped.objects.filter(email__endswith="@demo.hostalterra.cl").exists())
        self.assertTrue(ServicioSecundario.objects.filter(nombre_producto__contains="(demo)").exists())

        self.assertIn("No se cargó nada", comando("cargar_demo"))  # segunda vez: no duplica
        self.assertEqual(Habitacion.objects.filter(numero__startswith="D-").count(), demo)

        comando("cargar_demo", "--eliminar", "--si")
        self.assertFalse(Habitacion.objects.filter(numero__startswith="D-").exists())
        self.assertFalse(Huesped.objects.filter(email__endswith="@demo.hostalterra.cl").exists())
        self.assertTrue(Habitacion.objects.filter(pk=propia.pk).exists())  # los datos reales no se tocan


class UsuariosPruebaTests(TestCase):
    def test_crea_y_elimina_solo_los_de_prueba(self):
        real = User.objects.create_user("recep1", password="x")
        comando("crear_usuarios_prueba")
        self.assertEqual(User.objects.filter(username__in=[f"recep{n}" for n in range(3, 8)]).count(), 5)
        self.assertTrue(User.objects.get(username="admin_prueba").perfil.es_admin)
        comando("crear_usuarios_prueba", "--eliminar")
        self.assertEqual(list(User.objects.values_list("username", flat=True)), [real.username])
