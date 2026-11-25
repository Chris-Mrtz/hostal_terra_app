import React, { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { Alerta, Cargando } from "./crud.jsx";
import { FormularioAbrirCaja } from "./Caja.jsx";
import { DialogoAnular, DialogoCobroOnline, DialogoPago, DialogoReembolso } from "./DialogosCobro.jsx";
import { dinero, fechaHora } from "../formatos.js";
import { larga } from "../fechas.js";

const NOMBRE_METODO = { EFECTIVO: "Efectivo", TRANSFERENCIA: "Transferencia", TARJETA: "Tarjeta" };
const NOMBRE_PAGO = { PAGADO: "Pagado", PENDIENTE: "Pendiente", ANULADO: "Anulado", FALLIDO: "Fallido" };
const INSIGNIA_PAGO = { PAGADO: "text-bg-success", PENDIENTE: "text-bg-warning", ANULADO: "text-bg-secondary", FALLIDO: "text-bg-danger" };
const NOMBRE_REEMBOLSO = { COMPLETADO: "Completado", PENDIENTE: "Pendiente", FALLIDO: "Fallido" };
const INSIGNIA_REEMBOLSO = { COMPLETADO: "text-bg-success", PENDIENTE: "text-bg-warning", FALLIDO: "text-bg-danger" };
const NOMBRE_CONSUMO = { PENDIENTE: "Pendiente", CONFIRMADO: "Confirmado", DEVUELTO: "Devuelto", RECHAZADO: "Rechazado" };
const NOMBRE_OPERACION = { VENTA: "Venta", ARRIENDO: "Arriendo", SOLICITUD_HUESPED: "Solicitud del huésped" };
const NOMBRE_ESTADO_RESERVA = { PENDIENTE: "Pendiente", CONFIRMADA: "Confirmada", CHECKIN: "Check-in", CHECKOUT: "Check-out", CANCELADA: "Cancelada" };

// Descripción corta del medio de pago ("Crédito ····4242 · 3 cuotas", "Transferencia · Banco Estado · Op. 123").
export function detalleMedio(p) {
  if (p.metodo_pago === "TARJETA") {
    const tipo = p.tipo_tarjeta === "DEBITO" ? "Débito" : p.tipo_tarjeta === "CREDITO" ? "Crédito" : "Tarjeta";
    return [tipo, p.ultimos_4 && `····${p.ultimos_4}`, p.cuotas > 1 && `${p.cuotas} cuotas`, p.canal_cobro === "ONLINE" && "Webpay"].filter(Boolean).join(" · ");
  }
  if (p.metodo_pago === "TRANSFERENCIA") return ["Transferencia", p.banco, p.num_operacion && `Op. ${p.num_operacion}`].filter(Boolean).join(" · ");
  return p.moneda === "CLP" ? "Efectivo" : `Efectivo ${p.moneda}`;
}

function Tarjeta({ titulo, valor, detalle, borde }) {
  return (
    <div className="col-6 col-lg">
      <div className={`card h-100 ${borde || ""}`}><div className="card-body py-2">
        <div className="text-secondary small">{titulo}</div>
        <div className="fs-5 fw-semibold">{valor}</div>
        {detalle && <div className="small text-secondary">{detalle}</div>}
      </div></div>
    </div>
  );
}

function Resumen({ datos }) {
  const { reserva, saldo } = datos;
  const total = Number(saldo.saldo);
  const estado = total > 0 ? ["Saldo pendiente", "border-warning border-2"] : total < 0 ? ["Saldo a favor del huésped", "border-info border-2"] : ["Cuenta saldada", "border-success border-2"];
  return (
    <div className="row g-2 mb-3">
      <Tarjeta titulo="Alojamiento" valor={dinero(saldo.alojamiento)} detalle={`${reserva.noches} noche(s) × ${dinero(reserva.precio_noche)}`} />
      <Tarjeta titulo="Consumos" valor={dinero(saldo.consumos)} detalle="confirmados" />
      <Tarjeta titulo="Pagado" valor={dinero(saldo.pagado)} detalle={Number(saldo.reembolsado) > 0 ? `neto de ${dinero(saldo.reembolsado)} reembolsados` : undefined} />
      <Tarjeta titulo={estado[0]} valor={dinero(Math.abs(total))} borde={estado[1]} />
    </div>
  );
}

// Cuenta de una reserva: saldo, consumos, pagos y reembolsos, con las acciones de cobro.
// El servidor valida y autoriza cada acción (reembolsar es solo de la administradora); aquí se muestran sus mensajes.
export default function PanelCuenta({ reservaId, esAdmin, onCerrar, onCambio }) {
  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState(null);
  const [dialogo, setDialogo] = useState(null); // null | {tipo: "pago"|"online"|"anular"|"reembolso"|"caja", ...}
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const ctl = new AbortController();
    setCargando(true);
    api(`/api/reservas/${reservaId}/cuenta/`, { signal: ctl.signal })
      .then((r) => { setDatos(r); setError(""); })
      .catch((e) => { if (e.name !== "AbortError") setError(e.message); })
      .finally(() => { if (!ctl.signal.aborted) setCargando(false); });
    return () => ctl.abort();
  }, [reservaId, tick]);

  // Escape cierra el panel solo si no hay un diálogo encima (el diálogo atiende su propio Escape).
  useEffect(() => {
    const esc = (e) => e.key === "Escape" && !dialogo && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [dialogo, onCerrar]);

  const recargar = useCallback(() => setTick((n) => n + 1), []);
  const exito = (texto, cuenta) => {
    setDialogo(null);
    setMensaje({ tipo: "success", texto });
    if (cuenta) setDatos(cuenta); else recargar();
    onCambio?.();
  };

  async function reintentar(r) {
    setMensaje(null);
    try {
      await api(`/api/reembolsos/${r.id}/reintentar/`, { metodo: "POST" });
      exito("Reembolso completado.");
    } catch (e) {
      if (e.name !== "AbortError") setMensaje({ tipo: "danger", texto: e.message });
    }
  }

  const reserva = datos?.reserva;
  const saldo = datos ? Number(datos.saldo.saldo) : 0;

  return (
    <div className="modal d-block modal-fondo" tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="titulo-cuenta">
      <div className="modal-dialog modal-xl modal-dialog-scrollable">
        <div className="modal-content">
          <div className="modal-header">
            <div>
              <h2 className="modal-title fs-5" id="titulo-cuenta">Cuenta de la reserva {reserva?.codigo_reserva ?? ""}</h2>
              {reserva && (
                <div className="small text-secondary">
                  {reserva.huesped_nombre} · Hab. {reserva.habitacion_numero} · {larga(reserva.fecha_inicio)} → {larga(reserva.fecha_fin)} ·{" "}
                  <span className="badge text-bg-light border">{NOMBRE_ESTADO_RESERVA[reserva.estado_reserva]}</span>
                </div>
              )}
            </div>
            <button type="button" className="btn-close" aria-label="Cerrar" onClick={onCerrar} />
          </div>

          <div className="modal-body">
            {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
            {error && <Alerta>No se pudo cargar la cuenta: {error} <button className="btn btn-link btn-sm p-0 align-baseline" onClick={recargar}>Reintentar</button></Alerta>}
            {cargando && !datos && <Cargando texto="Cargando la cuenta…" />}

            {datos && (
              <>
                {!datos.puede_cobrar && <Alerta tipo="info">La reserva está cancelada: no admite nuevos cobros, pero sí reembolsos de lo ya pagado.</Alerta>}
                <Resumen datos={datos} />

                <div className="d-flex flex-wrap gap-2 align-items-center mb-3">
                  <button className="btn btn-primary" disabled={!datos.puede_cobrar} onClick={() => setDialogo({ tipo: "pago" })}>+ Registrar pago</button>
                  <button className="btn btn-outline-primary" disabled={!datos.puede_cobrar} onClick={() => setDialogo({ tipo: "online" })}>Cobrar con tarjeta (online)</button>
                  <span className="ms-auto small text-secondary" aria-label="Estado de su caja">
                    {Object.keys(datos.cajas).length
                      ? Object.keys(datos.cajas).map((m) => <span key={m} className="badge text-bg-success me-1">Caja {m} abierta</span>)
                      : <>Sin caja abierta · <button className="btn btn-link btn-sm p-0 align-baseline" onClick={() => setDialogo({ tipo: "caja", moneda: "CLP" })}>Abrir caja</button></>}
                  </span>
                </div>

                <h3 className="fs-6">Pagos</h3>
                <div className="table-responsive bg-white border rounded mb-3">
                  <table className="table table-sm align-middle mb-0">
                    <caption className="visually-hidden">Pagos de la reserva</caption>
                    <thead className="table-light"><tr><th>Fecha</th><th>Comprobante</th><th>Medio</th><th className="text-end">Monto</th><th>Estado</th><th className="text-end">Acciones</th></tr></thead>
                    <tbody>
                      {datos.pagos.map((p) => (
                        <tr key={p.id}>
                          <td className="text-nowrap">{fechaHora(p.fecha_pago)}</td>
                          <td className="text-nowrap">{p.num_comprobante}</td>
                          <td>{detalleMedio(p)}{p.usuario_registra && <div className="small text-secondary">por {p.usuario_registra}</div>}</td>
                          <td className="text-end text-nowrap">
                            {dinero(p.monto_total)}
                            {p.moneda !== "CLP" && <div className="small text-secondary">{dinero(p.monto_moneda_original, p.moneda)} a {p.tipo_cambio}</div>}
                            {Number(p.monto_reembolsado) > 0 && <div className="small text-danger">− {dinero(p.monto_reembolsado)} reembolsado</div>}
                          </td>
                          <td><span className={`badge ${INSIGNIA_PAGO[p.estado_pago]}`}>{NOMBRE_PAGO[p.estado_pago]}</span></td>
                          <td className="text-end text-nowrap">
                            <div className="btn-group btn-group-sm">
                              {p.url_comprobante && <a className="btn btn-outline-secondary" href={p.url_comprobante} target="_blank" rel="noopener noreferrer" aria-label={`Comprobante ${p.num_comprobante}`}>Comprobante</a>}
                              {p.puede_anular && <button className="btn btn-outline-warning" onClick={() => setDialogo({ tipo: "anular", pago: p })} aria-label={`Anular pago ${p.num_comprobante}`}>Anular</button>}
                              {esAdmin && p.puede_reembolsar && <button className="btn btn-outline-danger" onClick={() => setDialogo({ tipo: "reembolso", pago: p })} aria-label={`Reembolsar pago ${p.num_comprobante}`}>Reembolsar</button>}
                            </div>
                          </td>
                        </tr>
                      ))}
                      {!datos.pagos.length && <tr><td colSpan={6} className="text-center text-secondary py-3">Aún no hay pagos registrados.</td></tr>}
                    </tbody>
                  </table>
                </div>
                {!esAdmin && <p className="small text-secondary">Solo la administradora puede hacer reembolsos.</p>}

                {datos.reembolsos.length > 0 && (
                  <>
                    <h3 className="fs-6">Reembolsos</h3>
                    <div className="table-responsive bg-white border rounded mb-3">
                      <table className="table table-sm align-middle mb-0">
                        <caption className="visually-hidden">Reembolsos de la reserva</caption>
                        <thead className="table-light"><tr><th>Fecha</th><th>Pago</th><th className="text-end">Monto</th><th>Motivo</th><th>Estado</th>{esAdmin && <th className="text-end">Acciones</th>}</tr></thead>
                        <tbody>
                          {datos.reembolsos.map((r) => (
                            <tr key={r.id}>
                              <td className="text-nowrap">{fechaHora(r.fecha_solicitud)}</td>
                              <td className="text-nowrap">{r.num_comprobante}</td>
                              <td className="text-end text-nowrap">{dinero(r.monto)}</td>
                              <td>{r.motivo}{r.usuario && <div className="small text-secondary">por {r.usuario}</div>}</td>
                              <td><span className={`badge ${INSIGNIA_REEMBOLSO[r.estado]}`}>{NOMBRE_REEMBOLSO[r.estado]}</span></td>
                              {esAdmin && <td className="text-end">{r.estado === "PENDIENTE" && r.pago && <button className="btn btn-sm btn-outline-primary" onClick={() => reintentar(r)}>Reintentar</button>}</td>}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}

                <h3 className="fs-6">Consumos</h3>
                {datos.consumos.length ? (
                  <div className="table-responsive bg-white border rounded">
                    <table className="table table-sm align-middle mb-0">
                      <caption className="visually-hidden">Consumos de la reserva</caption>
                      <thead className="table-light"><tr><th>Fecha</th><th>Servicio</th><th>Operación</th><th className="text-end">Cant.</th><th className="text-end">Subtotal</th><th>Estado</th></tr></thead>
                      <tbody>
                        {datos.consumos.map((c) => (
                          <tr key={c.id}>
                            <td className="text-nowrap">{fechaHora(c.fecha_solicitud)}</td>
                            <td>{c.servicio_nombre}</td>
                            <td>{NOMBRE_OPERACION[c.tipo_operacion] || c.tipo_operacion}</td>
                            <td className="text-end">{c.cantidad}</td>
                            <td className="text-end">{dinero(c.subtotal)}</td>
                            <td>{NOMBRE_CONSUMO[c.estado] || c.estado}{!["CONFIRMADO", "DEVUELTO"].includes(c.estado) && <span className="small text-secondary"> (no suma)</span>}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : <p className="text-secondary small">Sin consumos registrados.</p>}
              </>
            )}
          </div>

          <div className="modal-footer">
            <button type="button" className="btn btn-outline-secondary" onClick={onCerrar}>Cerrar</button>
          </div>
        </div>
      </div>

      {dialogo?.tipo === "pago" && (
        <DialogoPago reservaId={reservaId} saldo={saldo} cajas={datos.cajas} esAdmin={esAdmin} onCerrar={() => setDialogo(null)}
          onGuardado={(cuenta, texto) => exito(texto, cuenta)} onAbrirCaja={(moneda) => setDialogo({ tipo: "caja", moneda, volverAPago: true })} />
      )}
      {dialogo?.tipo === "online" && (
        <DialogoCobroOnline reservaId={reservaId} saldo={saldo} pasarela={datos.pasarela}
          onCerrar={(huboCobro) => { setDialogo(null); if (huboCobro) recargar(); }} />
      )}
      {dialogo?.tipo === "anular" && <DialogoAnular pago={dialogo.pago} onCerrar={() => setDialogo(null)} onHecho={(t) => exito(t)} />}
      {dialogo?.tipo === "reembolso" && <DialogoReembolso pago={dialogo.pago} onCerrar={() => setDialogo(null)} onHecho={(t) => exito(t)} onActualizar={recargar} />}
      {dialogo?.tipo === "caja" && (
        <FormularioAbrirCaja monedaInicial={dialogo.moneda} onCerrar={() => setDialogo(dialogo.volverAPago ? { tipo: "pago" } : null)}
          onAbierta={(s) => { setDialogo(dialogo.volverAPago ? { tipo: "pago" } : null); setMensaje({ tipo: "success", texto: `Caja ${s.moneda} abierta.` }); recargar(); }} />
      )}
    </div>
  );
}
