// Prueba de contrato: usa respuestas REALES de la API de Django (src/fixtures/*.json, generadas desde el
// backend) para comprobar que el frontend entiende exactamente lo que el servidor envía.
import React from "react";
import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Caja from "./Caja.jsx";
import PanelCuenta from "./PanelCuenta.jsx";
import cuenta from "./fixtures/cuenta_real.json";
import caja from "./fixtures/caja_real.json";
import cajaCerrada from "./fixtures/caja_cerrada_real.json";

function servir(rutas) {
  vi.stubGlobal("fetch", vi.fn(async (url) => ({
    ok: true, status: 200, headers: { get: () => "application/json" }, json: async () => rutas[String(url).split("?")[0]] ?? {},
  })));
}
beforeEach(() => { document.cookie = "csrftoken=T"; });

describe("Contrato con la API real", () => {
  it("el panel muestra la cuenta completa tal como la entrega el servidor", async () => {
    servir({ [`/api/reservas/${cuenta.reserva.id}/cuenta/`]: cuenta });
    render(<PanelCuenta reservaId={cuenta.reserva.id} esAdmin onCerrar={() => {}} />);
    expect(await screen.findByText(`Cuenta de la reserva ${cuenta.reserva.codigo_reserva}`)).toBeInTheDocument();
    expect(screen.getByText(/Ana Pérez/)).toBeInTheDocument();

    // Resumen: 80.000 alojamiento + 8.000 consumos − 61.000 pagado neto = 27.000 pendiente
    expect(screen.getByText("Saldo pendiente")).toBeInTheDocument();
    expect(screen.getAllByText(/\$\s?27\.000/).length).toBeGreaterThan(0);
    expect(screen.getByText(/neto de \$\s?3\.000 reembolsados/)).toBeInTheDocument();

    // Pagos: cada medio con su detalle
    expect(screen.getByText("Crédito · ····4242 · 3 cuotas")).toBeInTheDocument();
    expect(screen.getByText("Transferencia · Estado · Op. 991")).toBeInTheDocument();
    expect(screen.getByText("Efectivo USD")).toBeInTheDocument();
    expect(screen.getByText(/US\$\s?20,00 a 950/)).toBeInTheDocument();
    expect(screen.getByText(/− \$\s?3\.000 reembolsado/)).toBeInTheDocument();

    // El cobro online pendiente se ve como pendiente y se puede anular; no tiene comprobante todavía
    const tablaPagos = screen.getByRole("table", { name: "Pagos de la reserva" });
    const filaPendiente = within(tablaPagos).getByText("Pendiente", { selector: "span.badge" }).closest("tr");
    expect(within(filaPendiente).getByRole("button", { name: /Anular pago/ })).toBeInTheDocument();
    expect(within(filaPendiente).queryByRole("link", { name: /Comprobante/ })).not.toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Comprobante/ })).toHaveLength(4);
    expect(screen.getAllByRole("link", { name: /Comprobante/ })[0].getAttribute("href")).toMatch(/^\/api\/pagos\/\d+\/comprobante\/$/);

    // Reembolsos, consumos y cajas abiertas
    expect(screen.getByText("Descuento acordado")).toBeInTheDocument();
    expect(screen.getByText("Desayuno")).toBeInTheDocument();
    expect(screen.queryByText(/\(no suma\)/)).not.toBeInTheDocument(); // el consumo está confirmado: sí suma
    expect(screen.getByText("Caja CLP abierta")).toBeInTheDocument();
    expect(screen.getByText("Caja USD abierta")).toBeInTheDocument();
  });

  it("solo la administradora ve Reembolsar, y solo en pagos reembolsables", async () => {
    servir({ [`/api/reservas/${cuenta.reserva.id}/cuenta/`]: cuenta });
    render(<PanelCuenta reservaId={cuenta.reserva.id} esAdmin onCerrar={() => {}} />);
    await screen.findByText(/Cuenta de la reserva/);
    const reembolsables = cuenta.pagos.filter((p) => p.puede_reembolsar).length;
    expect(reembolsables).toBe(4); // los 4 pagados (el pendiente no)
    expect(screen.getAllByRole("button", { name: /Reembolsar pago/ })).toHaveLength(reembolsables);
  });

  it("la vista de Caja entiende la caja abierta y los cierres reales", async () => {
    servir({ "/api/caja/": cajaCerrada });
    render(<Caja esAdmin />);
    expect(await screen.findByText("Caja USD")).toBeInTheDocument(); // la CLP ya se cerró en el escenario
    expect(screen.queryByText("Caja CLP")).not.toBeInTheDocument();
    const cierre = cajaCerrada.recientes[0];
    expect(cierre.estado).toBe("CERRADA");
    expect(await screen.findByText(/Falta \$\s?500/)).toBeInTheDocument(); // contado 24.500 vs esperado 25.000
  });

  it("caja abierta con resumen real", async () => {
    servir({ "/api/caja/": caja });
    render(<Caja esAdmin={false} />);
    expect(await screen.findByText(/Esperado \$\s?25\.000/)).toBeInTheDocument(); // 10.000 fondo + 15.000 efectivo
    expect(screen.getByText("Caja CLP")).toBeInTheDocument();
    expect(screen.getByText("Caja USD")).toBeInTheDocument();
  });
});
