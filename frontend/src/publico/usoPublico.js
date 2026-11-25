// Hooks de datos del sitio público. Todo pasa por /api/publico/ (sin sesión).
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";

const REFRESCO_MS = 60000; // la disponibilidad se vuelve a consultar cada 60 s mientras la pestaña está visible

export function useTitulo(titulo) {
  useEffect(() => {
    document.title = titulo ? `${titulo} · Hostal Terra` : "Hostal Terra · Habitaciones con baño privado en Puerto Natales";
  }, [titulo]);
}

// La API entrega las fotos a 1600 px; para miniaturas y galería pide versiones reducidas (?w=480 / ?w=960).
export const conAncho = (url, ancho) => (ancho ? `${url}?w=${ancho}` : url);

// Lista de países del selector de nacionalidad (la misma que valida el servidor). Se pide una vez por visita.
let paisesEnMemoria = null;
export function usePaises() {
  const [estado, setEstado] = useState({ paises: paisesEnMemoria || [], error: false });
  useEffect(() => {
    if (paisesEnMemoria) return undefined;
    const c = new AbortController();
    api("/api/publico/paises/", { signal: c.signal })
      .then((lista) => { paisesEnMemoria = lista; setEstado({ paises: lista, error: false }); })
      .catch((e) => e.name !== "AbortError" && setEstado({ paises: [], error: true }));
    return () => c.abort();
  }, []);
  return estado;
}

const hora = () => new Date().toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" });

// Catálogo de habitaciones (cambia poco: se pide una vez por visita a la página).
export function useCatalogo() {
  const [estado, setEstado] = useState({ cargando: true, error: "", habitaciones: [] });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    setEstado((e) => ({ ...e, cargando: true, error: "" }));
    api("/api/publico/habitaciones/", { signal: c.signal })
      .then((habitaciones) => setEstado({ cargando: false, error: "", habitaciones }))
      .catch((e) => e.name !== "AbortError" && setEstado({ cargando: false, error: e.message, habitaciones: [] }));
    return () => c.abort();
  }, [tick]);
  return { ...estado, reintentar: () => setTick((n) => n + 1) };
}

// Agrupa las habitaciones por tipo: { tipo, nombre, cantidad, capacidadMax, desde, hasta, fotos }.
export function agruparPorTipo(habitaciones) {
  const grupos = new Map();
  for (const h of habitaciones) {
    const g = grupos.get(h.tipo_habitacion) || { tipo: h.tipo_habitacion, nombre: h.tipo_nombre, cantidad: 0, capacidadMax: 0, desde: Infinity, hasta: 0, fotos: [] };
    g.cantidad += 1;
    g.fotos = g.fotos.concat(h.fotos || []).slice(0, 8); // las fotos de todas las habitaciones del tipo, hasta 8
    g.capacidadMax = Math.max(g.capacidadMax, h.capacidad_plazas);
    g.desde = Math.min(g.desde, h.precio_noche);
    g.hasta = Math.max(g.hasta, h.precio_noche);
    grupos.set(h.tipo_habitacion, g);
  }
  return [...grupos.values()];
}

// Disponibilidad de un rango. Se consulta al cambiar fechas/huéspedes, cada 60 s y al volver a la pestaña,
// para que lo que ve la persona esté lo más cerca posible de la realidad. La reserva igual se valida en el servidor.
export function useDisponibilidad(desde, hasta, huespedes) {
  const [estado, setEstado] = useState({ estado: "inactivo", datos: null, error: "", consultado: "" });
  const [tick, setTick] = useState(0);
  const ctl = useRef(null);
  const claveAnterior = useRef("");
  const completo = Boolean(desde && hasta && hasta > desde);

  useEffect(() => {
    const cada = setInterval(() => !document.hidden && setTick((n) => n + 1), REFRESCO_MS);
    const alVolver = () => !document.hidden && setTick((n) => n + 1);
    document.addEventListener("visibilitychange", alVolver);
    return () => { clearInterval(cada); document.removeEventListener("visibilitychange", alVolver); };
  }, []);

  useEffect(() => {
    ctl.current?.abort();
    if (!completo) { setEstado({ estado: "inactivo", datos: null, error: "", consultado: "" }); return undefined; }
    const c = (ctl.current = new AbortController());
    // Refresco de la misma consulta: conserva los datos mientras recarga (la lista no parpadea).
    // Consulta distinta (otras fechas/huéspedes): descarta lo anterior para no mostrar habitaciones de otro rango.
    const clave = `${desde}|${hasta}|${huespedes}`;
    const cambio = claveAnterior.current !== clave;
    claveAnterior.current = clave;
    setEstado((e) => (cambio ? { estado: "cargando", datos: null, error: "", consultado: "" } : { ...e, estado: "cargando", error: "" }));
    api("/api/publico/disponibilidad/", { params: { desde, hasta, huespedes }, signal: c.signal })
      .then((datos) => setEstado({ estado: "ok", datos, error: "", consultado: hora() }))
      .catch((e) => e.name !== "AbortError" && setEstado({ estado: "error", datos: null, error: e.message, consultado: "" }));
    return () => c.abort();
  }, [desde, hasta, huespedes, tick, completo]);

  const refrescar = useCallback(() => setTick((n) => n + 1), []);
  return { ...estado, refrescar };
}
