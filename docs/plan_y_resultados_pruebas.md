# Plan, ejecución y resultados de pruebas — Hostal Terra

| | |
|---|---|
| Versión del documento | 1.2 (agrega la ejecución 3, sección 7.6) |
| Fecha de ejecución | 18-11-2026 |
| Rama / commit base | Ejecución 1: `88dd453` · Ejecución 2: `f4d3d48` |
| Responsable | Equipo Hostal Terra |
| Requisitos de referencia | `diseño_de_la_solucion.md` (CU-01 a CU-06, RF, RNF-SEG) |

## 1. Objetivo y alcance

Verificar que el backend de Hostal Terra cumple los casos de uso del diseño (CU-01 a CU-06), los
controles de seguridad (RNF-SEG) y el rendimiento esperado bajo carga, documentando el resultado
de cada caso, las discrepancias encontradas y las recomendaciones de mejora.

**Dentro del alcance:** modelos y reglas de negocio, servicios, API REST, permisos por rol, webhook
de Booking.com, portal del huésped, cobros y caja, seguridad y carga concurrente.

**Fuera del alcance:** la interfaz de React (se verifica manualmente; sus llamadas a la API sí
están probadas, ver 6.7) y la pantalla del Punto de venta (CU-05), que no se construyó por decisión
del proyecto. Su lógica de stock sí se prueba por modelo, API y concurrencia (6.8).

## 2. Tipos de prueba

| Tipo | Herramienta | Qué valida |
|---|---|---|
| Unitaria | `django.test.TestCase` | Reglas de un modelo o función aislada (estados, cifrado, RUT). |
| Integración | `TestCase` + `APIClient` | Endpoint completo: autenticación, permisos, serializador, modelo, BD y auditoría. |
| Borde | Casos parametrizados (`subTest`, `pytest.mark.parametrize`) | Límites: día de salida = día de llegada, capacidad exacta, tamaño máximo de archivo, 5 intentos de login. |
| Negativa | Igual que las anteriores | Entradas inválidas, firmas alteradas, accesos sin rol, transiciones prohibidas. |
| Carga y estrés | Locust 2.47 + gunicorn + PostgreSQL | Tiempos de respuesta, errores y anti-overbooking con peticiones concurrentes reales. |

## 3. Entorno de ejecución

| Componente | Versión |
|---|---|
| Sistema operativo | Fedora Linux (kernel 7.3), 8 CPU |
| Python | 3.14.10 (venv local; producción usa 3.12, ver D-08) |
| Django / DRF | 5.2.18 / ≥ 3.15 |
| Base de datos (unitarias) | SQLite en memoria (la crea el runner de Django) |
| Base de datos (carga) | PostgreSQL 18.6, base aislada `hostal_terra_carga` (se borra al terminar) |
| Servidor (carga) | gunicorn, 4 workers, `DEBUG=False` |

## 4. Protocolo de ejecución

1. Preparar el entorno:
   ```bash
   source .venv/bin/activate
   pip install -r requirements-dev.txt     # incluye requirements.txt + pytest + pytest-django
   ```
2. **Suite de Django** (unitarias e integración): `python manage.py test gestion -v 2`.
   Criterio de aceptación: 0 fallos y 0 errores.
3. **Suite completa con pytest** (agrega los tests escritos con pytest): `pytest`.
   Criterio de aceptación: 0 fallos.
4. **Cobertura** (opcional): `coverage run --source=gestion --omit="gestion/migrations/*,gestion/test/*" manage.py test gestion && coverage report`.
5. **Carga y estrés** (instrucciones completas en la cabecera de `tests/carga/locustfile.py`):
   1. Crear una base PostgreSQL aparte y exportar `DATABASE_URL`, `DJANGO_SETTINGS_MODULE=settings_carga`,
      `PYTHONPATH=tests/carga`, `DEBUG=False`.
   2. `migrate`, `createcachetable`, `collectstatic`, `cargar_demo`, `crear_usuarios_prueba` y crear
      `recep1`/`recep2` con la misma clave.
   3. Levantar `gunicorn config.wsgi -w 4`.
   4. Ejecutar Locust en tres escenarios: **carga** (50 usuarios, 5/s, 2 min), **estrés** (150
      usuarios, 15/s, 2 min, `LOCUST_OFFSET_DIAS=10` para usar otra ventana de fechas) y
      **competencia por stock** (crear un servicio con stock 50 y correr
      `LOCUST_SERVICIO_ID=<id> locust ... CompetidorStock -u 60 -r 20 -t 40s`).
   5. Verificar la integridad en la BD: ninguna reserva activa debe solapar a otra en la misma
      habitación, y las ventas confirmadas del servicio deben ser exactamente su stock inicial, con stock final 0.
   Criterio de aceptación: 0 % de errores HTTP, p95 global < 1 s, 0 solapamientos y 0 sobreventas.
6. Registrar los resultados en este documento (secciones 6 y 7) y las discrepancias en la sección 8.

## 5. Matriz de trazabilidad: casos de uso → pruebas

| Caso de uso / requisito | Archivo(s) de prueba | N° tests |
|---|---|---|
| **CU-01** Gestionar reservas y disponibilidad | `test_reservas.py` (MaquinaEstados, Overbooking, Capacidad), `test_api_reservas.py` (FlujoReservaApi), `test_utils.py`, `test_utils_api.py` | 17 + 14 casos parametrizados |
| **CU-02** Sincronizar con Booking.com | `test_reservas.py` (ObserverBooking), `test_api_reservas.py` (WebhookBooking), `test_comandos.py` (SincronizarBooking) | 12 |
| **CU-03** Check-in / check-out | `test_reservas.py` (CheckinCheckout), `test_api_reservas.py` (RecepcionApi) | 7 |
| **CU-04** Cobro y comprobante | `test_cobros.py`, `test_api_cobros.py` | 65 |
| **CU-05** Servicios secundarios (stock) | `test_servicios.py`, `test_cobros.py` (consumos en la cuenta), Locust `CompetidorStock` | 10 + 1 escenario |
| **CU-06** Trazabilidad inmutable | `test_seguridad.py` (Inmutable), `test_api_reservas.py` (auditoría en el flujo) | 2 |
| Reportes de gestión: visitantes por nacionalidad según check-in real | `test_cobros.py` (ReportesTests) | 2 |
| RNF-SEG Cifrado, blind index, archivos, HMAC, IP, CSV | `test_seguridad.py` | 13 |
| RNF-SEG Autenticación y RBAC | `test_seguridad.py` (BloqueoLogin), `test_api_reservas.py` (Permisos) | 7 |
| Portal y check-in digital (enlace firmado, envío automático y rutas públicas) | `test_api_reservas.py` (PortalHuesped), `test_checkin_digital.py` | 6 |
| Retención y anonimización (RF-22) | `test_retencion.py` | 7 |
| Búsqueda y filtros de reservas (RF-20) | `test_filtros_reservas.py` | 4 |
| Catálogo y pedidos del portal (RF-13) | `test_portal_servicios.py` | 7 |
| Validación de RUT (módulo 11) | `test_rut.py` | 7 |
| Nacionalidad en formulario Django Admin de huéspedes | `test_admin.py` | 3 |
| Comandos de gestión (`cargar_demo`, `crear_usuarios_prueba`) | `test_comandos.py` | 2 |
| Rendimiento y concurrencia (RNF-04) | `tests/carga/locustfile.py` | 3 escenarios |

## 6. Casos de prueba y resultados

Leyenda: ✅ obtenido = esperado. Tipo: N = normal, B = borde, X = negativo, C = concurrencia.

### 6.1 Reservas (CU-01) — `gestion/test/test_reservas.py`, `test_api_reservas.py`

| ID | Escenario | Tipo | Resultado esperado | Obtenido |
|---|---|---|---|---|
| CP-RES-01 | Crear reserva y confirmarla | N | Nace `PENDIENTE`, pasa a `CONFIRMADA` | ✅ |
| CP-RES-02 | Reabrir una reserva cancelada (a PENDIENTE, CONFIRMADA o CHECKIN) | X | `ValidationError` «Transición inválida» en los 3 destinos | ✅ |
| CP-RES-03 | Devolver una confirmada a pendiente | X | «Transición inválida» | ✅ |
| CP-RES-04 | Crear una reserva directamente en `CHECKIN` | X | `ValidationError` | ✅ |
| CP-RES-05 | Fecha de salida igual o anterior a la llegada (0 y −2 noches) | B | `ValidationError` | ✅ |
| CP-RES-06 | Reserva que llega el día que otra sale, y que sale el día que otra llega | B | Se acepta (rango `[inicio, fin)`) | ✅ |
| CP-RES-07 | Cruce al inicio, al final, contenida, envolvente e idéntica | X | «Overbooking» en los 5 casos | ✅ |
| CP-RES-08 | Cancelar libera las fechas | N | Se puede reservar el mismo rango | ✅ |
| CP-RES-09 | Mismo rango en otra habitación | N | Se acepta | ✅ |
| CP-RES-10 | Modificar fechas hacia un choque | X | «Overbooking» | ✅ |
| CP-RES-11 | Reservar una habitación marcada no disponible | X | `ValidationError` | ✅ |
| CP-RES-12 | Capacidad exacta (2/2) y excedida (3/2) | B | Acepta 2; rechaza 3 con «admite 2» | ✅ |
| CP-RES-13 | API: crear → borrar activa → confirmar → cancelar → borrar | N/X | 201 → 409 → 200 → 200 → 204 y bitácora con las 3 acciones | ✅ |
| CP-RES-14 | API: overbooking | X | HTTP 400 con «Overbooking» | ✅ |
| CP-RES-15 | API: cambiar `estado_reserva` por PATCH | X | Se ignora (campo de solo lectura); sigue `PENDIENTE` | ✅ |
| CP-RES-16 | API: borrar una habitación con reservas | X | HTTP 409 | ✅ |
| CP-RES-17 | API: rango invertido, fechas mal escritas, rango > 60 días | X | HTTP 400 en los 3 casos | ✅ |
| CP-RES-18 | `superposicion_de_fechas`: 6 combinaciones de rangos + fechas invertidas | B/X | Cruce solo si comparten una noche; `ValueError` si inicio > fin | ✅ (tras corregir D-01) |
| CP-RES-19 | `/api/disponibilidad/`: 7 combinaciones contra una reserva del 10 al 15 | B | Libre en los bordes; ocupada con motivo «Ocupada (10-06…)» en los 5 cruces | ✅ (tras corregir D-03) |

### 6.2 Check-in y check-out (CU-03) — `test_reservas.py`

| ID | Escenario | Tipo | Resultado esperado | Obtenido |
|---|---|---|---|---|
| CP-CHK-01 | Check-in sin consentimiento, documento, escaneo ni firma | X | Error que lista los 4 requisitos faltantes | ✅ |
| CP-CHK-02 | Check-in antes de la fecha de llegada | B | Error «fecha de llegada» | ✅ |
| CP-CHK-03 | Check-in fallido no deja la firma guardada | X | Transacción revertida: 0 firmas | ✅ |
| CP-CHK-04 | Flujo completo check-in → check-out | N | Estados `CHECKIN` y `CHECKOUT`; retención del huésped ≥ hoy + 365 días (Ley 21.719) | ✅ |
| CP-CHK-05 | Check-out sin check-in previo | X | «Transición inválida» | ✅ |

### 6.3 Sincronización con Booking.com (CU-02) — `test_reservas.py`, `test_api_reservas.py`

| ID | Escenario | Tipo | Resultado esperado | Obtenido |
|---|---|---|---|---|
| CP-BKG-01 | Crear y cancelar notifican al observador | N | 2 registros `SALIDA` en `LogSincronizacion` | ✅ |
| CP-BKG-02 | Cambio originado en Booking (`omitir_sincronizacion`) | B | No se reenvía (sin bucle) | ✅ |
| CP-BKG-03 | Reserva inválida (overbooking) | X | No se encola ninguna notificación (`on_commit`) | ✅ |
| CP-BKG-04 | Webhook sin firma, con firma alterada o con otro algoritmo | X | HTTP 401 y la BD queda intacta | ✅ |
| CP-BKG-05 | Webhook `RESERVA_CREADA` repetido | B | 201 la primera vez, 200 la segunda; 1 sola reserva `BOOKING`/`CONFIRMADA` | ✅ |
| CP-BKG-06 | Webhook que provoca overbooking | X | HTTP 409 y log `ENTRADA`/`ERROR` | ✅ |
| CP-BKG-07 | Cancelar una reserva inexistente y una existente | N/X | 404 y 200 (queda `CANCELADA`) | ✅ |
| CP-BKG-08 | Cuerpo no JSON y aviso incompleto | X | HTTP 400 | ✅ |
| CP-BKG-09 | Webhook sin `BOOKING_WEBHOOK_SECRET` configurado | X | HTTP 503 (falla cerrado) | ✅ |

### 6.4 Seguridad (RNF-SEG) — `test_seguridad.py`, `test_api_reservas.py`

| ID | Escenario | Tipo | Resultado esperado | Obtenido |
|---|---|---|---|---|
| CP-SEG-01 | Cifrar y descifrar un documento | N | Mismo texto | ✅ |
| CP-SEG-02 | Cifrar dos veces el mismo valor | N | Textos cifrados distintos (nonce aleatorio) | ✅ |
| CP-SEG-03 | Alterar 1 bit del texto cifrado | X | Falla la autenticación GCM | ✅ |
| CP-SEG-04 | Descifrar un archivo con el contexto de otro registro | X | Falla | ✅ |
| CP-SEG-05 | Documento guardado en la BD | N | No aparece en texto plano; se muestra enmascarado `******785` | ✅ |
| CP-SEG-06 | Blind index | N | Determinista, de 64 hex, y distinto por tipo de documento | ✅ |
| CP-SEG-07 | Dos huéspedes con el mismo documento | X | `ValidationError` | ✅ |
| CP-SEG-08 | Archivo vacío, ejecutable disfrazado, PNG truncado, PDF sin `%%EOF` | X | Rechazados por contenido, no por extensión | ✅ |
| CP-SEG-09 | Archivo sobre el tamaño máximo | B | «supera el máximo» | ✅ |
| CP-SEG-10 | HMAC: válida, cuerpo alterado, sin prefijo, sin secreto | X | Solo la válida pasa | ✅ |
| CP-SEG-11 | `X-Forwarded-For` falsificado detrás de 1 proxy | X | Se toma la IP que agregó el proxy | ✅ |
| CP-SEG-12 | Celdas CSV `=`, `+`, `-`, `@` | X | Se anteponen con `'`; números negativos intactos | ✅ |
| CP-SEG-13 | Modificar o borrar un registro de la bitácora | X | `PermissionDenied` | ✅ |
| CP-SEG-14 | 5 logins fallidos y luego la clave correcta | B | Bloqueado: no inicia sesión | ✅ |
| CP-SEG-15 | 4 fallidos y luego la clave correcta | B | Inicia sesión (302) | ✅ |
| CP-SEG-16 | Anónimo, recepcionista y administradora contra 9 endpoints | X/N | Anónimo 401/403 en todos; recepcionista 403 en reportes, usuarios y auditoría, 200 en el resto; administradora 200 en todos | ✅ |
| CP-SEG-17 | Recepcionista crea habitación o borra reserva | X | HTTP 403 | ✅ |
| CP-SEG-18 | Cuenta pendiente de aprobación (`is_active=False`) | X | Sin acceso | ✅ |
| CP-SEG-19 | Portal con token válido, alterado y de reserva cancelada | N/X | 200, luego ≥ 400 y ≥ 400 | ✅ |
| CP-SEG-20 | El portal no expone el número de documento | X | Ni el número ni el campo cifrado en la respuesta | ✅ |
| CP-SEG-21 | Abrir `/portal` sin token y abrir el enlace firmado | N | Redirige a `/portal/` y ambas páginas responden 200 con instrucciones o datos del enlace | ✅ |
| CP-SEG-22 | Rutas del check-in y estado de recepción | X | La ruta pública reconoce la URL (405 a GET); el estado autenticado responde y marca la reserva | ✅ |
| CP-SEG-23 | Confirmar una reserva próxima a la llegada | B | Envía un correo con enlace firmado y registra el envío | ✅ |

### 6.5 Cobros y caja (CU-04) — `test_cobros.py`, `test_api_cobros.py`

65 casos ya existentes (pasarela simulada y Webpay, reembolsos, sesiones de caja, saldo con
consumos, retorno de la pasarela, permisos y ausencia de N+1 en la cuenta). Todos ✅.

### 6.6 RUT — `test_rut.py`

7 casos (formatos válidos, dígito verificador incorrecto, caracteres extraños y rango del cuerpo). Todos ✅.

### 6.7 Recepción por API (pantalla Panel del día) — `test_api_reservas.py`

| ID | Escenario | Tipo | Resultado esperado | Obtenido |
|---|---|---|---|---|
| CP-CHK-06 | Secuencia de la pantalla: panel → requisitos → check-in sin firma → subir escaneo (multipart) → check-in con firma PNG → panel → check-out | N/X | La llegada aparece en el panel; falta el escaneo; sin firma 400; escaneo 201; solo falta «firma»; check-in 200 y el huésped figura como alojado; check-out 200; bitácora con `CARGAR_DOCUMENTO`, `CHECKIN` y `CHECKOUT` | ✅ |
| CP-CHK-07 | Firma que no es una imagen (ejecutable con extensión `.png`) | X | 400 «Formato no permitido» (rechazada por contenido) | ✅ |

### 6.8 Servicios secundarios y stock (CU-05) — `test_servicios.py`

| ID | Escenario | Tipo | Resultado esperado | Obtenido |
|---|---|---|---|---|
| CP-SRV-01 | Consumo pendiente y luego confirmado | N | El pendiente no descuenta; al confirmar descuenta y calcula el subtotal en el servidor | ✅ |
| CP-SRV-02 | Volver a guardar un consumo ya confirmado | B | No descuenta dos veces | ✅ |
| CP-SRV-03 | Vender exactamente el stock disponible y luego 1 más | B | Stock en 0; el segundo intento da «Stock insuficiente» y no altera el stock | ✅ |
| CP-SRV-04 | Devolver un arriendo | N | Repone el stock y registra la fecha de devolución | ✅ |
| CP-SRV-05 | Devolver una venta | X | `ValidationError` | ✅ |
| CP-SRV-06 | Rechazar y luego intentar confirmar | X | Stock intacto; «Transición inválida» | ✅ |
| CP-SRV-07 | Cambiar la cantidad de un consumo confirmado | X | «no puede modificarse» | ✅ |
| CP-SRV-08 | Confirmar una solicitud del huésped sin indicar venta o arriendo | X | Error; con `ARRIENDO` se confirma y descuenta | ✅ |
| CP-SRV-09 | Consumo de un servicio inactivo o en una reserva cancelada | X | «inactivo» / «ya no admite consumos» | ✅ |
| CP-SRV-10 | Recepcionista edita el catálogo | X/N | Lectura 200, edición 403; administradora 200 | ✅ |

### 6.9 Comandos de gestión — `test_comandos.py`

| ID | Escenario | Tipo | Resultado esperado | Obtenido |
|---|---|---|---|---|
| CP-CMD-01 | Booking.com caído (`BOOKING_API_MOCK_FORZAR_ERROR`) al crear y luego `sincronizar_booking` con el servicio restablecido | N | Queda 1 log de ERROR; el reintento da «1 reintentadas, 1 exitosas»; la siguiente ejecución ya no tiene pendientes | ✅ |
| CP-CMD-02 | Booking.com caído durante más de 8 reintentos | B | La reserva queda «agotada» para revisión manual | ✅ |
| CP-CMD-03 | Conciliación con un aviso pendiente repetido | B | 2 avisos procesados sin error, 1 sola reserva; la cola queda vacía | ✅ |
| CP-CMD-04 | `cargar_demo` dos veces y `--eliminar --si` | B | Carga una vez («No se cargó nada» la segunda); el borrado quita solo los datos de demostración | ✅ |
| CP-CMD-05 | `crear_usuarios_prueba` y `--eliminar` | N | Crea `recep3`–`recep7` y `admin_prueba` (ADMIN); el borrado no toca a los usuarios reales | ✅ |

## 7. Resultados de la ejecución (18-11-2026)

### 7.1 Suites automatizadas

| Comando | Tests | Fallos | Errores | Tiempo |
|---|---|---|---|---|
| `python manage.py test gestion` | 126 | 0 | 0 | 8,9 s |
| `pytest` | 140 (+47 subcasos) | 0 | 0 | 11,2 s |

`pytest` corre 14 casos más que el runner de Django: los parametrizados de `test_utils.py` y
`test_utils_api.py` (ver D-05).

### 7.2 Cobertura de código (`coverage`, excluye migraciones y tests)

**73 % global** (3 577 sentencias, 958 sin ejecutar).

| Nivel | Módulos |
|---|---|
| ≥ 95 % | `models/reservas.py` 97 %, `models/base.py` 98 %, `seguridad.py` 95 %, `permissions.py` 96 %, `api_cobros.py` 96 %, `serializers_cobros.py` 99 %, `models/choices.py` 100 % |
| 80–94 % | `services_cobros.py` 92 %, `models/pagos.py` 88 %, `patterns.py` 84 %, `models/documentos.py` 80 % |
| 60–79 % | `pasarelas_pago.py` 78 %, `models/huespedes.py` 75 %, `admin.py` 73 %, `reportes.py` 69 %, `services.py` 68 %, `api.py` 67 %, `serializers.py` 67 %, `views.py` 64 %, `models/tributario.py` 60 % |
| < 60 % | `models/servicios.py` 50 %, `forms.py` 57 %, comandos `cargar_demo`, `crear_usuarios_prueba` y `sincronizar_booking` 0 % |

### 7.3 Carga y estrés (Locust)

Mezcla de usuarios del `locustfile`: 8 recepcionistas (listar, disponibilidad, calendario, panel
del día, búsqueda, crear y cancelar), 1 administradora (reportes, CSV, auditoría) y un grupo que
compite por reservar **la misma habitación en las mismas fechas**.

| Escenario | Usuarios | Peticiones | Errores | Mediana | p95 | p99 | Máx. | Req/s |
|---|---|---|---|---|---|---|---|---|
| Carga | 50 | 3 475 | 0 (0 %) | 20 ms | 85 ms | 250 ms | 467 ms | 29,2 |
| Estrés | 150 | 9 901 | 0 (0 %) | 32 ms | 710 ms | 1 300 ms | 2 077 ms | 83,0 |

Endpoints más lentos en el estrés (150 usuarios):

| Endpoint | Mediana | p95 | Observación |
|---|---|---|---|
| `POST /login/` | 780 ms | 1 700 ms | Costo intencional de Argon2id (D-09) |
| `GET /api/reportes/` | 130 ms | 890 ms | Agregaciones del período (D-10) |
| `POST /api/reservas/` (competencia) | 32 ms | 410 ms | 2 808 intentos concurrentes |

**Integridad tras la carga:** 36 reservas activas, **0 solapamientos**. En cada ventana disputada
quedó **exactamente 1 reserva**; los demás intentos recibieron 400 «Overbooking». El bloqueo
pesimista (`select_for_update`) funciona con PostgreSQL bajo concurrencia real. El log de
gunicorn no registró errores ni excepciones.

Reportes completos: `docs/pruebas/locust_50_usuarios.html|csv` y `docs/pruebas/locust_150_usuarios.html|csv`.

### 7.4 Veredicto

Se cumplen todos los criterios de aceptación del protocolo: 0 fallos en ambas suites, 0 % de
errores HTTP, p95 global < 1 s incluso con 150 usuarios, y 0 solapamientos.

### 7.5 Ejecución 2 (18-11-2026, tras construir el Panel del día y la Auditoría)

Se agregaron 17 tests (`test_servicios.py`, `test_comandos.py` y `RecepcionApiTests`) y un tercer
escenario de Locust. Se repitió el protocolo completo de la sección 4.

| Métrica | Ejecución 1 | Ejecución 2 | Variación |
|---|---|---|---|
| Tests `manage.py test` | 126 | 143 | +17 |
| Tests `pytest` | 140 | 157 | +17 |
| Fallos / errores | 0 / 0 | 0 / 0 | = |
| Cobertura global | 73 % | **83 %** | +10 pp |
| `models/servicios.py` | 50 % | 90 % | +40 pp |
| `services.py` | 68 % | 80 % | +12 pp |
| `patterns.py` | 84 % | 93 % | +9 pp |
| `sincronizar_booking` / `crear_usuarios_prueba` / `cargar_demo` | 0 % / 0 % / 0 % | 100 % / 100 % / 95 % | — |
| `models/tributario.py` | 60 % | 60 % | = (sin tests nuevos, R-02) |

**Escenario 3 — competencia por el stock** (`CompetidorStock`, PostgreSQL, gunicorn con 4 workers):
60 recepcionistas venden a la vez el mismo producto, con **stock inicial de 50 unidades**, durante 40 s.

| Peticiones | Errores HTTP | Mediana | p95 | p99 | Ventas confirmadas | Stock final | Consumos guardados |
|---|---|---|---|---|---|---|---|
| 6 158 | 0 (0 %) | 49 ms | 87 ms | 920 ms | **50** | **0** | 50 |

Se concretaron exactamente tantas ventas como unidades había. El stock nunca quedó negativo y los
6 108 intentos rechazados (400 «Stock insuficiente») no dejaron registros. El bloqueo
`select_for_update` sobre la fila del servicio funciona bajo concurrencia real. Reporte:
`docs/pruebas/locust_stock_60_usuarios.html|csv`.

**Veredicto de la ejecución 2:** cumple todos los criterios de aceptación.

### 7.6 Ejecución 3 (08-12-2026, tareas diarias y módulo tributario)

Se agregaron `test_tributario.py` (reglas de exención de IVA y documentos del SII) y
`test_tareas_diarias.py` (endpoint de tareas diarias y envío de enlaces de check-in).

| Métrica | Antes de los cambios | Ejecución 3 |
|---|---|---|
| Tests `manage.py test` | 217 (2 módulos de pytest sin cargar, D-05) | 231 |
| Tests `pytest` | 229 | **245** (más 70 subtests) |
| Fallos con `pytest` | 0 | 0 |
| Cobertura global | 85 % | **87 %** |
| `models/tributario.py` | 60 % | 100 % |
| `enviar_enlaces_checkin` | 0 % | 92 % |

Además, `check --deploy` y `makemigrations --check` no reportan problemas. En esta ejecución no se
repitieron las pruebas de carga: siguen vigentes las cifras de las secciones 7.3 y 7.5.

## 8. Discrepancias entre lo esperado y lo obtenido

| ID | Discrepancia | Causa | Impacto | Estado |
|---|---|---|---|---|
| D-01 | `superposicion_de_fechas` devolvía `True` para rangos sin cruce | Comparaba `max(inicio1, inicio2) <= min(inicio1, inicio2)`: usaba el **inicio** de ambos rangos en vez del fin | Alto: resultado incorrecto en cualquier llamada | **Corregido** (commit `1020e18`): ahora `inicio1 < fin2 and fin1 > inicio2` |
| D-02 | 2 casos de `test_utils.py` esperaban cruce cuando una reserva sale el mismo día que otra llega | El test asumía rangos cerrados `[inicio, fin]`; la regla del negocio es `[inicio, fin)` (el día de salida queda libre) | Medio: el test validaba la regla equivocada | **Corregido**: expectativas alineadas con `Reserva._validar_disponibilidad` |
| D-03 | Los 7 casos de `test_utils_api.py` daban error al preparar los datos | La fixture creaba un huésped sin `nacionalidad`, campo obligatorio que se agregó después | Medio: el endpoint de disponibilidad no se estaba probando | **Corregido** |
| D-04 | 3 errores en `PasarelaTests` (Webpay) | `transbank-sdk` está en `requirements.txt` pero no estaba instalado en el entorno local | Bajo: problema del entorno, no del código | **Resuelto** con `pip install -r requirements.txt` |
| D-05 | `manage.py test` no ejecuta `test_utils.py` ni `test_utils_api.py` | Están escritos con `pytest`, que no estaba en las dependencias; conviven dos estilos de test | Medio: 14 casos invisibles para el runner de Django; `utils.py` figura con 40 % de cobertura | **Mitigado**: `requirements-dev.txt` y `pytest.ini`; `pytest` corre todo. Ver R-03 |
| D-06 | El plan inicial suponía que `/api/sincronizacion/` era solo para la administradora; la recepcionista recibe 200 | El diseño (Paso 2) pone el estado de sincronización en el panel diario, que usa todo el personal | Ninguno: el código sigue al diseño; el error estaba en el caso de prueba | **Corregido el caso** |
| D-07 | `/api/reportes/` sin parámetros responde 400 | `desde` y `hasta` son obligatorios | Ninguno: comportamiento correcto, faltaba documentarlo | Documentado |
| D-08 | El entorno local usa Python 3.14; producción (`runtime.txt`) usa 3.12 | El venv se creó con el Python del sistema | Bajo: posibles diferencias entre local y Render | Abierto (R-05) |
| D-09 | `POST /login/` es el endpoint más lento (p95 1,7 s con 150 usuarios) | Argon2id es costoso **a propósito** contra fuerza bruta; 150 logins simultáneos compiten por CPU | Bajo: ocurre una vez por jornada (sesión de 8 h) | Aceptado por diseño |
| D-10 | `/api/reportes/` sube de p50 130 ms a p95 890 ms bajo estrés | Agregaciones sobre todo el período en cada petición, sin caché | Bajo: solo la administradora lo usa | Abierto (R-04) |
| D-11 | Las pruebas unitarias no pueden demostrar el anti-overbooking concurrente | SQLite ignora `select_for_update()`; el bloqueo solo actúa en PostgreSQL | Medio: el riesgo más grave del negocio | **Cubierto** con la prueba de competencia de Locust sobre PostgreSQL (sección 7.3) |
| D-12 | El stock de servicios secundarios (CU-05) tiene 50 % de cobertura | El POS no tiene pantalla y sus casos (descuento atómico, devolución, stock insuficiente) no se probaron de forma aislada | Medio | **Corregido** en la ejecución 2: 90 % y prueba de concurrencia (7.5) |
| D-13 | Comandos `cargar_demo` y `sincronizar_booking` con 0 % de cobertura; `tributario.py` 60 % | Sin pruebas propias | Bajo/Medio | **Corregido**: comandos cubiertos (ejecución 2) y `tributario.py` al 100 % (ejecución 3) |
| D-14 | Se esperaba que el check-out dejara la habitación «por limpiar», pero queda con el estado de limpieza que tenía | `realizar_checkout()` solo cambia la reserva y la retención; no toca `Habitacion.estado_limpieza` | Bajo: la recepcionista debe marcarla a mano en Habitaciones; el Panel del día no la muestra como pendiente | **Corregido** (R-10): `registrar_checkout()` marca la habitación `SUCIA` en la misma transacción, salvo que esté en `MANTENIMIENTO`; 2 tests nuevos (145 en total). Encontrado al construir la pantalla de check-out |
| D-15 | Las pantallas nuevas (Panel del día, check-in/out y Auditoría) no se probaron en un navegador | No hay pruebas end-to-end de la SPA; se verificaron con la compilación y con tests de API de la misma secuencia de llamadas (CP-CHK-06) | Medio: un error solo visual o de interacción (por ejemplo, el lienzo de firma en una tablet) no se detectaría | Abierto (R-08); revisión manual pendiente |
| D-19 | Las fotos de habitación se borran en cascada, cuando la regla general de las claves foráneas es `RESTRICT` o `SET_NULL` | Una foto no tiene sentido ni valor histórico sin su habitación (composición) | Bajo: una habitación con reservas no se puede borrar, así que no se pierde historial | **Aceptado por diseño** |
| D-21 | La anonimización al año (RF-22) se ejecutaba solo a mano | No había tarea periódica | Medio: riesgo de conservar datos más allá del plazo (Ley N° 21.719) | **Implementado, falta activar** (R-11): `POST /api/tareas/diarias/` y `.github/workflows/tareas-diarias.yml` |

Los identificadores D-19 y D-21 siguen la numeración del informe final.

## 9. Análisis

- **Reglas críticas bien cubiertas.** La máquina de estados, el anti-overbooking, el check-in/out y
  el cifrado superan el 95 % de cobertura y se probaron sus bordes. La única discrepancia de código
  encontrada (D-01) fue en una función auxiliar que no usa el flujo real de reservas: la validación
  de `Reserva` ya era correcta, y la prueba de carga lo confirmó con concurrencia real.
- **Seguridad verificada por comportamiento.** Cada control se probó desde el lado del atacante:
  firma alterada, bit cambiado, archivo disfrazado, IP falsificada, fórmula en CSV, acceso sin rol
  y fuerza bruta. Todos fallan cerrados.
- **Rendimiento holgado para un hostal.** Con 150 usuarios simultáneos (decenas de veces la
  operación real de recepción) no hubo errores y el p95 se mantuvo bajo 1 s. Los dos puntos lentos
  (login y reportes) se explican por decisiones conocidas.
- **Concurrencia demostrada en los dos recursos escasos.** Habitaciones (ejecución 1) y stock
  (ejecución 2) resistieron miles de intentos simultáneos sin sobreventa.
- **Deuda principal.** Hay dos estilos de test (D-05), faltan pruebas automatizadas de las pantallas en
  un navegador (D-15), el entorno local difiere de producción en la versión de Python (D-08) y falta
  activar las tareas diarias en producción (D-21).

## 10. Recomendaciones de mejora continua

| ID | Recomendación | Prioridad | Discrepancia |
|---|---|---|---|
| R-01 | ~~Pruebas de `ConsumoServicio` y competencia de Locust sobre el stock~~ **Hecho** en la ejecución 2 | Alta | D-12 |
| R-02 | ~~Pruebas del módulo tributario~~ **Hecho** en la ejecución 3 | Media | D-13 |
| R-03 | Unificar el estilo: migrar `test_utils*.py` a `TestCase` o adoptar pytest para toda la suite, y usar un solo comando en CI | Media | D-05 |
| R-04 | Cachear el reporte por período (caché en BD ya configurada, invalidar al registrar pagos) o precalcular los meses cerrados | Baja | D-10 |
| R-05 | Recrear el venv con Python 3.12 (`python3.12 -m venv .venv`) para igualar producción | Media | D-08 |
| R-06 | Integración continua (GitHub Actions) con PostgreSQL de servicio: `pytest` + `coverage` con umbral mínimo del 75 % y la prueba de competencia por la misma habitación en cada PR | Alta | D-04, D-05, D-11 |
| R-07 | Medir el login bajo carga con distintos parámetros de Argon2 y documentar el equilibrio entre seguridad y latencia | Baja | D-09 |
| R-08 | Agregar pruebas end-to-end de la SPA (por ejemplo, Playwright) para el flujo de reserva, check-in y cobro | Media | — |
| R-09 | Repetir este protocolo antes de cada entrega y anexar una nueva sección 7 con la fecha, para comparar la tendencia de tiempos y de cobertura | Alta | — |
| R-10 | ~~Al registrar el check-out, marcar la habitación como `SUCIA` dentro de la misma transacción~~ **Hecho** (la habitación aparece en «Habitaciones por preparar» del Panel del día) | Media | D-14 |
| R-11 | Activar las tareas diarias: definir `TAREAS_TOKEN` en Render y en GitHub, revisar la simulación y luego definir la variable `TAREAS_APLICAR=1` | Alta | D-21 |
