# Hostal Terra — Sistema de Gestión Integral

Sistema web para la gestión de un hostal: reservas con anti-overbooking, huéspedes con datos
personales cifrados, habitaciones, check-in/check-out con firma, cobros (efectivo, tarjeta,
transferencia y pago en línea), caja, reportes, portal del huésped y sincronización con
Booking.com.

Proyecto de Título — INACAP Punta Arenas.

- **Producción:** <https://hostal-terra-app.onrender.com/login/> (plan gratuito: la primera carga puede tardar ~1 min).
- **Diseño de la solución:** [`diseño_de_la_solucion.md`](diseño_de_la_solucion.md) (arquitectura 4+1, interfaces, modelo de datos y seguridad).
- **Plan y resultados de pruebas:** [`docs/plan_y_resultados_pruebas.md`](docs/plan_y_resultados_pruebas.md).

## Tecnologías

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12, Django 5.2, Django REST Framework |
| Frontend | React 18 + Vite + Bootstrap 5 (compilado en `static/app/`) |
| Base de datos | PostgreSQL (producción) · SQLite (desarrollo rápido) |
| Seguridad | AES-256-GCM (`cryptography`), Argon2id, HMAC-SHA256 |
| Otros | ReportLab (PDF), WhiteNoise (estáticos), gunicorn, Transbank SDK (Webpay Plus) |
| Pruebas | `django.test`, pytest, coverage, Locust (carga) |

## Requisitos previos

- Python **3.12** (la versión de `runtime.txt`, la misma de Render).
- Git.
- Opcional: PostgreSQL 14 o superior (sin él se usa SQLite automáticamente).
- Opcional: Node.js 18 o superior, solo si va a modificar el frontend.

## Instalación paso a paso

### 1. Clonar el repositorio

```bash
git clone https://github.com/Chris-Mrtz/hostal_terra_app.git
cd hostal_terra_app
```

### 2. Crear el entorno virtual e instalar las dependencias

```bash
python3.12 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt      # o requirements-dev.txt para incluir las herramientas de prueba
```

### 3. Configurar las variables de entorno

```bash
cp .env.example .env
```

Edite `.env`. Para desarrollo basta con `DEBUG=True` y una `SECRET_KEY` cualquiera; las demás
tienen valores por defecto.

| Variable | Obligatoria en producción | Descripción |
|---|---|---|
| `DEBUG` | — (debe ser `False`) | `True` solo en desarrollo. Con `False` se activan HTTPS, HSTS y cookies seguras. |
| `SECRET_KEY` | Sí | Clave de Django. Generar: `python -c "import secrets;print(secrets.token_urlsafe(50))"` |
| `ALLOWED_HOSTS` | Sí | Dominios permitidos, separados por coma. |
| `DATABASE_URL` | Sí | `postgres://usuario:clave@host:5432/hostal_terra`. Vacía = SQLite local. |
| `FIELD_ENCRYPTION_KEY` | Sí | Clave AES-256 (32 bytes en base64 urlsafe). Generar: `python -c "import os,base64;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`. En desarrollo puede quedar vacía. **Si se pierde, los documentos cifrados no se recuperan.** |
| `BOOKING_WEBHOOK_SECRET` | Si usa el webhook | Secreto HMAC del webhook de Booking.com. Vacía = el webhook responde 503. |
| `NUM_PROXIES` | Sí (Render: `1`) | Proxies delante de la app, para obtener la IP real del cliente. |
| `HUESPED_RETENCION_DIAS` | No (365) | Días de retención de datos personales (Ley N° 21.719). |
| `ARCHIVO_MAX_MB` | No (5) | Tamaño máximo de escaneos, firmas y fotos. |
| `BOOKING_API_MOCK_FORZAR_ERROR` | No (`False`) | `True` simula una caída de Booking.com (HTTP 503) para la demostración. |
| `CSRF_TRUSTED_ORIGINS` | Si hay dominio propio | Orígenes HTTPS de confianza. |

### 4. (Opcional) Crear la base PostgreSQL

```bash
createdb hostal_terra
# en .env: DATABASE_URL=postgres://postgres:clave@localhost:5432/hostal_terra
```

### 5. Crear las tablas, el caché y la administradora

```bash
python manage.py migrate
python manage.py createcachetable     # el límite de intentos de login usa el caché en BD
python manage.py createsuperuser      # queda con rol ADMIN
```

### 6. (Opcional) Cargar datos de demostración

```bash
python manage.py cargar_demo                 # habitaciones D-*, huéspedes @demo.hostalterra.cl, reservas y pagos
python manage.py cargar_demo --reiniciar     # los recrea
python manage.py cargar_demo --eliminar --si # borra solo los datos de demostración
```

### 7. Ejecutar

```bash
python manage.py runserver
```

Abra <http://127.0.0.1:8000/login/>. Tras iniciar sesión, la aplicación está en `/app/` y el
panel de administración de Django en `/admin/`.

### 8. Verificar la instalación

```bash
python manage.py check                 # sin problemas
python manage.py test gestion          # la suite completa debe pasar
```

## Uso

| Rol | Cómo se crea | Acceso |
|---|---|---|
| Administradora (`ADMIN`) | `createsuperuser`, o aprobando una solicitud y asignando el rol | Todo: reportes, usuarios, auditoría, habitaciones, catálogo y borrados |
| Recepcionista (`RECEPCIONISTA`) | Se registra en `/registro/`; la cuenta queda inactiva hasta que la administradora la aprueba en **Usuarios** | Calendario, reservas, huéspedes, cobros y caja |
| Visitante | No tiene cuenta | Sitio público (`/`): habitaciones, precios, ubicación, contacto y solicitud de reserva |
| Huésped | No tiene cuenta | Portal por enlace firmado (`/portal/<token>/`): check-in digital antes de la llegada; catálogo y, ya alojado, pedidos |

El enlace personal se envía al confirmar una reserva que llega dentro de los próximos
`CHECKIN_DIAS_ANTICIPACION` días. Para el resto, programe diariamente
`python manage.py enviar_enlaces_checkin` y configure el correo saliente en `.env`.
`/portal/` sin token muestra cómo obtener el enlace; el huésped debe abrir la URL completa
recibida por correo o entregada por recepción.

Pantallas: Calendario y disponibilidad, Reservas (con la cuenta de cobros y el enlace de check-in en línea),
Huéspedes (con anonimización), Habitaciones, Servicios (punto de venta, solicitudes del portal, arriendos, historial
y catálogo), Caja, Panel del día, Reportes, Usuarios y Auditoría. El menú muestra alertas de reservas nuevas,
llegadas de hoy y solicitudes pendientes.

## Sitio público y panel del personal

Una sola app React (React Router) con dos zonas separadas por el servidor:

| Zona | URL | Plantilla | Acceso |
|---|---|---|---|
| Sitio público | `/`, `/habitaciones`, `/reservar`, `/nosotros`, `/historia`, `/ubicacion`, `/contacto` | `gestion/publico.html` | Libre, sin sesión |
| Panel del personal | `/app/`, `/app/reservas`, `/app/caja`… | `gestion/spa.html` | Sesión + rol (`LoginRequiredMixin` y permisos de la API) |

El panel se descarga como paquete aparte (carga diferida): quien visita el sitio público no baja su código.

**Reservas web y anti-overbooking.** El sitio usa `/api/publico/` (sin sesión, con límite de uso por IP):
`habitaciones/` (catálogo), `disponibilidad/` (solo las habitaciones libres) y `reservas/` (solicitud). La
solicitud se guarda con `Reserva.save()`, la misma regla que usa el panel y el webhook de Booking.com
(bloqueo de la habitación + validación de solapamiento): no hay una segunda implementación que pueda
desfasarse. Si otra persona toma la habitación antes, la API responde 409 y el sitio pide elegir otra. La reserva
queda **PENDIENTE** (canal `WEB`) hasta que el personal la confirma, y bloquea las fechas desde ese momento.

Textos y datos de contacto del sitio: `frontend/src/publico/contenido.js` (lo que está vacío no se muestra).

**Fotos.**
- *Habitaciones:* la administradora las sube desde el panel (**Habitaciones > Fotos**): varias a la vez, con foto
  principal y descripción. Al guardarlas, el servidor las reduce a 1600 px, corrige la orientación y elimina los
  metadatos EXIF (incluida la ubicación GPS del celular). Se guardan en la BD (`FotoHabitacion`, hasta 12 por
  habitación) y el sitio las sirve en versiones de 480, 960 y 1600 px con caché.
- *Mientras no haya fotos reales*, el sitio muestra marcos con el texto "Foto próximamente" donde irán (habitaciones,
  sección "El hostal", lista de reserva). Se ocultan con `ESPACIOS_FOTO = false` en `contenido.js`; se reemplazan solos
  al subir las fotos.
- *Hostal en general* (fachada, living, entorno): copie los archivos a `frontend/public/fotos/`, declárelos en
  `FOTOS_HOSTAL` y `fotoPortada` de `contenido.js` y ejecute `npm run build`.

**Datos del cliente en la reserva web.** Nacionalidad es una lista de países (`gestion/paises.py`, la sirve
`/api/publico/paises/` y el servidor valida que el valor esté en ella). El documento se pide con su tipo (RUT, pasaporte o
DNI) y se valida igual que en el resto del sistema (RUT con módulo 11; otros, 5 a 20 letras o números). Se guarda cifrado
y nunca se devuelve en la respuesta. Si ese documento ya pertenece a otro huésped, la reserva continúa sin vincularlo ni
revelar nada (mismo criterio del pre-registro del portal): recepción lo completa a la llegada. El panel del personal sigue
usando texto libre para la nacionalidad.

**Personas por reserva.** El selector del sitio llega hasta la mayor capacidad entre las habitaciones publicadas
(se cambia en el panel, campo *Capacidad* de cada habitación). Cada reserva es de una habitación; para grupos
mayores se hace una solicitud por habitación.

## Frontend

El código fuente está en `frontend/src/` (`admin/` = panel, `publico/` = sitio público) y la versión compilada en
`static/app/`, que **se versiona en git** porque Render no ejecuta Node. Tras cualquier cambio en el frontend hay
que ejecutar `npm run build` y commitear `static/app/`.

```bash
cd frontend
npm install
npm run dev      # desarrollo en http://localhost:5173 (proxy de /api hacia 127.0.0.1:8000)
npm run build    # genera ../static/app/; hay que commitear el resultado
```

## Pruebas

```bash
pip install -r requirements-dev.txt
python manage.py test gestion    # suite de Django
pytest                           # suite completa (incluye los tests escritos con pytest)
coverage run --source=gestion --omit="gestion/migrations/*,gestion/test/*" manage.py test gestion && coverage report
```

La prueba de carga con Locust y su protocolo están en la cabecera de `tests/carga/locustfile.py`.
Los resultados, la matriz de casos de uso y el análisis están en
[`docs/plan_y_resultados_pruebas.md`](docs/plan_y_resultados_pruebas.md).

## Comandos de gestión

| Comando | Uso |
|---|---|
| `cargar_demo` | Datos de demostración (`--eliminar`, `--reiniciar`). |
| `sincronizar_booking` | Conciliación con Booking.com y reintentos de los envíos fallidos. Programar cada 15 min (cron). |
| `anonimizar_huespedes` | Anonimiza a quienes tienen la retención vencida y sin reservas activas (RF-22). **Irreversible**; `--simular` solo informa. Programar una vez al día. |
| `enviar_enlaces_checkin` | Envía por correo el enlace de check-in en línea. Programar una vez al día. |
| `crear_usuarios_prueba` | Usuarios para la prueba de carga (`--eliminar`). **No usar en producción.** |

## Despliegue en Render

1. Crear un servicio **Web** desde el repositorio, con *Build Command* `./build.sh` y *Start Command*
   `gunicorn config.wsgi`.
2. Crear una base **PostgreSQL** en Render y copiar su *Internal Database URL* en `DATABASE_URL`.
3. Definir las variables: `DEBUG=False`, `SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, `DATABASE_URL`,
   `ALLOWED_HOSTS` (dominio de Render), `NUM_PROXIES=1`, `BOOKING_WEBHOOK_SECRET` y
   `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_EMAIL` / `DJANGO_SUPERUSER_PASSWORD`.
4. Check-in en línea: `PORTAL_BASE_URL` (URL HTTPS pública, obligatoria para el envío programado de enlaces),
   `CONTACTO_PRIVACIDAD` (correo que figura en el consentimiento) y las `EMAIL_*` del proveedor de correo.
5. Opcionales: `CARGAR_DEMO=1` crea los datos de ejemplo en cada build; `ELIMINAR_DEMO=1` los borra.

`build.sh` instala las dependencias y ejecuta `collectstatic`, `migrate`, `createcachetable` y
`createsuperuser --no-input` (lo omite si ya existe).

## Estructura

```
config/          Configuración de Django (settings, urls, wsgi)
gestion/         Única app Django
  models/        Modelos por dominio (reservas, huéspedes, pagos, servicios, trazabilidad…)
  services*.py   Reglas que coordinan varios modelos (check-in, cobros, Booking, portal)
  api*.py        API REST (DRF)
  patterns.py    Patrones GoF: Singleton (ConexionBookingAPI) y Observer (ReservaSubject)
  seguridad.py   Cifrado, blind index, validación de archivos y RUT, HMAC
  test/          Pruebas automatizadas
templates/       Login, registro, sitio público, panel (SPA) y portal del huésped
frontend/        Código fuente de React (src/admin = panel, src/publico = sitio público)
static/app/      React compilado (versionado)
tests/carga/     Prueba de carga con Locust
docs/            Plan de pruebas y reportes
```

## Seguridad y datos personales

Cumple las leyes N° 19.628 y N° 21.719. Los números de documento se cifran con AES-256-GCM y se
buscan mediante un *blind index* HMAC, sin descifrarlos. Los escaneos y las firmas se guardan
cifrados en la base de datos. Se pide consentimiento informado y se define un período de retención
con anonimización. Las contraseñas usan Argon2id, el login se bloquea 15 min tras 5 intentos
fallidos, los permisos por rol se validan en el servidor y el webhook de Booking.com va firmado con
HMAC. Detalle en el Paso 4 de [`diseño_de_la_solucion.md`](diseño_de_la_solucion.md).
