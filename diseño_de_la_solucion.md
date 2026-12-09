**INACAP**
Sede: Punta Arenas
Carrera: Analista Programador
Proyecto: Hostal Terra -Sistema de Gestión Integral (Proyecto de Título)
Integrante(s): Diomedes Trinidad, Christian Martínez, Julio Díaz
Docente guía: Dennis Armando Juarez Cantellano

---

# Informe de Diseño de la Solución Informática — Hostal Terra

Informe técnico de diseño correspondiente al Proyecto de Título. Sistema de gestión de reservas, huéspedes, habitaciones, pagos, servicios secundarios (POS) y sincronización con Booking.com, construido en Django 5.


> Este informe describe la arquitectura, el modelo de datos y los estándares de seguridad.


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

- **Capa de Presentación:** tres interfaces que consumen la misma lógica.
  - **SPA React** (`frontend/` → compilada en `static/app/`), servida en `/app/` para el personal. Consume la **API REST** de DRF (`/api/`), con sesión de Django y CSRF.
  - **Portal del huésped y sitio público en React**, servidos por plantillas mínimas de Django (`portal.html`, `publico.html`).
  - **Plantillas de Django:** login y registro de personal (`templates/`).
  - **Panel de administración de Django** (`/admin/`), para soporte técnico.
- **Capa de Negocio:** las reglas de **una tabla** viven en los modelos (`Reserva.clean()/save()`, `ConsumoServicio`, `Huesped.asignar_documento()`). Las que **coordinan varios modelos** (check-in con firma, check-out, saldo, portal, webhook y conciliación con Booking.com, cobros, caja y reembolsos) viven en `services.py` y `services_cobros.py`. La sincronización con Booking.com se encapsula en los patrones GoF de `gestion/patterns.py`. Las vistas no contienen lógica de negocio.
- **Capa de Datos (persistencia):** esquema **100% relacional en 3FN**. Por restricción explícita de diseño del proyecto **no se usan `JSONField`, `FileField` ni `ImageField`**: todo —incluyendo documentos de identidad cifrados y logs de sincronización— vive en columnas tipadas de tablas relacionales. SQLite en desarrollo; PostgreSQL en producción (requerido por el bloqueo pesimista `select_for_update()`).


### 3. Vista de Desarrollo (Módulos reales del repositorio)

- `config/`: `settings.py`, `urls.py`, `wsgi.py`/`asgi.py` — configuración del proyecto Django.
- `gestion/` (única app Django):

- `models/` — 20 tablas relacionales, organizadas por dominio (`alojamiento`, `huespedes`, `documentos`, `reservas`, `pagos`, `pasarelas`, `servicios`, `checkin`, `tributario`, `trazabilidad`, `usuarios`). También contiene 3 clases base abstractas: `ValidaAlGuardar` (fuerza `full_clean()` en `save()`), `RegistroInmutable` (tablas de solo INSERT) y `ArchivoBinario` (archivo cifrado en `BinaryField`).
- `services.py`, `services_cobros.py` — reglas que coordinan varios modelos.
- `api.py`, `api_cobros.py`, `serializers*.py` — API REST (DRF): un `ModelViewSet` por recurso y `APIView` para disponibilidad, calendario, reportes, panel del día, portal y webhook.
- `views.py`, `forms.py` — páginas de Django: login con bloqueo, registro de personal, SPA y portal.
- `permissions.py` — roles (`EsPersonal`, `EsAdmin`, `PermisosPorAccionMixin`), validados en el servidor.
- `reportes.py` — agregaciones (`aggregate`/`annotate`) y exportación CSV/PDF.
- `pasarelas_pago.py` — pasarela de pago en línea simulada y Webpay Plus (Transbank).
- `patterns.py` — los dos patrones GoF del proyecto: **Singleton** (`ConexionBookingAPI`) y **Observer** (`ReservaSubject` / `IReservaObserver` / `SincronizadorBookingObserver`).
- `seguridad.py` — cifrado AES-256-GCM, *blind index* HMAC-SHA256, validación de archivos por contenido, firma HMAC, RUT chileno, IP real detrás del proxy.
- `signals.py` — crea automáticamente un `PerfilUsuario` al crear cualquier `User` (superusuario → rol ADMIN).
- `admin.py` — panel de administración de Django (soporte).
- `management/commands/` — `cargar_demo`, `sincronizar_booking`, `crear_usuarios_prueba`.
- `migrations/` — historial de esquema (0001 a 0004).
- `test/` — pruebas automatizadas (ver `docs/plan_y_resultados_pruebas.md`).
- Fuera de `gestion/`: `frontend/` (React), `templates/`, `tests/carga/` (Locust), `docs/`.


### 4. Vista de Procesos — Sincronización con Booking.com

La sincronización es **bidireccional**. La "API de Booking.com" es un mock interno (Singleton), pensado para reemplazarse por la integración real sin tocar el resto del flujo.

**Salida (Hostal Terra → Booking.com):**

```
1. Se crea/confirma/cancela una Reserva (SPA, API, admin o comando).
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
            |
            v
7. `python manage.py sincronizar_booking` (pensado para ejecutarse cada 15 min; hoy se lanza a mano) reintenta los envíos
   fallidos, hasta 8 intentos (2 horas); después quedan para revisión manual.
```

**Entrada (Booking.com → Hostal Terra):**

```
1. Booking.com envía un aviso a POST /api/booking/webhook/ con la cabecera
   X-Booking-Firma = "sha256=" + HMAC-SHA256(cuerpo, BOOKING_WEBHOOK_SECRET).
2. Sin firma válida -> 401, sin tocar la base de datos.
3. services.procesar_aviso_booking() aplica RESERVA_CREADA / MODIFICADA / CANCELADA:
   - es idempotente: un aviso repetido no duplica reservas (id_externo_booking único);
   - usa las mismas validaciones (anti-overbooking): un choque responde 409;
   - marca omitir_sincronizacion para no devolverle el mismo aviso (sin bucle).
4. Cada aviso deja un LogSincronizacion de ENTRADA (EXITO o ERROR).
5. sincronizar_booking también concilia: trae los avisos pendientes y los aplica
   con la misma lógica, por si algún webhook se perdió.
```


### 5. Vista Física (Topología de Despliegue)


```
[Navegador / Tablet de recepción]  [Huésped (portal)]  [Booking.com (webhook)]
              \                          |                     /
               +---------(HTTPS / TLS, proxy de Render)-------+
                                          |
                          [Render Web Service: gunicorn + Django]
                           SPA React (WhiteNoise) + API REST + admin
                                          |
              +---------------------------+---------------------------+
              |                           |                           |
   [Render PostgreSQL]          [ConexionBookingAPI]          [Transbank Webpay Plus]
   100% relacional; archivos     (Singleton, mock de la        (pago en línea; simulado
   cifrados en BinaryField;      extranet de Booking.com)       por defecto)
   caché en BD (cache_hostal)
```


> **No existe un "Servidor de Archivos" separado.** Los números de documento se cifran en una columna de texto (`Huesped.num_documento_cifrado`). Los escaneos, las firmas y las fotos de servicios se guardan **cifrados con AES-256-GCM en columnas `BinaryField`** de la base de datos (`DocumentoHuesped`, `FotoServicio`). Así no se pierden en el disco efímero de Render y quedan bajo el mismo respaldo que el resto de los datos.


## Paso 2: Diseño de Interfaces de Usuario (UI/UX)


> **Estado actual:** la interfaz propia está implementada como una SPA en React (`/app/`) el sitio público y el portal del huésped también en React, y plantillas de Django para el login y el registro. El panel de administración de Django queda solo como herramienta de soporte. Todos los procesos del alcance tienen pantalla, incluido el punto de venta.


### 1. Perfiles de Usuario y Funcionalidades Clave

- **Administradora / Gerente** (`PerfilUsuario.rol = ADMIN`): acceso total — aprobación y gestión de usuarios, reportes financieros, auditoría, catálogo de servicios, habitaciones y borrado de registros.
- **Recepcionista** (`PerfilUsuario.rol = RECEPCIONISTA`): acceso operativo — calendario, disponibilidad, reservas, huéspedes, check-in/out, cobros, caja y punto de venta.
- **Huésped:** no es un rol de autenticación. Recibe un **enlace firmado** (`/portal/<token>/`, válido hasta su fecha de salida) para hacer el check-in digital (datos, documento, consentimiento y firma), ver el catálogo y, ya alojado, pedir servicios.


### 2. Estructura de Navegación y Jerarquía

El menú lateral se arma según el rol; el servidor vuelve a validar cada permiso (ocultar una opción no basta).

| # | Pantalla | Rol | Funcionalidad | Estado |
|---|---|---|---|---|
| 1 | **Calendario** (inicio) | Personal | Grilla de habitaciones × días con las reservas por color. Al elegir un rango, el panel lateral muestra la disponibilidad y el motivo de cada bloqueo (ocupada, capacidad, mantenimiento). Se actualiza al cambiar filtros y cada 60 s (RNF-04). Desde aquí se abre el **formulario de reserva**. | Implementada |
| 2 | **Reservas** | Personal | Lista con filtros; confirmar, editar, cancelar y eliminar (solo canceladas, ADMIN). Abre la **cuenta de la reserva**: saldo, pagos (efectivo, tarjeta, transferencia y cobro en línea), comprobante PDF, reembolsos y consumos. | Implementada |
| 3 | **Check-in / Check-out** | Personal | Diálogo desde el Panel del día o desde Reservas: verifica los requisitos (consentimiento, documento y escaneo, que se puede cargar ahí mismo), captura la **firma en un lienzo táctil** y registra la llegada. Para la salida muestra el saldo de la cuenta. | Implementada |
| 4 | **Panel del día** | Personal | Indicadores del día; llegadas (botón de check-in), salidas de hoy o atrasadas y huéspedes alojados (check-out); habitaciones por preparar; últimas sincronizaciones con Booking.com y cantidad de errores. Se actualiza cada 60 s. | Implementada |
| 5 | **Huéspedes** | Personal | CRUD con validación de RUT al escribir, documento enmascarado, consentimiento y anonimización (ADMIN). | Implementada |
| 6 | **Habitaciones** | Personal (edición: ADMIN) | CRUD, estado de limpieza y disponibilidad. | Implementada |
| 7 | **Caja** | Personal | Apertura con fondo inicial, cierre con arqueo (esperado, contado y diferencia) y reembolsos en efectivo. | Implementada |
| 8 | **Reportes** | ADMIN | Ingresos, ticket promedio, ocupación y noches; por mes, canal y categoría; comparación con otro período; exportación CSV/PDF. | Implementada |
| 9 | **Usuarios** | ADMIN | Aprobación de solicitudes de registro, roles y desactivación. | Implementada |
| 10 | **Auditoría** | ADMIN | Dos pestañas de solo lectura: la bitácora de acciones (filtros por usuario, acción, tabla y fechas) y el registro de sincronización con Booking.com (por resultado y dirección). | Implementada |
| 11 | **Servicios (punto de venta)** | Personal (catálogo: ADMIN) | Venta y arriendo con cargo a una reserva o venta directa, solicitudes del huésped, arriendos por devolver, historial y catálogo con fotos. La venta directa descuenta stock, pero su cobro no entra al arqueo de caja. | Implementada |
| — | Login y registro de personal | Público | Plantillas de Django. | Implementadas |
| — | Portal del huésped | Enlace firmado | React: check-in digital, catálogo y pedidos. | Implementada |


### 3. Diagrama de Navegación (Mapa del Sitio)


```
[ Login ] ----> [ Registro de personal ] (queda pendiente de aprobación)
    |
    +--> [ /app/ SPA ]  (menú lateral según rol)
            |
            +--> [ Calendario + Disponibilidad ] --> [ Formulario de reserva ]
            +--> [ Panel del día ] ----------------> [ Check-in (firma) / Check-out ]
            +--> [ Reservas ] ---------------------> [ Cuenta: pagos, comprobante PDF, reembolsos ]
            +--> [ Huéspedes ]  [ Habitaciones ]  [ Caja: apertura / arqueo ]
            +--> [ Servicios: punto de venta, solicitudes, arriendos, catálogo ]
            +--> [ Reportes ] ---------------------> [ Exportar CSV / PDF ]          (ADMIN)
            +--> [ Usuarios ]  [ Auditoría ]                                         (ADMIN)

[ Enlace firmado ] --> [ Portal del huésped: check-in digital + servicios + pedidos ]   (sin cuenta)
```


### 4. Lineamientos visuales

- **Bootstrap 5** en todas las pantallas: el mismo menú lateral agrupado, tablas con encabezado claro, botones primarios para la acción principal y de contorno para las secundarias, y modales para los formularios (componentes comunes en `crud.jsx`).
- **Estados con insignias de color** consistentes en toda la app: verde = pagado/confirmado/limpia, amarillo = pendiente, rojo = fallido/mantenimiento, gris = anulado/cancelado.
- **Montos en CLP** y **fechas** con el formato chileno (`Intl` con locale `es-CL`, en `formatos.js` y `fechas.js`).
- **Mensajes en español**, siempre con la acción siguiente («Cancélela primero», «Abra la caja»). Los errores de validación del servidor se muestran junto al campo.
- **Accesibilidad:** roles ARIA en pestañas, alertas y búsquedas, etiquetas en los botones de solo ícono y diseño responsivo (el menú lateral muestra solo iconos en tablet, como la de recepción, y es desplegable en el móvil).


## Paso 3: Modelo de Base de Datos — 100% Relacional (3FN)

20 tablas en `gestion/models/` (más `auth_user` de Django y la tabla de caché `cache_hostal`), sin ningún campo JSON ni archivos en disco: los archivos van cifrados en columnas `BinaryField`.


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

Huesped          (1) ---- (N) DocumentoHuesped     (escaneo / firma; reserva opcional, SET_NULL)
Reserva          (1) ---- (1) DatosTributariosReserva
Reserva          (1) ---- (N) DocumentoTributario (N) ---- (N) Pago   (tabla intermedia M:N)
ServicioSecundario (1) -- (N) FotoServicio
Habitacion       (1) ---- (N) FotoHabitacion       (CASCADE: la foto es parte de la habitación)
Reserva          (1) -- (0..1) CheckinDigital      (inmutable, CASCADE)
Reserva          (1) ---- (N) EnvioEnlaceCheckin   (inmutable; FK opcional, SET_NULL)
Pago             (1) ---- (N) Reembolso
Pago             (1) ---- (N) TransaccionPasarela  (inmutable: bitácora de la pasarela)
SesionCaja       (1) ---- (N) Pago / Reembolso     (efectivo cobrado o devuelto en esa caja)
auth_user        (1) ---- (N) SesionCaja           (apertura y cierre, RESTRICT)
EventoWebhookPago                                   (independiente; único por proveedor + id_evento)
```

Las FK usan `RESTRICT` (o `SET_NULL` cuando el vínculo es opcional): no se borra en cascada nada que tenga valor contable. Las excepciones con `CASCADE` son `PerfilUsuario`, `FotoHabitacion` y `CheckinDigital`.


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
| estado_pago | PENDIENTE / PAGADO / ANULADO / FALLIDO |
| moneda, monto_moneda_original, tipo_cambio | CLP / USD / EUR y conversión del día |
| canal_cobro, proveedor, referencia_pasarela | Recepción o en línea; pasarela usada |
| tipo_tarjeta, marca_tarjeta, codigo_autorizacion, cuotas, num_voucher_pos | Solo datos no sensibles: nunca el número completo de la tarjeta |
| banco, num_operacion | Transferencias |
| sesion_caja_id, usuario_registra_id | FK → SesionCaja (RESTRICT) / auth_user (SET_NULL) |
| clave_idempotencia | Única: evita cobrar dos veces el mismo intento |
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
| estado | PENDIENTE / CONFIRMADO / DEVUELTO / RECHAZADO (solo CONFIRMADO descuenta stock) |
| cantidad | PositiveIntegerField |
| subtotal | DecimalField, calculado (no editable) |
| fecha_solicitud, fecha_devolucion | DateTimeField |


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


#### Tablas agregadas en las etapas de cobros, archivos, check-in y tributario

| Tabla | Campos principales | Restricciones / índices |
|---|---|---|
| DOCUMENTO_HUESPED | huesped_id (FK RESTRICT), reserva_id (FK SET_NULL), tipo (DOCUMENTO_IDENTIDAD / FIRMA), contenido_cifrado (BinaryField AES-256-GCM), tipo_mime, tamano_bytes, hash_sha256 | `ck_doc_tipo`, `ck_doc_mime`, `ck_doc_tamano`; la firma exige reserva; no se modifica, se reemplaza |
| FOTO_SERVICIO | servicio_id (FK RESTRICT), contenido (BinaryField), orden, tipo_mime, tamano_bytes, hash_sha256 | `uq_foto_servicio_orden`, `ck_foto_mime` (JPEG/PNG) |
| FOTO_HABITACION | habitacion_id (FK CASCADE), contenido (BinaryField, pública), orden, descripcion, tipo_mime, tamano_bytes, hash_sha256 | JPEG sin metadatos EXIF; máximo 12 por habitación |
| CHECKIN_DIGITAL *(inmutable)* | reserva_id (OneToOne), completado_en, hora_llegada_estimada, firma_incluida, version_consentimiento | Una sola vez por reserva |
| ENVIO_ENLACE_CHECKIN *(inmutable)* | reserva_id (FK SET_NULL), canal, destinatario (correo enmascarado), motivo, estado, detalle_error, usuario_id, fecha_hora | `ix_envio_reserva_estado`, `ck_envio_*` |
| SESION_CAJA | usuario_apertura_id, usuario_cierre_id, moneda, estado (ABIERTA / CERRADA), fondo_inicial, efectivo_esperado, efectivo_contado, diferencia, fechas | Una sola caja abierta por usuario y moneda (`UniqueConstraint` condicional) |
| REEMBOLSO | pago_id (FK RESTRICT), monto, estado (PENDIENTE / COMPLETADO / FALLIDO), motivo, referencia_proveedor, sesion_caja_id, usuario_id | `ck_reembolso_*`; la suma no puede superar lo pagado |
| TRANSACCION_PASARELA *(inmutable)* | pago_id, proveedor, operacion, token, orden_compra, resúmenes de solicitud y respuesta, codigo_http, exitosa, error | `ix_trx_proveedor_token`, `ix_trx_orden_compra`; solo INSERT |
| EVENTO_WEBHOOK_PAGO | proveedor, id_evento, cuerpo (sin datos de tarjeta), firma_valida, recibido_en, procesado_en | `uq_webhook_pago_evento` (idempotencia) |
| DATOS_TRIBUTARIOS_RESERVA | reserva_id (OneToOne), razón social, RUT, email, dirección, país de residencia, es_turista_extranjero, aplica_exencion_iva | Exención de IVA para turistas extranjeros |
| DOCUMENTO_TRIBUTARIO | reserva_id (FK), pagos (M:N), tipo (boleta / factura / nota de crédito…), estado (BORRADOR → ENVIADO → ACEPTADO / RECHAZADO / ANULADO), folio, montos | Preparado para la integración con el SII |


#### Índices para las consultas frecuentes

| Índice | Consulta que acelera |
|---|---|
| `ix_reserva_hab_fechas` (habitacion, fecha_inicio, fecha_fin) | Anti-overbooking, disponibilidad y calendario |
| `ix_reserva_estado` | Filtros por estado y reservas activas |
| `ix_huesped_email`, `documento_hash` (único) | Búsqueda de huéspedes y detección de duplicados sin descifrar |
| `ix_huesped_retencion` (anonimizado, fecha_retencion_max) | Huéspedes con la retención vencida |
| `ix_pago_estado_fecha` (estado_pago, fecha_pago) | Reportes de ingresos por período |
| `ix_pago_ref_pasarela`, `ix_trx_*` | Retorno y conciliación de la pasarela |
| `ix_consumo_estado` (estado, tipo_operacion) | Saldo de la cuenta y reportes por categoría |

Además, más de 30 `CheckConstraint` replican en la base de datos las reglas del modelo (montos ≥ 0, fechas coherentes, valores de los *choices*). Así, ni un `UPDATE` manual puede dejar datos inválidos.


### 3. Protección de datos personales dentro del modelo relacional

- **Cifrado:** `Huesped.num_documento_cifrado` guarda `base64(nonce || ciphertext || tag)` de AES-256-GCM (autenticado, con AAD fijo `b"huesped.documento"`), generado por `seguridad.cifrar()`. Se usa AES-256-GCM directo y no Fernet porque Fernet cifra con AES-128.
- **Blind index:** `Huesped.documento_hash` es un HMAC-SHA256 (clave derivada de `FIELD_ENCRYPTION_KEY`, dominio separado de la clave de cifrado) que permite detectar duplicados y buscar por documento **sin descifrar** ningún valor.
- **Retención:** `fecha_retencion_max` se calcula como hoy + `HUESPED_RETENCION_DIAS` (365 días) y se extiende con cada check-out. Al vencer, el huésped se puede **anonimizar** (`Huesped.anonimizar()`), lo que conserva las reservas y los pagos sin datos personales. El comando `python manage.py anonimizar_huespedes` hace lo mismo con todos los vencidos; la tarea diaria ya está definida (`.github/workflows/tareas-diarias.yml`); falta activarla en producción (`TAREAS_TOKEN` y `TAREAS_APLICAR=1`), porque sin eso no aplica cambios.
- **Trazabilidad inmutable:** en vez de un almacén NoSQL/Key-Value, `LogSincronizacion` y `BitacoraAuditoria` son tablas relacionales normales que heredan de `RegistroInmutable`: `save()` lanza `PermissionDenied` ante cualquier UPDATE y `delete()` siempre falla.


## Paso 4: Estándares de Programación Segura


### 1. Funciones y Permisos por Rol (RBAC)


| Rol | Usuarios y auditoría | Reportes financieros | Habitaciones y catálogo (edición) | Reservas, huéspedes, check-in/out | Cobros y caja | Reembolsos y borrados |
|---|---|---|---|---|---|---|
| Administradora | Sí | Sí | Sí | Sí | Sí | Sí |
| Recepcionista | No | No | No (solo consulta y estado de limpieza) | Sí | Sí | No |


> El Huésped no figura en la tabla porque no tiene cuenta: accede solo a su propia reserva mediante un enlace firmado (`django.core.signing`, con sal propia), válido mientras la reserva esté activa y hasta su fecha de salida.

Los permisos se validan **en el servidor** (`gestion/permissions.py`): `EsPersonal`, `EsAdmin` y `PermisosPorAccionMixin` (permisos por acción, por ejemplo `{"destroy": [EsAdmin], "*": [EsPersonal]}`). Ocultar una opción del menú no basta: una petición directa a la API sin el rol responde 403. Una cuenta nueva nace inactiva (`is_active=False`) hasta que la administradora la aprueba.


### 2. Estándares de Validación, Autenticación y Autorización

- **Autenticación:** sesiones estándar de Django, cookie `HttpOnly`, `SameSite=Lax`, expiración a las 8 horas. La API REST (DRF) usa la **misma sesión más el token CSRF**, porque la SPA se sirve desde el mismo dominio. *No se usa JWT*: no hay clientes de terceros y la cookie `HttpOnly` no es accesible desde JavaScript, a diferencia de un token guardado en el navegador.
- **Intentos fallidos de login:** bloqueo de **15 minutos tras 5 intentos fallidos** por IP + usuario (`LoginHostalView`, contador en el caché en BD). El registro público de personal también tiene un límite de solicitudes por IP.
- **Limitación de peticiones (throttling):** por tipo de cliente — anónimo 600/h, usuario 3000/h, portal del huésped 30/min y webhook 120/min.
- **Integraciones firmadas:** el webhook de Booking.com exige HMAC-SHA256 del cuerpo (comparación en tiempo constante) y, sin secreto configurado, responde 503 (falla cerrado). Además, cada aviso es idempotente.
- **Archivos:** se validan por su **contenido** (firma binaria y verificación con Pillow), no por la extensión ni por el `Content-Type`, con un tamaño máximo; se guardan cifrados y con hash SHA-256 de integridad.
- **IP real detrás del proxy:** `seguridad.ip_cliente()` toma la IP agregada por el proxy de confianza (`NUM_PROXIES`), no la que el cliente puede falsificar en `X-Forwarded-For`.
- **Cabeceras:** `X-Frame-Options: DENY` (contra clickjacking), `nosniff`, `Referrer-Policy: same-origin` y HSTS.
- **Validación de entradas (OWASP):** el ORM de Django usa siempre sentencias parametrizadas (previene inyección SQL) y el auto-escape de las plantillas de Django y el renderizado de React previenen XSS por defecto. Las exportaciones CSV neutralizan fórmulas (`=`, `+`, `-`, `@`) contra la inyección en planillas. Las reglas de negocio se centralizan en `Model.clean()`, forzadas también fuera de formularios gracias a `ValidaAlGuardar.full_clean()` dentro de `save()`.
- **Gestión de errores:** mensajes genéricos hacia el cliente cuando `DEBUG=False`; la traza completa solo queda en los logs del servidor. El portal del huésped usa mensajes genéricos para no revelar datos de otras personas (por ejemplo, ante un documento duplicado).
- **Trazabilidad:** `services.auditar()` deja en `BitacoraAuditoria` (inmutable) las acciones críticas: confirmaciones, cancelaciones, check-in/out, cobros, reembolsos, borrados y exportaciones de reportes.
- **Verificación:** los controles anteriores tienen pruebas automatizadas (`gestion/test/test_seguridad.py`, `test_api_reservas.py`) y `python manage.py check --deploy` no reporta problemas (ver `docs/plan_y_resultados_pruebas.md`).


### 3. Cifrado y Protección de Datos (Cumplimiento Ley N° 19.628 y Ley N° 21.719)

- **Cifrado en tránsito:** HTTPS/TLS obligatorio en producción — `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS (`SECURE_HSTS_SECONDS=31536000` con subdominios y preload) activados solo cuando `DEBUG=False`.
- **Cifrado en reposo — contraseñas:** Argon2id como *hasher* primario (`PASSWORD_HASHERS`), con PBKDF2 como compatibilidad; longitud mínima de 10 caracteres.
- **Cifrado en reposo — documento de identidad:** AES-256-GCM autenticado en la columna `Huesped.num_documento_cifrado` (no en un archivo ni directorio aparte); clave `FIELD_ENCRYPTION_KEY` de 32 bytes en base64 urlsafe, obligatoria en producción. En pantalla el documento se muestra enmascarado (`******785`).
- **Cifrado en reposo — archivos:** escaneos, firmas y fotos con AES-256-GCM y un contexto propio por archivo (no se puede mover el cifrado de un registro a otro).
- **Retención y anonimización:** `fecha_retencion_max` se extiende 365 días desde cada check-out. `Huesped.pendientes_de_anonimizar()` lista a los huéspedes con la retención vencida y sin reservas activas, y la administradora los **anonimiza** desde la API/SPA: se borran los datos personales y los archivos, y se conserva el historial contable. El comando `anonimizar_huespedes` (con `--simular`) la aplica a todos los vencidos. *Pendiente:* la tarea diaria ya está definida (`.github/workflows/tareas-diarias.yml`); falta activarla en producción (`TAREAS_TOKEN` y `TAREAS_APLICAR=1`), porque sin eso no aplica cambios.
