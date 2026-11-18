"""Pruebas de la API de cobros (panel de cuenta, caja, reembolsos y retorno de pasarela)."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import BitacoraAuditoria, EstadoPago, Habitacion, Huesped, Pago, Reserva

User = get_user_model()
CUENTA = "/api/reservas/{}/cuenta/"


class BaseApi(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin", password="x")
        cls.recep = User.objects.create_user("recep", password="x")
        cls.otra = User.objects.create_user("otra", password="x")
        hab = Habitacion.objects.create(numero="1", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=40000)
        h = Huesped(nombres="Ana", apellidos="Test", nacionalidad="Chile", email="a@b.cl", tipo_documento="RUT")
        h.asignar_documento("11.111.111-1", "RUT")
        h.save()
        ini = date.today() + timedelta(days=10)
        cls.reserva = Reserva.objects.create(huesped=h, habitacion=hab, fecha_inicio=ini, fecha_fin=ini + timedelta(days=2),
                                             cantidad_huespedes=2, canal_origen="DIRECTA")

    def cliente(self, usuario):
        c = APIClient()
        c.force_login(usuario)
        return c

    def cuenta(self, c):
        return c.get(CUENTA.format(self.reserva.pk)).json()

    def pagar(self, c, **datos):
        return c.post(CUENTA.format(self.reserva.pk) + "pagos/", datos, format="json")


class CuentaTests(BaseApi):
    def test_requiere_sesion(self):
        self.assertIn(APIClient().get(CUENTA.format(self.reserva.pk)).status_code, (401, 403))

    def test_forma_de_la_cuenta(self):
        j = self.cuenta(self.cliente(self.recep))
        self.assertEqual(j["saldo"]["saldo"], "80000")
        self.assertEqual((j["reserva"]["noches"], j["reserva"]["precio_noche"]), (2, "40000"))
        self.assertEqual((j["pagos"], j["reembolsos"], j["cajas"]), ([], [], {}))
        self.assertTrue(j["puede_cobrar"])
        self.assertEqual(j["pasarela"], "SIMULADA")

    def test_reserva_inexistente(self):
        self.assertEqual(self.cliente(self.recep).get(CUENTA.format(999999)).status_code, 404)

    def test_consultas_no_crecen_con_la_cantidad_de_pagos(self):
        c = self.cliente(self.recep)
        self.pagar(c, metodo_pago="TRANSFERENCIA", monto=1000, banco="Estado", num_operacion="1")

        def consultas():
            from django.db import connection
            from django.test.utils import CaptureQueriesContext
            with CaptureQueriesContext(connection) as ctx:
                c.get(CUENTA.format(self.reserva.pk))
            return len(ctx)

        con_uno = consultas()
        for i in range(4):
            self.pagar(c, metodo_pago="TRANSFERENCIA", monto=1000, banco="Estado", num_operacion=str(i))
        self.assertEqual(len(self.cuenta(c)["pagos"]), 5)
        self.assertEqual(consultas(), con_uno)  # sin N+1


class PagoTests(BaseApi):
    def test_efectivo_con_caja_abierta(self):
        c = self.cliente(self.recep)
        c.post("/api/caja/abrir/", {"fondo_inicial": 5000}, format="json")
        r = self.pagar(c, metodo_pago="EFECTIVO", monto=30000)
        self.assertEqual(r.status_code, 201)
        j = r.json()
        self.assertEqual(j["saldo"]["saldo"], "50000")
        self.assertEqual(j["pagos"][0]["metodo_pago"], "EFECTIVO")
        self.assertTrue(j["pagos"][0]["puede_anular"])
        self.assertEqual(Decimal(j["cajas"]["CLP"]["resumen"]["efectivo_esperado"]), 35000)

    def test_tarjeta_en_terminal(self):
        r = self.pagar(self.cliente(self.recep), metodo_pago="TARJETA", monto=40000, tipo_tarjeta="CREDITO", cuotas=3,
                       ultimos_4="4242", codigo_autorizacion="A1", num_voucher_pos="77")
        p = r.json()["pagos"][0]
        self.assertEqual((p["canal_cobro"], p["cuotas"], p["ultimos_4"], p["usuario_registra"]), ("TERMINAL", 3, "4242", "recep"))

    def test_validaciones_con_error_por_campo(self):
        c = self.cliente(self.recep)
        r = self.pagar(c, metodo_pago="TARJETA", monto=1000, ultimos_4="12ab")
        self.assertEqual(r.status_code, 400)
        self.assertIn("ultimos_4", r.json())
        r = self.pagar(c, metodo_pago="EFECTIVO", moneda="USD", monto_moneda_original="50")
        self.assertIn("tipo_cambio", r.json())
        r = self.pagar(c, metodo_pago="EFECTIVO")
        self.assertIn("monto", r.json())
        r = self.pagar(c, metodo_pago="TARJETA", monto=1000, tipo_tarjeta="DEBITO", cuotas=2)
        self.assertIn("cuotas", r.json())

    def test_sobrepago_solo_la_administradora(self):
        r = self.pagar(self.cliente(self.recep), metodo_pago="TRANSFERENCIA", monto=90000)
        self.assertEqual(r.status_code, 400)
        self.assertIn("monto_total", r.json())
        r = self.pagar(self.cliente(self.recep), metodo_pago="TRANSFERENCIA", monto=90000, permitir_sobrepago=True)
        self.assertEqual(r.status_code, 403)
        r = self.pagar(self.cliente(self.admin), metodo_pago="TRANSFERENCIA", monto=90000, permitir_sobrepago=True)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["saldo"]["saldo"], "-10000")

    def test_moneda_extranjera(self):
        c = self.cliente(self.recep)
        c.post("/api/caja/abrir/", {"moneda": "USD"}, format="json")
        r = self.pagar(c, metodo_pago="EFECTIVO", moneda="USD", monto_moneda_original="50", tipo_cambio="950")
        p = r.json()["pagos"][0]
        self.assertEqual((p["monto_total"], p["monto_moneda_original"], p["moneda"]), ("47500", "50.00", "USD"))

    def test_idempotencia_con_clave(self):
        c = self.cliente(self.recep)
        for _ in range(2):
            self.pagar(c, metodo_pago="TRANSFERENCIA", monto=1000, clave_idempotencia="clic-doble")
        self.assertEqual(Pago.objects.count(), 1)

    def test_no_se_crean_ni_editan_pagos_por_el_viewset_generico(self):
        c = self.cliente(self.admin)
        self.assertEqual(c.post("/api/pagos/", {"reserva": self.reserva.pk, "monto_total": 1}, format="json").status_code, 405)
        self.pagar(c, metodo_pago="TRANSFERENCIA", monto=1000)
        pk = Pago.objects.get().pk
        self.assertEqual(c.patch(f"/api/pagos/{pk}/", {"monto_total": 5}, format="json").status_code, 405)
        self.assertEqual(c.get(f"/api/pagos/{pk}/").status_code, 200)

    def test_anular_con_motivo_y_auditoria(self):
        c = self.cliente(self.recep)
        self.pagar(c, metodo_pago="TRANSFERENCIA", monto=1000)
        pk = Pago.objects.get().pk
        r = c.post(f"/api/pagos/{pk}/anular/", {"motivo": "monto mal digitado"}, format="json")
        self.assertEqual((r.status_code, r.json()["estado_pago"]), (200, "ANULADO"))
        self.assertTrue(BitacoraAuditoria.objects.filter(accion_realizada__startswith="ANULAR_PAGO: monto").exists())
        self.assertEqual(self.cuenta(c)["saldo"]["saldo"], "80000")

    def test_comprobante_sigue_funcionando(self):
        c = self.cliente(self.recep)
        j = self.pagar(c, metodo_pago="TRANSFERENCIA", monto=1000).json()
        r = c.get(j["pagos"][0]["url_comprobante"])
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))


class ReembolsoApiTests(BaseApi):
    def setUp(self):
        self.pagar(self.cliente(self.recep), metodo_pago="TRANSFERENCIA", monto=30000)
        self.pago = Pago.objects.get()

    def test_recepcionista_no_reembolsa(self):
        r = self.cliente(self.recep).post(f"/api/pagos/{self.pago.pk}/reembolsar/", {"monto": 1000, "motivo": "x"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_administradora_reembolsa_y_baja_el_saldo(self):
        c = self.cliente(self.admin)
        r = c.post(f"/api/pagos/{self.pago.pk}/reembolsar/", {"monto": 5000, "motivo": "descuento acordado"}, format="json")
        self.assertEqual((r.status_code, r.json()["estado"]), (201, "COMPLETADO"))
        j = self.cuenta(c)
        self.assertEqual((j["saldo"]["reembolsado"], j["saldo"]["saldo"]), ("5000", "55000"))
        p = j["pagos"][0]
        self.assertEqual((p["monto_reembolsado"], p["monto_reembolsable"], p["puede_anular"]), ("5000", "25000", False))
        self.assertEqual(j["reembolsos"][0]["motivo"], "descuento acordado")

    def test_errores(self):
        c = self.cliente(self.admin)
        self.assertEqual(c.post(f"/api/pagos/{self.pago.pk}/reembolsar/", {"monto": 99999, "motivo": "x"}, format="json").status_code, 400)
        self.assertIn("motivo", c.post(f"/api/pagos/{self.pago.pk}/reembolsar/", {"monto": 1}, format="json").json())


class CajaApiTests(BaseApi):
    def test_abrir_consultar_y_cerrar(self):
        c = self.cliente(self.recep)
        r = c.post("/api/caja/abrir/", {"fondo_inicial": 10000}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(c.post("/api/caja/abrir/", {}, format="json").status_code, 400)  # ya hay una abierta
        self.assertEqual(len(c.get("/api/caja/").json()["abiertas"]), 1)
        r = c.post(f"/api/caja/{r.json()['id']}/cerrar/", {"efectivo_contado": 9500, "observaciones": "faltan 500"}, format="json")
        j = r.json()
        self.assertEqual((r.status_code, j["estado"], j["diferencia"]), (200, "CERRADA", "-500.00"))
        self.assertEqual(c.get("/api/caja/").json()["abiertas"], [])
        self.assertEqual(len(c.get("/api/caja/").json()["recientes"]), 1)

    def test_solo_el_dueno_o_la_administradora_cierran(self):
        sid = self.cliente(self.recep).post("/api/caja/abrir/", {}, format="json").json()["id"]
        self.assertEqual(self.cliente(self.otra).post(f"/api/caja/{sid}/cerrar/", {"efectivo_contado": 0}, format="json").status_code, 403)
        self.assertEqual(self.cliente(self.admin).post(f"/api/caja/{sid}/cerrar/", {"efectivo_contado": 0}, format="json").status_code, 200)

    def test_historial_privado(self):
        sid = self.cliente(self.recep).post("/api/caja/abrir/", {}, format="json").json()["id"]
        self.cliente(self.recep).post(f"/api/caja/{sid}/cerrar/", {"efectivo_contado": 0}, format="json")
        self.assertEqual(len(self.cliente(self.otra).get("/api/caja/").json()["recientes"]), 0)
        self.assertEqual(len(self.cliente(self.admin).get("/api/caja/").json()["recientes"]), 1)

    def test_monto_negativo(self):
        c = self.cliente(self.recep)
        sid = c.post("/api/caja/abrir/", {}, format="json").json()["id"]
        self.assertEqual(c.post(f"/api/caja/{sid}/cerrar/", {"efectivo_contado": -5}, format="json").status_code, 400)


class CobroOnlineApiTests(BaseApi):
    def iniciar(self, c, monto=30000):
        return c.post(CUENTA.format(self.reserva.pk) + "cobro-online/", {"monto": monto}, format="json")

    def test_ciclo_completo(self):
        c = self.cliente(self.recep)
        r = self.iniciar(c)
        self.assertEqual(r.status_code, 201)
        j = r.json()
        self.assertTrue(j["simulada"] and j["token"] and j["url"])
        self.assertEqual(self.cuenta(c)["pagos"][0]["estado_pago"], "PENDIENTE")
        resp = c.get("/pagos/retorno/", {"token_ws": j["token"]})
        self.assertEqual(resp.status_code, 302)
        self.assertIn("cobro=PAGADO", resp["Location"])
        self.assertIn(f"reserva={self.reserva.pk}", resp["Location"])
        self.assertEqual(self.cuenta(c)["saldo"]["saldo"], "50000")
        c.post("/pagos/retorno/", {"token_ws": j["token"]})  # recarga: idempotente
        self.assertEqual(Pago.objects.filter(estado_pago=EstadoPago.PAGADO).count(), 1)

    def test_retorno_sin_sesion_no_rompe(self):
        j = self.iniciar(self.cliente(self.recep)).json()
        resp = APIClient().post("/pagos/retorno/", {"token_ws": j["token"]})  # el cliente no tiene sesión
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Pago.objects.get().estado_pago, EstadoPago.PAGADO)
        # sin sesión, la auditoría queda a nombre de quien inició el cobro
        self.assertTrue(BitacoraAuditoria.objects.filter(accion_realizada="COBRO_ONLINE_PAGADO", usuario=self.recep).exists())

    def test_abandono_y_parametros_invalidos(self):
        c = self.cliente(self.recep)
        j = self.iniciar(c).json()
        resp = c.get("/pagos/retorno/", {"TBK_TOKEN": j["token"], "TBK_ORDEN_COMPRA": "x", "TBK_ID_SESION": "y"})
        self.assertIn("cobro=FALLIDO", resp["Location"])
        self.assertIn("cobro=ERROR", c.get("/pagos/retorno/")["Location"])
        self.assertIn("cobro=ERROR", c.get("/pagos/retorno/", {"token_ws": "inventado"})["Location"])

    def test_no_cobra_mas_que_el_saldo(self):
        r = self.iniciar(self.cliente(self.recep), 999999)
        self.assertEqual(r.status_code, 400)
        self.assertIn("monto_total", r.json())

    def test_un_cobro_online_pagado_no_se_anula_pero_se_reembolsa(self):
        c = self.cliente(self.admin)
        c.get("/pagos/retorno/", {"token_ws": self.iniciar(c).json()["token"]})
        pago = Pago.objects.get()
        self.assertEqual(c.post(f"/api/pagos/{pago.pk}/anular/", {}, format="json").status_code, 400)
        r = c.post(f"/api/pagos/{pago.pk}/reembolsar/", {"monto": 10000, "motivo": "cancelación parcial"}, format="json")
        self.assertEqual((r.status_code, r.json()["estado"]), (201, "COMPLETADO"))
        p = self.cuenta(c)["pagos"][0]
        self.assertEqual((p["puede_anular"], p["monto_reembolsable"]), (False, "20000"))
