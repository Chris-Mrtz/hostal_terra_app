// Validaciones del lado del cliente. Son una ayuda para no perder tiempo: el servidor valida SIEMPRE de nuevo.
const RE_CORREO = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export const correoValido = (v) => RE_CORREO.test((v || "").trim());

// RUT chileno: módulo 11 (igual que seguridad.validar_rut del servidor).
export function rutValido(valor) {
  const limpio = (valor || "").replace(/[^0-9kK]/g, "").toUpperCase();
  if (limpio.length < 2 || !/^\d+$/.test(limpio.slice(0, -1))) return false;
  const cuerpo = limpio.slice(0, -1);
  let suma = 0, factor = 2;
  for (let i = cuerpo.length - 1; i >= 0; i--) {
    suma += Number(cuerpo[i]) * factor;
    factor = factor === 7 ? 2 : factor + 1;
  }
  const resto = 11 - (suma % 11);
  const esperado = resto === 11 ? "0" : resto === 10 ? "K" : String(resto);
  return limpio.slice(-1) === esperado;
}

export function documentoValido(tipo, valor) {
  if (tipo === "RUT") return rutValido(valor);
  return /^[A-Z0-9]{5,20}$/.test((valor || "").replace(/[\s.\-]/g, "").toUpperCase());
}

export const fechaValida = (iso) => !iso || (/^\d{4}-\d{2}-\d{2}$/.test(iso) && !Number.isNaN(new Date(`${iso}T00:00:00`).getTime()));
export const vencido = (iso, hoy = new Date()) => {
  if (!iso) return false;
  const h = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate());
  return new Date(`${iso}T00:00:00`) < h;
};

export const TIPOS_ARCHIVO = ["image/jpeg", "image/png", "application/pdf"];
