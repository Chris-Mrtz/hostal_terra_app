"""
Pruebas de carga de Hostal Terra.

Preparación (una vez):
    python manage.py crear_usuarios_prueba      # recep3..recep7 y admin_prueba
    python manage.py cargar_demo                # habitaciones y huéspedes de ejemplo

Ejecución (servidor local con PostgreSQL, DEBUG=False y gunicorn con varios workers):
    locust -f tests/carga/locustfile.py --host http://127.0.0.1:8000

IMPORTANTE: el límite de la API es 3000 peticiones/hora por usuario (DEFAULT_THROTTLE_RATES). Con
muchos usuarios simulados aparecerán 429. Súbalo solo durante la prueba (p. ej. "user": "1000000/hour"),
o la prueba medirá el limitador y no el servidor. `tests/carga/settings_carga.py` ya lo hace (y permite
HTTP sin TLS); úselo con una base de datos aparte:
    export DJANGO_SETTINGS_MODULE=settings_carga PYTHONPATH=tests/carga DEBUG=False
    export DATABASE_URL=postgres://usuario:clave@localhost:5432/hostal_terra_carga
    gunicorn config.wsgi -w 4 -b 127.0.0.1:8765
    locust -f tests/carga/locustfile.py --host http://127.0.0.1:8765 --headless -u 150 -r 15 -t 2m \
        --csv docs/pruebas/locust --html docs/pruebas/locust.html
Protocolo y resultados: docs/plan_y_resultados_pruebas.md.

Variables de entorno opcionales: LOCUST_PASSWORD, LOCUST_ADMIN_USER, LOCUST_ADMIN_PASSWORD.
"""
import os
import random
from datetime import date, timedelta

from locust import HttpUser, between, task
from locust.exception import StopUser

CLAVE = os.environ.get("LOCUST_PASSWORD", "ClaveSegura123")
RECEPCIONISTAS = [(f"recep{n}", CLAVE) for n in range(1, 8)]  # recep1-2 existentes; recep3-7 de prueba
ADMIN = (os.environ.get("LOCUST_ADMIN_USER", "admin_prueba"),
         os.environ.get("LOCUST_ADMIN_PASSWORD", CLAVE))


def iso(d: date) -> str:
    return d.isoformat()


class SesionMixin:
    """Login con CSRF y comprobación de éxito. Si falla, el usuario simulado se detiene."""

    def iniciar_sesion(self, usuario: str, clave: str):
        self.client.get("/login/", name="/login/ [GET]")
        token = self.client.cookies.get("csrftoken")
        if not token:
            raise StopUser()
        # allow_redirects=False: un login correcto responde 302; uno fallido, 200 (y suma al bloqueo).
        with self.client.post(
            "/login/", name="/login/ [POST]", allow_redirects=False, catch_response=True,
            data={"username": usuario, "password": clave, "csrfmiddlewaretoken": token},
        ) as r:
            if r.status_code != 302:
                r.failure(f"login fallido para {usuario}: HTTP {r.status_code}")
                raise StopUser()
        # Django rota el token CSRF al autenticar: hay que leer el nuevo.
        self.h = {"X-CSRFToken": self.client.cookies.get("csrftoken", "")}

    def ids(self, url: str) -> list[int]:
        r = self.client.get(url, name=url.split("?")[0] + " [setup]")
        if r.status_code != 200:
            return []
        return [x["id"] for x in r.json().get("results", [])]


class Recepcionista(SesionMixin, HttpUser):
    """Uso diario del personal: consultas, búsquedas y reservas sin choque."""

    weight = 8
    wait_time = between(1, 3)

    def on_start(self):
        self.iniciar_sesion(*random.choice(RECEPCIONISTAS))
        self.habitaciones = self.ids("/api/habitaciones/")
        self.huespedes = self.ids("/api/huespedes/")
        if not self.habitaciones or not self.huespedes:
            raise StopUser()  # sin datos: ejecute cargar_demo

    def rango(self, dias=14):
        ini = date.today() + timedelta(days=random.randint(0, 30))
        return {"desde": iso(ini), "hasta": iso(ini + timedelta(days=dias))}

    @task(5)
    def listar_reservas(self):
        self.client.get("/api/reservas/")

    @task(3)
    def disponibilidad(self):
        self.client.get("/api/disponibilidad/", params={**self.rango(7), "huespedes": random.randint(1, 3)},
                        name="/api/disponibilidad/")

    @task(2)
    def calendario(self):
        self.client.get("/api/calendario/", params=self.rango(30), name="/api/calendario/")

    @task(2)
    def panel_dia(self):
        self.client.get("/api/panel-dia/")

    @task(2)
    def buscar_huesped(self):
        self.client.get("/api/huespedes/", params={"search": random.choice(["a", "e", "mar", "gon"])},
                        name="/api/huespedes/?search")

    @task(1)
    def crear_y_cancelar_reserva(self):
        """Fechas lejanas y aleatorias: casi nunca chocan. Se cancela después para no ensuciar la BD."""
        ini = date.today() + timedelta(days=random.randint(400, 900))
        with self.client.post("/api/reservas/", name="/api/reservas/ [POST]", headers=self.h,
                              catch_response=True, json={
            "huesped": random.choice(self.huespedes), "habitacion": random.choice(self.habitaciones),
            "fecha_inicio": iso(ini), "fecha_fin": iso(ini + timedelta(days=2)),
            "cantidad_huespedes": 1, "canal_origen": "DIRECTA",
        }) as r:
            if r.status_code == 201:
                r.success()
                self.client.post(f"/api/reservas/{r.json()['id']}/cancelar/",
                                 name="/api/reservas/[id]/cancelar/", headers=self.h)
            elif r.status_code in (400, 409):
                r.success()  # rechazo de regla de negocio = comportamiento correcto
            else:
                r.failure(f"HTTP {r.status_code}")


class Competidor(SesionMixin, HttpUser):
    """
    Estrés de concurrencia: todos piden LA MISMA habitación y fechas. Debe haber a lo más una
    reserva creada (201); el resto debe recibir 400/409 por overbooking. Cualquier 201 repetido
    o un 5xx indica una falla del bloqueo pesimista (select_for_update; requiere PostgreSQL).
    """

    weight = 2
    wait_time = between(0.5, 1.5)
    # Ventana fija y lejana; cambie el año/offset entre ejecuciones para repetir el experimento.
    FECHA = date.today() + timedelta(days=1200 + int(os.environ.get("LOCUST_OFFSET_DIAS", "0")))

    def on_start(self):
        self.iniciar_sesion(*random.choice(RECEPCIONISTAS))
        self.habitaciones = self.ids("/api/habitaciones/")
        self.huespedes = self.ids("/api/huespedes/")
        if not self.habitaciones or not self.huespedes:
            raise StopUser()

    @task
    def pelear_por_la_misma_habitacion(self):
        with self.client.post("/api/reservas/", name="/api/reservas/ [POST competencia]", headers=self.h,
                              catch_response=True, json={
            "huesped": random.choice(self.huespedes), "habitacion": min(self.habitaciones),
            "fecha_inicio": iso(self.FECHA), "fecha_fin": iso(self.FECHA + timedelta(days=2)),
            "cantidad_huespedes": 1, "canal_origen": "DIRECTA",
        }) as r:
            if r.status_code in (201, 400, 409):
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")


class Administradora(SesionMixin, HttpUser):
    """Reportes (agregaciones pesadas, solo ADMIN) y catálogos."""

    weight = 1
    wait_time = between(3, 8)

    def on_start(self):
        self.iniciar_sesion(*ADMIN)

    @task(3)
    def reporte_mensual(self):
        hoy = date.today()
        self.client.get("/api/reportes/", name="/api/reportes/", params={
            "desde": iso(hoy - timedelta(days=30)), "hasta": iso(hoy),
            "comparar_desde": iso(hoy - timedelta(days=61)), "comparar_hasta": iso(hoy - timedelta(days=31)),
        })

    @task(1)
    def reporte_anual(self):
        hoy = date.today()
        self.client.get("/api/reportes/", name="/api/reportes/ (anual)",
                        params={"desde": iso(hoy - timedelta(days=365)), "hasta": iso(hoy)})

    @task(1)
    def exportar_csv(self):
        hoy = date.today()
        self.client.get("/api/reportes/exportar/", name="/api/reportes/exportar/ csv",
                        params={"formato": "csv", "desde": iso(hoy - timedelta(days=30)), "hasta": iso(hoy)})

    @task(1)
    def auditoria(self):
        self.client.get("/api/auditoria/")


class CompetidorStock(SesionMixin, HttpUser):
    """
    Muchas recepcionistas venden a la vez el mismo producto con stock limitado (CU-05).
    Esperado: se confirman exactamente tantas ventas como unidades había y el stock nunca queda negativo
    (bloqueo select_for_update sobre la fila del servicio). Solo corre si se indica el servicio:
        LOCUST_SERVICIO_ID=<id> locust -f tests/carga/locustfile.py CompetidorStock ...
    """

    SERVICIO = os.environ.get("LOCUST_SERVICIO_ID")
    weight = 1 if SERVICIO else 0  # sin LOCUST_SERVICIO_ID no participa en la mezcla normal
    wait_time = between(0.1, 0.5)

    def on_start(self):
        if not self.SERVICIO:
            raise StopUser()
        self.iniciar_sesion(*random.choice(RECEPCIONISTAS))

    @task
    def vender_la_ultima_unidad(self):
        with self.client.post("/api/consumos/", name="/api/consumos/ [POST competencia stock]", headers=self.h,
                              catch_response=True, json={"servicio": int(self.SERVICIO), "cantidad": 1,
                                                         "tipo_operacion": "VENTA"}) as r:
            if r.status_code in (201, 400):  # 400 = "Stock insuficiente": rechazo correcto
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")
