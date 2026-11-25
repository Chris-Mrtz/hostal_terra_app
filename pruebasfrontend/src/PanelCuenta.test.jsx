import React from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App.jsx";
import Caja from "./Caja.jsx";
import PanelCuenta from "./PanelCuenta.jsx";

// ---------------------------------------------------------------------------
// Servidor simulado: cada ruta devuelve {estado, datos}; se registran las llamadas.
// ---------------------------------------------------------------------------
let llamadas;
let rutas;
function respuesta(estado, datos) {
  return { ok: estado >= 200 && estado < 300, status: estado, headers: { get: () => "application/json" }, json: async () => datos };
}
beforeEach(() => {
  llamadas = [];
  rutas = {};
  document.cookie = "csrftoken=TOKEN";
  vi.stubGlobal("fetch", vi.fn(async (url, op = {}) => {
    const metodo = op.method || "GET";
    const cuerpo = op.body ? JSON.parse(op.body) : undefined;
    const ruta = String(url).split("?")[0];
    llamadas.push({ metodo, ruta, cuerpo, url: String(url), csrf: op.headers?.["X-CSRFToken"] });
    const manejador = rutas[`${metodo} ${ruta}`];
    if (!manejador) return respuesta(200, ruta.includes("/reservas/") && !ruta.includes("cuenta") ? { results: [], count: 0 } : {});
    const r = typeof manejador === "function" ? manejador(cuerpo, llamadas.filter((l) => l.metodo === metodo && l.ruta === ruta).length) : manejador;
    return respuesta(r.estado ?? 200, r.datos ?? r);
  }));
});
const enviadas = (metodo, ruta) => llamadas.filter((l) => l.metodo === metodo && l.ruta === ruta);

const pagoBase = (extra = {}) => ({
  id: 1, num_comprobante: "CP-20261115-AAAAAA", fecha_pago: "2026-11-15T10:00:00Z", metodo_pago: "TRANSFERENCIA", estado_pago: "PAGADO",
  canal_cobro: "RECEPCION", proveedor: "MANUAL", monto_total: "30000", moneda: "CLP", monto_moneda_original: null, tipo_cambio: null,
  tipo_tarjeta: "", marca_tarjeta: "", ultimos_4: "", codigo_autorizacion: "", cuotas: 1, num_voucher_pos: "", banco: "Estado",
  num_operacion: "991", usuario_registra: "recep", url_comprobante: "/api/pagos/1/comprobante/", monto_reembolsado: "0",
  monto_reembolsable: "30000", puede_anular: true, puede_reembolsar: true, ...extra,
});
const cuentaBase = (extra = {}) => ({
  reserva: { id: 7, codigo_reserva: "HT-ABC123", estado_reserva: "CONFIRMADA", huesped_nombre: "Ana Test", habitacion_numero: "1",
    fecha_inicio: "2026-11-25", fecha_fin: "2026-11-27", noches: 2, precio_noche: "40000" },
  saldo: { alojamiento: "80000", consumos: "0", pagado: "0", reembolsado: "0", saldo: "80000" },
  consumos: [], pagos: [], reembolsos: [], cajas: {}, puede_cobrar: true, pasarela: "SIMULADA", ...extra,
});
const abrir = (props = {}) => render(<PanelCuenta reservaId={7} esAdmin={false} onCerrar={() => {}} onCambio={() => {}} {...props} />);
const dialogo = () => screen.getByRole("dialog", { name: /registrar pago/i });

// ---------------------------------------------------------------------------
describe("Resumen de la cuenta", () => {
  it("muestra alojamiento, saldo pendiente y la caja", async () => {
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase();
    abrir();
    expect(await screen.findByText("Cuenta de la reserva HT-ABC123")).toBeInTheDocument();
    expect(screen.getByText("Saldo pendiente")).toBeInTheDocument();
    expect(screen.getAllByText(/\$\s?80\.000/).length).toBeGreaterThan(0);
    expect(screen.getByText(/2 noche\(s\) × \$\s?40\.000/)).toBeInTheDocument();
    expect(screen.getByText("Aún no hay pagos registrados.")).toBeInTheDocument();
    expect(screen.getByText(/Sin caja abierta/)).toBeInTheDocument();
  });

  it("indica cuenta saldada y saldo a favor con texto (no solo color)", async () => {
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase({ saldo: { alojamiento: "80000", consumos: "0", pagado: "80000", reembolsado: "0", saldo: "0" } });
    const { unmount } = abrir();
    expect(await screen.findByText("Cuenta saldada")).toBeInTheDocument();
    unmount();
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase({ saldo: { alojamiento: "80000", consumos: "0", pagado: "90000", reembolsado: "0", saldo: "-10000" } });
    abrir();
    expect(await screen.findByText("Saldo a favor del huésped")).toBeInTheDocument();
  });

  it("reserva cancelada: no permite cobrar", async () => {
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase({ puede_cobrar: false });
    abrir();
    expect(await screen.findByText(/está cancelada/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "+ Registrar pago" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cobrar con tarjeta (online)" })).toBeDisabled();
  });

  it("muestra el error de carga y permite reintentar", async () => {
    rutas["GET /api/reservas/7/cuenta/"] = (_, n) => (n === 1 ? { estado: 500, datos: { detail: "Falla del servidor" } } : cuentaBase());
    abrir();
    expect(await screen.findByText(/No se pudo cargar la cuenta: Falla del servidor/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Cuenta de la reserva HT-ABC123")).toBeInTheDocument();
  });

  it("lista pagos con su medio, reembolsos y consumos", async () => {
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase({
      pagos: [
        pagoBase(),
        pagoBase({ id: 2, num_comprobante: "CP-2", metodo_pago: "TARJETA", tipo_tarjeta: "CREDITO", ultimos_4: "4242", cuotas: 3, banco: "", num_operacion: "" }),
        pagoBase({ id: 3, num_comprobante: "CP-3", metodo_pago: "EFECTIVO", moneda: "USD", monto_total: "47500", monto_moneda_original: "50.00", tipo_cambio: "950.0000" }),
      ],
      reembolsos: [{ id: 1, pago: 1, num_comprobante: "CP-20261115-AAAAAA", monto: "5000", moneda: "CLP", estado: "COMPLETADO", motivo: "Descuento acordado", usuario: "admin", fecha_solicitud: "2026-11-15T11:00:00Z" }],
      consumos: [{ id: 1, servicio_nombre: "Desayuno", tipo_operacion: "VENTA", estado: "PENDIENTE", cantidad: 2, subtotal: "8000", fecha_solicitud: "2026-11-15T09:00:00Z" }],
    });
    abrir();
    expect(await screen.findByText("Transferencia · Estado · Op. 991")).toBeInTheDocument();
    expect(screen.getByText("Crédito · ····4242 · 3 cuotas")).toBeInTheDocument();
    expect(screen.getByText("Efectivo USD")).toBeInTheDocument();
    expect(screen.getByText(/US\$\s?50,00 a 950/)).toBeInTheDocument();
    expect(screen.getByText("Descuento acordado")).toBeInTheDocument();
    expect(screen.getByText(/\(no suma\)/)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("Registrar pago", () => {
  beforeEach(() => { rutas["GET /api/reservas/7/cuenta/"] = cuentaBase(); });

  it("efectivo: avisa que falta la caja, envía el pago con clave de idempotencia y actualiza la cuenta", async () => {
    const nueva = cuentaBase({ saldo: { alojamiento: "80000", consumos: "0", pagado: "30000", reembolsado: "0", saldo: "50000" }, pagos: [pagoBase({ metodo_pago: "EFECTIVO" })] });
    rutas["POST /api/reservas/7/cuenta/pagos/"] = { estado: 201, datos: nueva };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    const d = within(dialogo());
    expect(d.getByText(/No tiene una/)).toBeInTheDocument();
    const monto = d.getByLabelText("Monto (CLP)");
    expect(monto).toHaveValue(80000); // sugiere el saldo pendiente
    await userEvent.clear(monto);
    await userEvent.type(monto, "30000");
    await userEvent.click(d.getByRole("button", { name: "Registrar pago" }));

    await waitFor(() => expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")).toHaveLength(1));
    const { cuerpo, csrf } = enviadas("POST", "/api/reservas/7/cuenta/pagos/")[0];
    expect(cuerpo).toMatchObject({ metodo_pago: "EFECTIVO", moneda: "CLP", monto: 30000 });
    expect(cuerpo.clave_idempotencia).toMatch(/.{8,}/);
    expect(csrf).toBe("TOKEN");
    expect(await screen.findByText(/Pago de \$\s?30\.000 registrado/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: /registrar pago/i })).not.toBeInTheDocument();
    expect(screen.getAllByText(/\$\s?50\.000/).length).toBeGreaterThan(0); // saldo actualizado sin recargar
  });

  it("moneda extranjera: pide tipo de cambio, muestra el equivalente y no envía 'monto'", async () => {
    rutas["POST /api/reservas/7/cuenta/pagos/"] = { estado: 201, datos: cuentaBase() };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    const d = within(dialogo());
    await userEvent.selectOptions(d.getByLabelText("Moneda"), "USD");
    await userEvent.type(d.getByLabelText("Monto recibido (USD)"), "50");
    await userEvent.type(d.getByLabelText("Tipo de cambio (CLP por 1 USD)"), "950");
    expect(d.getByText(/Equivale a/).textContent).toMatch(/47\.500/);
    await userEvent.click(d.getByRole("button", { name: "Registrar pago" }));
    await waitFor(() => expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")).toHaveLength(1));
    const { cuerpo } = enviadas("POST", "/api/reservas/7/cuenta/pagos/")[0];
    expect(cuerpo).toMatchObject({ moneda: "USD", monto_moneda_original: "50", tipo_cambio: "950" });
    expect(cuerpo).not.toHaveProperty("monto");
  });

  it("tarjeta: solo pesos, últimos 4 solo dígitos, el débito no tiene cuotas", async () => {
    rutas["POST /api/reservas/7/cuenta/pagos/"] = { estado: 201, datos: cuentaBase() };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    const d = within(dialogo());
    await userEvent.selectOptions(d.getByLabelText("Moneda"), "USD");
    await userEvent.selectOptions(d.getByLabelText("Método de pago"), "TARJETA");
    expect(d.getByLabelText("Moneda")).toBeDisabled();
    expect(d.getByLabelText("Moneda")).toHaveValue("CLP");
    await userEvent.type(d.getByLabelText("Últimos 4 dígitos"), "42a4b2c99");
    expect(d.getByLabelText("Últimos 4 dígitos")).toHaveValue("4242");
    expect(d.getByLabelText("Cuotas")).toBeInTheDocument();
    await userEvent.selectOptions(d.getByLabelText("Tipo de tarjeta"), "DEBITO");
    expect(d.queryByLabelText("Cuotas")).not.toBeInTheDocument();
    await userEvent.click(d.getByRole("button", { name: "Registrar pago" }));
    await waitFor(() => expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")).toHaveLength(1));
    expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")[0].cuerpo).toMatchObject({ metodo_pago: "TARJETA", tipo_tarjeta: "DEBITO", ultimos_4: "4242", cuotas: 1 });
  });

  it("transferencia: envía banco y número de operación", async () => {
    rutas["POST /api/reservas/7/cuenta/pagos/"] = { estado: 201, datos: cuentaBase() };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    const d = within(dialogo());
    await userEvent.selectOptions(d.getByLabelText("Método de pago"), "TRANSFERENCIA");
    await userEvent.type(d.getByLabelText("Banco de origen"), "Santander");
    await userEvent.type(d.getByLabelText("N° de operación"), "123");
    await userEvent.click(d.getByRole("button", { name: "Registrar pago" }));
    await waitFor(() => expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")).toHaveLength(1));
    expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")[0].cuerpo).toMatchObject({ metodo_pago: "TRANSFERENCIA", banco: "Santander", num_operacion: "123" });
  });

  it("error del servidor: se muestra en el formulario sin cerrarlo, y el reintento reutiliza la misma clave", async () => {
    rutas["POST /api/reservas/7/cuenta/pagos/"] = (_, n) => (n === 1
      ? { estado: 400, datos: { monto_total: ["El monto ($90.000) excede el saldo pendiente ($80.000)."] } }
      : { estado: 201, datos: cuentaBase() });
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    const d = within(dialogo());
    await userEvent.click(d.getByRole("button", { name: "Registrar pago" }));
    expect(await d.findAllByText(/excede el saldo pendiente/)).not.toHaveLength(0);
    expect(dialogo()).toBeInTheDocument();
    await userEvent.click(d.getByRole("button", { name: "Registrar pago" }));
    await waitFor(() => expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")).toHaveLength(2));
    const [a, b] = enviadas("POST", "/api/reservas/7/cuenta/pagos/");
    expect(a.cuerpo.clave_idempotencia).toBe(b.cuerpo.clave_idempotencia);
  });

  it("sobrepago: la recepcionista ve el aviso; la administradora puede autorizarlo", async () => {
    const { unmount } = abrir({ esAdmin: false });
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    await userEvent.type(within(dialogo()).getByLabelText("Monto (CLP)"), "5");
    expect(within(dialogo()).getByText(/Solo la administradora puede registrar un pago mayor/)).toBeInTheDocument();
    unmount();

    rutas["POST /api/reservas/7/cuenta/pagos/"] = { estado: 201, datos: cuentaBase() };
    abrir({ esAdmin: true });
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    await userEvent.type(within(dialogo()).getByLabelText("Monto (CLP)"), "5");
    await userEvent.click(within(dialogo()).getByLabelText(/Permitir pagar más que el saldo/));
    await userEvent.click(within(dialogo()).getByRole("button", { name: "Registrar pago" }));
    await waitFor(() => expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")).toHaveLength(1));
    expect(enviadas("POST", "/api/reservas/7/cuenta/pagos/")[0].cuerpo.permitir_sobrepago).toBe(true);
  });

  it("desde el aviso se abre la caja y se vuelve al pago", async () => {
    rutas["POST /api/caja/abrir/"] = { estado: 201, datos: { id: 1, moneda: "CLP" } };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    await userEvent.click(within(dialogo()).getByRole("button", { name: "Abrir caja CLP" }));
    const caja = await screen.findByRole("dialog", { name: /abrir caja/i });
    await userEvent.type(within(caja).getByLabelText(/Fondo inicial/), "10000");
    await userEvent.click(within(caja).getByRole("button", { name: "Abrir caja" }));
    await waitFor(() => expect(enviadas("POST", "/api/caja/abrir/")).toHaveLength(1));
    expect(enviadas("POST", "/api/caja/abrir/")[0].cuerpo).toEqual({ moneda: "CLP", fondo_inicial: "10000" });
    expect(await screen.findByRole("dialog", { name: /registrar pago/i })).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("Anular y reembolsar", () => {
  const conPago = (extra = {}) => { rutas["GET /api/reservas/7/cuenta/"] = cuentaBase({ pagos: [pagoBase(extra)] }); };

  it("la recepcionista no ve Reembolsar; la administradora sí", async () => {
    conPago();
    const { unmount } = abrir({ esAdmin: false });
    expect(await screen.findByRole("button", { name: /Anular pago/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Reembolsar pago/ })).not.toBeInTheDocument();
    expect(screen.getByText(/Solo la administradora puede hacer reembolsos/)).toBeInTheDocument();
    unmount();
    abrir({ esAdmin: true });
    expect(await screen.findByRole("button", { name: /Reembolsar pago/ })).toBeInTheDocument();
  });

  it("oculta las acciones que no corresponden", async () => {
    conPago({ puede_anular: false, puede_reembolsar: false, estado_pago: "ANULADO", url_comprobante: "/api/pagos/1/comprobante/" });
    abrir({ esAdmin: true });
    await screen.findByText("Anulado");
    expect(screen.queryByRole("button", { name: /Anular pago/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Reembolsar pago/ })).not.toBeInTheDocument();
  });

  it("anular: envía el motivo y recarga la cuenta", async () => {
    conPago();
    rutas["POST /api/pagos/1/anular/"] = { estado_pago: "ANULADO" };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: /Anular pago/ }));
    const d = within(screen.getByRole("dialog", { name: /anular pago/i }));
    await userEvent.type(d.getByLabelText(/Motivo/), "monto mal digitado");
    await userEvent.click(d.getByRole("button", { name: "Anular pago" }));
    await waitFor(() => expect(enviadas("POST", "/api/pagos/1/anular/")).toHaveLength(1));
    expect(enviadas("POST", "/api/pagos/1/anular/")[0].cuerpo).toEqual({ motivo: "monto mal digitado" });
    expect(await screen.findByText(/Pago CP-20261115-AAAAAA anulado/)).toBeInTheDocument();
    await waitFor(() => expect(enviadas("GET", "/api/reservas/7/cuenta/").length).toBeGreaterThanOrEqual(2));
  });

  it("anular: el rechazo del servidor se muestra en el diálogo", async () => {
    conPago();
    rutas["POST /api/pagos/1/anular/"] = { estado: 400, datos: { detail: ["El pago tiene reembolsos registrados; no se puede anular."] } };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: /Anular pago/ }));
    await userEvent.click(within(screen.getByRole("dialog", { name: /anular pago/i })).getByRole("button", { name: "Anular pago" }));
    expect(await screen.findByText(/tiene reembolsos registrados/)).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: /anular pago/i })).toBeInTheDocument();
  });

  it("reembolsar: sugiere el máximo, exige motivo y envía el monto", async () => {
    conPago({ monto_reembolsable: "25000" });
    rutas["POST /api/pagos/1/reembolsar/"] = { estado: 201, datos: { id: 1, monto: "5000", estado: "COMPLETADO" } };
    abrir({ esAdmin: true });
    await userEvent.click(await screen.findByRole("button", { name: /Reembolsar pago/ }));
    const d = within(screen.getByRole("dialog", { name: /reembolsar pago/i }));
    expect(d.getByLabelText("Monto a reembolsar (CLP)")).toHaveValue(25000);
    await userEvent.clear(d.getByLabelText("Monto a reembolsar (CLP)"));
    await userEvent.type(d.getByLabelText("Monto a reembolsar (CLP)"), "5000");
    await userEvent.type(d.getByLabelText("Motivo"), "descuento acordado");
    await userEvent.click(d.getByRole("button", { name: "Reembolsar" }));
    await waitFor(() => expect(enviadas("POST", "/api/pagos/1/reembolsar/")).toHaveLength(1));
    expect(enviadas("POST", "/api/pagos/1/reembolsar/")[0].cuerpo).toEqual({ monto: 5000, motivo: "descuento acordado" });
    expect(await screen.findByText(/Reembolso de \$\s?5\.000 registrado/)).toBeInTheDocument();
  });

  it("reembolso online sin respuesta de la pasarela: muestra el error y recarga (queda pendiente)", async () => {
    conPago({ proveedor: "WEBPAY_PLUS", canal_cobro: "ONLINE", metodo_pago: "TARJETA" });
    rutas["POST /api/pagos/1/reembolsar/"] = { estado: 400, datos: { detail: ["No se pudo contactar a la pasarela: sin red. El reembolso quedó pendiente; reintente más tarde."] } };
    abrir({ esAdmin: true });
    await userEvent.click(await screen.findByRole("button", { name: /Reembolsar pago/ }));
    const d = within(screen.getByRole("dialog", { name: /reembolsar pago/i }));
    expect(d.getByText(/a través de la pasarela/)).toBeInTheDocument();
    await userEvent.type(d.getByLabelText("Motivo"), "cancelación");
    await userEvent.click(d.getByRole("button", { name: "Reembolsar" }));
    expect(await screen.findByText(/quedó pendiente/)).toBeInTheDocument();
    await waitFor(() => expect(enviadas("GET", "/api/reservas/7/cuenta/").length).toBeGreaterThanOrEqual(2));
  });

  it("reintentar un reembolso pendiente (solo administradora)", async () => {
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase({ pagos: [pagoBase()], reembolsos: [{ id: 9, pago: 1, num_comprobante: "CP-1", monto: "1000", moneda: "CLP", estado: "PENDIENTE", motivo: "x", usuario: "admin", fecha_solicitud: "2026-11-15T11:00:00Z" }] });
    rutas["POST /api/reembolsos/9/reintentar/"] = { datos: { id: 9, estado: "COMPLETADO" } };
    abrir({ esAdmin: true });
    await userEvent.click(await screen.findByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(enviadas("POST", "/api/reembolsos/9/reintentar/")).toHaveLength(1));
    expect(await screen.findByText("Reembolso completado.")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("Cobro online", () => {
  let assign;
  beforeEach(() => {
    assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, search: "", pathname: "/app/" });
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase();
  });

  it("pasarela simulada: crea el cobro y permite simular el pago aprobado o el abandono", async () => {
    rutas["POST /api/reservas/7/cuenta/cobro-online/"] = { estado: 201, datos: { url: "https://pasarela-simulada.local/pagar", token: "SIMTOKEN", pago: 4, simulada: true } };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "Cobrar con tarjeta (online)" }));
    const d = within(screen.getByRole("dialog", { name: /cobrar con tarjeta/i }));
    expect(d.getByText(/modo simulado/)).toBeInTheDocument();
    expect(d.getByLabelText("Monto a cobrar (CLP)")).toHaveValue(80000);
    await userEvent.click(d.getByRole("button", { name: "Iniciar cobro" }));
    await waitFor(() => expect(enviadas("POST", "/api/reservas/7/cuenta/cobro-online/")).toHaveLength(1));
    expect(enviadas("POST", "/api/reservas/7/cuenta/cobro-online/")[0].cuerpo).toMatchObject({ monto: 80000 });
    expect(await d.findByText(/El pago queda/)).toBeInTheDocument();

    await userEvent.click(d.getByRole("button", { name: "Simular que el cliente abandona el pago" }));
    expect(assign).toHaveBeenLastCalledWith(expect.stringMatching(/^\/pagos\/retorno\/\?TBK_TOKEN=SIMTOKEN/));
    await userEvent.click(d.getByRole("button", { name: "Simular pago aprobado" }));
    expect(assign).toHaveBeenLastCalledWith("/pagos/retorno/?token_ws=SIMTOKEN");
  });

  it("pasarela real: redirige con un formulario POST que lleva el token_ws", async () => {
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase({ pasarela: "WEBPAY_PLUS" });
    rutas["POST /api/reservas/7/cuenta/cobro-online/"] = { estado: 201, datos: { url: "https://webpay3gint.transbank.cl/webpayserver/initTransaction", token: "TBKTOKEN", pago: 4, simulada: false } };
    const enviar = vi.spyOn(HTMLFormElement.prototype, "submit").mockImplementation(function () { this.dataset.enviado = "1"; });
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "Cobrar con tarjeta (online)" }));
    const d = within(screen.getByRole("dialog", { name: /cobrar con tarjeta/i }));
    expect(d.queryByText(/modo simulado/)).not.toBeInTheDocument();
    await userEvent.click(d.getByRole("button", { name: "Iniciar cobro" }));
    await userEvent.click(await d.findByRole("button", { name: "Ir a pagar" }));
    const form = document.querySelector('form[action^="https://webpay3gint"]');
    expect(form).not.toBeNull();
    expect(form.method).toBe("post");
    expect(form.querySelector('input[name="token_ws"]').value).toBe("TBKTOKEN");
    expect(enviar).toHaveBeenCalled();
    enviar.mockRestore();
  });

  it("cerrar el diálogo con un cobro ya iniciado recarga la cuenta (aparece el pago pendiente)", async () => {
    rutas["POST /api/reservas/7/cuenta/cobro-online/"] = { estado: 201, datos: { url: "u", token: "T", pago: 4, simulada: true } };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "Cobrar con tarjeta (online)" }));
    const dlg = screen.getByRole("dialog", { name: /cobrar con tarjeta/i });
    await userEvent.click(within(dlg).getByRole("button", { name: "Iniciar cobro" }));
    await within(dlg).findByText(/El pago queda/);
    await userEvent.click(within(dlg).getByRole("button", { name: "Cancelar" }));
    await waitFor(() => expect(enviadas("GET", "/api/reservas/7/cuenta/").length).toBeGreaterThanOrEqual(2));
  });

  it("error al iniciar (por ejemplo, monto mayor al saldo)", async () => {
    rutas["POST /api/reservas/7/cuenta/cobro-online/"] = { estado: 400, datos: { monto_total: ["El monto ($999.999) excede el saldo pendiente ($80.000)."] } };
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "Cobrar con tarjeta (online)" }));
    await userEvent.click(within(screen.getByRole("dialog", { name: /cobrar con tarjeta/i })).getByRole("button", { name: "Iniciar cobro" }));
    expect((await screen.findAllByText(/excede el saldo pendiente/)).length).toBeGreaterThan(0);
  });
});

// ---------------------------------------------------------------------------
describe("Teclado y cierre", () => {
  it("Escape cierra el panel, pero con un diálogo abierto solo cierra el diálogo", async () => {
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase();
    const onCerrar = vi.fn();
    abrir({ onCerrar });
    await userEvent.click(await screen.findByRole("button", { name: "+ Registrar pago" }));
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: /registrar pago/i })).not.toBeInTheDocument();
    expect(onCerrar).not.toHaveBeenCalled();
    await userEvent.keyboard("{Escape}");
    expect(onCerrar).toHaveBeenCalledTimes(1);
  });
});

// ---------------------------------------------------------------------------
describe("Caja", () => {
  const sesion = (extra = {}) => ({
    id: 3, moneda: "CLP", estado: "ABIERTA", usuario_apertura: "recep", fecha_apertura: "2026-11-15T08:00:00Z", fondo_inicial: "10000.00",
    resumen: { moneda: "CLP", estado: "ABIERTA", fondo_inicial: "10000.00", cobros_efectivo: "20000", cantidad_cobros: 1, reembolsos_efectivo: "4000", efectivo_esperado: "26000.00", efectivo_contado: null, diferencia: null },
    ...extra,
  });

  it("muestra la caja abierta con su resumen y los cierres anteriores", async () => {
    rutas["GET /api/caja/"] = { abiertas: [sesion()], recientes: [sesion({ id: 2, estado: "CERRADA", fecha_cierre: "2026-11-14T20:00:00Z", efectivo_esperado: "15000.00", efectivo_contado: "14500.00", diferencia: "-500.00" })] };
    render(<Caja esAdmin={false} />);
    expect(await screen.findByText("Caja CLP")).toBeInTheDocument();
    expect(screen.getByText(/Esperado \$\s?26\.000/)).toBeInTheDocument();
    expect(screen.getByText(/Falta \$\s?500/)).toBeInTheDocument();
  });

  it("sin caja abierta lo explica", async () => {
    rutas["GET /api/caja/"] = { abiertas: [], recientes: [] };
    render(<Caja esAdmin={false} />);
    expect(await screen.findByText(/No tiene ninguna caja abierta/)).toBeInTheDocument();
    expect(screen.getByText("Aún no hay cierres de caja.")).toBeInTheDocument();
  });

  it("cierra la caja mostrando la diferencia en vivo", async () => {
    rutas["GET /api/caja/"] = { abiertas: [sesion()], recientes: [] };
    rutas["POST /api/caja/3/cerrar/"] = { estado: 200, datos: sesion({ estado: "CERRADA" }) };
    render(<Caja esAdmin={false} />);
    await userEvent.click(await screen.findByRole("button", { name: "Cerrar caja" }));
    const d = within(screen.getByRole("dialog", { name: /cerrar caja clp/i }));
    await userEvent.type(d.getByLabelText(/Efectivo contado/), "25500");
    expect(d.getByText(/Faltan \$\s?500/)).toBeInTheDocument();
    await userEvent.clear(d.getByLabelText(/Efectivo contado/));
    await userEvent.type(d.getByLabelText(/Efectivo contado/), "26000");
    expect(d.getByText("La caja cuadra.")).toBeInTheDocument();
    await userEvent.click(d.getByRole("button", { name: "Cerrar caja" }));
    await waitFor(() => expect(enviadas("POST", "/api/caja/3/cerrar/")).toHaveLength(1));
    expect(enviadas("POST", "/api/caja/3/cerrar/")[0].cuerpo).toMatchObject({ efectivo_contado: "26000" });
    expect(await screen.findByText("Caja CLP cerrada.")).toBeInTheDocument();
  });

  it("no deja abrir una segunda caja (error del servidor)", async () => {
    rutas["GET /api/caja/"] = { abiertas: [sesion()], recientes: [] };
    rutas["POST /api/caja/abrir/"] = { estado: 400, datos: { detail: ["Ya tiene una caja abierta en CLP. Ciérrela antes de abrir otra."] } };
    render(<Caja esAdmin={false} />);
    await userEvent.click(await screen.findByRole("button", { name: "+ Abrir caja" }));
    await userEvent.click(within(screen.getByRole("dialog", { name: /abrir caja/i })).getByRole("button", { name: "Abrir caja" }));
    expect(await screen.findByText(/Ya tiene una caja abierta/)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("Integración con App", () => {
  const sesionApp = { usuario: "recep", nombre: "Recep", rol: "RECEPCIONISTA", es_admin: false };
  const poner = (search) => vi.stubGlobal("location", { ...window.location, search, pathname: "/app/", assign: vi.fn() });
  beforeEach(() => { vi.stubGlobal("history", { replaceState: vi.fn() }); });

  it("al volver de la pasarela con un cobro aprobado muestra el aviso y reabre la cuenta", async () => {
    poner("?cobro=PAGADO&reserva=7&pago=4");
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase();
    render(<App sesion={sesionApp} />);
    expect(await screen.findByText("El cobro con tarjeta fue aprobado.")).toBeInTheDocument();
    expect(await screen.findByText("Cuenta de la reserva HT-ABC123")).toBeInTheDocument();
    expect(window.history.replaceState).toHaveBeenCalled(); // limpia la URL para no repetir el aviso al recargar
  });

  it("cobro fallido y error de retorno se informan sin abrir cuentas ajenas", async () => {
    poner("?cobro=FALLIDO&reserva=7");
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase();
    const { unmount } = render(<App sesion={sesionApp} />);
    expect(await screen.findByText(/no se concretó/)).toBeInTheDocument();
    unmount();
    poner("?cobro=ERROR&detalle=Cobro%20no%20encontrado");
    render(<App sesion={sesionApp} />);
    expect(await screen.findByText("Cobro no encontrado")).toBeInTheDocument();
    expect(screen.queryByText(/Cuenta de la reserva/)).not.toBeInTheDocument();
  });

  it("el menú incluye Caja y la lista de reservas abre la cuenta", async () => {
    poner("");
    rutas["GET /api/reservas/"] = { results: [{ id: 7, codigo_reserva: "HT-ABC123", huesped_nombre: "Ana Test", habitacion_numero: "1", fecha_inicio: "2026-11-25", fecha_fin: "2026-11-27", noches: 2, canal_origen: "DIRECTA", estado_reserva: "CONFIRMADA", huesped: 1, habitacion: 1 }], count: 1 };
    rutas["GET /api/reservas/7/cuenta/"] = cuentaBase();
    render(<App sesion={sesionApp} />);
    expect(screen.getByRole("tab", { name: /Caja/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Reservas/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Cuenta de la reserva HT-ABC123/ }));
    expect(await screen.findByText("Cuenta de la reserva HT-ABC123")).toBeInTheDocument();
  });
});
