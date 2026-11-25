// Ayudas SOLO para pruebas: servidor simulado (fetch) que registra cada llamada, incluidos los FormData.
import { vi } from "vitest";

export const ok = (datos, estado = 200) => ({ estado, datos });
export const falla = (fixture) => ({ estado: fixture.estado, datos: fixture.cuerpo }); // fixtures {estado, cuerpo} generados por Django

export function servidor() {
  const rutas = {};
  const llamadas = [];
  vi.stubGlobal("fetch", vi.fn(async (url, op = {}) => {
    const metodo = op.method || "GET";
    const ruta = String(url).split("?")[0];
    const cuerpo = op.body instanceof FormData ? Object.fromEntries(op.body.entries()) : op.body ? JSON.parse(op.body) : undefined;
    llamadas.push({ metodo, ruta, cuerpo, credentials: op.credentials, headers: op.headers });
    const m = rutas[`${metodo} ${ruta}`];
    if (!m) return { ok: false, status: 404, headers: { get: () => "application/json" }, json: async () => ({ detail: "no encontrado (mock)" }) };
    if (m instanceof Error) throw m;
    const r = typeof m === "function" ? m(cuerpo, llamadas.filter((l) => l.metodo === metodo && l.ruta === ruta).length) : m;
    return { ok: r.estado >= 200 && r.estado < 300, status: r.estado, headers: { get: () => "application/json" }, json: async () => r.datos };
  }));
  return { rutas, llamadas, enviadas: (metodo, ruta) => llamadas.filter((l) => l.metodo === metodo && l.ruta === ruta) };
}
