import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { Link } from "react-router-dom";
import { Alerta, AvisoFlotante, Cargando, Casilla, Modal, useEnvio } from "./crud.jsx";
import Icono from "./Icono.jsx";
import iconoLlegadas from "bootstrap-icons/icons/box-arrow-in-right.svg?raw";
import iconoSalidas from "bootstrap-icons/icons/box-arrow-right.svg?raw";
import iconoAlojados from "bootstrap-icons/icons/house-check.svg?raw";
import iconoErrores from "bootstrap-icons/icons/exclamation-triangle.svg?raw";
import { larga } from "../fechas.js";
import { dinero, fechaHora } from "../formatos.js";

// Recepción (CU-03): Panel del día, check-in con firma y check-out.
// El servidor valida los requisitos (consentimiento, documento, escaneo, firma y fecha de llegada) y la
// máquina de estados; aquí solo se guía a la recepcionista y se muestran sus mensajes.

const REFRESCO_MS = 60000; // mismo criterio que el calendario (RNF-04)
const LIMPIEZA = { LIMPIA: ["Limpia", "text-bg-success"], SUCIA: ["Por limpiar", "text-bg-warning"], MANTENIMIENTO: ["Mantenimiento", "text-bg-danger"] };

// Lleva a una sección del propio panel y le entrega el foco.
function irA(id) {
  const el = document.getElementById(id);
  const sinMovimiento = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  el?.scrollIntoView({ behavior: sinMovimiento ? "auto" : "smooth", block: "start" });
  el?.focus({ preventScroll: true });
}

export default function PanelDia({ esAdmin, onVerCuenta, onCambio }) {
  const [datos, setDatos] = useState(null);
  const [habitaciones, setHabitaciones] = useState([]);
  const [sync, setSync] = useState({ errores: 0, ultimos: [] });
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const [actualizado, setActualizado] = useState("");
  const [checkin, setCheckin] = useState(null);   // reserva en check-in
  const [checkout, setCheckout] = useState(null); // reserva en check-out
  const [mensaje, setMensaje] = useState(null);

  useEffect(() => {
    const ctl = new AbortController();
    const o = { signal: ctl.signal };
    Promise.all([
      api("/api/panel-dia/", o),
      api("/api/habitaciones/", { ...o, params: { ordering: "numero" } }),
      api("/api/sincronizacion/", { ...o, params: { estado_sync: "ERROR" } }),
      api("/api/sincronizacion/", o),
    ]).then(([panel, habs, errores, ultimos]) => {
      setDatos(panel);
      setHabitaciones((habs.results || habs).filter((h) => h.estado_limpieza !== "LIMPIA"));
      setSync({ errores: errores.count ?? 0, ultimos: (ultimos.results || ultimos).slice(0, 5) });
      setError("");
      setActualizado(new Date().toLocaleTimeString("es-CL"));
    }).catch((e) => e.name !== "AbortError" && setError(e.message));
    const t = setTimeout(() => setTick((n) => n + 1), REFRESCO_MS);
    return () => { ctl.abort(); clearTimeout(t); };
  }, [tick]);

  const recargar = () => setTick((n) => n + 1);
  const listo = (texto, tipo = "success") => { setCheckin(null); setCheckout(null); setMensaje({ tipo, texto }); recargar(); onCambio?.(); };

  async function marcarLimpia(h) {
    try {
      await api(`/api/habitaciones/${h.id}/estado-limpieza/`, { metodo: "POST", cuerpo: { estado_limpieza: "LIMPIA" } });
      recargar();
    } catch (e) { setError(e.message); }
  }

  if (!datos && !error) return <Cargando />;

  return (
    <section aria-labelledby="t-panel">
      <div className="d-flex flex-wrap gap-2 justify-content-between align-items-center mb-3">
        <h1 className="h4 mb-0" id="t-panel">Panel del día {datos && <span className="text-secondary fs-6">· {larga(datos.fecha)}</span>}</h1>
        <div className="small text-secondary">
          Actualizado {actualizado} <button className="btn btn-outline-secondary ms-2" onClick={recargar}>Actualizar</button>
        </div>
      </div>

      <AvisoFlotante aviso={mensaje} onCerrar={() => setMensaje(null)} />
      {error && <Alerta onCerrar={() => setError("")}>No se pudo cargar el panel: {error}</Alerta>}

      {datos && (
        <>
          <div className="row g-2 mb-3" role="list" aria-label="Resumen del día">
            <Indicador titulo="Llegadas de hoy" valor={datos.totales.llegadas} icono={iconoLlegadas} onClick={() => irA("sec-llegadas")} />
            <Indicador titulo="Salidas pendientes" valor={datos.totales.salidas} icono={iconoSalidas} onClick={() => irA("sec-salidas")} />
            <Indicador titulo="Huéspedes alojados" valor={datos.alojados.length} icono={iconoAlojados} onClick={() => irA("sec-alojados")} />
            {/* Auditoría es solo de la administradora; recepción baja al resumen de sincronización. */}
            <Indicador titulo="Errores de sincronización" valor={sync.errores} icono={iconoErrores} alerta={sync.errores > 0}
              {...(esAdmin ? { a: "/app/auditoria?pestana=sincronizacion" } : { onClick: () => irA("sec-sync") })} />
          </div>

          <div className="row g-3">
            <div className="col-xxl-6">
              <TablaReservas id="sec-llegadas" titulo="Llegadas de hoy" vacio="No hay llegadas pendientes para hoy." filas={datos.llegadas}
                accion={(r) => <button className="btn btn-success" onClick={() => setCheckin(r)} aria-label={`Check-in de ${r.codigo_reserva}`}>Check-in</button>}
                onVerCuenta={onVerCuenta} />
            </div>
            <div className="col-xxl-6">
              <TablaReservas id="sec-salidas" titulo="Salidas (hoy o atrasadas)" vacio="No hay salidas pendientes." filas={datos.salidas}
                accion={(r) => <button className="btn btn-primary" onClick={() => setCheckout(r)} aria-label={`Check-out de ${r.codigo_reserva}`}>Check-out</button>}
                onVerCuenta={onVerCuenta} />
            </div>
            <div className="col-xxl-6">
              <TablaReservas id="sec-alojados" titulo="Huéspedes alojados" vacio="No hay huéspedes alojados." filas={datos.alojados}
                accion={(r) => <button className="btn btn-outline-primary" onClick={() => setCheckout(r)} aria-label={`Check-out de ${r.codigo_reserva}`}>Check-out</button>}
                onVerCuenta={onVerCuenta} />
            </div>
            <div className="col-xxl-6">
              <Tarjeta titulo="Habitaciones por preparar">
                {habitaciones.length ? (
                  <ul className="list-group list-group-flush">
                    {habitaciones.map((h) => (
                      <li key={h.id} className="list-group-item acciones justify-content-between align-items-center">
                        <span>Hab. {h.numero} <span className={`badge ms-1 ${LIMPIEZA[h.estado_limpieza]?.[1]}`}>{LIMPIEZA[h.estado_limpieza]?.[0]}</span></span>
                        {h.estado_limpieza === "SUCIA" && <button className="btn btn-outline-success" onClick={() => marcarLimpia(h)}>Marcar limpia</button>}
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-secondary small mb-0">Todas las habitaciones están limpias.</p>}
              </Tarjeta>
              <Tarjeta id="sec-sync" titulo="Sincronización con Booking.com">
                {sync.ultimos.length ? (
                  <ul className="list-group list-group-flush small">
                    {sync.ultimos.map((l) => (
                      <li key={l.id} className="list-group-item">
                        <span className={`badge me-1 ${l.estado_sync === "EXITO" ? "text-bg-success" : "text-bg-danger"}`}>{l.estado_sync === "EXITO" ? "Éxito" : "Error"}</span>
                        <span className="text-secondary">{fechaHora(l.fecha_hora)} · {l.direccion === "ENTRADA" ? "Entrada" : "Salida"} · HTTP {l.codigo_http}</span>
                        <div className="text-truncate" title={l.mensaje_detalle}>{l.reserva_codigo && <strong>{l.reserva_codigo}: </strong>}{l.mensaje_detalle}</div>
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-secondary small mb-0">Aún no hay registros de sincronización.</p>}
              </Tarjeta>
            </div>
          </div>
        </>
      )}

      {checkin && <DialogoCheckin reserva={checkin} onCerrar={() => setCheckin(null)} onListo={listo} />}
      {checkout && <DialogoCheckout reserva={checkout} onCerrar={() => setCheckout(null)} onListo={listo} onVerCuenta={onVerCuenta} />}
    </section>
  );
}

function Indicador({ titulo, valor, icono, alerta, a, onClick }) {
  const clase = `indicador border rounded p-2 bg-white h-100 w-100 text-start ${alerta ? "border-danger" : ""}`;
  const contenido = (
    <>
      <span className="d-flex gap-2 align-items-center small text-secondary"><Icono svg={icono} />{titulo}</span>
      <span className={`d-block fs-4 fw-semibold ${alerta ? "text-danger" : ""}`}>{valor}</span>
    </>
  );
  return (
    <div className="col-6 col-md-3" role="listitem">
      {a ? <Link to={a} className={`d-block text-decoration-none text-body ${clase}`}>{contenido}</Link>
         : <button type="button" className={clase} onClick={onClick}>{contenido}</button>}
    </div>
  );
}

function Tarjeta({ id, titulo, children }) {
  return (
    <div id={id} tabIndex={id ? -1 : undefined} className="border rounded bg-white mb-3">
      <h2 className="fs-6 px-3 py-2 mb-0 border-bottom bg-body-tertiary">{titulo}</h2>
      <div className="p-2">{children}</div>
    </div>
  );
}

function TablaReservas({ id, titulo, filas, vacio, accion, onVerCuenta }) {
  return (
    <Tarjeta id={id} titulo={`${titulo} (${filas.length})`}>
      {filas.length ? (
        <div className="table-responsive">
          <table className="table table-sm align-middle mb-0">
            <thead><tr><th>Hab.</th><th>Huésped</th><th>Estadía</th><th className="text-end">Acciones</th></tr></thead>
            <tbody>
              {filas.map((r) => (
                <tr key={r.id}>
                  <td>{r.habitacion_numero}</td>
                  <td>{r.huesped_nombre}<div className="small text-secondary">{r.codigo_reserva} · {r.cantidad_huespedes} pers.</div></td>
                  <td className="text-nowrap small">{larga(r.fecha_inicio)} → {larga(r.fecha_fin)}</td>
                  <td>
                    <div className="acciones justify-content-end">
                      {onVerCuenta && <button className="btn btn-outline-secondary" onClick={() => onVerCuenta(r.id)} aria-label={`Cuenta de ${r.codigo_reserva}`}>Cuenta</button>}
                      {accion(r)}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="text-secondary small mb-0">{vacio}</p>}
    </Tarjeta>
  );
}

// Check-in: verifica los requisitos, permite cargar el escaneo del documento y captura la firma.
export function DialogoCheckin({ reserva, onCerrar, onListo }) {
  const [detalle, setDetalle] = useState(null);
  const [errorCarga, setErrorCarga] = useState("");
  const [escaneo, setEscaneo] = useState(null);
  const [firma, setFirma] = useState(null); // Blob PNG o null
  const [tick, setTick] = useState(0);
  const { enviando, error, ejecutar } = useEnvio();

  useEffect(() => {
    api(`/api/reservas/${reserva.id}/`).then(setDetalle).catch((e) => setErrorCarga(e.message));
  }, [reserva.id, tick]);

  // La firma se captura aquí mismo: no es un requisito previo.
  const faltan = (detalle?.requisitos_checkin || []).filter((f) => f !== "firma");
  const faltaEscaneo = faltan.some((f) => f.includes("escaneo"));
  const faltaDatos = faltan.filter((f) => !f.includes("escaneo"));

  async function subirEscaneo() {
    await ejecutar(async () => {
      const fd = new FormData();
      fd.append("huesped", detalle.huesped);
      fd.append("reserva", detalle.id);
      fd.append("tipo", "DOCUMENTO_IDENTIDAD");
      fd.append("archivo", escaneo);
      await api("/api/documentos/", { metodo: "POST", cuerpo: fd });
      setEscaneo(null);
      setTick((n) => n + 1);
    });
  }

  // Solo guía a quien atiende: el servidor vuelve a validar todo al registrar.
  const motivo = errorCarga ? "No se pudieron cargar los requisitos."
    : !detalle ? "Cargando requisitos…"
    : faltan.length ? `Falta: ${faltan.join(", ")}.`
    : !firma ? "Falta la firma del huésped." : "";

  async function enviar(e) {
    e.preventDefault();
    if (motivo) return;
    await ejecutar(async () => {
      const fd = new FormData();
      fd.append("firma", firma, "firma.png");
      const r = await api(`/api/reservas/${reserva.id}/checkin/`, { metodo: "POST", cuerpo: fd });
      onListo(`Check-in registrado: ${r.huesped_nombre}, habitación ${r.habitacion_numero}.`);
    });
  }

  return (
    <Modal titulo={`Check-in · ${reserva.codigo_reserva}`} onCerrar={onCerrar} onEnviar={enviar} enviando={enviando}
           textoEnviar="Registrar check-in" grande pantallaCompleta motivoDeshabilitado={motivo}>
      {errorCarga && <Alerta>{errorCarga}</Alerta>}
      {!detalle && !errorCarga && <Cargando />}
      {detalle && (
        <>
          <p className="mb-2">
            <strong>{detalle.huesped_nombre}</strong> · Hab. {detalle.habitacion_numero} · {larga(detalle.fecha_inicio)} → {larga(detalle.fecha_fin)} ({detalle.noches} noche/s)
          </p>
          {Number(detalle.saldo?.saldo) > 0 && <p className="small text-secondary">Saldo pendiente: {dinero(detalle.saldo.saldo)} (se puede cobrar desde la cuenta).</p>}

          <h3 className="fs-6 mt-3">1. Requisitos</h3>
          {faltan.length === 0 ? (
            <Alerta tipo="success">Consentimiento, documento y escaneo: completos.</Alerta>
          ) : (
            <>
              {faltaDatos.length > 0 && (
                <Alerta tipo="warning">
                  Falta: {faltaDatos.join(", ")}. Complételo en <strong>Huéspedes → Editar</strong> y vuelva a abrir el check-in.
                </Alerta>
              )}
              {faltaEscaneo && (
                <div className="border rounded p-2 mb-3">
                  <label className="form-label" htmlFor="ck-escaneo">Escaneo o foto del documento de identidad (JPG, PNG o PDF)</label>
                  <div className="d-flex gap-2">
                    <input id="ck-escaneo" type="file" className="form-control" accept="image/jpeg,image/png,application/pdf"
                           onChange={(e) => setEscaneo(e.target.files?.[0] || null)} />
                    <button type="button" className="btn btn-outline-primary text-nowrap" disabled={!escaneo || enviando} onClick={subirEscaneo}>Cargar</button>
                  </div>
                </div>
              )}
            </>
          )}

          <h3 className="fs-6 mt-3">2. Firma del huésped</h3>
          <p className="small text-secondary mb-1">El huésped firma con el dedo o el lápiz en la tablet (o con el mouse).</p>
          <PadFirma onCambio={setFirma} />

          {error && <div className="mt-3"><Alerta>{error.texto}</Alerta></div>}
        </>
      )}
    </Modal>
  );
}

// Lienzo de firma con Pointer Events (dedo, lápiz o mouse). Entrega un PNG al terminar cada trazo.
function PadFirma({ onCambio }) {
  const lienzo = useRef(null);
  const dibujando = useRef(false);
  const hayTrazo = useRef(false); // un toque sin trazo no es una firma
  const [vacio, setVacio] = useState(true);

  useEffect(() => {
    const c = lienzo.current;
    const escala = window.devicePixelRatio || 1;
    c.width = c.clientWidth * escala;
    c.height = c.clientHeight * escala;
    const ctx = c.getContext("2d");
    ctx.scale(escala, escala);
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.lineWidth = 2.2;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#1a1a1a";
  }, []);

  const punto = (e) => {
    const r = lienzo.current.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  };
  const inicio = (e) => {
    e.preventDefault();
    lienzo.current.setPointerCapture(e.pointerId);
    dibujando.current = true;
    const ctx = lienzo.current.getContext("2d");
    ctx.beginPath();
    ctx.moveTo(...punto(e));
  };
  const mover = (e) => {
    if (!dibujando.current) return;
    const ctx = lienzo.current.getContext("2d");
    ctx.lineTo(...punto(e));
    ctx.stroke();
    hayTrazo.current = true;
    setVacio(false);
  };
  const fin = () => {
    if (!dibujando.current) return;
    dibujando.current = false;
    if (!hayTrazo.current) return;
    lienzo.current.toBlob((b) => onCambio(b), "image/png");
  };
  const limpiar = () => {
    const c = lienzo.current;
    const ctx = c.getContext("2d");
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.restore();
    hayTrazo.current = false;
    setVacio(true);
    onCambio(null);
  };

  return (
    <div>
      <canvas ref={lienzo} className="pad-firma" aria-label="Área de firma del huésped" role="img"
              onPointerDown={inicio} onPointerMove={mover} onPointerUp={fin} onPointerLeave={fin} onPointerCancel={fin} />
      <div className="d-flex justify-content-between align-items-center mt-1">
        <span className="small text-secondary">{vacio ? "Sin firma." : "Firma capturada."}</span>
        <button type="button" className="btn btn-outline-secondary" onClick={limpiar} disabled={vacio}>Borrar firma</button>
      </div>
    </div>
  );
}

// Check-out: muestra el saldo antes de cerrar la estadía (no se bloquea: puede haber pagos posteriores).
export function DialogoCheckout({ reserva, onCerrar, onListo, onVerCuenta }) {
  const [detalle, setDetalle] = useState(null);
  const [errorCarga, setErrorCarga] = useState("");
  const { enviando, error, ejecutar } = useEnvio();

  useEffect(() => {
    api(`/api/reservas/${reserva.id}/`).then(setDetalle).catch((e) => setErrorCarga(e.message));
  }, [reserva.id]);

  const saldo = Number(detalle?.saldo?.saldo || 0);
  const [porLimpiar, setPorLimpiar] = useState(true);

  // El servidor ya deja la habitación «por limpiar» al registrar la salida (nunca pisa un mantenimiento).
  // Si se desmarca la casilla, vuelve a «Limpia» solo si lo estaba antes.
  async function enviar(e) {
    e.preventDefault();
    if (!detalle) return;
    await ejecutar(async () => {
      const habitacion = `/api/habitaciones/${detalle.habitacion}/`;
      const antes = porLimpiar ? null : (await api(habitacion)).estado_limpieza;
      const r = await api(`/api/reservas/${reserva.id}/checkout/`, { metodo: "POST" });
      const hecho = `Check-out registrado: ${r.huesped_nombre}, habitación ${r.habitacion_numero}.`;
      if (antes === "SUCIA") return onListo(`${hecho} La habitación sigue «por limpiar», como antes de la salida.`);
      if (antes !== "LIMPIA") return onListo(hecho);
      try {
        await api(`${habitacion}estado-limpieza/`, { metodo: "POST", cuerpo: { estado_limpieza: "LIMPIA" } });
        onListo(`${hecho} La habitación se mantiene como limpia.`);
      } catch (err) { // la salida ya quedó registrada: no se reintenta
        onListo(`${hecho} La habitación quedó «por limpiar» porque no se pudo cambiar: ${err.message}`, "warning");
      }
    });
  }

  return (
    <Modal titulo={`Check-out · ${reserva.codigo_reserva}`} onCerrar={onCerrar} onEnviar={enviar} enviando={enviando}
           textoEnviar="Registrar check-out" motivoDeshabilitado={detalle ? "" : "Cargando la cuenta…"}>
      {errorCarga && <Alerta>{errorCarga}</Alerta>}
      {!detalle && !errorCarga && <Cargando />}
      {detalle && (
        <>
          <p><strong>{detalle.huesped_nombre}</strong> · Hab. {detalle.habitacion_numero} · salida {larga(detalle.fecha_fin)}</p>
          <table className="table table-sm mb-3">
            <tbody>
              <tr><td>Alojamiento</td><td className="text-end">{dinero(detalle.saldo.alojamiento)}</td></tr>
              <tr><td>Consumos</td><td className="text-end">{dinero(detalle.saldo.consumos)}</td></tr>
              <tr><td>Pagado</td><td className="text-end">− {dinero(detalle.saldo.pagado)}</td></tr>
              <tr className="fw-semibold"><td>Saldo</td><td className="text-end">{dinero(detalle.saldo.saldo)}</td></tr>
            </tbody>
          </table>
          {saldo > 0 ? (
            <Alerta tipo="warning">
              Queda un saldo de {dinero(saldo)}. Cóbrelo antes de la salida
              {onVerCuenta && <> desde la <button type="button" className="btn btn-link p-0 align-baseline" onClick={() => { onCerrar(); onVerCuenta(reserva.id); }}>cuenta de la reserva</button></>}.
            </Alerta>
          ) : <Alerta tipo="success">La cuenta está saldada.</Alerta>}
          <Casilla id="co-limpiar" etiqueta="Marcar habitación por limpiar" marcado={porLimpiar} onCambio={setPorLimpiar} />
          <p className="small text-secondary mb-0">Al registrar la salida, los datos del huésped se conservan 1 año desde hoy (Ley N° 21.719).</p>
          {error && <div className="mt-3"><Alerta>{error.texto}</Alerta></div>}
        </>
      )}
    </Modal>
  );
}
