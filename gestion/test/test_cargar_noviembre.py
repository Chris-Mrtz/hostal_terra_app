"""Pruebas del comando cargar_noviembre: reservas de noviembre (completadas) y de diciembre (futuras)."""
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from ..management.commands.cargar_noviembre import (
    DOMINIO_DICIEMBRE, DOMINIO_HUESPED, RESERVAS, RESERVAS_DICIEMBRE,
)
from ..models import (
    CanalOrigen, DocumentoHuesped, EstadoPago, EstadoReserva, Habitacion, Huesped, Pago, Reserva, TipoHabitacion,
)


def _ejecutar(*args):
    salida = StringIO()
    call_command("cargar_noviembre", *args, stdout=salida)
    return salida.getvalue()


class CargarDiciembreTests(TestCase):
    def test_carga_noviembre_y_diciembre(self):
        _ejecutar()

        self.assertEqual(Reserva.objects.filter(huesped__email__iendswith=DOMINIO_HUESPED).count(), len(RESERVAS))
        diciembre = Reserva.objects.filter(huesped__email__iendswith=DOMINIO_DICIEMBRE)
        self.assertEqual(diciembre.count(), 12)
        self.assertEqual(len(RESERVAS_DICIEMBRE), 12)

    def test_las_de_diciembre_son_futuras_sin_checkin_ni_checkout(self):
        _ejecutar()

        for r in Reserva.objects.filter(huesped__email__iendswith=DOMINIO_DICIEMBRE):
            self.assertEqual((r.fecha_inicio.year, r.fecha_inicio.month), (2026, 12))
            self.assertEqual((r.fecha_fin.year, r.fecha_fin.month), (2026, 12))
            self.assertIn(r.estado_reserva, (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA))
            self.assertIsNone(r.fecha_checkin)
            self.assertIsNone(r.fecha_checkout)

    def test_anticipos_son_parciales_y_pagados(self):
        _ejecutar()

        pagos = Pago.objects.filter(reserva__huesped__email__iendswith=DOMINIO_DICIEMBRE)
        self.assertTrue(pagos.exists())
        for pago in pagos:
            self.assertEqual(pago.estado_pago, EstadoPago.PAGADO)
            self.assertLess(pago.monto_total, pago.reserva.total_alojamiento)
            self.assertNotEqual(pago.metodo_pago, "EFECTIVO")  # el efectivo exigiría caja abierta

    def test_ejecutar_dos_veces_no_duplica(self):
        _ejecutar()
        segunda = _ejecutar()

        self.assertIn("ya están cargadas", segunda)
        self.assertEqual(Huesped.objects.filter(email__iendswith=DOMINIO_DICIEMBRE).count(), 12)

    def test_si_noviembre_ya_esta_cargado_agrega_solo_diciembre(self):
        _ejecutar()
        huespedes = Huesped.objects.filter(email__iendswith=DOMINIO_DICIEMBRE)
        reservas = Reserva.objects.filter(huesped__in=huespedes)
        Pago.objects.filter(reserva__in=reservas).delete()  # mismo orden que usa --eliminar
        DocumentoHuesped.objects.filter(huesped__in=huespedes).delete()
        reservas.delete()
        huespedes.delete()
        antes = Reserva.objects.count()

        _ejecutar()

        self.assertEqual(Reserva.objects.count(), antes + 12)
        self.assertEqual(Reserva.objects.filter(huesped__email__iendswith=DOMINIO_HUESPED).count(), len(RESERVAS))

    def test_choque_con_otra_reserva_no_carga_nada(self):
        # Una reserva real ocupa la 102 el 13 de diciembre: diciembre choca y tampoco debe cargarse noviembre.
        from datetime import date

        hab = Habitacion.objects.create(numero="102", tipo_habitacion=TipoHabitacion.MATRIMONIAL, capacidad_plazas=2, precio_noche=42990)
        real = Huesped(nombres="Real", apellidos="Cliente", tipo_documento="PASAPORTE", nacionalidad="Chile",
                       email="real@cliente.cl", consentimiento_ley=True)
        real.asignar_documento("AB1234567", "PASAPORTE")
        real.save()
        Reserva(huesped=real, habitacion=hab, fecha_inicio=date(2026, 12, 13), fecha_fin=date(2026, 12, 14),
                canal_origen=CanalOrigen.DIRECTA, cantidad_huespedes=1).save()

        with self.assertRaises(CommandError):
            _ejecutar()

        self.assertFalse(Huesped.objects.filter(email__iendswith=DOMINIO_HUESPED).exists())
        self.assertFalse(Huesped.objects.filter(email__iendswith=DOMINIO_DICIEMBRE).exists())

    def test_eliminar_borra_noviembre_y_diciembre_sin_tocar_otros_datos(self):
        _ejecutar()
        otros_antes = Habitacion.objects.count()

        call_command("cargar_noviembre", "--eliminar", "--si", stdout=StringIO())

        self.assertFalse(Huesped.objects.filter(email__iendswith=DOMINIO_HUESPED).exists())
        self.assertFalse(Huesped.objects.filter(email__iendswith=DOMINIO_DICIEMBRE).exists())
        self.assertFalse(Reserva.objects.exists())
        self.assertEqual(Habitacion.objects.count(), otros_antes)  # las habitaciones reales se conservan
