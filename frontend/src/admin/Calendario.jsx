import React from "react";
import { aFecha, corta, diaSemana, hoyISO, sumarDias } from "../fechas.js";

export const DIAS_VENTANA = 14;
const ETIQUETA = { BOOKING: "B", DIRECTA: "D", WEB: "W" };

// Calendario único por habitación (RF-02): filas = habitaciones, columnas = noches.
// Una reserva [fecha_inicio, fecha_fin) ocupa las noches; el día de salida queda libre.
export default function Calendario({ inicio, datos, seleccion, onElegirDia, onMover, cargando }) {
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
          <td key={d} colSpan={span} className={`res ${r.canal} ${r.estado}`}
              title={`${r.codigo} · ${r.huesped} · ${r.cantidad_huespedes} huésp. · ${r.estado} · ${r.canal}`}>
            {ETIQUETA[r.canal]} {span > 1 ? r.huesped : ""}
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
        <div className="btn-group btn-group-sm" role="group" aria-label="Navegar calendario">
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
        Haga clic en la noche de llegada y luego en el día de salida. Rayado = reserva pendiente de confirmar.
      </div>
    </div>
  );
}
