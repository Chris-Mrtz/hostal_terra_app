# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Qué es este proyecto

Hostal Terra es un sistema de gestión (reservas, huéspedes, habitaciones, pagos, servicios
secundarios/POS y sincronización con Booking.com) construido en Django 5, desarrollado como
proyecto de grado. El código y los comentarios están en español; mantén ese idioma al editar
docstrings, mensajes de validación y comentarios.

Restricciones de diseño explícitas del proyecto (ver cabecera de `models.py`):
- Esquema 100% relacional en 3FN: **no usar `JSONField`, `FileField` ni `ImageField`**.
- Cumplimiento de las leyes chilenas N° 19.628 y N° 21.719 (protección de datos personales):
  el número de documento del huésped se cifra (AES-256-GCM) y nunca se guarda en texto plano;
  existe un período de retención (`fecha_retencion_max`) y consentimiento informado obligatorio.
- Dos patrones GoF implementados a propósito y documentados en `gestion/patterns.py`:
  Singleton (`ConexionBookingAPI`) y Observer (`ReservaSubject` / `IReservaObserver`).

El proyecto avanza por pasos numerados (ver comentarios "PASO 2-3" en `urls.py`/`admin.py`):
por ahora solo existe el panel de administración de Django; aún no hay vistas, URLs de la app
ni plantillas propias.

## Estructura del repositorio

El proyecto Django real vive en `hostal_terra/` (carpeta con `manage.py`), no en la raíz:

```
hostal_terra_app/
├── models.py, patterns.py        # copias sueltas, idénticas a las de gestion/ (ver nota abajo)
└── hostal_terra/                 # proyecto Django
    ├── manage.py
    ├── requirements.txt
    ├── .env.example
    ├── config/                   # settings, urls, wsgi/asgi
    └── gestion/                  # única app Django del proyecto
        ├── models.py
        ├── patterns.py           # Singleton + Observer
        ├── seguridad.py          # cifrado AES-256-GCM, blind index, validación de RUT
        ├── signals.py
        ├── admin.py
        ├── apps.py
        └── migrations/
```

**Nota:** `models.py` y `patterns.py` en la raíz del repo son copias byte a byte de
`hostal_terra/gestion/models.py` y `hostal_terra/gestion/patterns.py`. El código fuente que
realmente ejecuta Django es el de `hostal_terra/gestion/`; trata esa carpeta como la fuente
canónica al editar, y si editas una, replica el cambio en la otra (o confirma con el usuario
si conviene eliminar la copia de la raíz).

## Comandos de desarrollo

Todos los comandos de Django se ejecutan desde `hostal_terra/` (donde está `manage.py`).

```bash
# entorno virtual está en la raíz del repo (hostal_terra_app/.venv) y aún no tiene
# las dependencias instaladas
cd hostal_terra_app
source .venv/bin/activate
pip install -r hostal_terra/requirements.txt

cd hostal_terra
cp .env.example .env        # ajustar SECRET_KEY, FIELD_ENCRYPTION_KEY, etc.

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

- Generar una `FIELD_ENCRYPTION_KEY` válida (AES-256, 32 bytes en base64 urlsafe):
  `python -c "import os,base64;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`
- Sin `DATABASE_URL` en `.env`, Django usa SQLite local automáticamente (`settings.py`).
- `BOOKING_API_MOCK_FORZAR_ERROR=True` fuerza que el mock de la API de Booking.com responda
  HTTP 503, útil para demostrar el registro de errores en `LogSincronizacion`.
- No hay suite de tests ni app de tests todavía.

## Arquitectura

### Modelo de datos (`gestion/models.py`)

Dos clases base abstractas marcan el comportamiento de persistencia de todo el esquema:
- `ValidaAlGuardar`: fuerza `full_clean()` dentro de `save()`, para que las reglas de negocio
  se cumplan también desde shell/seeds/scripts, no solo desde formularios.
- `RegistroInmutable`: para tablas de trazabilidad (`LogSincronizacion`, `BitacoraAuditoria`);
  `save()` solo permite INSERT (lanza `PermissionDenied` en UPDATE) y `delete()` siempre falla.

Entidades principales y por qué son interesantes:
- `Huesped`: el documento de identidad se cifra con `seguridad.cifrar()` (AES-256-GCM, no
  Fernet porque ese usa AES-128) y se guarda también un **blind index** (`documento_hash`,
  HMAC-SHA256) para poder buscar duplicados sin descifrar. `asignar_documento()` es el único
  punto de entrada correcto para fijar el documento (normaliza, valida RUT/pasaporte/DNI vía
  `seguridad.py`, cifra y calcula el hash).
- `Reserva`: máquina de estados (`TRANSICIONES_RESERVA`) validada en `clean()`, comparando el
  estado cargado desde la BD (`_estado_original`, capturado en `from_db()`) contra el nuevo
  valor. La validación anti-overbooking (`_validar_disponibilidad`) revisa solapamiento de
  fechas `[inicio, fin)` contra otras reservas activas (`ESTADOS_ACTIVOS`) en la misma
  habitación. `save()` envuelve todo en `transaction.atomic()` con
  `Habitacion.objects.select_for_update()` (bloqueo pesimista, requiere PostgreSQL en
  producción) para serializar reservas concurrentes sobre la misma habitación, y solo dispara
  el patrón Observer (`transaction.on_commit`) si la transacción efectivamente se confirma.
- `ConsumoServicio`: descuenta stock de `ServicioSecundario` de forma atómica con
  `select_for_update()` sobre el servicio. Usa un snapshot (`_snapshot`, capturado en
  `from_db()`) para distinguir un consumo recién creado de uno ya confirmado, y así impedir
  que se modifique un consumo que ya descontó stock (`_ya_confirmado()` /
  `_requiere_descuento()`).
- `Pago`, `ServicioSecundario`, `PerfilUsuario`, `LogSincronizacion`, `BitacoraAuditoria`:
  modelos más simples; `BitacoraAuditoria.registrar(usuario, accion, instancia)` es el atajo
  para dejar auditoría desde cualquier vista.

### Patrones de diseño (`gestion/patterns.py`)

Flujo documentado en la cabecera del archivo:

```
Reserva.save() -> (on_commit) -> reserva_subject.notificar(reserva, evento)
    -> SincronizadorBookingObserver -> ConexionBookingAPI + registro en LogSincronizacion
```

- **Singleton**: `ConexionBookingAPI` usa double-checked locking (`threading.Lock`) para
  garantizar una sola instancia por proceso; simula la extranet REST de Booking.com
  (`actualizar_disponibilidad`) y guarda un historial acotado (`deque(maxlen=100)`).
- **Observer**: `ReservaSubject` (instancia global `reserva_subject`) mantiene la lista de
  observadores y notifica sin dejar que un observador roto rompa el flujo (captura
  excepciones y las loggea). `SincronizadorBookingObserver` es el único observador registrado
  hoy; interpreta el evento (`CREADA`/`CONFIRMADA` bloquean fechas, `CANCELADA` las libera) y
  siempre deja trazabilidad en `LogSincronizacion`, incluso si la llamada "falla".
- Los observadores por defecto se registran en `GestionConfig.ready()`
  (`gestion/apps.py`) llamando a `registrar_observadores_por_defecto()`, no al importar el
  módulo — importante si agregas un observador nuevo.

### Seguridad y datos personales (`gestion/seguridad.py`)

- `cifrar()`/`descifrar()`: AES-256-GCM autenticado (AAD fijo `b"huesped.documento"|`), nonce
  de 12 bytes generado por llamada, todo codificado en un solo `CharField` base64.
- `hash_documento()`: HMAC-SHA256 con una subclave derivada de `FIELD_ENCRYPTION_KEY`
  (dominio separado de la clave de cifrado) — es el blind index usado para unicidad/búsqueda.
- `validar_rut()` implementa el algoritmo de módulo 11 del RUT chileno; `normalizar_documento()`
  despacha entre RUT/pasaporte/DNI.
- La clave (`settings.FIELD_ENCRYPTION_KEY`) debe ser base64 urlsafe de 32 bytes exactos; en
  `DEBUG=True` sin clave configurada, `settings.py` deriva una a partir de `SECRET_KEY` solo
  para desarrollo — en producción es obligatoria y Django falla al arrancar si falta.

### Configuración (`config/settings.py`)

- Todo lo sensible viene de variables de entorno vía `python-decouple` (ver `.env.example`);
  el mismo código corre con SQLite local o PostgreSQL en PaaS (`dj_database_url`, detecta
  hosts de Render/Railway automáticamente).
- Hashing de contraseñas con Argon2id como primario (`PASSWORD_HASHERS`), largo mínimo 10.
- Endurecimiento de producción (HSTS, cookies seguras, `SECURE_SSL_REDIRECT`) activado solo
  cuando `DEBUG=False`.
- Zona horaria `America/Punta_Arenas`, locale `es-cl`.
- No hay `MEDIA_ROOT` ni almacenamiento de archivos: coherente con la regla de no usar
  `FileField`/`ImageField`.

### Admin (`gestion/admin.py`)

Única interfaz de usuario existente por ahora. Puntos no obvios:
- `HuespedAdminForm` expone un campo de texto plano `numero_documento` que nunca se mapea
  directamente a un campo del modelo (excluye `num_documento_cifrado`/`documento_hash` del
  `ModelForm`); en `clean()` llama a `instance.asignar_documento()` para cifrar y valida
  duplicados contra `documento_hash` antes de guardar.
- `LogSincronizacionAdmin` y `BitacoraAuditoriaAdmin` heredan de `SoloLecturaAdmin`, que
  deshabilita agregar/editar/eliminar — refuerza en el admin la inmutabilidad que ya impone
  `RegistroInmutable` a nivel de modelo.
- `ReservaAdmin.save_model()` asigna `usuario_crea` automáticamente al crear desde el admin.
