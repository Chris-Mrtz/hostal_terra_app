import React from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import EnlaceCheckin from "./EnlaceCheckin.jsx";
import Reservas from "./Reservas.jsx";
import { falla, ok, servidor } from "./testUtils.js";
import estadoInicial from "./fixtures/checkin_estado_inicial_real.json";
import estadoEnviado from "./fixtures/checkin_enviar_real.json";
import estadoCompleto from "./fixtures/checkin_estado_completado_real.json";
import enlaceReal from "./fixtures/checkin_enlace_portal_real.json";
import listaReal from "./fixtures/checkin_lista_reservas_real.json";

const ESTADO = "GET /api/reservas/7/checkin-digital/";
let s;
const abrir = (props = {}) => render(<EnlaceCheckin reservaId={7} codigo="HT-ABC123" onCerrar={() => {}} onCambio={() => {}} {...props} />);
const pendiente = { ...estadoInicial, completado: false, puede_enviar: true, razon_no_enviable: null, envios: [] };

beforeEach(() => { document.cookie = "csrftoken=T"; s = servidor(); s.rutas[ESTADO] = ok(pendiente); });

describe("Check-in en línea (recepción)", () => {
  it("pendiente: muestra lo que falta, el destinatario enmascarado y cómo se envía solo", async () => {
    abrir();
    expect(await screen.findByText("El huésped aún no completa el check-in en línea.")).toBeInTheDocument();
    expect(screen.getByText(/Falta para el check-in/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Enviar por correo a a\*\*\*@correo\.cl/ })).toBeInTheDocument();
    expect(screen.getByText(/se envía solo por correo 3 día\(s\) antes/)).toBeInTheDocument();
    expect(screen.getByText("Aún no se ha enviado el enlace.")).toBeInTheDocument();
  });

  it("envía por correo y muestra el nuevo registro del historial", async () => {
    s.rutas["POST /api/reservas/7/checkin-digital/enviar/"] = ok(estadoEnviado, 201);
    const onCambio = vi.fn();
    abrir({ onCambio });
    await userEvent.click(await screen.findByRole("button", { name: /Enviar por correo/ }));
    expect(await screen.findByText("Correo enviado.")).toBeInTheDocument();
    expect(onCambio).toHaveBeenCalled();
    const tabla = screen.getByRole("table", { name: "Envíos del enlace de check-in" });
    expect(within(tabla).getAllByText("Enviado").length).toBe(estadoEnviado.envios.filter((e) => e.estado === "ENVIADO").length);
    expect(within(tabla).getByText(/por recep/)).toBeInTheDocument();
    expect(s.enviadas("POST", "/api/reservas/7/checkin-digital/enviar/")[0].headers["X-CSRFToken"]).toBe("T");
  });

  it("muestra el error del envío y deja ver los intentos fallidos", async () => {
    s.rutas["POST /api/reservas/7/checkin-digital/enviar/"] = { estado: 400, datos: ["No se pudo enviar el correo. Intente de nuevo o entregue el enlace al huésped."] };
    s.rutas[ESTADO] = ok({ ...pendiente, envios: [{ fecha_hora: "2026-11-18T09:00:00Z", motivo: "AUTOMATICO", estado: "ERROR", destinatario: "a***@correo.cl", usuario: null, detalle_error: "SMTP caído" }] });
    abrir();
    await screen.findByText("SMTP caído");
    expect(screen.getByText("Error")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Enviar por correo/ }));
    expect(await screen.findByText(/No se pudo enviar el correo/)).toBeInTheDocument();
  });

  it("genera el enlace y lo copia al portapapeles", async () => {
    s.rutas["POST /api/reservas/7/enlace-portal/"] = ok(enlaceReal);
    const escribir = vi.fn().mockResolvedValue();
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText: escribir } });
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "Generar enlace para copiar" }));
    const campo = await screen.findByLabelText("Enlace de check-in");
    expect(campo).toHaveValue(enlaceReal.url);
    expect(enlaceReal.url).toMatch(/\/portal\//);
    await userEvent.click(screen.getByRole("button", { name: "Copiar" }));
    expect(escribir).toHaveBeenCalledWith(enlaceReal.url);
    expect(await screen.findByText("Enlace copiado.")).toBeInTheDocument();
  });

  it("si el navegador no permite copiar, deja el enlace seleccionado y lo explica", async () => {
    s.rutas["POST /api/reservas/7/enlace-portal/"] = ok(enlaceReal);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denegado")) } });
    abrir();
    await userEvent.click(await screen.findByRole("button", { name: "Generar enlace para copiar" }));
    await userEvent.click(await screen.findByRole("button", { name: "Copiar" }));
    expect(await screen.findByText(/use Ctrl\+C/i)).toBeInTheDocument();
  });

  it("completado: informa fecha, hora de llegada y firma, y ya no ofrece enviar", async () => {
    s.rutas[ESTADO] = ok(estadoCompleto);
    abrir();
    expect(await screen.findByText(/completó el check-in en línea/)).toBeInTheDocument();
    expect(screen.getByText("15:30")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Enviar por correo/ })).not.toBeInTheDocument();
    expect(screen.getByText(/La firma se toma en recepción/)).toBeInTheDocument();
  });

  it("no enviable: explica el motivo en vez de mostrar botones", async () => {
    s.rutas[ESTADO] = ok({ ...pendiente, puede_enviar: false, razon_no_enviable: "El huésped no tiene correo registrado." });
    abrir();
    expect(await screen.findByText("El huésped no tiene correo registrado.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Enviar por correo/ })).not.toBeInTheDocument();
  });

  it("error de carga y Escape para cerrar", async () => {
    s.rutas[ESTADO] = { estado: 500, datos: { detail: "Falla" } };
    const onCerrar = vi.fn();
    abrir({ onCerrar });
    expect(await screen.findByText(/No se pudo cargar el estado: Falla/)).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(onCerrar).toHaveBeenCalled();
  });
});

describe("Lista de reservas", () => {
  it("marca a quien ya hizo el check-in en línea y abre la gestión del enlace", async () => {
    s.rutas["GET /api/reservas/"] = ok(listaReal);
    const r = listaReal.results[0];
    expect(typeof r.checkin_digital).toBe("boolean"); // el servidor real entrega el indicador
    s.rutas["GET /api/reservas/"] = ok({ count: 2, results: [{ ...r, checkin_digital: true }, { ...r, id: 99, codigo_reserva: "HT-OTRA", checkin_digital: false }] });
    s.rutas["GET /api/reservas/99/checkin-digital/"] = ok(pendiente);
    render(<Reservas esAdmin={false} onCambio={() => {}} />);
    expect(await screen.findByText("En línea ✓")).toBeInTheDocument();
    expect(screen.getAllByText("En línea ✓")).toHaveLength(1);
    await userEvent.click(await screen.findByRole("button", { name: "Check-in en línea de la reserva HT-OTRA" }));
    expect(await screen.findByText("Check-in en línea · HT-OTRA")).toBeInTheDocument();
  });

  it("el botón solo aparece en reservas que aún admiten check-in", async () => {
    const r = listaReal.results[0];
    s.rutas["GET /api/reservas/"] = ok({ count: 2, results: [{ ...r, estado_reserva: "CONFIRMADA" }, { ...r, id: 50, codigo_reserva: "HT-CANC", estado_reserva: "CANCELADA" }] });
    render(<Reservas esAdmin={false} onCambio={() => {}} />);
    await screen.findByText("HT-CANC");
    expect(screen.getAllByRole("button", { name: /Check-in en línea de la reserva/ })).toHaveLength(1);
  });
});
