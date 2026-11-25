import React, { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { Alerta, Cargando } from "../admin/crud.jsx";
import { fechaHora } from "../formatos.js";
import { larga } from "../fechas.js";

const NOMBRE_MOTIVO = { AUTOMATICO: "Automático", MANUAL: "Manual" };

// Check-in en línea de una reserva (recepción): estado, enlace para copiar o enviar por correo y bitácora de envíos.
// El servidor valida y decide si se puede enviar (reserva activa, correo del huésped, sin check-in ya completado).
export default function EnlaceCheckin({ reservaId, codigo, onCerrar, onCambio }) {
  const [estado, setEstado] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState(null);
  const [enlace, setEnlace] = useState(null);
  const [ocupado, setOcupado] = useState("");
  const campo = useRef(null);

  const cargar = useCallback((signal) => {
    setCargando(true);
    return api(`/api/reservas/${reservaId}/checkin-digital/`, { signal })
      .then((r) => { setEstado(r); setError(""); })
      .catch((e) => { if (e.name !== "AbortError") setError(e.message); })
      .finally(() => { if (!signal?.aborted) setCargando(false); });
  }, [reservaId]);
  useEffect(() => {
    const ctl = new AbortController();
    cargar(ctl.signal);
    return () => ctl.abort();
  }, [cargar]);

  useEffect(() => {
    const esc = (e) => e.key === "Escape" && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onCerrar]);

  async function accion(nombre, fn, ok) {
    setOcupado(nombre);
    setMensaje(null);
    try {
      await fn();
      if (ok) setMensaje({ tipo: "success", texto: ok });
    } catch (e) {
      if (e.name !== "AbortError") setMensaje({ tipo: "danger", texto: e.message });
    } finally {
      setOcupado("");
    }
  }
  const generar = () => accion("enlace", async () => {
    const r = await api(`/api/reservas/${reservaId}/enlace-portal/`, { metodo: "POST" });
    setEnlace(r);
  });
  const copiar = () => accion("copiar", async () => {
    try {
      await navigator.clipboard.writeText(enlace.url);
    } catch { // sin permiso del portapapeles: se deja el texto seleccionado para copiarlo a mano
      campo.current?.select();
      throw new Error("No se pudo copiar automáticamente; el enlace quedó seleccionado: use Ctrl+C.");
    }
  }, "Enlace copiado.");
  const enviar = () => accion("enviar", async () => {
    const r = await api(`/api/reservas/${reservaId}/checkin-digital/enviar/`, { metodo: "POST" });
    setEstado(r);
    onCambio?.();
  }, "Correo enviado.");

  return (
    <div className="modal d-block modal-fondo" tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="titulo-checkin-digital">
      <div className="modal-dialog modal-lg modal-dialog-scrollable">
        <div className="modal-content">
          <div className="modal-header">
            <h2 className="modal-title fs-5" id="titulo-checkin-digital">Check-in en línea · {codigo}</h2>
            <button type="button" className="btn-close" aria-label="Cerrar" onClick={onCerrar} />
          </div>
          <div className="modal-body">
            {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
            {error && <Alerta>No se pudo cargar el estado: {error}</Alerta>}
            {cargando && !estado && <Cargando />}

            {estado && (
              <>
                {estado.completado ? (
                  <Alerta tipo="success">
                    <strong>El huésped completó el check-in en línea</strong> el {fechaHora(estado.completado_en)}.
                    {estado.hora_llegada_estimada && <> Llegada estimada: <strong>{estado.hora_llegada_estimada.slice(0, 5)}</strong>.</>}
                    {estado.firma_incluida ? " Firmó en el formulario." : estado.pide_firma ? "" : " La firma se toma en recepción."}
                  </Alerta>
                ) : (
                  <Alerta tipo="warning">El huésped aún no completa el check-in en línea.</Alerta>
                )}

                {estado.requisitos_pendientes.length > 0 && (
                  <p className="small">Falta para el check-in: <strong>{estado.requisitos_pendientes.join(", ")}</strong>.</p>
                )}

                {!estado.completado && (
                  <div className="border rounded p-3 mb-3">
                    <h3 className="fs-6">Enlace para el huésped</h3>
                    {estado.puede_enviar ? (
                      <>
                        <p className="small text-secondary mb-2">
                          El enlace se envía solo por correo {estado.dias_anticipacion} día(s) antes de la llegada de las reservas confirmadas. Aquí puede enviarlo ahora o copiarlo (por ejemplo, para WhatsApp).
                        </p>
                        <div className="d-flex flex-wrap gap-2">
                          <button className="btn btn-primary" onClick={enviar} disabled={!!ocupado}>
                            {ocupado === "enviar" ? "Enviando…" : `Enviar por correo a ${estado.destinatario}`}
                          </button>
                          {!enlace && <button className="btn btn-outline-secondary" onClick={generar} disabled={!!ocupado}>Generar enlace para copiar</button>}
                        </div>
                        {enlace && (
                          <div className="input-group mt-3">
                            <input ref={campo} className="form-control" readOnly value={enlace.url} aria-label="Enlace de check-in" onFocus={(e) => e.target.select()} />
                            <button className="btn btn-outline-primary" onClick={copiar} disabled={!!ocupado}>Copiar</button>
                          </div>
                        )}
                        {enlace && <div className="form-text">Válido hasta el {larga(enlace.valido_hasta)}. Es personal: no se comparte con terceros.</div>}
                      </>
                    ) : (
                      <p className="mb-0 text-secondary">{estado.razon_no_enviable}</p>
                    )}
                  </div>
                )}

                <h3 className="fs-6">Envíos del enlace</h3>
                <div className="table-responsive bg-white border rounded">
                  <table className="table table-sm align-middle mb-0">
                    <caption className="visually-hidden">Envíos del enlace de check-in</caption>
                    <thead className="table-light"><tr><th>Fecha</th><th>Tipo</th><th>Destinatario</th><th>Resultado</th></tr></thead>
                    <tbody>
                      {estado.envios.map((e, i) => (
                        <tr key={i}>
                          <td className="text-nowrap">{fechaHora(e.fecha_hora)}</td>
                          <td>{NOMBRE_MOTIVO[e.motivo] || e.motivo}{e.usuario && <div className="small text-secondary">por {e.usuario}</div>}</td>
                          <td>{e.destinatario}</td>
                          <td>{e.estado === "ENVIADO" ? <span className="badge text-bg-success">Enviado</span> : <><span className="badge text-bg-danger">Error</span><div className="small text-secondary">{e.detalle_error}</div></>}</td>
                        </tr>
                      ))}
                      {!estado.envios.length && <tr><td colSpan={4} className="text-center text-secondary py-3">Aún no se ha enviado el enlace.</td></tr>}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
          <div className="modal-footer"><button type="button" className="btn btn-outline-secondary" onClick={onCerrar}>Cerrar</button></div>
        </div>
      </div>
    </div>
  );
}
