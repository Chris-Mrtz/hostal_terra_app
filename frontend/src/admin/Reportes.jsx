import React, { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { clp, iso, larga, noches, sumarDias } from "../fechas.js";

const hoy = new Date();
const GRAN = { dia: "por día", semana: "por semana", mes: "por mes" };
const COLOR_CANAL = { BOOKING: "#5b7f9e", DIRECTA: "#1f4e45", WEB: "#c8763a" };

// Periodos predefinidos: terminan hoy (inclusive). Los meses se restan desde hoy y se empieza al día siguiente.
const PERIODOS = [
  { id: "7d", etiqueta: "Últimos 7 días", rango: () => [sumarDias(iso(hoy), -6), iso(hoy)] },
  { id: "30d", etiqueta: "Últimos 30 días", rango: () => [sumarDias(iso(hoy), -29), iso(hoy)] },
  { id: "3m", etiqueta: "Últimos 3 meses", rango: () => rangoMeses(3) },
  { id: "6m", etiqueta: "Últimos 6 meses", rango: () => rangoMeses(6) },
  { id: "12m", etiqueta: "Últimos 12 meses", rango: () => rangoMeses(12) },
  { id: "personalizado", etiqueta: "Personalizado" },
];
function rangoMeses(n) {
  const d = new Date(hoy.getFullYear(), hoy.getMonth() - n, hoy.getDate());
  if (d.getDate() !== hoy.getDate()) d.setDate(0); // 31 → mes más corto: último día de ese mes
  return [sumarDias(iso(d), 1), iso(hoy)];
}
const rangoAnterior = ([d, h]) => {
  const dias = noches(d, h) + 1;
  const fin = sumarDias(d, -1);
  return [sumarDias(fin, -(dias - 1)), fin];
};

const fmt = {
  ingresos_alojamiento: clp, ingresos_servicios: clp, ticket_promedio: clp, reservas_total: (v) => v,
  ocupacion: (v) => `${v} %`, tasa_cancelacion: (v) => `${v} %`, estadia_promedio: (v) => v,
};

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

// Gráfico de barras apilado por canal en SVG propio (sin librerías): cada barra lleva su total escrito.
function escalaY(max) {
  if (max <= 5) return { tope: 5, paso: 1 };
  const paso = [2, 5, 10, 20, 50, 100, 200, 500].find((p) => max / p <= 5) || 1000;
  return { tope: Math.ceil(max / paso) * paso, paso };
}

function GraficoEvolucion({ ev, canales }) {
  const W = 800, H = 280, ml = 36, mr = 8, mt = 18, mb = 34;
  const tramos = ev.tramos;
  const { tope, paso } = escalaY(Math.max(0, ...tramos.map((t) => t.total)));
  const ancho = (W - ml - mr) / tramos.length;
  const barra = Math.min(48, ancho * 0.7);
  const y = (v) => mt + (H - mt - mb) * (1 - v / tope);
  const cadaN = Math.ceil(tramos.length / 16); // etiquetas del eje X sin amontonarse
  const ticks = []; for (let v = 0; v <= tope; v += paso) ticks.push(v);
  const total = tramos.reduce((a, t) => a + t.total, 0);
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Evolución de reservas ${GRAN[ev.granularidad]}: ${total} reservas en ${tramos.length} tramos`} style={{ width: "100%", height: "auto" }}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={ml} x2={W - mr} y1={y(v)} y2={y(v)} stroke="#dee2e6" strokeWidth="1" />
            <text x={ml - 6} y={y(v) + 4} textAnchor="end" fontSize="11" fill="#6c757d">{v}</text>
          </g>
        ))}
        {tramos.map((t, i) => {
          const x = ml + ancho * i + (ancho - barra) / 2;
          let acum = 0;
          return (
            <g key={t.desde}>
              <title>{`${larga(t.desde)} → ${larga(t.hasta)}: ${t.total} reserva(s)`}</title>
              {canales.map((c) => {
                const n = t.por_canal[c.canal] || 0;
                if (!n) return null;
                const y1 = y(acum + n), alto = y(acum) - y1; acum += n;
                return <rect key={c.canal} x={x} y={y1} width={barra} height={alto} fill={COLOR_CANAL[c.canal]} />;
              })}
              {t.total > 0 && <text x={x + barra / 2} y={y(t.total) - 4} textAnchor="middle" fontSize="11" fontWeight="600" fill="#212529">{t.total}</text>}
              {i % cadaN === 0 && <text x={x + barra / 2} y={H - mb + 16} textAnchor="middle" fontSize="11" fill="#6c757d">{t.etiqueta}</text>}
            </g>
          );
        })}
      </svg>
      <div className="d-flex flex-wrap gap-3 small mt-1">
        {canales.map((c) => <span key={c.canal}><span className="d-inline-block me-1 align-middle" style={{ width: 12, height: 12, background: COLOR_CANAL[c.canal] }} />{c.etiqueta}</span>)}
      </div>
    </>
  );
}

// Ingresos ($, barras) y cantidad de pagos (línea) por tramo, con dos ejes, como un gráfico combinado.
const abrev = (v) => (v >= 1e6 ? `$ ${+(v / 1e6).toFixed(1)} M` : v >= 1e3 ? `$ ${+(v / 1e3).toFixed(0)} mil` : `$ ${v}`);

function GraficoIngresos({ ev }) {
  const W = 800, H = 280, ml = 62, mr = 34, mt = 18, mb = 34;
  const tramos = ev.tramos;
  const ym = escalaY(Math.max(0, ...tramos.map((t) => t.ingresos)) / 1000); // en miles de pesos para elegir la escala
  const topeI = ym.tope * 1000, pasoI = ym.paso * 1000;
  const yc = escalaY(Math.max(0, ...tramos.map((t) => t.cantidad_pagos)));
  const ancho = (W - ml - mr) / tramos.length;
  const barra = Math.min(48, ancho * 0.7);
  const yI = (v) => mt + (H - mt - mb) * (1 - v / topeI);
  const yC = (v) => mt + (H - mt - mb) * (1 - v / yc.tope);
  const cx = (i) => ml + ancho * i + ancho / 2;
  const cadaN = Math.ceil(tramos.length / 16);
  const ticks = []; for (let v = 0; v <= topeI; v += pasoI) ticks.push(v);
  const ticksC = []; for (let v = 0; v <= yc.tope; v += yc.paso) ticksC.push(v);
  const linea = tramos.map((t, i) => `${i ? "L" : "M"}${cx(i)},${yC(t.cantidad_pagos)}`).join(" ");
  const total = tramos.reduce((a, t) => a + t.ingresos, 0);
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Ingresos ${GRAN[ev.granularidad]}: ${clp(total)} en ${tramos.length} tramos`} style={{ width: "100%", height: "auto" }}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={ml} x2={W - mr} y1={yI(v)} y2={yI(v)} stroke="#e9ecef" strokeWidth="1" />
            <text x={ml - 6} y={yI(v) + 4} textAnchor="end" fontSize="11" fill="#6c757d">{abrev(v)}</text>
          </g>
        ))}
        {ticksC.map((v) => <text key={v} x={W - mr + 6} y={yC(v) + 4} fontSize="11" fill="#6c757d">{v}</text>)}
        {tramos.map((t, i) => (
          <g key={t.desde}>
            <title>{`${larga(t.desde)} → ${larga(t.hasta)}: ${clp(t.ingresos)} · ${t.cantidad_pagos} pago(s)`}</title>
            {t.ingresos > 0 && <rect x={cx(i) - barra / 2} y={yI(t.ingresos)} width={barra} height={yI(0) - yI(t.ingresos)} rx="5" fill="#1b4a80" />}
            {i % cadaN === 0 && <text x={cx(i)} y={H - mb + 16} textAnchor="middle" fontSize="11" fill="#6c757d">{t.etiqueta}</text>}
          </g>
        ))}
        <path d={linea} fill="none" stroke="#ff7a50" strokeWidth="2.5" strokeLinejoin="round" />
        {tramos.map((t, i) => <circle key={t.desde} cx={cx(i)} cy={yC(t.cantidad_pagos)} r="4" fill="#ff7a50" />)}
      </svg>
      <div className="d-flex flex-wrap gap-3 small mt-1">
        <span><span className="d-inline-block me-1 align-middle rounded-circle" style={{ width: 10, height: 10, background: "#ff7a50" }} />Cantidad de pagos</span>
        <span><span className="d-inline-block me-1 align-middle rounded-circle" style={{ width: 10, height: 10, background: "#1b4a80" }} />Ingresos $ (netos de reembolsos)</span>
      </div>
    </>
  );
}

function TablaEvolucion({ ev, canales }) {
  return (
    <div className="table-responsive">
      <table className="table table-sm mb-0 align-middle">
        <thead><tr><th>Tramo</th>{canales.map((c) => <th key={c.canal} className="text-end">{c.etiqueta}</th>)}<th className="text-end">Total</th><th className="text-end">Noches ocupadas</th><th className="text-end">Ocupación</th><th className="text-end">Ingresos</th><th className="text-end">Pagos</th></tr></thead>
        <tbody>
          {ev.tramos.map((t) => (
            <tr key={t.desde}>
              <td>{ev.granularidad === "dia" ? larga(t.desde) : `${larga(t.desde)} → ${larga(t.hasta)}`}</td>
              {canales.map((c) => <td key={c.canal} className="text-end">{t.por_canal[c.canal] || 0}</td>)}
              <td className="text-end fw-semibold">{t.total}</td><td className="text-end">{t.noches_ocupadas}</td><td className="text-end">{t.ocupacion_pct} %</td><td className="text-end">{clp(t.ingresos)}</td><td className="text-end">{t.cantidad_pagos}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Tarjeta({ titulo, valor, detalle }) {
  return (
    <div className="col-6 col-lg-4">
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
  const maxNacionalidades = Math.max(0, ...r.nacionalidades_visitantes.map((n) => n.cantidad));
  const totalVisitas = r.nacionalidades_visitantes.reduce((total, n) => total + n.cantidad, 0);
  return (
    <>
      <div className="row g-3 mb-3">
        <Tarjeta titulo="Ingresos por alojamiento" valor={clp(r.ingresos_alojamiento)} detalle={`${r.cantidad_pagos} pago(s)`} />
        <Tarjeta titulo="Ticket promedio" valor={clp(r.ticket_promedio)} />
        <Tarjeta titulo="Ingresos por servicios" valor={clp(r.ingresos_servicios)} />
        <Tarjeta titulo="Reservas" valor={r.reservas_total} detalle="llegadas del periodo, sin canceladas" />
        <Tarjeta titulo="Cancelaciones" valor={`${r.tasa_cancelacion} %`} detalle={`${r.reservas_canceladas} cancelada(s)`} />
        <Tarjeta titulo="Estadía promedio" valor={`${r.estadia_promedio} noches`} />
      </div>
      <div className="card mb-3">
        <div className="card-header fw-semibold">Evolución de reservas ({GRAN[r.evolucion.granularidad]})</div>
        <div className="card-body"><GraficoEvolucion ev={r.evolucion} canales={r.reservas_por_canal} /></div>
      </div>
      <div className="card mb-3">
        <div className="card-header fw-semibold">Evolución de ingresos ({GRAN[r.evolucion.granularidad]})</div>
        <div className="card-body"><GraficoIngresos ev={r.evolucion} /></div>
        <details>
          <summary className="px-3 py-2 small border-top">Ver detalle por tramo</summary>
          <TablaEvolucion ev={r.evolucion} canales={r.reservas_por_canal} />
        </details>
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
      <div className="card mt-3">
        <div className="card-header fw-semibold">Nacionalidades de visitantes</div>
        <div className="card-body">
          <p className="small text-secondary">Hués. principal por reserva con check-in realizado durante el período (según fecha real de ingreso). Total: {totalVisitas} visita(s).</p>
          {r.nacionalidades_visitantes.length
            ? r.nacionalidades_visitantes.map((n) => (
              <Barra key={n.nacionalidad} etiqueta={n.nacionalidad} valor={n.cantidad} max={maxNacionalidades}
                     texto={`${n.cantidad} visita(s) · ${n.porcentaje} %`} />
            ))
            : <p className="text-secondary small mb-0">No hay check-ins realizados en el período.</p>}
        </div>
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

// Reportes por periodo con gráfico de evolución y comparación (RF-14). Solo ADMIN; el servidor también lo bloquea.
export default function Reportes() {
  const [periodo, setPeriodo] = useState("30d");
  const [p, setP] = useState({ desde: sumarDias(iso(hoy), -29), hasta: iso(hoy) }); // solo para «Personalizado»
  const [comparar, setComparar] = useState("no"); // no | anterior | personalizado
  const [c, setC] = useState({ desde: sumarDias(iso(hoy), -59), hasta: sumarDias(iso(hoy), -30) });
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);

  const rango = useCallback(() => {
    const def = PERIODOS.find((x) => x.id === periodo);
    return def.rango ? def.rango() : [p.desde, p.hasta];
  }, [periodo, p]);

  const params = useCallback(() => {
    const r = rango();
    const q = { desde: r[0], hasta: r[1] };
    if (comparar !== "no") {
      const [cd, ch] = comparar === "anterior" ? rangoAnterior(r) : [c.desde, c.hasta];
      q.comparar_desde = cd; q.comparar_hasta = ch;
    }
    return q;
  }, [rango, c, comparar]);

  const generar = useCallback(async (e) => {
    e?.preventDefault();
    setCargando(true); setError("");
    try { setDatos(await api("/api/reportes/", { params: params() })); }
    catch (err) { setError(err.message); setDatos(null); }
    finally { setCargando(false); }
  }, [params]);

  // Los periodos predefinidos y la comparación se aplican al elegirlos; «Personalizado» espera al botón.
  useEffect(() => { if (periodo !== "personalizado" && (comparar !== "personalizado")) generar(); }, [periodo, comparar]); // eslint-disable-line

  const descarga = (formato) => `/api/reportes/exportar/?${new URLSearchParams({ ...params(), formato })}`;
  const campo = (obj, set, k, etiqueta, id) => (
    <div className="col-6 col-md-3">
      <label className="form-label small mb-1" htmlFor={id}>{etiqueta}</label>
      <input id={id} type="date" required className="form-control form-control-sm" value={obj[k]} onChange={(e) => set({ ...obj, [k]: e.target.value })} />
    </div>
  );
  const [rd, rh] = rango();

  return (
    <>
      <h1 className="h4 mb-3">Reportes</h1>
      <form className="card mb-3" onSubmit={generar}>
        <div className="card-body">
          <div className="row g-2 align-items-end">
            <div className="col-12 col-md-3">
              <label className="form-label small mb-1" htmlFor="rp-periodo">Período</label>
              <select id="rp-periodo" className="form-select form-select-sm" value={periodo} onChange={(e) => setPeriodo(e.target.value)}>
                {PERIODOS.map((x) => <option key={x.id} value={x.id}>{x.etiqueta}</option>)}
              </select>
            </div>
            {periodo === "personalizado" && <>{campo(p, setP, "desde", "Desde", "rp-desde")}{campo(p, setP, "hasta", "Hasta", "rp-hasta")}</>}
            {periodo !== "personalizado" && <div className="col-12 col-md-4 small text-secondary">{larga(rd)} → {larga(rh)}</div>}
            <div className="col-12 col-md-3">
              <label className="form-label small mb-1" htmlFor="rp-comp">Comparar con</label>
              <select id="rp-comp" className="form-select form-select-sm" value={comparar} onChange={(e) => setComparar(e.target.value)}>
                <option value="no">Sin comparación</option>
                <option value="anterior">Período anterior equivalente</option>
                <option value="personalizado">Otro rango…</option>
              </select>
            </div>
            {comparar === "personalizado" && <>{campo(c, setC, "desde", "Comparar desde", "rc-desde")}{campo(c, setC, "hasta", "Comparar hasta", "rc-hasta")}</>}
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
