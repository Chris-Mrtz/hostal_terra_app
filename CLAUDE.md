# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Qué es este proyecto

Hostal Terra es un sistema de gestión (reservas, huéspedes, habitaciones, pagos, servicios
secundarios/POS, portal del huésped y sincronización con Booking.com) construido en Django 5 con
una interfaz React, desarrollado como proyecto de grado y evaluado en la asignatura Backend
(Evaluación 2). El código y los comentarios están en español; mantén ese idioma al editar
docstrings, mensajes de validación y comentarios.

Restricciones de diseño explícitas del proyecto (ver cabecera de `gestion/models/__init__.py`):
- Esquema 100% relacional en 3FN: **no usar `JSONField`, `FileField` ni `ImageField`**. Los
  archivos (escaneos de documentos, firmas, fotos de servicios) se guardan **cifrados en la BD**
  como `BinaryField` (`ArchivoBinario` → `DocumentoHuesped`, `FotoServicio`, `FotoHabitacion`). Por eso no hay
  `MEDIA_ROOT`, y no se pierden archivos en el disco efímero de Render.
- Cumplimiento de las leyes chilenas N° 19.628 y N° 21.719 (protección de datos personales):
  el número de documento del huésped se cifra (AES-256-GCM) y nunca se guarda en texto plano;
  existe un período de retención (`fecha_retencion_max`) y consentimiento informado obligatorio.
- Dos patrones GoF implementados a propósito y documentados en `gestion/patterns.py`:
  Singleton (`ConexionBookingAPI`) y Observer (`ReservaSubject` / `IReservaObserver`).

Los comentarios del código citan requisitos del documento `diseño_de_la_solucion.md` con códigos
como RF-08 (funcional), RNF-SEG-01 (seguridad) o RNF-04; búscalos ahí para entender el porqué.

## Estructura del repositorio

El proyecto Django vive directamente en la raíz del repo (carpeta con `manage.py`):

```
hostal_terra_app/
├── manage.py
├── build.sh                  # build de Render (ver Despliegue)
├── requirements.txt
├── runtime.txt / .python-version   # Python 3.12
├── .env.example
├── README.md                 # instalación paso a paso (para personas)
├── docs/                     # plan y resultados de pruebas, reportes de Locust
├── diseño_de_la_solucion.md  # requisitos RF/RNF
├── config/                   # settings, urls, wsgi/asgi
├── gestion/                  # única app Django
│   ├── models/               # paquete por dominio (reservas, huespedes, pagos...); todo se reexporta en __init__.py
│   ├── services.py           # reglas que coordinan varios modelos (+ services_checkin, services_cobros)
│   ├── api.py                # ViewSets/APIViews de DRF (+ api_checkin, api_cobros, api_publico)
│   ├── serializers.py        # (+ serializers_checkin, serializers_cobros)
│   ├── views.py              # CBV de Django: login, registro, SPA, portal
│   ├── permissions.py        # roles y permisos
│   ├── reportes.py           # agregaciones + export CSV/PDF
│   ├── patterns.py           # Singleton + Observer
│   ├── seguridad.py          # cifrado, blind index, RUT, IP del cliente
│   ├── forms.py, signals.py, admin.py, apps.py
│   ├── management/commands/  # cargar_demo, sincronizar_booking
│   └── migrations/           # 0001 a 0006 (0004 y 0006 = merge)
├── templates/                # base.html, registration/, gestion/ (spa.html, publico.html, portal.html)
├── frontend/                 # React + Vite (src/admin = panel, src/publico = sitio público)
└── static/app/               # build de React, VERSIONADO en git
```

El repositorio usa git (rama de trabajo `hostalTerra`, principal `main`), remoto `origin` en GitHub
(`Chris-Mrtz/hostal_terra_app`). Los entregables de la evaluación (informes, guion, presentación)
ya no se versionan en el repo.

## Comandos de desarrollo

Todos los comandos de Django se ejecutan desde la raíz del repo (donde está `manage.py`).

```bash
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # ajustar SECRET_KEY, FIELD_ENCRYPTION_KEY, etc.

python manage.py migrate
python manage.py createcachetable     # el caché (límite de logins) vive en la BD
python manage.py createsuperuser
python manage.py cargar_demo          # datos de ejemplo (ver abajo)
python manage.py runserver
```

- Generar una `FIELD_ENCRYPTION_KEY` válida (AES-256, 32 bytes en base64 urlsafe):
  `python -c "import os,base64;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`
- Sin `DATABASE_URL` en `.env`, Django usa SQLite local automáticamente (`settings.py`).
- `DEBUG` vale `False` por defecto; el `.env.example` lo pone en `True` para desarrollo.
- `BOOKING_API_MOCK_FORZAR_ERROR=True` fuerza que el mock de la API de Booking.com responda
  HTTP 503, útil para demostrar el registro de errores en `LogSincronizacion`.
- `python manage.py cargar_demo` crea datos de demostración (habitaciones `D-*`, huéspedes
  `@demo.hostalterra.cl`, servicios `(demo)`); `--eliminar [--si]` borra solo esos datos y
  `--reiniciar` los recrea. La semilla es fija y las fechas son relativas a hoy.
- `python manage.py sincronizar_booking` ejecuta la conciliación y los reintentos de sincronización.
- `python manage.py anonimizar_huespedes [--simular]` anonimiza a los huéspedes con la retención vencida (irreversible).
- Tests en `gestion/test/` (`python manage.py test gestion`, o `pip install -r requirements-dev.txt && pytest`,
  que también corre los dos archivos escritos con pytest). Plan de pruebas, matriz CU→tests, resultados,
  discrepancias y recomendaciones en `docs/plan_y_resultados_pruebas.md`; actualízalo al agregar tests.
  `python manage.py check --deploy` con `DEBUG=False` no reporta problemas.
- Pruebas de carga con Locust en `tests/carga/locustfile.py` (protocolo en su cabecera, configuración en
  `tests/carga/settings_carga.py`, usar una BD PostgreSQL aparte); usan `python manage.py crear_usuarios_prueba`.
  Los reportes quedan en `docs/pruebas/`.

### Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev      # servidor de desarrollo; proxy de /api y /logout hacia 127.0.0.1:8000
npm run build    # genera ../static/app (app.js, app.css, index.html)
```

**Importante:** `static/app/` se versiona y Render **no ejecuta Node**: tras cambiar algo en
`frontend/src/`, hay que correr `npm run build` y commitear `static/app/` o el cambio no llega a
producción. `frontend/node_modules/` y `staticfiles/` están en `.gitignore`.

Ningún paquete puede importar `app.js` (en producción se sirve como `app.<hash>.js` y la app se ejecutaría dos
veces): un módulo que usen la entrada y un paquete diferido va en `shared` (`manualChunks` en `vite.config.js`).
El build falla si esto se incumple.

## Arquitectura

### Capas

Las reglas de **una tabla** viven en `gestion/models/`; las que **coordinan varios modelos** (check-in
con firma, check-out, saldo, enlace firmado del portal, comprobante PDF, webhook de Booking,
conciliación y reintentos, bitácora) viven en `services.py`. Las vistas no deben contener lógica
de negocio.

### Modelo de datos (`gestion/models/`)

El antiguo `models.py` es ahora un paquete con un módulo por dominio (`choices`, `base`, `usuarios`,
`alojamiento`, `huespedes`, `reservas`, `documentos`, `servicios`, `pagos`, `pasarelas`, `tributario`,
`trazabilidad`). `__init__.py` reexporta todo (`from .models import Pago` sigue funcionando) y documenta
el orden de dependencias, que va en un solo sentido; **todo modelo nuevo debe registrarse ahí**.

Clases base abstractas que marcan el comportamiento de persistencia:
- `ValidaAlGuardar`: fuerza `full_clean()` dentro de `save()`, para que las reglas de negocio
  se cumplan también desde shell/seeds/scripts, no solo desde formularios.
- `RegistroInmutable`: para tablas de trazabilidad (`LogSincronizacion`, `BitacoraAuditoria`);
  `save()` solo permite INSERT (lanza `PermissionDenied` en UPDATE) y `delete()` siempre falla.
- `ArchivoBinario`: contenido cifrado en `BinaryField` (`DocumentoHuesped`, `FotoServicio`).
- `FotoHabitacion` (también `ArchivoBinario`, pública y sin cifrar): fotos del sitio web. `cargar()` valida por contenido y
  guarda un JPEG de ≤1600 px sin EXIF/GPS; máximo 12 por habitación; la de menor `orden` es la principal. Se gestionan
  desde `HabitacionViewSet` (acciones `fotos`, `borrar_foto`, `foto_principal`; solo ADMIN) y se sirven en
  `/api/publico/fotos-habitaciones/<id>/` (`?w=480|960` = variante reducida; ETag y caché de 1 día).

Entidades principales:
- `Huesped`: el documento de identidad se cifra con `seguridad.cifrar()` (AES-256-GCM, no
  Fernet porque ese usa AES-128) y se guarda también un **blind index** (`documento_hash`,
  HMAC-SHA256) para buscar duplicados sin descifrar. `asignar_documento()` es el único
  punto de entrada correcto para fijar el documento.
- `Reserva`: máquina de estados (`TRANSICIONES_RESERVA`) validada en `clean()`, comparando el
  estado cargado desde la BD (`_estado_original`, capturado en `from_db()`) contra el nuevo
  valor. La validación anti-overbooking (`_validar_disponibilidad`) revisa solapamiento de
  fechas `[inicio, fin)` contra otras reservas activas (`ESTADOS_ACTIVOS`) en la misma
  habitación. `save()` envuelve todo en `transaction.atomic()` con
  `Habitacion.objects.select_for_update()` (bloqueo pesimista, requiere PostgreSQL en
  producción) y solo dispara el patrón Observer (`transaction.on_commit`) si la transacción
  se confirma.
- `ConsumoServicio`: descuenta stock de `ServicioSecundario` de forma atómica con
  `select_for_update()`. Usa un snapshot (`_snapshot`, capturado en `from_db()`) para
  distinguir un consumo recién creado de uno ya confirmado e impedir que se modifique uno que
  ya descontó stock (`_ya_confirmado()` / `_requiere_descuento()`).
- `Pago`, `ServicioSecundario`, `Habitacion`, `PerfilUsuario` (rol `ADMIN` o `RECEPCIONISTA`),
  `LogSincronizacion`, `BitacoraAuditoria`: modelos más simples.
  `services.auditar(usuario, accion, ...)` deja auditoría desde cualquier vista.

### API y vistas

- **Páginas de Django** (`views.py`, CBV, `urls.py`): `LoginHostalView` (bloqueo 15 min tras 5
  intentos fallidos por IP+usuario, usando el caché en BD), `LogoutHostalView` (solo POST),
  `RegistroView` (registro público de personal: la cuenta nace `is_active=False` y la
  administradora la aprueba; límite de registros por IP), `SpaView` (`LoginRequiredMixin`,
  entrega `datos_sesion` con nombre y rol a `spa.html`), `PublicoView` (sitio web público,
  `publico.html`, sin sesión ni datos de usuario; es también el comodín de `urls.py` para las rutas de React
  Router) y `PortalView` (portal público del huésped por enlace firmado).
- **API REST** (`api.py`, DRF, bajo `/api/`): un `ModelViewSet` por recurso
  (habitaciones, huespedes, documentos, reservas, pagos, servicios, consumos, usuarios) más
  vistas de solo lectura (sincronizacion, auditoria) y `APIView` para `sesion`,
  `disponibilidad`, `calendario`, `reportes` (+ `reportes/exportar/` CSV/PDF), `panel-dia`,
  `portal/<token>/...`, `booking/webhook/` (firmado con HMAC) y `tareas/diarias/` (token `TAREAS_TOKEN`; sin
  `?aplicar=1` solo simula; la llama `.github/workflows/tareas-diarias.yml`). Autenticación por sesión de
  Django (cookie HttpOnly + CSRF), paginación de 25 y throttling por tipo (anon, user, portal,
  webhook, publico, publico_reserva).
- **API pública del sitio** (`api_publico.py`, bajo `/api/publico/`, sin sesión): `habitaciones/`,
  `disponibilidad/` y `reservas/`. Nunca expone códigos de otras reservas ni estado de limpieza. La reserva web
  se crea con `Reserva.save()` (única fuente de la regla anti-overbooking; no la dupliques), queda PENDIENTE
  con canal WEB, y un choque responde 409 con un mensaje genérico (el texto original trae datos de otra
  reserva). Límites: 30 noches, 18 meses de anticipación, 3 pendientes por correo. Nacionalidad = país de `paises.py` (ChoiceField; los
  nombres deben pasar `validar_nombre`, hay prueba). Documento obligatorio: `seguridad.normalizar_documento` + `asignar_documento`;
  si su hash ya existe, se guarda al huésped SIN documento (no se vincula ni se revela, como `aplicar_preregistro`).
- `BorradoControladoMixin` centraliza el borrado: valida reglas, responde 409 (`Conflicto`) si
  hay registros asociados (`ProtectedError`/`RestrictedError`) y audita. Reutilízalo en
  recursos nuevos.
- Consultas: usa `select_related`/`prefetch_related` y `defer("contenido_cifrado")` en listados
  para evitar N+1 y no cargar binarios.

### Roles y permisos (`gestion/permissions.py`)

El bloqueo se hace en el servidor; ocultar un enlace del menú no basta. API: `EsPersonal`
(ADMIN o RECEPCIONISTA), `EsAdmin` y `PermisosPorAccionMixin`
(`permisos_por_accion = {"list": [EsPersonal], "destroy": [EsAdmin], "*": [...]}`; por defecto
todo es solo para el personal). Vistas de Django: `RolRequeridoMixin` junto a
`LoginRequiredMixin`. Solo la administradora accede a reportes, usuarios, auditoría, catálogo,
habitaciones y borrado.

### Reportes (`gestion/reportes.py`)

`aggregate` para un valor único del período (ingresos, ticket promedio, cantidad, noches
ocupadas) y `annotate` para un valor por grupo (por mes con `TruncMonth`, categoría, canal).
Incluye comparación contra el período anterior y exportación CSV/PDF (con protección contra
inyección de fórmulas en CSV: `_celda_segura`). El dashboard de React (`Reportes.jsx`) usa
barras de Bootstrap y tablas.

### Frontend (`frontend/src/`)

App React 18 + Vite + Bootstrap + React Router, compilada a `static/app/` con nombres fijos. `App.jsx` solo
reparte rutas: `/app/*` es el panel (`admin/AdminApp.jsx`, carga diferida; la sección activa sale de la URL) y el
resto es el sitio público (`publico/`: Inicio, Habitaciones, Reservar, Nosotros, Historia, Ubicación, Contacto, Privacidad).
Django decide la plantilla (`spa.html` con sesión en `/app/`, `publico.html` sin sesión en el resto) y el servidor
es quien protege: ocultar rutas en React no es seguridad. Textos y contacto del sitio: `publico/contenido.js`.
Estilos del sitio bajo `.tp` (`publico/publico.css`) para no afectar al panel. Pantallas del panel: calendario, disponibilidad, formulario de reserva,
reservas, huéspedes, habitaciones (CRUD completos), caja, panel del día, reportes, usuarios y
auditoría (reportes, usuarios y auditoría, solo ADMIN). El menú se arma según el rol, y `api.js` centraliza
las llamadas a `/api/` (acepta `FormData` para archivos). El panel del día y los diálogos de check-in
(firma en canvas) y check-out están en `Recepcion.jsx`; la auditoría (bitácora y log de sincronización)
en `Auditoria.jsx`. `Servicios.jsx` agrupa punto de venta (cargo a una reserva con check-in o venta directa),
solicitudes del portal, arriendos por devolver, historial y catálogo con fotos (edición solo ADMIN). La venta directa
no entra al arqueo de caja porque `Pago` exige reserva. `publico/EnlaceCheckin.jsx` entrega desde Reservas el enlace
firmado del portal. El menú muestra alertas (RF-19) consultadas cada 60 s: reservas pendientes (aviso si
llega una nueva), llegadas de hoy y solicitudes del portal. En Huéspedes, ADMIN puede anonimizar (RF-22).

Diseño del panel: el menú lateral agrupado está en `admin/MenuLateral.jsx` (iconos en tablet, desplegable en móvil);
`/app` abre el calendario a ADMIN y el panel del día a recepción. La paleta se limita a `<html class="tema-panel">`
(`spa.html`, login y registro) porque `estilos.css` también lo cargan el sitio público y el portal. Acciones táctiles
con la clase `acciones` (44 px); confirmaciones con `ConfirmarModal`, diálogos con `Dialogo` y resultados con
`AvisoFlotante` (en `crud.jsx`). Los iconos se importan uno a uno (`bootstrap-icons/icons/x.svg?raw`).

El sitio está solo en español (la traducción queda a cargo del navegador). Los datos estructurados (`Hostel`) los genera
`PublicoLayout.jsx` desde `contenido.js`. El sitio y el panel no deben importar el mismo icono (el build se corta).

El portal del huésped (`publico/portal/Portal.jsx`, ruta `/portal/<token>`, plantilla `portal.html`; `main.jsx` lo monta
si la página trae `datos-portal`) es el check-in digital: datos, documento, consentimiento, firma y revisión.
No usa sesión: el token firmado identifica la reserva y la API comprueba su vigencia. Las pestañas Servicios y Mis pedidos
(`CatalogoHuesped.jsx`, `PedidosHuesped.jsx`, carga diferida; reciben todo por props para no importar `app.js`) usan el
catálogo y las solicitudes (RF-13). El catálogo se mira con el enlace; pedir exige reserva en `CHECKIN`
(`services.puede_pedir_servicios`).

### Patrones de diseño (`gestion/patterns.py`)

```
Reserva.save() -> (on_commit) -> reserva_subject.notificar(reserva, evento)
    -> SincronizadorBookingObserver -> ConexionBookingAPI + registro en LogSincronizacion
    -> EnlaceCheckinObserver        -> services_checkin.enviar_enlace_automatico
```

- **Singleton**: `ConexionBookingAPI` usa double-checked locking (`threading.Lock`) para
  garantizar una sola instancia por proceso; simula la extranet REST de Booking.com y guarda
  un historial acotado (`deque(maxlen=100)`).
- **Observer**: `ReservaSubject` (instancia global `reserva_subject`) notifica sin dejar que un
  observador roto rompa el flujo. Hay dos observadores: `SincronizadorBookingObserver`
  (`CREADA`/`CONFIRMADA` bloquean fechas, `CANCELADA` las libera; siempre deja trazabilidad en
  `LogSincronizacion`, incluso si la llamada «falla») y `EnlaceCheckinObserver` (al `CONFIRMADA`,
  envía el enlace del check-in digital si la llegada está dentro del plazo configurado).
- Los observadores por defecto se registran en `GestionConfig.ready()` (`gestion/apps.py`)
  llamando a `registrar_observadores_por_defecto()`, no al importar el módulo: importante si
  agregas un observador nuevo.

### Seguridad y datos personales (`gestion/seguridad.py`)

- `cifrar()`/`descifrar()`: AES-256-GCM autenticado (AAD fijo `b"huesped.documento"|`), nonce
  de 12 bytes por llamada, codificado en un solo `CharField` base64. Para binarios existen
  `cifrar_bytes()`/`descifrar_bytes()` con contexto propio por archivo.
- `hash_documento()`: HMAC-SHA256 con una subclave derivada de `FIELD_ENCRYPTION_KEY`
  (dominio separado de la clave de cifrado), usado como blind index.
- `validar_rut()` implementa módulo 11; `normalizar_documento()` despacha entre RUT/pasaporte/DNI.
- `ip_cliente()` resuelve la IP real detrás del proxy según `NUM_PROXIES` (en Render: 1).
- La clave debe ser base64 urlsafe de 32 bytes exactos; en `DEBUG=True` sin clave, `settings.py`
  deriva una desde `SECRET_KEY` solo para desarrollo. En producción es obligatoria.

### Configuración (`config/settings.py`)

- Todo lo sensible viene de variables de entorno vía `python-decouple` (ver `.env.example`).
  El mismo código corre con SQLite local o PostgreSQL (`dj_database_url`).
- Hashing de contraseñas con Argon2id como primario, largo mínimo 10.
- Sesión de 8 horas, cookie HttpOnly, SameSite Lax. Con `DEBUG=False` se activan HSTS, cookies
  seguras y `SECURE_SSL_REDIRECT`.
- Estáticos con WhiteNoise (`CompressedManifestStaticFilesStorage` en producción).
- Caché en BD (`DatabaseCache`, tabla `cache_hostal`); requiere `createcachetable`.
- Zona horaria `America/Punta_Arenas`, locale `es-cl`.
- Parámetros propios: `HUESPED_RETENCION_DIAS`, `ARCHIVO_MAX_MB`, `BOOKING_WEBHOOK_SECRET`,
  `BOOKING_API_BASE_URL`, `BOOKING_API_MOCK_FORZAR_ERROR`, `NUM_PROXIES`, `TAREAS_TOKEN`.

### Admin (`gestion/admin.py`)

- `HuespedAdminForm` expone un campo de texto plano `numero_documento` que nunca se mapea
  directamente al modelo; en `clean()` llama a `asignar_documento()` y valida duplicados contra
  `documento_hash`.
- `LogSincronizacionAdmin` y `BitacoraAuditoriaAdmin` heredan de `SoloLecturaAdmin`
  (sin agregar/editar/eliminar), reforzando la inmutabilidad del modelo.
- `ReservaAdmin.save_model()` asigna `usuario_crea` automáticamente al crear.

## Despliegue (Render)

URL pública: https://hostal-terra-app.onrender.com/login/ (plan de pago). Mantención, respaldos y
hoja de ruta en `docs/plan_de_mantencion.md`.

`build.sh` instala dependencias, ejecuta `collectstatic`, `migrate`, `createcachetable` y
`createsuperuser --no-input` (toma `DJANGO_SUPERUSER_*` del entorno; si ya existe, lo omite).
Variables opcionales de demo: `CARGAR_DEMO=1` crea datos de ejemplo y `ELIMINAR_DEMO=1` los borra
(con ambas se recrean). En producción deben estar definidas `SECRET_KEY`,
`FIELD_ENCRYPTION_KEY` y `DATABASE_URL`, con `DEBUG=False`.
