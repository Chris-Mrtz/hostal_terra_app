// RUT chileno: mismas reglas que gestion/seguridad.py (módulo 11, cuerpo entre 1.000.000 y 99.999.999).
export const limpiarRut = (v) => (v || "").replace(/[^0-9kK]/g, "").toUpperCase().slice(0, 9);

// Da formato mientras se escribe: 123456785 → 12.345.678-5
export function formatearRut(v) {
  const l = limpiarRut(v);
  if (l.length < 2) return l;
  const cuerpo = l.slice(0, -1).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${cuerpo}-${l.slice(-1)}`;
}

// Devuelve "" si es válido o el mensaje de error.
export function errorRut(v) {
  const l = limpiarRut(v);
  if (!l) return "";
  const cuerpo = l.slice(0, -1);
  if (l.length < 2 || !/^\d+$/.test(cuerpo)) return "RUT inválido: use el formato 12.345.678-5.";
  const n = Number(cuerpo);
  if (n < 1000000 || n > 99999999) return "RUT inválido: el número está fuera del rango permitido.";
  let suma = 0, f = 2;
  for (let i = cuerpo.length - 1; i >= 0; i--) { suma += Number(cuerpo[i]) * f; f = f === 7 ? 2 : f + 1; }
  const r = 11 - (suma % 11);
  const esperado = r === 10 ? "K" : r === 11 ? "0" : String(r);
  return l.slice(-1) === esperado ? "" : "RUT inválido: el dígito verificador no coincide.";
}
