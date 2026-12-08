import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Dialogo } from "./crud.jsx";
import { aFecha, corta, diaSemana, hoyISO, larga, noches, sumarDias } from "../fechas.js";

export const DIAS_VENTANA = 14;
const ETIQUETA = { BOOKING: "B", DIRECTA: "D", WEB: "W" };
const CANAL = { BOOKING: "Booking.com", DIRECTA: "Directa", WEB: "Web" };
const ESTADO = { PENDIENTE: "Pendiente", CONFIRMADA: "Confirmada", CHECKIN: "Alojado (check-in)" };

// Calendario único por habitación (RF-02): filas = habitaciones, columnas = noches.
// Una reserva [fecha_inicio, fecha_fin) ocupa las noches; el día de salida queda libre.
export default function Calendario({ inicio, datos, seleccion, onElegirDia, onMover, onVerCuenta, cargando }) {
  const [abierta, setAbierta] = useState(null); // reserva cuyo detalle se muestra
  const hoy = hoyISO();
  const dias = Array.from({ length: DIAS_VENTANA }, (_, i) => sumarDias(inicio, i));
  const { desde, hasta } = seleccion;
  const enSeleccion = (d) => desde && ((hasta && d >= desde && d < hasta) || (!hasta && d === desde));

  const filas = (datos?.habitaciones || []).map((h) => {
    const reservas = (datos.reservas || []).filter((r) => r.habitacion === h.id);
    const celdas = [];
    for (let i = 0; i < dias.length; ) {
      const d = dias[i];
      const r = reservas.find((x) => x.fecha_inicio <= d && d < x.fecha_fin);
      if (r) {
        let span = 1;
        while (i + span < dias.length && dias[i + span] < r.fecha_fin) span++;
        celdas.push(
          <td key={d} colSpan={span} className={`res ${r.canal} ${r.estado}`}>
            <button type="button" className="res-boton" onClick={() => setAbierta({ ...r, habitacion_numero: h.numero })}
                    aria-label={`Ver reserva ${r.codigo} de ${r.huesped}, habitación ${h.numero}, ${ESTADO[r.estado] || r.estado}, canal ${CANAL[r.canal] || r.canal}`}>
              {ETIQUETA[r.canal]} {span > 1 ? r.huesped : ""}
            </button>
          </td>
        );
        i += span;
      } else {
        const pasado = d < hoy;
        celdas.push(
          <td key={d}
              className={`${pasado ? "pasado" : "libre"} ${enSeleccion(d) ? "sel" : ""} ${d === desde ? "sel-ini" : ""}`}
              {...(!pasado && !h.disponible ? {} : {})}
              tabIndex={pasado ? -1 : 0} role="button" aria-disabled={pasado}
              aria-label={`Habitación ${h.numero}, ${d}${pasado ? ", pasado" : ", libre"}`}
              onClick={() => !pasado && onElegirDia(d, h.id)}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && !pasado && (e.preventDefault(), onElegirDia(d, h.id))} />
        );
        i += 1;
      }
    }
    return (
      <tr key={h.id}>
        <th scope="row" className="hab">
          <div className="fw-semibold">Hab. {h.numero}</div>
          <div className="text-secondary" style={{ fontSize: ".7rem" }}>{h.tipo_habitacion === "DOBLE" ? "Doble" : "Matrimonial"}</div>
        </th>
        {celdas}
      </tr>
    );
  });

  return (
    <div className="card">
      <div className="card-header d-flex flex-wrap gap-2 justify-content-between align-items-center">
        <h1 className="h4 w-100 mb-0">Calendario</h1>
        <div className="acciones" role="group" aria-label="Navegar calendario">
          <button className="btn btn-outline-secondary" onClick={() => onMover(-7)}>« 7 días</button>
          <button className="btn btn-outline-secondary" onClick={() => onMover(0)}>Hoy</button>
          <button className="btn btn-outline-secondary" onClick={() => onMover(7)}>7 días »</button>
        </div>
        <strong>{corta(dias[0])} → {corta(dias[dias.length - 1])}</strong>
        <div className="leyenda small">
          <span className="me-3"><i style={{ background: "var(--c-booking)" }} />B Booking.com</span>
          <span className="me-3"><i style={{ background: "var(--c-directa)" }} />D Directa</span>
          <span><i style={{ background: "var(--c-web)" }} />W Web</span>
        </div>
      </div>
      <div className="cal-wrap" aria-busy={cargando}>
        <table className="cal">
          <thead>
            <tr>
              <th className="hab">Habitación</th>
              {dias.map((d) => (
                <th key={d} className={`${d === hoy ? "hoy" : ""} ${[0, 6].includes(aFecha(d).getDay()) ? "finde" : ""}`}>
                  <div>{diaSemana(d)}</div><div>{corta(d)}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>{filas}</tbody>
        </table>
      </div>
      <div className="card-footer small text-secondary">
        Haga clic en la noche de llegada y luego en el día de salida. Toque una reserva para ver su detalle. Rayado = pendiente de confirmar.
      </div>
      {abierta && <DetalleReserva reserva={abierta} onCerrar={() => setAbierta(null)} onVerCuenta={onVerCuenta} />}
    </div>
  );
}

function DetalleReserva({ reserva: r, onCerrar, onVerCuenta }) {
  const datos = [
    ["Huésped", r.huesped], ["Habitación", r.habitacion_numero], ["Llegada", larga(r.fecha_inicio)], ["Salida", larga(r.fecha_fin)],
    ["Noches", noches(r.fecha_inicio, r.fecha_fin)], ["Personas", r.cantidad_huespedes], ["Estado", ESTADO[r.estado] || r.estado], ["Canal", CANAL[r.canal] || r.canal],
  ];
  return (
    <Dialogo titulo={`Reserva ${r.codigo}`} onCerrar={onCerrar} pie={
      <>
        <button data-foco type="button" className="btn btn-outline-secondary" onClick={onCerrar}>Cerrar</button>
        {onVerCuenta && <button type="button" className="btn btn-outline-primary" onClick={() => { onCerrar(); onVerCuenta(r.id); }}>Ver cuenta</button>}
        <Link className="btn btn-primary" to={`/app/reservas?buscar=${encodeURIComponent(r.codigo)}`}>Abrir en Reservas</Link>
      </>
    }>
      <dl className="row mb-0">
        {datos.map(([nombre, valor]) => (
          <React.Fragment key={nombre}><dt className="col-4">{nombre}</dt><dd className="col-8">{valor}</dd></React.Fragment>
        ))}
      </dl>
    </Dialogo>
  );
}
