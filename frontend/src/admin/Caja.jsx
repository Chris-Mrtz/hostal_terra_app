import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Alerta, Cargando, Entrada, Modal, Selector, useEnvio } from "./crud.jsx";
import { OPCIONES_MONEDA, dinero, fechaHora } from "../formatos.js";

// Turnos de caja (efectivo). Cada usuario abre su caja por moneda, cobra en efectivo y la cierra
// contando lo que hay: el sistema calcula el efectivo esperado y la diferencia.

export function FormularioAbrirCaja({ monedaInicial = "CLP", onCerrar, onAbierta }) {
  const [f, setF] = useState({ moneda: monedaInicial, fondo_inicial: "" }); // vacío = 0
  const { enviando, error, ejecutar } = useEnvio();
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }));
  const campo = (k) => error?.campos?.[k]?.join(" ");

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      const sesion = await api("/api/caja/abrir/", { metodo: "POST", cuerpo: { moneda: f.moneda, fondo_inicial: f.fondo_inicial === "" ? 0 : f.fondo_inicial } });
      onAbierta(sesion);
    });
  }

  return (
    <Modal titulo="Abrir caja" onCerrar={onCerrar} onEnviar={enviar} enviando={enviando} textoEnviar="Abrir caja">
      {error && <Alerta>{error.texto}</Alerta>}
      <Selector id="ca-moneda" etiqueta="Moneda de la caja" valor={f.moneda} onCambio={set("moneda")} opciones={OPCIONES_MONEDA} error={campo("moneda")} />
      <Entrada id="ca-fondo" etiqueta={`Fondo inicial (${f.moneda})`} tipo="number" min="0" step={f.moneda === "CLP" ? "1" : "0.01"}
               valor={f.fondo_inicial} onCambio={set("fondo_inicial")} error={campo("fondo_inicial")} placeholder="0" autoFocus
               ayuda="Efectivo con el que parte el turno (para dar vuelto)." />
    </Modal>
  );
}

export function FormularioCerrarCaja({ sesion, onCerrar, onCerrada }) {
  const esperado = Number(sesion.resumen.efectivo_esperado);
  const [contado, setContado] = useState("");
  const [obs, setObs] = useState("");
  const { enviando, error, ejecutar } = useEnvio();
  const campo = (k) => error?.campos?.[k]?.join(" ");
  const diferencia = contado === "" ? null : Number(contado) - esperado;

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      const r = await api(`/api/caja/${sesion.id}/cerrar/`, { metodo: "POST", cuerpo: { efectivo_contado: contado === "" ? "" : contado, observaciones: obs } });
      onCerrada(r);
    });
  }

  return (
    <Modal titulo={`Cerrar caja ${sesion.moneda}`} onCerrar={onCerrar} onEnviar={enviar} enviando={enviando} textoEnviar="Cerrar caja">
      {error && <Alerta>{error.texto}</Alerta>}
      <dl className="row mb-3">
        <dt className="col-7 fw-normal">Fondo inicial</dt><dd className="col-5 text-end mb-1">{dinero(sesion.resumen.fondo_inicial, sesion.moneda)}</dd>
        <dt className="col-7 fw-normal">Cobros en efectivo ({sesion.resumen.cantidad_cobros})</dt><dd className="col-5 text-end mb-1">{dinero(sesion.resumen.cobros_efectivo, sesion.moneda)}</dd>
        <dt className="col-7 fw-normal">Reembolsos en efectivo</dt><dd className="col-5 text-end mb-1">− {dinero(sesion.resumen.reembolsos_efectivo, sesion.moneda)}</dd>
        <dt className="col-7">Efectivo esperado</dt><dd className="col-5 text-end fw-semibold">{dinero(esperado, sesion.moneda)}</dd>
      </dl>
      <Entrada id="cc-contado" etiqueta={`Efectivo contado (${sesion.moneda})`} tipo="number" min="0" step={sesion.moneda === "CLP" ? "1" : "0.01"}
               valor={contado} onCambio={setContado} error={campo("efectivo_contado")} required autoFocus />
      {diferencia !== null && (
        <p className={`mb-3 ${diferencia === 0 ? "text-success" : "text-danger"}`} aria-live="polite">
          {diferencia === 0 ? "La caja cuadra." : diferencia > 0 ? `Sobran ${dinero(diferencia, sesion.moneda)}.` : `Faltan ${dinero(-diferencia, sesion.moneda)}.`}
        </p>
      )}
      <Entrada id="cc-obs" etiqueta="Observaciones (opcional)" valor={obs} onCambio={setObs} maxLength={500} error={campo("observaciones")} />
    </Modal>
  );
}

function EtiquetaDiferencia({ valor, moneda }) {
  const n = Number(valor);
  if (valor === null || valor === undefined) return "—";
  if (n === 0) return <span className="badge text-bg-success">Cuadra</span>;
  return <span className={`badge ${n > 0 ? "text-bg-info" : "text-bg-danger"}`}>{n > 0 ? "Sobra" : "Falta"} {dinero(Math.abs(n), moneda)}</span>;
}

// /api/caja/ devuelve {abiertas, recientes} (no una lista paginada), por eso no usa useListado.
function useCaja() {
  const [datos, setDatos] = useState({ abiertas: [], recientes: [] });
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const ctl = new AbortController();
    setCargando(true);
    api("/api/caja/", { signal: ctl.signal })
      .then((r) => { setDatos(r); setError(""); })
      .catch((e) => { if (e.name !== "AbortError") setError(e.message); })
      .finally(() => { if (!ctl.signal.aborted) setCargando(false); });
    return () => ctl.abort();
  }, [tick]);
  return { datos, cargando, error, recargar: () => setTick((n) => n + 1) };
}

export default function Caja({ esAdmin }) {
  const { datos, cargando, error, recargar } = useCaja();
  const [dialogo, setDialogo] = useState(null); // null | {tipo: "abrir"} | {tipo: "cerrar", sesion}
  const [mensaje, setMensaje] = useState(null);

  return (
    <section aria-labelledby="t-caja">
      <div className="d-flex flex-wrap gap-2 justify-content-between align-items-center mb-3">
        <h1 className="h4 mb-0" id="t-caja">Caja</h1>
        <button className="btn btn-primary" onClick={() => setDialogo({ tipo: "abrir" })}>+ Abrir caja</button>
      </div>
      {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      {error && <Alerta>No se pudo cargar la caja: {error}</Alerta>}
      {cargando && <Cargando />}

      <h2 className="h6">Mis cajas abiertas</h2>
      {!cargando && !datos.abiertas.length && <p className="text-secondary">No tiene ninguna caja abierta. Ábrala para cobrar en efectivo.</p>}
      <div className="row g-3 mb-4">
        {datos.abiertas.map((s) => (
          <div className="col-md-6 col-lg-4" key={s.id}>
            <div className="card h-100"><div className="card-body">
              <div className="d-flex justify-content-between"><strong>Caja {s.moneda}</strong><span className="badge text-bg-success">Abierta</span></div>
              <div className="small text-secondary mb-2">Desde {fechaHora(s.fecha_apertura)}</div>
              <div className="small">Fondo inicial: {dinero(s.resumen.fondo_inicial, s.moneda)}</div>
              <div className="small">Cobros en efectivo ({s.resumen.cantidad_cobros}): {dinero(s.resumen.cobros_efectivo, s.moneda)}</div>
              <div className="small">Reembolsos: − {dinero(s.resumen.reembolsos_efectivo, s.moneda)}</div>
              <div className="fs-5 fw-semibold mt-1">Esperado {dinero(s.resumen.efectivo_esperado, s.moneda)}</div>
              <button className="btn btn-outline-primary btn-sm mt-2" onClick={() => setDialogo({ tipo: "cerrar", sesion: s })}>Cerrar caja</button>
            </div></div>
          </div>
        ))}
      </div>

      <h2 className="h6">{esAdmin ? "Últimos cierres de caja" : "Mis últimos cierres"}</h2>
      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm align-middle mb-0">
          <thead className="table-light"><tr><th>Cierre</th>{esAdmin && <th>Usuario</th>}<th>Moneda</th><th className="text-end">Esperado</th><th className="text-end">Contado</th><th>Resultado</th></tr></thead>
          <tbody>
            {datos.recientes.map((s) => (
              <tr key={s.id}>
                <td className="text-nowrap">{fechaHora(s.fecha_cierre)}</td>
                {esAdmin && <td>{s.usuario_apertura}</td>}
                <td>{s.moneda}</td>
                <td className="text-end">{dinero(s.efectivo_esperado, s.moneda)}</td>
                <td className="text-end">{dinero(s.efectivo_contado, s.moneda)}</td>
                <td><EtiquetaDiferencia valor={s.diferencia} moneda={s.moneda} /></td>
              </tr>
            ))}
            {!cargando && !datos.recientes.length && <tr><td colSpan={esAdmin ? 6 : 5} className="text-center text-secondary py-3">Aún no hay cierres de caja.</td></tr>}
          </tbody>
        </table>
      </div>

      {dialogo?.tipo === "abrir" && (
        <FormularioAbrirCaja onCerrar={() => setDialogo(null)}
          onAbierta={(s) => { setDialogo(null); setMensaje({ tipo: "success", texto: `Caja ${s.moneda} abierta.` }); recargar(); }} />
      )}
      {dialogo?.tipo === "cerrar" && (
        <FormularioCerrarCaja sesion={dialogo.sesion} onCerrar={() => setDialogo(null)}
          onCerrada={(s) => { setDialogo(null); setMensaje({ tipo: "success", texto: `Caja ${s.moneda} cerrada.` }); recargar(); }} />
      )}
    </section>
  );
}
