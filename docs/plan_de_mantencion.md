# Plan de mantención: Hostal Terra

| | |
|---|---|
| Versión | 1.0 (08-12-2026) |
| Vigencia | 12 meses; se revisa cada 6 meses |
| Sistema | Django 5.2 + React 18, PostgreSQL, desplegado en Render |
| Contexto | Hostal de 6 habitaciones con máximo para 12 personas, en Puerto Natales; temporada alta de octubre a marzo |

**Estado de cada medida:** ✅ ya funciona · 🟡 implementada, falta activar · ⬜ propuesta.

## 1. Objetivo y alcance

Mantener el sistema disponible, seguro y útil después de la entrega. Cubre la aplicación, la base de
datos, las dependencias, el despliegue y los datos personales. No cubre los equipos del hostal ni su
conexión a internet.

**Regla de temporada alta (octubre a marzo):** solo correcciones y parches de seguridad. Las mejoras y
los cambios de versión se hacen entre abril y septiembre.

## 2. Tipos de mantención

| Tipo | Qué incluye | Cuándo | Ejemplos |
|---|---|---|---|
| Correctiva | Reparar errores | Al detectarlos (ver sección 5) | Un cobro que no cuadra, una pantalla que falla |
| Preventiva | Evitar fallas | Calendario fijo (sección 4) | Actualizar dependencias, probar la restauración |
| Adaptativa | Ajustarse a cambios externos | Cuando cambia la norma o un proveedor | Leyes de datos, SII, API de Booking.com, Webpay |
| Perfectiva y evolutiva | Mejorar y agregar funciones | Abril a septiembre | Caché de reportes, envío de correo, pagos en línea |

## 3. Roles y responsabilidades

Los roles son cargos: una persona puede tener más de uno, pero cada tarea tiene un solo responsable.

| Rol | Responsabilidad | Dedicación estimada |
|---|---|---|
| Administradora del hostal | Aprueba cambios y gastos, gestiona usuarios, revisa reportes y auditoría, atiende solicitudes sobre datos personales | 2 h al mes |
| Recepción | Informa errores, verifica la operación diaria | Dentro de la jornada |
| Responsable técnico | Correcciones, actualizaciones, despliegues, respaldos y monitoreo | 6 h al mes |
| Responsable de respaldo | Reemplaza al responsable técnico; ejecuta la prueba de restauración | 2 h al trimestre |
| Contador (externo) | Define la exención de IVA y la emisión de documentos tributarios | A pedido |

## 4. Calendario de actividades

| Frecuencia | Actividad | Responsable | Herramienta | Estado |
|---|---|---|---|---|
| Diaria | Anonimizar huéspedes con retención vencida (RF-22) y enviar enlaces de check-in | Automática | GitHub Actions → `POST /api/tareas/diarias/` | 🟡 simulación probada en producción; falta `TAREAS_APLICAR=1` y el correo |
| Diaria | Revisar errores de sincronización | Recepción | Panel del día | ✅ |
| Diaria | Respaldo continuo de la base de datos | Render | Recuperación a un punto en el tiempo | ⬜ confirmar que la base es de pago |
| Semanal | Revisar errores del servidor y ejecuciones fallidas | Responsable técnico | Logs de Render, pestaña Actions | ⬜ |
| Semanal | Reintentar sincronizaciones fallidas | Responsable técnico | `manage.py sincronizar_booking` | ⬜ hoy es manual |
| Mensual | Exportar la base de datos y guardarla fuera de Render | Responsable técnico | Export de Render o `pg_dump` | ⬜ |
| Mensual | Parches de seguridad de dependencias | Responsable técnico | `pip-audit`, `npm audit`, Dependabot | ⬜ |
| Mensual | Revisar usuarios activos, roles y bitácora | Administradora | Usuarios y Auditoría | ✅ |
| Mensual | Revisar tamaño de la base, memoria y CPU | Responsable técnico | Métricas de Render | ⬜ |
| Trimestral | Probar la restauración de un respaldo | Responsable de respaldo | Base temporal | ⬜ |
| Semestral | Pruebas de carga y revisión de este plan | Responsable técnico | Locust | ✅ protocolo disponible |
| Anual (abril) | Actualizar versiones de Python, Django, React y PostgreSQL; rotar contraseñas y tokens | Responsable técnico | Rama de prueba | ⬜ |
| Antes de cada publicación | Pruebas, cobertura y `check --deploy` | Responsable técnico | `pytest`, `coverage` | ✅ manual; ⬜ automática |

La ejecución programada de GitHub puede atrasarse, y en repositorios sin actividad GitHub la desactiva
tras 60 días: la revisión semanal debe comprobar que siga corriendo.

## 5. Gestión de incidencias

| Severidad | Definición | Respuesta | Solución objetivo |
|---|---|---|---|
| Crítica | Sistema caído, doble reserva o exposición de datos personales | 1 hora | 4 horas |
| Alta | No se puede reservar, hacer check-in o cobrar | 4 horas | 1 día |
| Media | Falla con alternativa manual | 1 día hábil | 1 semana |
| Baja | Detalle visual o de texto | 1 semana | Siguiente versión |

Flujo: **registrar** (GitHub Issues: qué se hacía, qué pasó, hora; sin datos de huéspedes) →
**clasificar** → **reproducir** en local con datos de demostración → **corregir** con una prueba que
falle antes del arreglo → **revisar** por pull request → **publicar** → **confirmar** con quien informó.

**Contingencia si el sistema no está disponible:** recepción trabaja con la última exportación de
reservas del día en una planilla impresa y registra las operaciones al volver el servicio. La
lista diaria es ⬜: hoy habría que imprimir o copiar el calendario a mano.

**Incidente con datos personales:** contener (cambiar claves y desactivar cuentas), revisar la bitácora,
documentar el alcance y avisar a los afectados. Desde el 15 de octubre de 2027, con la Ley N° 21.719
vigente, avisar además a la Agencia de Protección de Datos Personales.

## 6. Publicación de cambios y vuelta atrás

1. Trabajar en la rama `hostalTerra`.
2. `pytest` sin fallos y cobertura de 75 % o más (hoy 87 %).
3. Si cambió el frontend: `npm run build` y versionar `static/app/`.
4. Exportar la base de datos si hay migraciones.
5. Pull request y merge a `main`; Render despliega.
6. Verificar login, calendario y una consulta de disponibilidad.

**Vuelta atrás:** en Render, volver al despliegue anterior. Si hubo una migración que cambió datos,
restaurar la base al momento previo al despliegue.

## 7. Respaldos y recuperación

| Elemento | Respaldo | Conservación |
|---|---|---|
| Base de datos (incluye documentos, firmas y fotos) | Recuperación a un punto en el tiempo de Render | 3 días en espacio Hobby, 7 en Pro |
| Copia externa de la base | Exportación mensual cifrada | 90 días |
| `FIELD_ENCRYPTION_KEY` y `SECRET_KEY` | Gestor de contraseñas, dos personas con acceso | Mientras exista la base |
| Código | Git en GitHub | Permanente |

- **Pérdida máxima aceptable:** 1 hora de datos con la recuperación de Render.
- **Tiempo de recuperación objetivo:** 4 horas.
- **La clave de cifrado es crítica:** sin ella los documentos de identidad no se pueden descifrar,
  aunque exista el respaldo. No se guarda junto a la base.
- **Rotar la clave de cifrado** exige volver a cifrar los datos y recalcular el índice de búsqueda; hoy
  no existe un comando para eso (⬜ desarrollarlo antes de necesitarlo).
- **Privacidad:** las copias contienen datos personales. Se borran al cumplir su plazo y, tras restaurar
  una, se vuelve a ejecutar la anonimización.

## 8. Monitoreo

| Qué | Umbral de alerta | Herramienta | Estado |
|---|---|---|---|
| Disponibilidad de `/login/` | 2 fallos seguidos | Monitor externo (por ejemplo, UptimeRobot) | ⬜ |
| Tareas diarias | Ejecución en rojo | Correo de GitHub | ✅ |
| Despliegues fallidos | Cualquiera | Notificaciones de Render | ⬜ |
| Sincronización con Booking.com | Algún error | Panel del día | ✅ |
| Tiempo de respuesta p95 | Más de 1 s | Métricas de Render y Locust | ⬜ |
| Memoria o CPU | Más de 80 % sostenido | Métricas de Render | ⬜ |

## 9. Escalabilidad

La carga medida (150 usuarios simultáneos, p95 de 710 ms, sin errores, en un entorno de pruebas) supera
con holgura la operación de 6 habitaciones.

| Señal | Acción |
|---|---|
| p95 sobre 1 s o CPU alta | Subir de plan la instancia o agregar procesos de gunicorn |
| Reportes lentos (D-10) | Guardar en caché por período e invalidar al registrar pagos |
| La base crece sobre el 80 % del disco | Ampliar almacenamiento; revisar peso de documentos y fotos |
| Varias instancias web | Posible sin cambios de sesión ni caché: ambos viven en la base de datos |
| Segundo establecimiento | Requiere agregar la entidad «sucursal» al modelo: es un proyecto aparte |

## 10. Hoja de ruta

| Plazo | Tarea | Referencia |
|---|---|---|
| Diciembre 2026 | Configurar el correo saliente y activar las tareas diarias | D-21, R-11 |
| Diciembre 2026 | Monitor de disponibilidad, notificaciones y copia de la clave de cifrado | Secciones 7 y 8 |
| Enero 2027 | Primera prueba de restauración | Sección 7 |
| Abril 2027 | Integración continua con PostgreSQL y Dependabot | R-06 |
| Abril 2027 | Igualar Python local y producción (3.12) | D-08, R-05 |
| Mayo 2027 | Pruebas automatizadas de pantallas | D-15, R-08 |
| Junio 2027 | Caché de reportes | D-10, R-04 |
| Junio a septiembre 2027 | API real de Booking.com, Webpay en producción y documentos tributarios con un proveedor | Evolutiva, según contratos |
| Antes de abril 2028 | Migrar desde Django 5.2 LTS a la siguiente versión LTS | Fin de soporte de 5.2 |

## 11. Recursos, herramientas y costos

**Herramientas:** GitHub (código, incidencias, Actions), Render (aplicación y base de datos), pytest,
coverage, Locust, y un gestor de contraseñas.

| Concepto | Costo mensual estimado |
|---|---|
| Servicio web en Render (instancia de 512 MB) | US$ 7 |
| PostgreSQL en Render (256 MB) | US$ 6, más US$ 0,30 por GB de disco |
| Correo, monitoreo y GitHub | US$ 0 con planes gratuitos, sujeto a sus límites |
| **Infraestructura** | **Desde unos US$ 13** |
| Trabajo técnico | 6 h al mes (72 h al año) por el valor hora que se acuerde |

Los precios son de referencia (diciembre 2026) y suponen las instancias indicadas: confirmarlos en
[render.com/pricing](https://render.com/pricing). El dominio propio se paga aparte.

## 12. Indicadores

| Indicador | Meta |
|---|---|
| Disponibilidad mensual | 99,5 % o más |
| Incidencias críticas resueltas en plazo | 100 % |
| Parches de seguridad aplicados | En 30 días o menos |
| Cobertura de pruebas | 75 % o más |
| Pruebas de restauración exitosas | 4 al año |
| Dobles reservas | 0 |
