import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import FirmaCanvas from "./FirmaCanvas.jsx";
import Portal from "./Portal.jsx";
import { reducirImagen } from "./imagen.js";
import { documentoValido, rutValido, vencido } from "./validaciones.js";
import { falla, ok, servidor } from "../testUtils.js";
import resumenReal from "../fixtures/portal_resumen_real.json";
import resumenFirmaReal from "../fixtures/portal_resumen_firma_real.json";
import resumenCompletoReal from "../fixtures/portal_resumen_completo_real.json";
import errRut from "../fixtures/portal_error_rut_real.json";
import errArchivo from "../fixtures/portal_error_archivo_real.json";
import errConsent from "../fixtures/portal_error_consentimiento_real.json";
import errFirma from "../fixtures/portal_error_firma_real.json";
import okReal from "../fixtures/portal_ok_real.json";
import conflictoReal from "../fixtures/portal_conflicto_real.json";
import noEncontrado from "../fixtures/portal_404_real.json";

const GET = "GET /api/portal/T/";
const POST = "POST /api/portal/T/checkin/";
let s;
const user = () => userEvent.setup();
const carnet = (nombre = "carnet.jpg", tipo = "image/jpeg", bytes = 2000) => new File([new Uint8Array(bytes)], nombre, { type: tipo });
const abrir = () => render(<Portal datos={{ token: "T" }} />);
const boton = (nombre) => screen.getByRole("button", { name: nombre });

beforeEach(() => {
  localStorage.clear();
  vi.spyOn(navigator, "language", "get").mockReturnValue("es-CL");
  s = servidor();
  s.rutas[GET] = ok(resumenReal);
});

// Recorre el formulario hasta la revisión.
async function hastaRevision(u, { firma = false } = {}) {
  await u.click(await screen.findByRole("button", { name: "Comenzar" }));
  await u.type(screen.getByLabelText(/Correo electrónico/), "ana@correo.cl");
  await u.selectOptions(screen.getByLabelText(/Hora estimada de llegada/), "15:30");
  await u.click(boton("Siguiente"));
  await u.type(screen.getByLabelText(/Número de documento/), "11.111.111-1");
  await u.upload(screen.getByTestId("archivo-documento"), carnet());
  await u.click(boton("Siguiente"));
  await u.click(screen.getByLabelText(/He leído y acepto/));
  await u.click(boton("Siguiente"));
  if (firma) {
    dibujar(screen.getByRole("img", { name: "Su firma" }));
    await waitFor(() => expect(boton("Borrar y volver a firmar")).toBeEnabled());
    await u.click(boton("Siguiente"));
  }
  await screen.findByText("Revise y envíe");
}
function dibujar(lienzo, largo = 200) {
  fireEvent.pointerDown(lienzo, { clientX: 5, clientY: 5, pointerId: 1 });
  for (let i = 1; i <= 10; i++) fireEvent.pointerMove(lienzo, { clientX: 5 + (largo / 10) * i, clientY: 5 + i * 3, pointerId: 1 });
  fireEvent.pointerUp(lienzo, { pointerId: 1 });
}

// ---------------------------------------------------------------------------
describe("Carga e idioma", () => {
  it("muestra la bienvenida con los datos reales de la reserva", async () => {
    abrir();
    expect(await screen.findByText("Hola, Ana María")).toBeInTheDocument();
    expect(screen.getByText(resumenReal.codigo_reserva)).toBeInTheDocument();
    expect(screen.getByText(resumenReal.establecimiento)).toBeInTheDocument();
    expect(screen.queryByText(/Dibujar su firma/)).not.toBeInTheDocument(); // la firma está deshabilitada en este resumen
    expect(s.llamadas[0].credentials).toBe("omit"); // el portal nunca envía cookies de sesión
  });

  it("cambia a inglés y recuerda la elección", async () => {
    const u = user();
    const { unmount } = abrir();
    await screen.findByText("Hola, Ana María");
    await u.selectOptions(screen.getByLabelText("Idioma"), "en");
    expect(screen.getByText("Hello, Ana María")).toBeInTheDocument();
    expect(boton("Start")).toBeInTheDocument();
    unmount();
    abrir();
    expect(await screen.findByText("Hello, Ana María")).toBeInTheDocument();
  });

  it("usa el idioma del navegador si es inglés", async () => {
    vi.spyOn(navigator, "language", "get").mockReturnValue("en-US");
    abrir();
    expect(await screen.findByText("Hello, Ana María")).toBeInTheDocument();
  });

  it("enlace inválido, check-in ya completado, check-in ya registrado en recepción y fallo de red", async () => {
    s.rutas[GET] = falla(noEncontrado);
    const a = abrir();
    expect(await screen.findByText("Este enlace no es válido o ya venció")).toBeInTheDocument();
    a.unmount();

    s.rutas[GET] = ok(resumenCompletoReal);
    const b = abrir();
    expect(await screen.findByText("Ya completó su check-in en línea")).toBeInTheDocument();
    b.unmount();

    s.rutas[GET] = ok({ ...resumenReal, preregistro_abierto: false });
    const c = abrir();
    expect(await screen.findByText("El check-in ya está registrado")).toBeInTheDocument();
    c.unmount();

    s.rutas[GET] = new Error("sin red");
    abrir();
    expect(await screen.findByText(/No hay conexión con el servidor/)).toBeInTheDocument();
    s.rutas[GET] = ok(resumenReal);
    await user().click(boton("Reintentar"));
    expect(await screen.findByText("Hola, Ana María")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("Validación por paso", () => {
  it("regresión: escribir no hace perder el foco del campo", async () => {
    const u = user();
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    const campo = screen.getByLabelText(/Correo electrónico/);
    await u.type(campo, "ana@correo.cl");
    expect(campo).toHaveValue("ana@correo.cl");
    expect(document.activeElement).toBe(campo);
    expect(screen.getByLabelText(/Correo electrónico/)).toBe(campo); // el mismo elemento: no se volvió a crear
  });

  it("datos: exige correo y lo valida", async () => {
    const u = user();
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    await u.click(boton("Siguiente"));
    expect(screen.getByText("Este dato es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("Paso 1 de 4")).toBeInTheDocument(); // no avanzó
    await u.type(screen.getByLabelText(/Correo electrónico/), "ana@");
    await u.click(boton("Siguiente"));
    expect(screen.getByText(/Escriba un correo válido/)).toBeInTheDocument();
    await u.type(screen.getByLabelText(/Correo electrónico/), "correo.cl");
    await u.click(boton("Siguiente"));
    expect(screen.getByText("Paso 2 de 4")).toBeInTheDocument();
  });

  it("documento: valida el RUT, el vencimiento y exige el archivo", async () => {
    const u = user();
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    await u.type(screen.getByLabelText(/Correo electrónico/), "ana@correo.cl");
    await u.click(boton("Siguiente"));
    await u.type(screen.getByLabelText(/Número de documento/), "11.111.111-9");
    await u.type(screen.getByLabelText(/Fecha de vencimiento/), "2020-01-01");
    await u.click(boton("Siguiente"));
    expect(screen.getByText(/El RUT no es válido/)).toBeInTheDocument();
    expect(screen.getByText("El documento está vencido.")).toBeInTheDocument();
    expect(screen.getByText("Adjunte una foto o PDF de su documento.")).toBeInTheDocument();
    expect(screen.getByText("Paso 2 de 4")).toBeInTheDocument();
  });

  it("pasaporte: acepta letras y números, no un RUT", async () => {
    const u = user();
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    await u.type(screen.getByLabelText(/Correo electrónico/), "ana@correo.cl");
    await u.click(boton("Siguiente"));
    await u.selectOptions(screen.getByLabelText("Tipo de documento"), "PASAPORTE");
    await u.type(screen.getByLabelText(/Número de documento/), "AB-1234");
    await u.click(boton("Siguiente"));
    expect(screen.queryByText(/Use entre 5 y 20/)).not.toBeInTheDocument(); // "AB1234" es válido; solo falta el archivo
    expect(screen.getByText("Adjunte una foto o PDF de su documento.")).toBeInTheDocument();
    await u.clear(screen.getByLabelText(/Número de documento/));
    await u.type(screen.getByLabelText(/Número de documento/), "AB1");
    await u.click(boton("Siguiente"));
    expect(screen.getByText("Use entre 5 y 20 letras o números.")).toBeInTheDocument();
  });

  it("archivo: rechaza tipos no permitidos y archivos muy pesados", async () => {
    const u = userEvent.setup({ applyAccept: false });
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    await u.type(screen.getByLabelText(/Correo electrónico/), "ana@correo.cl");
    await u.click(boton("Siguiente"));
    const entrada = screen.getByTestId("archivo-documento");
    await u.upload(entrada, carnet("virus.exe", "application/x-msdownload"));
    expect(await screen.findByText("Use una foto JPG o PNG, o un PDF.")).toBeInTheDocument();
    await u.upload(entrada, carnet("grande.jpg", "image/jpeg", 6 * 1024 * 1024));
    expect(await screen.findByText("El archivo es muy pesado (máximo 5 MB).")).toBeInTheDocument();
    await u.upload(entrada, carnet("carnet.jpg"));
    expect(await screen.findByText("carnet.jpg")).toBeInTheDocument();
    expect(screen.queryByText(/muy pesado/)).not.toBeInTheDocument();
  });

  it("consentimiento: es obligatorio y se muestra el texto en el idioma elegido", async () => {
    const u = user();
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    await u.type(screen.getByLabelText(/Correo electrónico/), "ana@correo.cl");
    await u.click(boton("Siguiente"));
    await u.type(screen.getByLabelText(/Número de documento/), "11.111.111-1");
    await u.upload(screen.getByTestId("archivo-documento"), carnet());
    await u.click(boton("Siguiente"));
    expect(screen.getByText(/19\.628/)).toBeInTheDocument();
    await u.click(boton("Siguiente"));
    expect(screen.getByText("Debe aceptar para continuar.")).toBeInTheDocument();
    await u.selectOptions(screen.getByLabelText("Idioma"), "en");
    expect(screen.getByText(/Chilean Laws/)).toBeInTheDocument();
  });

  it("Atrás conserva lo escrito", async () => {
    const u = user();
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    await u.type(screen.getByLabelText(/Correo electrónico/), "ana@correo.cl");
    await u.click(boton("Siguiente"));
    await u.click(boton("Atrás"));
    expect(screen.getByLabelText(/Correo electrónico/)).toHaveValue("ana@correo.cl");
  });

  it("avisa al intentar salir con datos escritos", async () => {
    const u = user();
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    const antes = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(antes);
    expect(antes.defaultPrevented).toBe(false); // nada escrito: no molesta
    await u.type(screen.getByLabelText(/Correo electrónico/), "a");
    const despues = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(despues);
    expect(despues.defaultPrevented).toBe(true);
  });
});

// ---------------------------------------------------------------------------
describe("Envío", () => {
  it("envía un multipart con los archivos como archivos y muestra la pantalla final", async () => {
    const u = user();
    s.rutas[POST] = falla(okReal);
    abrir();
    await hastaRevision(u);
    expect(screen.getByText("Se tomará en recepción")).toBeInTheDocument(); // sin firma en el portal
    await u.click(boton("Enviar check-in"));
    await screen.findByText("¡Listo, Ana!");
    const { cuerpo } = s.enviadas("POST", "/api/portal/T/checkin/")[0];
    expect(cuerpo).toMatchObject({
      nombres: "Ana María", apellidos: "Pérez Soto", nacionalidad: "Chilena", email: "ana@correo.cl", tipo_documento: "RUT",
      numero_documento: "11.111.111-1", consentimiento: "true", hora_llegada_estimada: "15:30",
    });
    expect(cuerpo.documento).toBeInstanceOf(File);
    expect(cuerpo.documento.name).toBe("carnet.jpg");
    expect(cuerpo).not.toHaveProperty("firma");
    expect(cuerpo).not.toHaveProperty("fec_vencimiento_doc"); // vacío: no se envía
    expect(screen.getByText(/recepción le pedirá su firma/)).toBeInTheDocument();
  });

  it("con firma en el portal: el paso de firma es obligatorio y la firma viaja como firma.png", async () => {
    const u = user();
    s.rutas[GET] = ok(resumenFirmaReal);
    s.rutas[POST] = ok({ ...okReal.cuerpo, pendiente_en_recepcion: [] }, 201);
    abrir();
    await u.click(await screen.findByRole("button", { name: "Comenzar" }));
    await u.type(screen.getByLabelText(/Correo electrónico/), "ana@correo.cl");
    await u.click(boton("Siguiente"));
    await u.type(screen.getByLabelText(/Número de documento/), "11.111.111-1");
    await u.upload(screen.getByTestId("archivo-documento"), carnet());
    await u.click(boton("Siguiente"));
    await u.click(screen.getByLabelText(/He leído y acepto/));
    await u.click(boton("Siguiente"));
    expect(screen.getByText("Paso 4 de 5")).toBeInTheDocument();
    await u.click(boton("Siguiente"));
    expect(screen.getByText("Dibuje su firma para continuar.")).toBeInTheDocument(); // sin firma no avanza
    dibujar(screen.getByRole("img", { name: "Su firma" }));
    await u.click(boton("Siguiente"));
    expect(screen.getByText("Firma registrada")).toBeInTheDocument();
    await u.click(boton("Enviar check-in"));
    await screen.findByText("¡Listo, Ana!");
    const { cuerpo } = s.enviadas("POST", "/api/portal/T/checkin/")[0];
    expect(cuerpo.firma).toBeInstanceOf(File);
    expect(cuerpo.firma.name).toBe("firma.png");
    expect(screen.getByText(/recepción verificará su documento/)).toBeInTheDocument(); // ya no falta la firma
  });

  it("errores del servidor: lleva a la persona al paso del campo con problema", async () => {
    const u = user();
    s.rutas[POST] = falla(errRut);
    abrir();
    await hastaRevision(u);
    await u.click(boton("Enviar check-in"));
    expect(await screen.findByText(/dígito verificador no coincide/)).toBeInTheDocument();
    expect(screen.getByText("Paso 2 de 4")).toBeInTheDocument(); // volvió al paso del documento
    expect(screen.getByLabelText(/Número de documento/)).toHaveValue("11.111.111-1"); // sin perder lo escrito

    s.rutas[POST] = falla(errArchivo);
    await u.type(screen.getByLabelText(/Número de documento/), "{Backspace}1"); // sigue válido
    await u.click(boton("Siguiente"));
    await u.click(boton("Siguiente"));
    await u.click(boton("Enviar check-in"));
    expect(await screen.findByText(/Formato no permitido/)).toBeInTheDocument();
    expect(screen.getByText("Paso 2 de 4")).toBeInTheDocument();
  });

  it("errores de consentimiento y de firma del servidor se muestran en su paso", async () => {
    const u = user();
    s.rutas[POST] = falla(errConsent);
    abrir();
    await hastaRevision(u);
    await u.click(boton("Enviar check-in"));
    expect(await screen.findByText(/Debe aceptar el consentimiento informado/)).toBeInTheDocument();
    expect(screen.getByText("Paso 3 de 4")).toBeInTheDocument();
  });

  it("firma exigida por el servidor aunque el formulario no la pidiera", async () => {
    const u = user();
    s.rutas[POST] = falla(errFirma);
    abrir();
    await hastaRevision(u);
    await u.click(boton("Enviar check-in"));
    // el formulario no tiene paso de firma: el error del servidor se muestra en la revisión, sin romper la pantalla
    expect(await screen.findByText(/Dibuje su firma para continuar/)).toBeInTheDocument();
    expect(screen.getByText("Revise y envíe")).toBeInTheDocument();
    expect(boton("Enviar check-in")).toBeEnabled();
  });

  it("409 (ya completado), 404 (enlace), 429 y sin conexión", async () => {
    const u = user();
    s.rutas[POST] = falla(conflictoReal);
    const a = abrir();
    await hastaRevision(u);
    await u.click(boton("Enviar check-in"));
    expect(await screen.findByText("Ya completó su check-in en línea")).toBeInTheDocument();
    a.unmount();

    s.rutas[POST] = falla(noEncontrado);
    const b = abrir();
    await hastaRevision(u);
    await u.click(boton("Enviar check-in"));
    expect(await screen.findByText("Este enlace no es válido o ya venció")).toBeInTheDocument();
    b.unmount();

    s.rutas[POST] = { estado: 429, datos: { detail: "Throttled" } };
    const c = abrir();
    await hastaRevision(u);
    await u.click(boton("Enviar check-in"));
    expect(await screen.findByText(/Demasiados intentos/)).toBeInTheDocument();
    s.rutas[POST] = new Error("sin red");
    await u.click(boton("Enviar check-in"));
    expect(await screen.findByText(/No hay conexión con el servidor/)).toBeInTheDocument();
    c.unmount();
  });

  it("no se puede enviar dos veces mientras se procesa", async () => {
    const u = user();
    abrir();
    await hastaRevision(u);
    let terminar;
    const envios = vi.fn(() => new Promise((r) => {
      terminar = () => r({ ok: true, status: 201, headers: { get: () => "application/json" }, json: async () => okReal.cuerpo });
    }));
    vi.stubGlobal("fetch", envios);
    await u.click(boton("Enviar check-in"));
    expect(boton("Enviando…")).toBeDisabled();
    await u.click(boton("Enviando…")); // un clic extra sobre el botón deshabilitado no dispara otro envío
    terminar();
    await screen.findByText("¡Listo, Ana!");
    expect(envios).toHaveBeenCalledTimes(1);
  });
});

// ---------------------------------------------------------------------------
describe("Piezas", () => {
  it("validaciones: RUT, documentos y vencimiento", () => {
    expect(rutValido("11.111.111-1")).toBe(true);
    expect(rutValido("12.345.678-5")).toBe(true);
    expect(rutValido("11.111.111-2")).toBe(false);
    expect(rutValido("abc")).toBe(false);
    expect(documentoValido("PASAPORTE", "ab-1234")).toBe(true);
    expect(documentoValido("PASAPORTE", "12")).toBe(false);
    expect(documentoValido("DNI", "x".repeat(21))).toBe(false);
    expect(vencido("2020-01-01", new Date(2026, 5, 1))).toBe(true);
    expect(vencido("2026-06-01", new Date(2026, 5, 1))).toBe(false); // vence hoy: todavía vale
    expect(vencido("", new Date())).toBe(false);
  });

  it("reducirImagen: achica fotos grandes, deja pasar PDF y no empeora archivos livianos", async () => {
    const grande = new File([new Uint8Array(4_000_000)], "foto.png", { type: "image/png" });
    vi.stubGlobal("createImageBitmap", async () => ({ width: 4000, height: 3000, close() {} }));
    const medidas = [];
    const ctx = { fillRect() {}, drawImage: (...a) => medidas.push(a.slice(3)) };
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx);
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((cb) => cb(new Blob([new Uint8Array(300_000)], { type: "image/jpeg" })));
    const r = await reducirImagen(grande);
    expect([r.type, r.name]).toEqual(["image/jpeg", "documento.jpg"]);
    expect(r.size).toBe(300_000);
    expect(medidas[0]).toEqual([1600, 1200]); // máx. 1600 px y proporción 4:3

    const pdf = new File(["x"], "d.pdf", { type: "application/pdf" });
    expect(await reducirImagen(pdf)).toBe(pdf);
    const liviano = new File([new Uint8Array(100)], "l.png", { type: "image/png" });
    expect(await reducirImagen(liviano)).toBe(liviano); // la versión reducida pesaba más
    vi.stubGlobal("createImageBitmap", async () => { throw new Error("formato no soportado"); });
    expect(await reducirImagen(grande)).toBe(grande); // si falla, se usa el original
  });

  it("firma: un toque suelto no cuenta, un trazo sí, y se puede borrar", () => {
    const cambios = [];
    render(<FirmaCanvas etiqueta="Firma" textoVacio="Dibuje aquí" textoBorrar="Borrar" onCambio={(b) => cambios.push(b)} />);
    const lienzo = screen.getByRole("img", { name: "Firma" });
    fireEvent.pointerDown(lienzo, { clientX: 5, clientY: 5, pointerId: 1 });
    fireEvent.pointerUp(lienzo, { pointerId: 1 });
    expect(cambios).toEqual([]); // un punto no es una firma
    expect(screen.getByText("Dibuje aquí")).toBeInTheDocument();
    dibujar(lienzo);
    expect(cambios).toHaveLength(1);
    expect(cambios[0]).toBeInstanceOf(Blob);
    expect(screen.queryByText("Dibuje aquí")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Borrar" }));
    expect(cambios.at(-1)).toBeNull();
    expect(screen.getByText("Dibuje aquí")).toBeInTheDocument();
  });
});
