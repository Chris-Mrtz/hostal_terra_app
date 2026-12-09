import React, { useEffect, useState } from "react";
import { api, ErrorApi } from "../api.js";
import { clp, larga } from "../fechas.js";
import ConsentimientoModal from "../ConsentimientoModal.jsx";
import { usePaises } from "../publico/usoPublico.js";

const VACIO = { nombres: "", apellidos: "", nacionalidad: "", email: "", telefono: "" };

// Confirmación de reserva (RF-01): huésped existente o nuevo con datos mínimos, resumen y creación.
// Un overbooking o una capacidad excedida se muestra en el formulario sin perder lo ingresado.
export default function FormularioReserva({ habitacion, desde, hasta, noches, huespedes, onCerrar, onCreada, onConflicto }) {
  const [busqueda, setBusqueda] = useState("");
  const [resultados, setResultados] = useState([]);
  const [huesped, setHuesped] = useState(null);
  const [nuevo, setNuevo] = useState(false);
  const [datos, setDatos] = useState(VACIO);
  const [cantidad, setCantidad] = useState(huespedes);
  const [confirmar, setConfirmar] = useState(true);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState(null); // {texto, campos, conflicto}
  const [mostrarConsentimiento, setMostrarConsentimiento] = useState(false);
  const { paises, error: errorPaises } = usePaises();

  useEffect(() => {
    if (busqueda.trim().length < 2) return setResultados([]);
    const ctl = new AbortController();
    const t = setTimeout(() => {
      api("/api/huespedes/", { params: { search: busqueda.trim() }, signal: ctl.signal })
        .then((r) => setResultados((r.results || r).filter((h) => !h.anonimizado).slice(0, 6)))
        .catch(() => {});
    }, 250);
    return () => { clearTimeout(t); ctl.abort(); };
  }, [busqueda]);

  useEffect(() => {
    const esc = (e) => e.key === "Escape" && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onCerrar]);

  const campo = (k) => error?.campos?.[k]?.join(" ");
  const total = habitacion.precio_noche * noches;

  async function enviar(e) {
    e.preventDefault();
    setError(null);
    setEnviando(true);
    try {
      let id = huesped?.id;
      if (nuevo) {
        const h = await api("/api/huespedes/", { metodo: "POST", cuerpo: { ...datos, telefono: datos.telefono || undefined } });
        id = h.id;
      }
      if (!id) throw new ErrorApi(400, { huesped: "Elija un huésped o registre uno nuevo." });
      const reserva = await api("/api/reservas/", {
        metodo: "POST",
        cuerpo: { huesped: id, habitacion: habitacion.id, fecha_inicio: desde, fecha_fin: hasta, cantidad_huespedes: Number(cantidad), canal_origen: "DIRECTA" },
      });
      let final = reserva;
      if (confirmar) final = await api(`/api/reservas/${reserva.id}/confirmar/`, { metodo: "POST" });
      onCreada(final);
    } catch (err) {
      if (err.name === "AbortError") return;
      const e2 = err instanceof ErrorApi ? err : new ErrorApi(0, { detail: "Error inesperado." });
      setError({ texto: e2.message, campos: e2.campos, conflicto: e2.esConflicto });
      if (e2.esConflicto) onConflicto(); // refresca calendario y disponibilidad; el formulario se conserva
    } finally {
      setEnviando(false);
    }
  }

  return (
    <>
      <div className="modal d-block modal-fondo" tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="titulo-reserva">
        <div className="modal-dialog modal-lg">
          <form className="modal-content" onSubmit={enviar} noValidate>
          <div className="modal-header">
            <h2 className="modal-title fs-5" id="titulo-reserva">Confirmar reserva</h2>
            <button type="button" className="btn-close" aria-label="Cerrar" onClick={onCerrar} />
          </div>
          <div className="modal-body">
            {error?.conflicto && (
              <div className="alert alert-warning" role="alert">
                <strong>No se pudo reservar.</strong> {error.texto}
                <div className="small mt-1">La disponibilidad se actualizó. Cierre este formulario para elegir otra habitación o fechas.</div>
              </div>
            )}
            {error && !error.conflicto && <div className="alert alert-danger" role="alert">{error.texto}</div>}

            <div className="row g-3 mb-3">
              <div className="col-md-6">
                <div className="border rounded p-3 bg-body-tertiary h-100">
                  <div className="fw-semibold">Habitación {habitacion.numero} · {habitacion.tipo_habitacion === "DOBLE" ? "Doble" : "Matrimonial"} con baño privado</div>
                  <div className="small">Llegada {larga(desde)} · Salida {larga(hasta)}</div>
                  <div className="small">{noches} noche(s) × {clp(habitacion.precio_noche)}</div>
                  <div className="fs-5 fw-semibold mt-1">Total {clp(total)}</div>
                </div>
              </div>
              <div className="col-md-6">
                <label className="form-label" htmlFor="r-cantidad">Cantidad de huéspedes</label>
                <input id="r-cantidad" type="number" min="1" max={habitacion.capacidad_plazas}
                       className={`form-control ${campo("cantidad_huespedes") ? "is-invalid" : ""}`}
                       value={cantidad} onChange={(e) => setCantidad(e.target.value)} />
                <div className="invalid-feedback">{campo("cantidad_huespedes")}</div>
                <div className="form-text">Capacidad de la habitación: {habitacion.capacidad_plazas}.</div>
                <div className="form-check mt-3">
                  <input id="r-confirmar" type="checkbox" className="form-check-input" checked={confirmar} onChange={(e) => setConfirmar(e.target.checked)} />
                  <label htmlFor="r-confirmar" className="form-check-label">Confirmar la reserva al crearla</label>
                </div>
              </div>
            </div>

            <div className="alert alert-info py-2 mb-3">
              El consentimiento del huésped se registra antes del check-in.{" "}
              <button type="button" className="btn btn-link p-0 align-baseline" onClick={() => setMostrarConsentimiento(true)}>
                Leer consentimiento informado
              </button>
            </div>

            <h3 className="fs-6">Huésped</h3>
            {!nuevo && (
              <>
                {huesped ? (
                  <div className="alert alert-success py-2 d-flex justify-content-between align-items-center">
                    <span>{huesped.nombres} {huesped.apellidos} · {huesped.email}</span>
                    <button type="button" className="btn btn-sm btn-outline-secondary" onClick={() => setHuesped(null)}>Cambiar</button>
                  </div>
                ) : (
                  <>
                    <input className={`form-control ${campo("huesped") ? "is-invalid" : ""}`} placeholder="Buscar por nombre, apellido o email…"
                           aria-label="Buscar huésped" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
                    <div className="invalid-feedback">{campo("huesped")}</div>
                    <div className="list-group mt-2">
                      {resultados.map((h) => (
                        <button type="button" key={h.id} className="list-group-item list-group-item-action" onClick={() => setHuesped(h)}>
                          {h.nombres} {h.apellidos} <span className="text-secondary small">· {h.email}</span>
                        </button>
                      ))}
                    </div>
                  </>
                )}
                <button type="button" className="btn btn-link px-0" onClick={() => setNuevo(true)}>+ Registrar huésped nuevo</button>
              </>
            )}
            {nuevo && (
              <div className="row g-2">
                {[["nombres", "Nombres"], ["apellidos", "Apellidos"], ["email", "Email"], ["telefono", "Teléfono (opcional)"]].map(([k, et]) => (
                  <div className="col-md-6" key={k}>
                    <label className="form-label small mb-1" htmlFor={`h-${k}`}>{et}</label>
                    <input id={`h-${k}`} className={`form-control form-control-sm ${campo(k) ? "is-invalid" : ""}`} value={datos[k]}
                           type={k === "email" ? "email" : "text"} onChange={(e) => setDatos({ ...datos, [k]: e.target.value })} />
                    <div className="invalid-feedback">{campo(k)}</div>
                  </div>
                ))}
                <div className="col-md-6">
                  <label className="form-label small mb-1" htmlFor="h-nacionalidad">Nacionalidad</label>
                  <select id="h-nacionalidad" className={`form-select form-select-sm ${campo("nacionalidad") ? "is-invalid" : ""}`}
                          value={datos.nacionalidad} required disabled={errorPaises || !paises.length}
                          onChange={(e) => setDatos({ ...datos, nacionalidad: e.target.value })}>
                    <option value="">Elija un país</option>
                    {paises.map((pais) => <option key={pais} value={pais}>{pais}</option>)}
                  </select>
                  <div className="invalid-feedback">{campo("nacionalidad")}</div>
                  {errorPaises && <div className="form-text text-danger">No se pudo cargar la lista de países. Recargue la página e intente nuevamente.</div>}
                </div>
                <div className="col-12 form-text">El documento y el consentimiento se registran después, antes del check-in.</div>
                <div className="col-12"><button type="button" className="btn btn-link px-0" onClick={() => setNuevo(false)}>Buscar huésped existente</button></div>
              </div>
            )}
          </div>
          <div className="modal-footer">
            <button type="button" className="btn btn-outline-secondary" onClick={onCerrar}>Cancelar</button>
            <button type="submit" className="btn btn-primary" disabled={enviando}>{enviando ? "Guardando…" : "Confirmar reserva"}</button>
          </div>
          </form>
        </div>
      </div>
      {mostrarConsentimiento && <ConsentimientoModal modo="panel" onCerrar={() => setMostrarConsentimiento(false)} />}
    </>
  );
}
