# Cumplimiento de normativas y estándares: Hostal Terra

| | |
|---|---|
| Versión | 1.0 (08-12-2026) |
| Método | Revisión del código, pruebas automatizadas (245) y revisión automática de pantallas en local |
| Alcance | Autoevaluación del equipo. No es una auditoría externa ni asesoría legal |

**Estado:** ✅ cumple · 🟡 cumple en parte · ❌ no cumple todavía.

## 1. Protección de datos personales (Chile)

**Qué rige hoy:** la Ley N° 19.628. La Ley N° 21.719 la reforma y debía regir desde el 1 de diciembre
de 2026, pero la Ley N° 21.855 (publicada el 23 de noviembre de 2026) postergó su vigencia al
**15 de octubre de 2027**. *Este dato proviene de fuentes secundarias: confirmarlo en
[LeyChile](https://www.bcn.cl/leychile/navegar?idNorma=1230520).* El sistema se diseñó anticipando la
ley nueva.

| Requisito | Cómo se cumple | Evidencia | Estado |
|---|---|---|---|
| Consentimiento expreso y demostrable | Casilla obligatoria en la reserva web y en el check-in; se guarda la fecha, y la versión del texto en el check-in digital | `Huesped.registrar_consentimiento`, `api_publico.py`, `CheckinDigital.version_consentimiento` | ✅ |
| Información al titular | El portal explica finalidad, plazo y derechos. La reserva web solo muestra una frase y el sitio no tiene política de privacidad | `services_checkin.texto_consentimiento`, `Reservar.jsx` | 🟡 |
| Texto revisado por un abogado y contacto de privacidad | El texto es una base sin revisión legal; `CONTACTO_PRIVACIDAD` hay que definirlo en producción | Comentario en `texto_consentimiento` | ❌ |
| Finalidad y minimización | Solo se piden datos necesarios para el alojamiento | `models/huespedes.py` | ✅ |
| Seguridad del dato sensible | Documento cifrado (AES-256-GCM) con índice ciego; archivos cifrados | `seguridad.py`, `test_seguridad.py` | ✅ |
| Acceso restringido y trazable | Solo personal autenticado; la descarga de documentos queda en la bitácora | `permissions.py`, `DocumentoHuespedViewSet.descargar` | ✅ |
| Plazo de conservación | 1 año desde el check-out y anonimización | `anonimizar_vencidos`, `test_retencion.py` | 🟡 la tarea automática falta activarla |
| Derecho de rectificación | El personal edita la ficha; queda en la bitácora | `EDITAR_HUESPED` | ✅ |
| Derecho de supresión | La administradora anonimiza (borra documentos y firma; conserva la contabilidad) | `Huesped.anonimizar` | 🟡 no alcanza a los datos de facturación |
| Derecho de acceso | No existe una opción para entregar al titular todos sus datos | | ❌ |
| Portabilidad (Ley 21.719) | No hay exportación de los datos de un huésped en formato reutilizable | | ❌ |
| Oposición y bloqueo | Solo de forma manual, sin marca en el sistema | | ❌ |
| Responder solicitudes en plazo | Falta un procedimiento escrito y un registro de solicitudes | Ver sección 5 | ❌ |
| Aviso de incidentes de seguridad | Procedimiento en el plan de mantención | `plan_de_mantencion.md`, sección 5 | 🟡 sin simulacro |
| Encargados y transferencia internacional | Los datos se alojan en Render (fuera de Chile): revisar contrato y región | Panel de Render | ❌ sin revisar |

## 2. Seguridad: OWASP Top 10 (edición 2025)

| Categoría | Controles | Estado y brecha |
|---|---|---|
| A01 Control de acceso | Roles comprobados en el servidor; portal con enlace firmado; la API pública no expone datos de otros | ✅ |
| A02 Configuración de seguridad | HSTS, cookies seguras, `X-Frame-Options: DENY`, `check --deploy` sin avisos | 🟡 sin cabecera Content-Security-Policy |
| A03 Cadena de suministro | Dependencias conocidas y versionadas en el frontend (`package-lock.json`) | ❌ Python sin versiones fijas; sin Dependabot ni `pip-audit` |
| A04 Fallas criptográficas | AES-256-GCM, HMAC-SHA256, Argon2id, HTTPS | ✅ |
| A05 Inyección | ORM sin SQL manual, escape de React y Django, protección de fórmulas en CSV | ✅ |
| A06 Diseño inseguro | Máquina de estados, anti-sobreventa, límites de peticiones y de reservas web | ✅ |
| A07 Autenticación | Contraseña de 10 caracteres o más, bloqueo tras 5 intentos, sesión de 8 horas | 🟡 sin segundo factor |
| A08 Integridad de software y datos | Webhook firmado, tokens firmados, registros inmutables | 🟡 sin integración continua que valide antes de publicar |
| A09 Registro y alertas | Bitácora y log de sincronización inmutables | 🟡 sin alertas automáticas |
| A10 Manejo de condiciones excepcionales | Transacciones atómicas, manejador de errores de la API, un observador que falla no rompe la reserva | ✅ |

El informe final y la presentación anterior usan la numeración de 2021: conviene indicar la edición.

## 3. Accesibilidad: WCAG 2.1 nivel AA

Revisión automática de 7 páginas del sitio, inicio de sesión, portal del huésped (primera pantalla) y
10 pantallas del panel, con datos de demostración. **Una revisión automática no certifica el nivel AA.**

| Criterio | Resultado | Estado |
|---|---|---|
| 1.1.1 Texto alternativo | Ninguna imagen sin `alt` | ✅ |
| 1.3.1 Información y relaciones | Campos con etiqueta, regiones `main`; Calendario y Reportes sin título principal | 🟡 |
| 1.4.3 Contraste | Sin fallos en sitio (texto sobre fondo liso), login y panel. Portal: pestañas azules 4,27:1 y textos grises 4,45:1 (mínimo 4,5) | 🟡 |
| 1.4.10 Reflujo a 320 px | Sin desplazamiento horizontal de página en las pantallas medidas | ✅ |
| 2.4.1 Saltar bloques | El sitio tiene enlace «Saltar al contenido»; panel y portal solo usan regiones | 🟡 |
| 2.4.2 y 3.1.1 Título e idioma | Todas las páginas con título e idioma `es` | ✅ |
| 4.1.2 Nombre de los controles | Ningún control sin nombre accesible | ✅ |

**No revisado:** uso solo con teclado, lector de pantalla, foco visible, diálogos, mensajes de estado,
zoom de texto al 200 % y pasos siguientes del check-in.

## 4. Normativa tributaria (SII)

| Requisito | Estado actual |
|---|---|
| Modelo de datos para boletas, facturas, exportación y notas de crédito | ✅ con validaciones y montos inmutables tras emitir (`test_tributario.py`) |
| Reglas de exención de IVA a turistas extranjeros | 🟡 validadas en el modelo; su procedencia la define el contador |
| Emisión de documentos tributarios electrónicos ante el SII | ❌ no implementada: no hay proveedor, folios ni pantalla |
| Comprobante entregado al huésped | ✅ PDF interno que declara no reemplazar la boleta ni la factura |

El hostal debe emitir sus documentos tributarios por su medio actual hasta integrar un proveedor.

## 5. Plan de cierre de brechas

| Prioridad | Acción | Plazo propuesto |
|---|---|---|
| Alta | Activar las tareas diarias (conservación) | Diciembre 2026 |
| Alta | Página de política de privacidad y enlace desde la reserva web | Antes de abrir reservas reales |
| Alta | Revisión legal del texto de consentimiento y definir el contacto | Antes de abrir reservas reales |
| Alta | Procedimiento de solicitudes: recibir, verificar identidad, registrar y responder dentro de 30 días corridos | Enero 2027 |
| Alta | Fijar versiones de Python, activar Dependabot y `pip-audit` | Enero 2027 |
| Media | Corregir contraste del portal y agregar títulos en Calendario y Reportes | Antes de la presentación, si se aprueba |
| Media | Exportar los datos de un huésped (acceso y portabilidad) | Antes del 15 de octubre de 2027 |
| Media | Marca de bloqueo u oposición y anonimizar datos de facturación cuando la ley lo permita | Antes del 15 de octubre de 2027 |
| Media | Content-Security-Policy y segundo factor para la administradora | Abril a septiembre 2027 |
| Media | Revisión manual de accesibilidad (teclado y lector de pantalla) | Mayo 2027 |
| Según contrato | Integración con un proveedor de documentos tributarios | Temporada baja 2027 |

## Fuera de alcance

Obligaciones del establecimiento que el software no cubre, como registros ante SERNATUR, patente o
normas de protección al consumidor. Deben verificarse aparte.
