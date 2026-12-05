// Cliente del portal del huésped. Sin sesión ni CSRF: la autorización es el enlace firmado (token en la ruta).
// Los errores se normalizan con la misma clase ErrorApi del resto de la aplicación.
import { ErrorApi } from "../../api.js";

async function pedir(ruta, opciones = {}) {
  let r;
  try {
    r = await fetch(ruta, { credentials: "omit", headers: { Accept: "application/json" }, ...opciones });
  } catch {
    throw new ErrorApi(0, { detail: "Sin conexión con el servidor." });
  }
  const datos = r.status === 204 ? null : await r.json().catch(() => ({}));
  if (!r.ok) throw new ErrorApi(r.status, datos);
  return datos;
}

const base = (token) => `/api/portal/${encodeURIComponent(token)}`;

export const obtenerResumen = (token) => pedir(`${base(token)}/`);
export const obtenerCatalogo = (token) => pedir(`${base(token)}/catalogo/`);
export const obtenerSolicitudes = (token) => pedir(`${base(token)}/solicitudes/`);
export const crearSolicitud = (token, servicio, cantidad) => pedir(`${base(token)}/solicitudes/`, {
  method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify({ servicio, cantidad }),
});

// FormData (multipart): los archivos viajan como archivos, no en base64.
export const enviarCheckin = (token, formData) =>
  pedir(`${base(token)}/checkin/`, { method: "POST", body: formData });
