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

export const obtenerResumen = (token) => pedir(`/api/portal/${encodeURIComponent(token)}/`);

// FormData (multipart): los archivos viajan como archivos, no en base64.
export const enviarCheckin = (token, formData) =>
  pedir(`/api/portal/${encodeURIComponent(token)}/checkin/`, { method: "POST", body: formData });
