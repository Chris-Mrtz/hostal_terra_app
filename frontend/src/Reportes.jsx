import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { clp, iso, larga } from "./fechas.js";

const hoy = new Date();
const primeroMes = iso(new Date(hoy.getFullYear(), hoy.getMonth(), 1));
const mesAnterior = [iso(new Date(hoy.getFullYear(), hoy.getMonth() - 1, 1)), iso(new Date(hoy.getFullYear(), hoy.getMonth(), 0))];

const fmt = { ingresos_alojamiento: clp, ingresos_servicios: clp, ticket_promedio: clp, reservas_total: (v) => v, ocupacion: (v) => `${v} %` };

// Barra horizontal con Bootstrap: el valor siempre va escrito, no depende del color.
function Barra({ etiqueta, valor, max, texto }) {
  const pct = max ? Math.round((valor * 100) / max) : 0;
  return (
    <div className="mb-2">
      <div className="d-flex justify-content-between small"><span>{etiqueta}</span><strong>{texto}</strong></div>
      <div className="progress" role="progressbar" aria-label={etiqueta} aria-valuenow={pct} aria-valuemin="0" aria-valuemax="100" style={{ height: 10 }}>
        <div className="progress-bar" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function Tarjeta({ titulo, valor, detalle }) {
  return (
    <div className="col-6 col-lg-3">
      <div className="card h-100"><div className="card-body">
        <div className="text-secondary small">{titulo}</div>
        <div className="fs-4 fw-semibold">{valor}</div>
        {detalle && <div className="small text-secondary">{detalle}</div>}
      </div></div>
    </div>
  );
}

function Resumen({ r }) {
  const maxMes = Math.max(0, ...r.ingresos_por_mes.map((m) => m.total));
  const maxCat = Math.max(0, ...r.servicios_por_categoria.map((c) => c.total));
  return (
    <>
      <div className="row g-3 mb-3">
        <Tarjeta titulo="Ingresos por alojamiento" valor={clp(r.ingresos_alojamiento)} detalle={`${r.cantidad_pagos} pago(s)`} />
        <Tarjeta titulo="Ticket promedio" valor={clp(r.ticket_promedio)} />
        <Tarjeta titulo="Ingresos por servicios" valor={clp(r.ingresos_servicios)} />
        <Tarjeta titulo="Reservas" valor={r.reservas_total} detalle="llegadas del periodo, sin canceladas" />
      </div>
      <div className="row g-3">
        <div className="col-md-6"><div className="card h-100"><div className="card-header fw-semibold">Ocupación</div><div className="card-body">
          <div className="display-6">{r.ocupacion.porcentaje} %</div>
          <div className="small text-secondary mb-2">{r.ocupacion.noches_ocupadas} de {r.ocupacion.noches_disponibles} noches (6 habitaciones × {r.periodo.dias} días)</div>
          <Barra etiqueta="Noches ocupadas" valor={r.ocupacion.noches_ocupadas} max={r.ocupacion.noches_disponibles} texto={`${r.ocupacion.porcentaje} %`} />
        </div></div></div>
        <div className="col-md-6"><div className="card h-100"><div className="card-header fw-semibold">Reservas por canal</div><div className="card-body">
          {r.reservas_por_canal.map((c) => <Barra key={c.canal} etiqueta={c.etiqueta} valor={c.cantidad} max={r.reservas_total} texto={`${c.cantidad} (${c.porcentaje} %)`} />)}
        </div></div></div>
        <div className="col-md-6"><div className="card h-100"><div className="card-header fw-semibold">Ingresos por mes</div><div className="card-body">
          {r.ingresos_por_mes.length ? r.ingresos_por_mes.map((m) => <Barra key={m.mes} etiqueta={m.mes} valor={m.total} max={maxMes} texto={clp(m.total)} />) : <p className="text-secondary small mb-0">Sin pagos en el periodo.</p>}
        </div></div></div>
        <div className="col-md-6"><div className="card h-100"><div className="card-header fw-semibold">Servicios por categoría</div><div className="card-body">
          {r.servicios_por_categoria.map((c) => <Barra key={c.categoria} etiqueta={c.etiqueta} valor={c.total} max={maxCat} texto={clp(c.total)} />)}
        </div></div></div>
      </div>
    </>
  );
}

function Comparacion({ variaciones, actual, comparado }) {
  return (
    <div className="card mb-3">
      <div className="card-header fw-semibold">Comparación: {larga(actual.periodo.desde)} → {larga(actual.periodo.hasta)} frente a {larga(comparado.periodo.desde)} → {larga(comparado.periodo.hasta)}</div>
      <div className="table-responsive">
        <table className="table table-sm mb-0 align-middle">
          <thead><tr><th>Indicador</th><th className="text-end">Actual</th><th className="text-end">Comparado</th><th className="text-end">Diferencia</th><th className="text-end">Variación</th></tr></thead>
          <tbody>
            {variaciones.map((v) => {
              const f = fmt[v.clave];
              const signo = v.diferencia > 0 ? "▲ +" : v.diferencia < 0 ? "▼ " : "= ";
              return (
                <tr key={v.clave}>
                  <td>{v.etiqueta}</td><td className="text-end">{f(v.actual)}</td><td className="text-end">{f(v.comparado)}</td>
                  <td className="text-end">{signo}{f(v.diferencia)}</td>
                  <td className="text-end">{v.porcentaje === null ? "sin base" : `${v.porcentaje > 0 ? "+" : ""}${v.porcentaje} %`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// Reportes por periodo con comparación por rango elegido a mano (RF-14). Solo ADMIN; el servidor también lo bloquea.
export default function Reportes() {
  const [p, setP] = useState({ desde: primeroMes, hasta: iso(hoy) });
  const [comparar, setComparar] = useState(false);
  const [c, setC] = useState({ desde: mesAnterior[0], hasta: mesAnterior[1] });
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);

  const params = useCallback(() => {
    const q = { desde: p.desde, hasta: p.hasta };
    if (comparar) { q.comparar_desde = c.desde; q.comparar_hasta = c.hasta; }
    return q;
  }, [p, c, comparar]);

  const generar = useCallback(async (e) => {
    e?.preventDefault();
    setCargando(true); setError("");
    try { setDatos(await api("/api/reportes/", { params: params() })); }
    catch (err) { setError(err.message); setDatos(null); }
    finally { setCargando(false); }
  }, [params]);

  useEffect(() => { generar(); /* primera carga */ }, []); // eslint-disable-line

  const descarga = (formato) => `/api/reportes/exportar/?${new URLSearchParams({ ...params(), formato })}`;
  const campo = (obj, set, k, etiqueta, id) => (
    <div className="col-6 col-md-3">
      <label className="form-label small mb-1" htmlFor={id}>{etiqueta}</label>
      <input id={id} type="date" required className="form-control form-control-sm" value={obj[k]} onChange={(e) => set({ ...obj, [k]: e.target.value })} />
    </div>
  );

  return (
    <>
      <form className="card mb-3" onSubmit={generar}>
        <div className="card-body">
          <div className="row g-2 align-items-end">
            {campo(p, setP, "desde", "Desde", "rp-desde")}
            {campo(p, setP, "hasta", "Hasta", "rp-hasta")}
            <div className="col-12 col-md-6 d-flex flex-wrap gap-2 align-items-end">
              <div className="form-check me-2">
                <input id="rp-comp" type="checkbox" className="form-check-input" checked={comparar} onChange={(e) => setComparar(e.target.checked)} />
                <label className="form-check-label" htmlFor="rp-comp">Comparar con otro periodo</label>
              </div>
            </div>
            {comparar && <>{campo(c, setC, "desde", "Comparar desde", "rc-desde")}{campo(c, setC, "hasta", "Comparar hasta", "rc-hasta")}</>}
          </div>
          <div className="d-flex flex-wrap gap-2 mt-3">
            <button className="btn btn-primary btn-sm" disabled={cargando}>{cargando ? "Generando…" : "Generar reporte"}</button>
            <a className="btn btn-outline-secondary btn-sm" href={descarga("pdf")}>Exportar PDF</a>
            <a className="btn btn-outline-secondary btn-sm" href={descarga("csv")}>Exportar planilla (CSV)</a>
          </div>
        </div>
      </form>
      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {datos && (
        <>
          {datos.comparado && <Comparacion variaciones={datos.variaciones} actual={datos.actual} comparado={datos.comparado} />}
          <Resumen r={datos.actual} />
        </>
      )}
    </>
  );
}
