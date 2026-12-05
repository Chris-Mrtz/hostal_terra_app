"""Pruebas de la capa de servicios de cobros (caja, pagos, reembolsos y cobro online)."""
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from .. import reportes, services, services_cobros as sc
from ..models import (
    BitacoraAuditoria, EstadoPago, EstadoReembolso, EstadoReserva, Habitacion, Huesped, MetodoPago, Moneda,
    OperacionPasarela, Pago, Reserva, TransaccionPasarela,
)
from ..pasarelas_pago import (
    PasarelaError, PasarelaSimulada, ResultadoConfirmacion, TipoRetorno, WebpayPlusPasarela, obtener_pasarela,
)

User = get_user_model()
URL_RETORNO = "https://hostal.test/pago/retorno"


class BaseCobros(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = User.objects.create_user("cajera", password="x")
        cls.hab = Habitacion.objects.create(numero="1", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=40000)
        huesped = Huesped(nombres="Ana", apellidos="Test", nacionalidad="Chile", email="a@b.cl", tipo_documento="RUT")
        huesped.asignar_documento("11.111.111-1", "RUT")
        huesped.save()
        cls.huesped = huesped

    def setUp(self):
        inicio = date.today() + timedelta(days=10)
        # 2 noches x $40.000 = $80.000 de alojamiento
        self.reserva = Reserva.objects.create(
            huesped=self.huesped, habitacion=self.hab, fecha_inicio=inicio,
            fecha_fin=inicio + timedelta(days=2), cantidad_huespedes=2, canal_origen="DIRECTA",
        )

    def saldo(self):
        return services.saldo_reserva(self.reserva)["saldo"]


# ===========================================================================
class CajaTests(BaseCobros):
    def test_abrir_y_cerrar_con_cuadre(self):
        caja = sc.abrir_caja(self.usuario, fondo_inicial=10000)
        sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.EFECTIVO, usuario=self.usuario, monto=20000)
        res = sc.resumen_caja(caja)
        self.assertEqual(res["efectivo_esperado"], 30000)
        self.assertEqual(res["cantidad_cobros"], 1)
        sc.cerrar_caja(caja, self.usuario, 29000, "faltó una moneda")
        self.assertEqual(caja.diferencia, Decimal("-1000"))
        self.assertEqual(caja.estado, "CERRADA")

    def test_una_sola_caja_abierta_por_moneda(self):
        sc.abrir_caja(self.usuario)
        with self.assertRaises(ValidationError):
            sc.abrir_caja(self.usuario)
        sc.abrir_caja(self.usuario, moneda=Moneda.USD)  # otra moneda: sí

    def test_no_se_cierra_dos_veces_ni_con_monto_negativo(self):
        caja = sc.abrir_caja(self.usuario)
        with self.assertRaises(ValidationError):
            sc.cerrar_caja(caja, self.usuario, -1)
        sc.cerrar_caja(caja, self.usuario, 0)
        with self.assertRaises(ValidationError):
            sc.cerrar_caja(caja, self.usuario, 0)

    def test_se_audita(self):
        caja = sc.abrir_caja(self.usuario)
        sc.cerrar_caja(caja, self.usuario, 0)
        acciones = set(BitacoraAuditoria.objects.values_list("accion_realizada", flat=True))
        self.assertTrue({"ABRIR_CAJA", "CERRAR_CAJA"} <= acciones)


# ===========================================================================
class PagoManualTests(BaseCobros):
    def test_efectivo_usa_la_caja_abierta(self):
        caja = sc.abrir_caja(self.usuario)
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.EFECTIVO, usuario=self.usuario, monto=30000)
        self.assertEqual(pago.sesion_caja, caja)
        self.assertEqual(pago.estado_pago, EstadoPago.PAGADO)
        self.assertEqual(self.saldo(), 50000)

    @override_settings(CAJA_OBLIGATORIA=True)
    def test_efectivo_sin_caja_si_es_obligatoria(self):
        with self.assertRaises(ValidationError):
            sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.EFECTIVO, usuario=self.usuario, monto=1000)

    def test_tarjeta_en_terminal(self):
        pago = sc.registrar_pago_manual(
            self.reserva, metodo=MetodoPago.TARJETA, usuario=self.usuario, monto=40000,
            tipo_tarjeta="CREDITO", cuotas=3, ultimos_4="4242", codigo_autorizacion="A1", num_voucher_pos="77",
        )
        self.assertEqual(pago.canal_cobro, "TERMINAL")
        self.assertEqual(pago.cuotas, 3)

    def test_debito_no_admite_cuotas(self):
        with self.assertRaises(ValidationError):
            sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TARJETA, usuario=self.usuario, monto=1000,
                                     tipo_tarjeta="DEBITO", cuotas=2)

    def test_no_permite_pagar_mas_que_el_saldo(self):
        with self.assertRaises(ValidationError):
            sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=80001)
        sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=80001,
                                 permitir_sobrepago=True)

    def test_moneda_extranjera_calcula_el_equivalente_en_clp(self):
        sc.abrir_caja(self.usuario, moneda=Moneda.USD)
        pago = sc.registrar_pago_manual(
            self.reserva, metodo=MetodoPago.EFECTIVO, usuario=self.usuario, moneda=Moneda.USD,
            monto_moneda_original=50, tipo_cambio=Decimal("950"),
        )
        self.assertEqual(pago.monto_total, 47500)
        self.assertEqual(pago.sesion_caja.moneda, Moneda.USD)
        self.assertEqual(self.saldo(), 80000 - 47500)

    def test_moneda_extranjera_exige_tipo_de_cambio(self):
        with self.assertRaises(ValidationError):
            sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario,
                                     moneda=Moneda.USD, monto_moneda_original=50)

    def test_idempotencia(self):
        args = dict(metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=10000, clave_idempotencia="k1")
        a = sc.registrar_pago_manual(self.reserva, **args)
        b = sc.registrar_pago_manual(self.reserva, **args)
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(Pago.objects.count(), 1)

    def test_campos_no_permitidos(self):
        with self.assertRaises(TypeError):
            sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.EFECTIVO, usuario=self.usuario, monto=1,
                                     estado_pago="ANULADO")

    def test_reserva_cancelada(self):
        Reserva.objects.filter(pk=self.reserva.pk).update(estado_reserva=EstadoReserva.CANCELADA)
        self.reserva.refresh_from_db()
        with self.assertRaises(ValidationError):
            sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=1000)


# ===========================================================================
class AnulacionTests(BaseCobros):
    def test_anular_es_idempotente(self):
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=10000)
        sc.anular_pago(pago, self.usuario, "error de digitación")
        sc.anular_pago(pago, self.usuario)
        pago.refresh_from_db()
        self.assertEqual(pago.estado_pago, EstadoPago.ANULADO)
        self.assertEqual(self.saldo(), 80000)

    def test_no_anula_si_tiene_reembolsos(self):
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=10000)
        sc.solicitar_reembolso(pago, 1000, "ajuste", self.usuario)
        with self.assertRaises(ValidationError):
            sc.anular_pago(pago, self.usuario)

    def test_no_anula_efectivo_de_una_caja_cerrada(self):
        caja = sc.abrir_caja(self.usuario)
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.EFECTIVO, usuario=self.usuario, monto=10000)
        sc.cerrar_caja(caja, self.usuario, 10000)
        with self.assertRaises(ValidationError):
            sc.anular_pago(pago, self.usuario)


# ===========================================================================
class ReembolsoTests(BaseCobros):
    def test_reembolso_manual_se_completa_y_descuenta_el_saldo(self):
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=30000)
        r = sc.solicitar_reembolso(pago, 5000, "descuento acordado", self.usuario)
        self.assertEqual(r.estado, EstadoReembolso.COMPLETADO)
        datos = services.saldo_reserva(self.reserva)
        self.assertEqual((datos["pagado"], datos["reembolsado"], datos["saldo"]), (25000, 5000, 55000))
        self.assertEqual(pago.monto_reembolsable(), 25000)

    def test_no_reembolsa_mas_de_lo_cobrado(self):
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=10000)
        sc.solicitar_reembolso(pago, 6000, "x", self.usuario)
        with self.assertRaises(ValidationError):
            sc.solicitar_reembolso(pago, 5000, "x", self.usuario)

    def test_exige_motivo(self):
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=10000)
        with self.assertRaises(ValidationError):
            sc.solicitar_reembolso(pago, 1000, "  ", self.usuario)

    def test_reembolso_en_efectivo_afecta_el_cuadre_de_caja(self):
        caja = sc.abrir_caja(self.usuario, fondo_inicial=0)
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.EFECTIVO, usuario=self.usuario, monto=20000)
        sc.solicitar_reembolso(pago, 4000, "devolución", self.usuario)
        self.assertEqual(sc.resumen_caja(caja)["efectivo_esperado"], 16000)

    def test_reembolso_parcial_en_dolares_es_proporcional(self):
        sc.abrir_caja(self.usuario, moneda=Moneda.USD)
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.EFECTIVO, usuario=self.usuario, moneda=Moneda.USD,
                                        monto_moneda_original=100, tipo_cambio=Decimal("400"))  # 40.000 CLP
        r = sc.solicitar_reembolso(pago, 10000, "devolución parcial", self.usuario)
        self.assertEqual(r.monto_moneda_original, Decimal("25.00"))


# ===========================================================================
class CobroOnlineTests(BaseCobros):
    def iniciar(self, monto=30000, **kw):
        return sc.iniciar_cobro_online(self.reserva, monto, self.usuario, URL_RETORNO, **kw)

    def test_flujo_exitoso(self):
        cobro = self.iniciar()
        self.assertEqual(cobro.pago.estado_pago, EstadoPago.PENDIENTE)
        self.assertEqual(cobro.pago.canal_cobro, "ONLINE")
        self.assertTrue(cobro.url.startswith("https://"))
        self.assertEqual(self.saldo(), 80000)  # pendiente no descuenta
        pago = sc.procesar_retorno_cobro_online({"token_ws": cobro.token}, self.usuario)
        self.assertEqual(pago.estado_pago, EstadoPago.PAGADO)
        self.assertEqual((pago.ultimos_4, pago.tipo_tarjeta, pago.codigo_autorizacion), ("6623", "CREDITO", "123456"))
        self.assertEqual(self.saldo(), 50000)
        ops = list(TransaccionPasarela.objects.filter(pago=pago).values_list("operacion", flat=True))
        self.assertCountEqual(ops, [OperacionPasarela.CREAR, OperacionPasarela.CONFIRMAR])

    def test_recargar_la_pagina_de_retorno_no_duplica(self):
        cobro = self.iniciar()
        sc.procesar_retorno_cobro_online({"token_ws": cobro.token})
        sc.procesar_retorno_cobro_online({"token_ws": cobro.token})
        self.assertEqual(TransaccionPasarela.objects.filter(operacion=OperacionPasarela.CONFIRMAR).count(), 1)
        self.assertEqual(self.saldo(), 50000)

    def test_idempotencia_al_iniciar(self):
        a = self.iniciar(clave_idempotencia="abc")
        b = self.iniciar(clave_idempotencia="abc")
        self.assertEqual((a.pago.pk, a.token, a.url), (b.pago.pk, b.token, b.url))
        with self.assertRaises(ValidationError):
            self.iniciar(monto=1000, clave_idempotencia="abc")  # misma clave, otros datos

    @override_settings(PASARELA_MOCK_FORZAR_RECHAZO=True)
    def test_rechazo_marca_fallido(self):
        cobro = self.iniciar()
        pago = sc.procesar_retorno_cobro_online({"token_ws": cobro.token})
        self.assertEqual(pago.estado_pago, EstadoPago.FALLIDO)
        self.assertEqual(self.saldo(), 80000)

    def test_abandono_y_timeout(self):
        c1 = self.iniciar(10000)
        p1 = sc.procesar_retorno_cobro_online({"TBK_TOKEN": c1.token, "TBK_ORDEN_COMPRA": "x", "TBK_ID_SESION": "y"})
        self.assertEqual(p1.estado_pago, EstadoPago.FALLIDO)
        c2 = self.iniciar(10000)
        orden = TransaccionPasarela.objects.get(pago=c2.pago, operacion=OperacionPasarela.CREAR).orden_compra
        p2 = sc.procesar_retorno_cobro_online({"TBK_ORDEN_COMPRA": orden, "TBK_ID_SESION": "y"})
        self.assertEqual(p2.estado_pago, EstadoPago.FALLIDO)

    def test_error_de_comunicacion_al_crear_deja_el_pago_fallido_y_la_bitacora(self):
        with mock.patch.object(PasarelaSimulada, "crear", side_effect=PasarelaError("sin red", codigo="503")):
            with self.assertRaises(ValidationError):
                self.iniciar()
        pago = Pago.objects.get()
        self.assertEqual(pago.estado_pago, EstadoPago.FALLIDO)
        self.assertTrue(TransaccionPasarela.objects.filter(pago=pago, exitosa=False).exists())

    def test_error_al_confirmar_deja_pendiente_y_conserva_la_bitacora(self):
        cobro = self.iniciar()
        with mock.patch.object(PasarelaSimulada, "confirmar", side_effect=PasarelaError("timeout")):
            with self.assertRaises(ValidationError):
                sc.procesar_retorno_cobro_online({"token_ws": cobro.token})
        cobro.pago.refresh_from_db()
        self.assertEqual(cobro.pago.estado_pago, EstadoPago.PENDIENTE)
        self.assertTrue(TransaccionPasarela.objects.filter(operacion=OperacionPasarela.CONFIRMAR, exitosa=False).exists())

    def test_monto_distinto_se_revierte(self):
        cobro = self.iniciar(30000)
        distinto = ResultadoConfirmacion(True, 99999, "o", "0", "1", "6623", "CREDITO", 1)
        with mock.patch.object(PasarelaSimulada, "confirmar", return_value=distinto), \
                mock.patch.object(PasarelaSimulada, "reembolsar") as revertir:
            with self.assertRaises(ValidationError):
                sc.procesar_retorno_cobro_online({"token_ws": cobro.token})
        revertir.assert_called_once()
        cobro.pago.refresh_from_db()
        self.assertEqual(cobro.pago.estado_pago, EstadoPago.FALLIDO)

    def test_no_cobra_mas_que_el_saldo_ni_en_reserva_cancelada(self):
        with self.assertRaises(ValidationError):
            self.iniciar(80001)
        Reserva.objects.filter(pk=self.reserva.pk).update(estado_reserva=EstadoReserva.CANCELADA)
        self.reserva.refresh_from_db()
        with self.assertRaises(ValidationError):
            self.iniciar(1000)

    def test_expirar_cobros_abandonados(self):
        cobro = self.iniciar()
        Pago.objects.filter(pk=cobro.pago.pk).update(fecha_pago=cobro.pago.fecha_pago - timedelta(hours=1))
        self.assertEqual(sc.expirar_cobros_pendientes(), 1)
        cobro.pago.refresh_from_db()
        self.assertEqual(cobro.pago.estado_pago, EstadoPago.FALLIDO)
        self.assertEqual(sc.expirar_cobros_pendientes(), 0)

    def test_reembolso_de_un_cobro_online_pasa_por_la_pasarela(self):
        cobro = self.iniciar(30000)
        pago = sc.procesar_retorno_cobro_online({"token_ws": cobro.token})
        r = sc.solicitar_reembolso(pago, 10000, "cancelación parcial", self.usuario)
        self.assertEqual(r.estado, EstadoReembolso.COMPLETADO)
        self.assertTrue(r.referencia_proveedor.startswith("SIMREF"))
        self.assertTrue(TransaccionPasarela.objects.filter(operacion=OperacionPasarela.REEMBOLSO, exitosa=True).exists())
        with self.assertRaises(ValidationError):  # un cobro online pagado no se anula
            sc.anular_pago(pago, self.usuario)

    def test_reembolso_online_sin_respuesta_queda_pendiente_y_se_reintenta(self):
        cobro = self.iniciar(30000)
        pago = sc.procesar_retorno_cobro_online({"token_ws": cobro.token})
        with mock.patch.object(PasarelaSimulada, "reembolsar", side_effect=PasarelaError("sin red")):
            with self.assertRaises(ValidationError):
                sc.solicitar_reembolso(pago, 10000, "x", self.usuario)
        r = pago.reembolsos.get()
        self.assertEqual(r.estado, EstadoReembolso.PENDIENTE)
        self.assertEqual(pago.monto_reembolsable(), 20000)  # el monto queda reservado
        sc.reintentar_reembolso(r, self.usuario)
        r.refresh_from_db()
        self.assertEqual(r.estado, EstadoReembolso.COMPLETADO)


# ===========================================================================
class PasarelaTests(TestCase):
    def test_interpretar_retorno(self):
        i = PasarelaSimulada.interpretar_retorno
        self.assertEqual(i({"token_ws": "T"}).tipo, TipoRetorno.CONFIRMAR)
        self.assertEqual(i({"TBK_TOKEN": "T", "TBK_ORDEN_COMPRA": "O"}).tipo, TipoRetorno.ABANDONO)
        self.assertEqual(i({"token_ws": "T", "TBK_TOKEN": "T"}).tipo, TipoRetorno.ABANDONO)  # error de formulario
        self.assertEqual(i({"TBK_ORDEN_COMPRA": "O"}).tipo, TipoRetorno.TIMEOUT)
        with self.assertRaises(PasarelaError):
            i({})

    def test_fabrica(self):
        self.assertIsInstance(obtener_pasarela(), PasarelaSimulada)
        self.assertIsInstance(obtener_pasarela("WEBPAY_PLUS"), WebpayPlusPasarela)
        with self.assertRaises(Exception):
            obtener_pasarela("INEXISTENTE")

    def test_webpay_traduce_la_respuesta_del_sdk_sin_guardar_la_tarjeta(self):
        respuesta = {"vci": "TSY", "amount": 30000, "status": "AUTHORIZED", "buy_order": "HT1abc", "session_id": "S1",
                     "card_detail": {"card_number": "6623"}, "accounting_date": "0522",
                     "transaction_date": "2026-11-14T10:00:00Z", "authorization_code": "1213",
                     "payment_type_code": "VD", "response_code": 0, "installments_number": 0}
        tx = mock.Mock()
        tx.commit.return_value = respuesta
        pasarela = WebpayPlusPasarela()
        pasarela._tx = tx
        res = pasarela.confirmar("tok")
        self.assertTrue(res.aprobado)
        self.assertEqual((res.tipo_tarjeta, res.ultimos_4, res.monto, res.cuotas), ("DEBITO", "6623", 30000, 1))
        self.assertNotIn("card", res.resumen)

    def test_webpay_rechazado(self):
        tx = mock.Mock()
        tx.commit.return_value = {"amount": 1000, "status": "FAILED", "response_code": -1, "buy_order": "o"}
        pasarela = WebpayPlusPasarela()
        pasarela._tx = tx
        self.assertFalse(pasarela.confirmar("tok").aprobado)

    def test_webpay_reembolso_tipos(self):
        pasarela = WebpayPlusPasarela()
        pasarela._tx = mock.Mock()
        pasarela._tx.refund.return_value = {"type": "REVERSED"}
        self.assertTrue(pasarela.reembolsar("t", 100).exitoso)
        pasarela._tx.refund.return_value = {"type": "NULLIFIED", "response_code": 0, "authorization_code": "9"}
        self.assertTrue(pasarela.reembolsar("t", 100).exitoso)
        pasarela._tx.refund.return_value = {"type": "NULLIFIED", "response_code": -1}
        self.assertFalse(pasarela.reembolsar("t", 100).exitoso)


# ===========================================================================
class ReportesTests(BaseCobros):
    def test_ingresos_netos_de_reembolsos(self):
        pago = sc.registrar_pago_manual(self.reserva, metodo=MetodoPago.TRANSFERENCIA, usuario=self.usuario, monto=30000)
        sc.solicitar_reembolso(pago, 5000, "ajuste", self.usuario)
        hoy = date.today()
        r = reportes.calcular(hoy - timedelta(days=1), hoy + timedelta(days=1))
        self.assertEqual(r["ingresos_alojamiento"], 25000)
        self.assertEqual(r["reembolsos_total"], 5000)
        self.assertEqual(sum(m["total"] for m in r["ingresos_por_mes"]), 25000)

    def test_visitantes_por_nacionalidad_solo_cuenta_checkins_reales_del_periodo(self):
        hoy = timezone.localdate()
        checkin = timezone.now()
        Reserva.objects.filter(pk=self.reserva.pk).update(
            estado_reserva=EstadoReserva.CHECKIN, fecha_checkin=checkin
        )

        def crear_visita(numero_habitacion, nacionalidad, estado, fecha_checkin):
            huesped = Huesped.objects.create(
                nombres="Huésped", apellidos=numero_habitacion,
                nacionalidad=nacionalidad, email=f"{numero_habitacion}@test.cl",
            )
            habitacion = Habitacion.objects.create(
                numero=numero_habitacion, tipo_habitacion="DOBLE",
                capacidad_plazas=2, precio_noche=40000,
            )
            reserva = Reserva.objects.create(
                huesped=huesped, habitacion=habitacion, fecha_inicio=hoy,
                fecha_fin=hoy + timedelta(days=1), cantidad_huespedes=1,
            )
            Reserva.objects.filter(pk=reserva.pk).update(
                estado_reserva=estado, fecha_checkin=fecha_checkin
            )

        crear_visita("2", "Argentina", EstadoReserva.CHECKOUT, checkin)
        crear_visita("3", "Chile", EstadoReserva.CHECKOUT, checkin)
        crear_visita("4", "Brasil", EstadoReserva.PENDIENTE, None)
        crear_visita("5", "Uruguay", EstadoReserva.CHECKOUT, checkin - timedelta(days=1))

        reporte = reportes.calcular(hoy, hoy)

        self.assertEqual(
            reporte["nacionalidades_visitantes"],
            [
                {"nacionalidad": "Chile", "cantidad": 2, "porcentaje": 66.7},
                {"nacionalidad": "Argentina", "cantidad": 1, "porcentaje": 33.3},
            ],
        )
        csv = reportes.exportar_csv(reporte).decode("utf-8-sig")
        self.assertIn("Visitas por nacionalidad (check-in realizado)", csv)
        self.assertIn("Chile;2;66.7", csv)
