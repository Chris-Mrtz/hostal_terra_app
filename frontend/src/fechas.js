// Fechas como texto AAAA-MM-DD (sin zona horaria) para evitar desfases de un día.
export const iso = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const aFecha = (s) => {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
};
export const sumarDias = (s, n) => {
  const f = aFecha(s);
  f.setDate(f.getDate() + n);
  return iso(f);
};
export const hoyISO = () => iso(new Date());
export const noches = (desde, hasta) => Math.round((aFecha(hasta) - aFecha(desde)) / 86400000);
export const corta = (s) => (s ? s.split("-").reverse().slice(0, 2).join("-") : "");
export const larga = (s) => (s ? s.split("-").reverse().join("-") : "");
const DIAS = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"];
export const diaSemana = (s) => DIAS[aFecha(s).getDay()];
export const clp = (n) => new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 }).format(n);
