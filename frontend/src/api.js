// Cliente de la API: misma sesión de Django (cookie HttpOnly) + token CSRF en cada petición que modifica datos.
function csrf() {
  const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

// Aplana los errores de DRF ({campo: [msg]} o {detail}) en una lista de textos y un mapa por campo.
function interpretar(datos) {
  const campos = {};
  const mensajes = [];
  const visitar = (v, clave) => {
    if (typeof v === "string") {
      mensajes.push(v);
      if (clave && clave !== "detail" && clave !== "non_field_errors") campos[clave] = (campos[clave] || []).concat(v);
    } else if (Array.isArray(v)) v.forEach((x) => visitar(x, clave));
    else if (v && typeof v === "object") Object.entries(v).forEach(([k, x]) => visitar(x, k));
  };
  visitar(datos, null);
  return { mensajes, campos };
}

export class ErrorApi extends Error {
  constructor(estado, datos) {
    const { mensajes, campos } = interpretar(datos);
    super(mensajes.join(" ") || "No se pudo completar la operación.");
    this.estado = estado;
    this.campos = campos;
    this.mensajes = mensajes;
    // Overbooking / capacidad / habitación no disponible: el servidor lo informa como 400 o 409.
    this.esConflicto = estado === 409 || /overbooking|ya está reservada|no está disponible|admite/i.test(this.message);
  }
}

export async function api(ruta, { metodo = "GET", cuerpo, params, signal } = {}) {
  const url = ruta + (params ? "?" + new URLSearchParams(params) : "");
  const opciones = { method: metodo, credentials: "same-origin", signal, headers: { Accept: "application/json" } };
  if (metodo !== "GET") {
    opciones.headers["X-CSRFToken"] = csrf();
    if (cuerpo instanceof FormData) {
      opciones.body = cuerpo; // archivos (firma, escaneo): el navegador fija el multipart/form-data con su boundary
    } else if (cuerpo !== undefined) {
      opciones.headers["Content-Type"] = "application/json";
      opciones.body = JSON.stringify(cuerpo);
    }
  }
  let r;
  try {
    r = await fetch(url, opciones);
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new ErrorApi(0, { detail: "Sin conexión con el servidor. Reintente en unos segundos." });
  }
  if (r.status === 401 || (r.status === 403 && !r.headers.get("content-type")?.includes("json"))) {
    window.location.href = "/login/?next=/app/"; // sesión vencida (8 h)
    throw new ErrorApi(r.status, { detail: "Sesión vencida." });
  }
  const datos = r.status === 204 ? null : await r.json().catch(() => ({}));
  if (!r.ok) throw new ErrorApi(r.status, datos);
  return datos;
}
