"""Genera respuestas REALES de la API de cobros como fixtures JSON para las pruebas de contrato del frontend."""
import json, sys
import django; django.setup()
from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from gestion.models import *
from gestion import services_cobros as sc
User = get_user_model()
admin = User.objects.create_superuser("admin", password="x"); recep = User.objects.create_user("recep", password="x")
hab = Habitacion.objects.create(numero="1", tipo_habitacion="DOBLE", capacidad_plazas=2, precio_noche=40000)
h = Huesped(nombres="Ana", apellidos="Pérez", nacionalidad="Chilena", email="a@b.cl", tipo_documento="RUT"); h.asignar_documento("11.111.111-1", "RUT"); h.save()
ini = date.today() + timedelta(days=10)
r = Reserva.objects.create(huesped=h, habitacion=hab, fecha_inicio=ini, fecha_fin=ini + timedelta(days=2), cantidad_huespedes=2, canal_origen="DIRECTA")
srv = ServicioSecundario.objects.create(nombre_producto="Desayuno", categoria=CategoriaServicio.values[0], precio_unitario=4000, stock_disponible=50)
c = ConsumoServicio(reserva=r, servicio=srv, tipo_operacion="VENTA", cantidad=2); c.save(); c.estado = "CONFIRMADO"; c.save()
sc.abrir_caja(recep, "CLP", 10000); sc.abrir_caja(recep, "USD", 0)
sc.registrar_pago_manual(r, metodo="EFECTIVO", usuario=recep, monto=15000)
sc.registrar_pago_manual(r, metodo="TARJETA", usuario=recep, monto=20000, tipo_tarjeta="CREDITO", cuotas=3, ultimos_4="4242", codigo_autorizacion="A1", num_voucher_pos="77")
sc.registrar_pago_manual(r, metodo="EFECTIVO", usuario=recep, moneda="USD", monto_moneda_original=Decimal("20"), tipo_cambio=Decimal("950"))
pt = sc.registrar_pago_manual(r, metodo="TRANSFERENCIA", usuario=recep, monto=10000, banco="Estado", num_operacion="991")
sc.solicitar_reembolso(pt, 3000, "Descuento acordado", admin)
sc.iniciar_cobro_online(r, 5000, recep, "http://t/pagos/retorno/")
out = sys.argv[1]
cl = APIClient(); cl.force_login(recep)
json.dump(cl.get(f"/api/reservas/{r.pk}/cuenta/").json(), open(out + "cuenta_real.json", "w"), ensure_ascii=False, indent=1)
json.dump(cl.get("/api/caja/").json(), open(out + "caja_real.json", "w"), ensure_ascii=False, indent=1)
sid = next(s["id"] for s in cl.get("/api/caja/").json()["abiertas"] if s["moneda"] == "CLP")
cl.post(f"/api/caja/{sid}/cerrar/", {"efectivo_contado": 24500}, format="json")   # esperado 25.000 -> falta 500
json.dump(cl.get("/api/caja/").json(), open(out + "caja_cerrada_real.json", "w"), ensure_ascii=False, indent=1)
print("fixtures generados")
