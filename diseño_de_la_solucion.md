# Diseño de la Solución Informática — Hostal Terra

Proyecto de grado. Sistema de gestión de reservas, huéspedes, habitaciones, pagos, servicios secundarios (POS) y sincronización con Booking.com, construido en Django 5.


> **Nota de actualización.** Esta versión corrige el documento original para que coincida con la implementación real del código en `gestion/`: elimina las referencias a almacenamiento NoSQL/Blob y a archivos de documentos (el proyecto es 100% relacional en 3FN, sin `JSONField`/`FileField`/`ImageField`), documenta los dos patrones GoF realmente implementados (Singleton y Observer), amplía el modelo de datos a las 9 entidades existentes y ajusta los estándares de seguridad a lo que el código aplica hoy (sesiones de Django, no JWT; sin bloqueo de intentos fallidos todavía). Las secciones que describen funcionalidad **aún no construida** se marcan explícitamente como visión objetivo.


## Paso 1: Arquitectura de la Solución (Modelo 4+1)

El diseño de la arquitectura se basa en el **modelo 4+1 de Kruchten**, adaptado a un sistema web en Django 5 para la gestión del Hostal Terra.


```
                          +---------------------------------+
                          |   Vista de Escenarios (HU/UC)  |
                          +---------------------------------+
                                        |
          +-----------------------+-----------------------+
          |                       |                       |
 +---------------+       +---------------+       +----------------+
 | Vista Lógica  |       | Vista Proceso |       |Vista Desarrollo|
 +---------------+       +---------------+       +----------------+
          |                       |                       |
          +-----------------------+-----------------------+
                                        |
                          +---------------------------------+
                          |          Vista Física            |
                          +---------------------------------+
```


### 1. Vista de Escenarios (Casos de Uso)

- **Actores principales:** Administradora (Gerente), Recepcionista, Huésped (sin cuenta propia; origina reservas vía canal **WEB**), Plataforma Booking.com (actor externo, simulado hoy por un mock interno — ver `ConexionBookingAPI`).

**Casos de uso clave:**

- **CU-01:** Gestionar reservas (crear, modificar, cancelar y consultar disponibilidad).
- **CU-02:** Sincronizar calendario con Booking.com.
- **CU-03:** Ejecutar check-in / check-out del huésped.
- **CU-04:** Registrar cobro y emitir comprobante.
- **CU-05:** Administrar catálogo y venta/arriendo de servicios secundarios (artesanías, camping, cafetería), con descuento de stock.
- **CU-06:** Dejar trazabilidad inmutable de sincronización y de auditoría.


### 2. Vista Lógica

Estructura interna en capas sobre una única app Django (`gestion`):

- **Capa de Presentación:** hoy, únicamente el **panel de administración de Django** (`gestion/admin.py`). Las vistas propias de la app (dashboard, calendario, check-in, caja, tienda, reportes) son la **visión objetivo** descrita en el Paso 2 y están pendientes de desarrollo (ver comentarios "PASO 2-3" en `urls.py`).
- **Capa de Negocio:** no existe una capa de *services* separada; la lógica de negocio vive en los propios modelos (`Reserva.clean()/save()`, `ConsumoServicio.clean()/save()`, `Huesped.asignar_documento()`), más la sincronización con Booking.com encapsulada en los patrones GoF de `gestion/patterns.py`.
- **Capa de Datos (persistencia):** esquema **100% relacional en 3FN**. Por restricción explícita de diseño del proyecto **no se usan `JSONField`, `FileField` ni `ImageField`**: todo —incluyendo documentos de identidad cifrados y logs de sincronización— vive en columnas tipadas de tablas relacionales. SQLite en desarrollo; PostgreSQL en producción (requerido por el bloqueo pesimista `select_for_update()`).


### 3. Vista de Desarrollo (Módulos reales del repositorio)

- `config/`: `settings.py`, `urls.py`, `wsgi.py`/`asgi.py` — configuración del proyecto Django.
- `gestion/` (única app Django):

- `models.py` — 9 entidades relacionales + 2 clases base abstractas: `ValidaAlGuardar` (fuerza `full_clean()` en `save()`) y `RegistroInmutable` (tablas de solo-INSERT, sin UPDATE/DELETE).
- `patterns.py` — los dos patrones GoF del proyecto: **Singleton** (`ConexionBookingAPI`) y **Observer** (`ReservaSubject` / `IReservaObserver` / `SincronizadorBookingObserver`).
- `seguridad.py` — cifrado AES-256-GCM, *blind index* HMAC-SHA256, validación de RUT chileno.
- `signals.py` — crea automáticamente un `PerfilUsuario` al crear cualquier `User` (superusuario → rol ADMIN).
- `admin.py` — única interfaz de usuario existente hoy.
- `migrations/` — historial de esquema.


### 4. Vista de Procesos — Sincronización con Booking.com

Flujo real implementado (no un webhook externo: la "API de Booking.com" es un mock interno, Singleton, pensado para reemplazarse por la integración real sin tocar el resto del flujo):


```
1. Se crea/confirma/cancela una Reserva (admin o, a futuro, la app propia).
            |
            v
2. Reserva.save() abre transaction.atomic():
   - select_for_update() bloquea la fila de Habitacion (serializa reservas
     concurrentes sobre la misma habitación; requiere PostgreSQL)
   - full_clean() valida la máquina de estados y el anti-overbooking
            |
            v
3. Solo si la transacción se confirma -> transaction.on_commit():
   reserva_subject.notificar(reserva, evento)      [patrón Observer]
            |
            v
4. SincronizadorBookingObserver.actualizar(reserva, evento)
   - evento CREADA / CONFIRMADA -> bloquea las fechas en Booking.com
   - evento CANCELADA          -> libera las fechas
            |
            v
5. ConexionBookingAPI.actualizar_disponibilidad(...)   [patrón Singleton]
   - BOOKING_API_MOCK_FORZAR_ERROR=True fuerza HTTP 503 (para demostrar
     el manejo de errores sin depender de la API real)
            |
            v
6. Se registra SIEMPRE un LogSincronizacion (tabla relacional inmutable),
   incluso si la llamada simulada falla. Un observador roto nunca revierte
   ni bloquea el guardado de la Reserva (las excepciones se capturan y
   quedan en el log del servidor).
```


### 5. Vista Física (Topología de Despliegue)


```
[Navegador / Tablet de recepción] --(HTTPS / TLS 1.3)--> [Servidor Django]
                                                            (gestion + admin)
                                                                  |
                                          +-----------------------+-----------------------+
                                          |                                                |
                              [PostgreSQL en producción /         [ConexionBookingAPI (Singleton)]
                               SQLite en desarrollo]                simula la extranet REST de
                               100% datos relacionales               Booking.com (mock interno)
                               (sin almacenamiento de archivos)
```


> A diferencia del diseño original, **no existe un "Servidor de Archivos" separado**: los documentos de identidad se cifran y se guardan como texto en una columna relacional (`Huesped.num_documento_cifrado`), no como blobs/archivos.


## Paso 2: Diseño de Interfaces de Usuario (UI/UX) — Visión objetivo


> **Estado actual:** aún no existen vistas ni plantillas propias de la app; solo el panel de administración de Django. Esta sección documenta el **diseño objetivo** de la interfaz propia, a construir en los próximos pasos numerados del proyecto.


### 1. Perfiles de Usuario y Funcionalidades Clave

- **Administrador / Gerente** (`PerfilUsuario.rol = ADMIN`): acceso total — gestión de usuarios, reportes financieros, catálogo de servicios y configuración de la integración.
- **Recepcionista** (`PerfilUsuario.rol = RECEPCIONISTA`): acceso operativo — calendario diario, check-in/out, cobros y venta de servicios secundarios.
- **Huésped (pre-registro web):** no es un rol de autenticación del sistema; corresponde a reservas con `canal_origen = WEB` sin usuario autenticado (`Reserva.usuario_crea` queda nulo). Formulario rápido de pre-registro y consulta de catálogo.


### 2. Estructura de Navegación y Jerarquía

1. **Inicio / Dashboard:** panel diario de check-in, check-out y estado de sincronización (últimas entradas de `LogSincronizacion`).
2. **Calendario de Reservas:** vista interactiva de habitaciones, con validación de anti-overbooking en tiempo real.
3. **Módulo de Check-In / Check-Out:** formulario que llama a `Reserva.registrar_checkin()` / `registrar_checkout()`.
4. **Caja y Pagos:** registro de pagos (efectivo, tarjeta, transferencia) y emisión de comprobante (`Pago.num_comprobante`).
5. **Servicios y Tienda (POS):** catálogo con stock disponible; cada venta/arriendo crea un `ConsumoServicio` que descuenta stock de forma atómica.
6. **Reportes (solo Admin):** ocupación, ingresos y estado de sincronización.


### 3. Diagrama de Navegación (Mapa del Sitio)


```
[ Pantalla de Login ]
        |
        +--> [ Dashboard Principal ]
                 |
                 +---> [ Calendario de Reservas ] ---> [ Formulario Nueva Reserva ]
                 |
                 +---> [ Recepción / Check-In ] ------> [ Registrar Check-in/out ]
                 |                                +---> [ Generar Comprobante ]
                 |
                 +---> [ Tienda de Servicios ] -------> [ Registrar Venta/Arriendo ]
                 |
                 +---> [ Reportes y Gestión ] --------> [ Exportar Ocupación/Ventas ]
```


## Paso 3: Modelo de Base de Datos — 100% Relacional (3FN)

Las 9 entidades existentes en `gestion/models.py`, sin ningún campo de tipo JSON ni almacenamiento de archivos.


### 1. Relaciones principales


```
Huesped          (1) ---- (N) Reserva (N) ---- (1) Habitacion
Reserva          (1) ---- (N) Pago
Reserva          (1) ---- (N) ConsumoServicio (N) ---- (1) ServicioSecundario
                                 (reserva es opcional: venta a público sin reserva)
Reserva          (1) ---- (N) LogSincronizacion   (FK opcional, SET_NULL)
auth_user (Django)(1) ---- (1) PerfilUsuario
auth_user (Django)(1) ---- (N) Reserva            (usuario_crea, opcional)
auth_user (Django)(1) ---- (N) BitacoraAuditoria  (RESTRICT: no se borra el usuario)
```


### 2. Diccionario de entidades


#### HUESPED


| Campo | Tipo / Notas |
|---|---|
| id_huesped | PK |
| nombres, apellidos | CharField |
| tipo_documento | RUT / PASAPORTE / DNI |
| num_documento_cifrado | CharField — AES-256-GCM, nunca texto plano |
| documento_hash | CharField único — blind index HMAC-SHA256 (buscar sin descifrar) |
| fec_vencimiento_doc | DateField, opcional |
| nacionalidad, email, telefono | CharField / EmailField |
| consentimiento_ley | BooleanField — obligatorio (Ley N° 19.628 / N° 21.719) |
| fecha_retencion_max | DateField — límite legal de conservación (por defecto hoy + 365 días) |


#### RESERVA


| Campo | Tipo / Notas |
|---|---|
| id_reserva | PK |
| huesped_id | FK → Huesped (RESTRICT) |
| habitacion_id | FK → Habitacion (RESTRICT) |
| usuario_crea_id | FK → auth_user (SET_NULL, nulo en pre-registro web) |
| codigo_reserva | CharField único, autogenerado (HT-XXXXXXXX) |
| fecha_inicio, fecha_fin | DateField — rango [inicio, fin) |
| canal_origen | BOOKING / DIRECTA / WEB |
| estado_reserva | PENDIENTE / CONFIRMADA / CHECKIN / CHECKOUT / CANCELADA (máquina de estados) |
| fecha_checkin, fecha_checkout | DateTimeField, opcionales |


#### HABITACION


| Campo | Tipo / Notas |
|---|---|
| id_habitacion | PK |
| numero | CharField único |
| tipo_habitacion | DOBLE / MATRIMONIAL |
| capacidad_plazas | PositiveIntegerField |
| precio_noche | DecimalField (CLP, sin decimales) |
| estado_limpieza | LIMPIA / SUCIA / MANTENIMIENTO |
| disponible | BooleanField |


#### PAGO


| Campo | Tipo / Notas |
|---|---|
| id_pago | PK |
| reserva_id | FK → Reserva (RESTRICT) |
| monto_total | DecimalField |
| metodo_pago | EFECTIVO / TARJETA / TRANSFERENCIA |
| estado_pago | PENDIENTE / PAGADO / ANULADO |
| num_comprobante | CharField único, autogenerado (CP-AAAAMMDD-XXXXXX) |
| fecha_pago | DateTimeField |


#### SERVICIO_SECUNDARIO


| Campo | Tipo / Notas |
|---|---|
| id_servicio | PK |
| nombre_producto | CharField |
| categoria | ARTESANIA / CAMPING / CAFETERIA |
| precio_unitario | DecimalField |
| stock_disponible | PositiveIntegerField |
| activo | BooleanField |


#### CONSUMO_SERVICIO


| Campo | Tipo / Notas |
|---|---|
| id_consumo | PK |
| reserva_id | FK → Reserva (RESTRICT, opcional: venta a público sin reserva) |
| servicio_id | FK → ServicioSecundario (RESTRICT) |
| tipo_operacion | VENTA / ARRIENDO / SOLICITUD_HUESPED |
| cantidad | PositiveIntegerField |
| subtotal | DecimalField, calculado (no editable) |
| fecha_solicitud | DateTimeField |


#### PERFIL_USUARIO


| Campo | Tipo / Notas |
|---|---|
| id_perfil | PK |
| usuario_id | FK → auth_user (OneToOne) |
| rol | ADMIN / RECEPCIONISTA |


#### LOG_SINCRONIZACION  (tabla inmutable: solo INSERT)


| Campo | Tipo / Notas |
|---|---|
| id_log | PK |
| reserva_id | FK → Reserva (SET_NULL, opcional) |
| fecha_hora | DateTimeField |
| canal_externo | CharField (por defecto "Booking.com") |
| codigo_http | IntegerField (0 = sin conexión) |
| estado_sync | EXITO / ERROR |
| mensaje_detalle | CharField |


#### BITACORA_AUDITORIA  (tabla inmutable: solo INSERT)


| Campo | Tipo / Notas |
|---|---|
| id_bitacora | PK |
| usuario_id | FK → auth_user (RESTRICT: no se borra un usuario con historial) |
| accion_realizada | CharField |
| tabla_afectada | CharField |
| id_registro_afectado | PositiveBigIntegerField, opcional |
| fecha_hora | DateTimeField |


### 3. Protección de datos personales dentro del modelo relacional

- **Cifrado:** `Huesped.num_documento_cifrado` guarda `base64(nonce || ciphertext || tag)` de AES-256-GCM (autenticado, con AAD fijo `b"huesped.documento"`), generado por `seguridad.cifrar()`. Se usa AES-256-GCM directo y no Fernet porque Fernet cifra con AES-128.
- **Blind index:** `Huesped.documento_hash` es un HMAC-SHA256 (clave derivada de `FIELD_ENCRYPTION_KEY`, dominio separado de la clave de cifrado) que permite detectar duplicados y buscar por documento **sin descifrar** ningún valor.
- **Retención:** `fecha_retencion_max` se calcula por defecto como hoy + `HUESPED_RETENCION_DIAS` (365 días). El job de purga automática (management command / tarea programada) que borre los registros vencidos es **trabajo pendiente**: el modelo ya deja la fecha límite lista para que ese proceso se implemente.
- **Trazabilidad inmutable:** en vez de un almacén NoSQL/Key-Value, `LogSincronizacion` y `BitacoraAuditoria` son tablas relacionales normales que heredan de `RegistroInmutable`: `save()` lanza `PermissionDenied` ante cualquier UPDATE y `delete()` siempre falla.


## Paso 4: Estándares de Programación Segura


### 1. Funciones y Permisos por Rol (RBAC)


| Rol | Gestión usuarios | Reportes financieros | Crear/editar reservas | Check-in / Check-out | Venta de servicios |
|---|---|---|---|---|---|
| Administrador | Sí | Sí | Sí | Sí | Sí |
| Recepcionista | No | No | Sí | Sí | Sí |


> El Huésped no figura en la tabla porque no es un rol de acceso al sistema; no tiene cuenta ni permisos — solo origina reservas vía `canal_origen = WEB`. `PerfilUsuario.rol` documenta hoy el rol de cada usuario; la restricción de permisos por rol a nivel de vistas de la app propia (más allá de lo que ya ofrece el admin de Django) es parte del trabajo pendiente del Paso 2.


### 2. Estándares de Validación, Autenticación y Autorización

- **Autenticación:** sesiones estándar de Django (`django.contrib.sessions`), cookie `HttpOnly`, `SameSite=Lax`, expiración a las 8 horas. *No se usa JWT* — el proyecto no expone una API REST hoy; si en el futuro se agrega una (p. ej. para el pre-registro móvil del huésped), ahí correspondería evaluar tokens (DRF + JWT).
- **Intentos fallidos de login:** *pendiente* — Django no limita intentos por sí solo; se recomienda `django-axes` u otro limitador antes de exponer el sistema en producción.
- **Validación de entradas (OWASP):** el ORM de Django usa siempre sentencias parametrizadas (previene inyección SQL) y, cuando existan templates propios, el auto-escape de Django previene XSS por defecto. Las reglas de negocio se centralizan en `Model.clean()`, forzadas también fuera de formularios gracias a `ValidaAlGuardar.full_clean()` dentro de `save()`.
- **Gestión de errores:** mensajes genéricos hacia el cliente cuando `DEBUG=False`; la traza completa solo queda en los logs del servidor.


### 3. Cifrado y Protección de Datos (Cumplimiento Ley N° 19.628 y Ley N° 21.719)

- **Cifrado en tránsito:** HTTPS/TLS obligatorio en producción — `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS (`SECURE_HSTS_SECONDS=31536000` con subdominios y preload) activados solo cuando `DEBUG=False`.
- **Cifrado en reposo — contraseñas:** Argon2id como *hasher* primario (`PASSWORD_HASHERS`), con PBKDF2 como compatibilidad; longitud mínima de 10 caracteres.
- **Cifrado en reposo — documento de identidad:** AES-256-GCM autenticado en la columna `Huesped.num_documento_cifrado` (no en un archivo ni directorio aparte); clave `FIELD_ENCRYPTION_KEY` de 32 bytes en base64 urlsafe, obligatoria en producción.
- **Eliminación segura:** `fecha_retencion_max` calculada por modelo; el script/tarea de purga automática que borre huéspedes vencidos está **pendiente de implementar**.
