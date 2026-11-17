// Formatos de dinero y fecha para cobros. Los montos del servidor llegan como texto ("80000", "50.00").
const MONEDAS = { CLP: "Peso chileno", USD: "Dólar estadounidense", EUR: "Euro", ARS: "Peso argentino", BRL: "Real brasileño" };
export const OPCIONES_MONEDA = Object.entries(MONEDAS).map(([v, t]) => [v, `${v} · ${t}`]);

export const dinero = (valor, moneda = "CLP") =>
  new Intl.NumberFormat("es-CL", {
    style: "currency", currency: moneda, maximumFractionDigits: moneda === "CLP" ? 0 : 2, minimumFractionDigits: moneda === "CLP" ? 0 : 2,
  }).format(Number(valor || 0));

export const fechaHora = (iso) => (iso ? new Date(iso).toLocaleString("es-CL", { dateStyle: "short", timeStyle: "short" }) : "—");
