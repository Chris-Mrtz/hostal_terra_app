import React from "react";
import { clp, larga } from "../fechas.js";

// Habitaciones libres para el rango y la cantidad de huéspedes elegidos.
export default function PanelDisponibilidad({ seleccion, huespedes, setHuespedes, setFecha, disp, error, cargando, actualizado, onRefrescar, habitacionSugerida, onReservar }) {
  const completo = seleccion.desde && seleccion.hasta;
  return (
    <div className="card h-100">
      <div className="card-header fw-semibold">Disponibilidad</div>
      <div className="card-body">
        <div className="row g-2 mb-3">
          <div className="col-6">
            <label className="form-label small mb-1" htmlFor="f-llegada">Llegada</label>
            <input id="f-llegada" type="date" className="form-control form-control-sm" value={seleccion.desde || ""}
                   onChange={(e) => setFecha("desde", e.target.value)} />
          </div>
          <div className="col-6">
            <label className="form-label small mb-1" htmlFor="f-salida">Salida</label>
            <input id="f-salida" type="date" className="form-control form-control-sm" value={seleccion.hasta || ""}
                   min={seleccion.desde || undefined} onChange={(e) => setFecha("hasta", e.target.value)} />
          </div>
          <div className="col-6">
            <label className="form-label small mb-1" htmlFor="f-huespedes">Huéspedes</label>
            <input id="f-huespedes" type="number" min="1" max="12" className="form-control form-control-sm" value={huespedes}
                   onChange={(e) => setHuespedes(Math.max(1, Math.min(12, Number(e.target.value) || 1)))} />
          </div>
        </div>

        {!completo && <p className="text-secondary small mb-0">Elija llegada y salida en el calendario para ver las habitaciones libres.</p>}
        {error && <div className="alert alert-danger py-2 small" role="alert">{error}</div>}

        {completo && disp && (
          <>
            <p className="small mb-2" aria-live="polite">
              <strong>{disp.libres}</strong> libre(s) · {disp.noches} noche(s) · {larga(disp.desde)} → {larga(disp.hasta)}
            </p>
            <ul className="list-group list-group-flush">
              {disp.habitaciones.map((h) => (
                <li key={h.id} className={`list-group-item px-0 d-flex justify-content-between align-items-center ${h.libre ? "" : "text-secondary"}`}>
                  <div>
                    <div className="fw-semibold">Hab. {h.numero} <span className="fw-normal small">{h.tipo_habitacion === "DOBLE" ? "Doble" : "Matrimonial"}</span>
                      {h.id === habitacionSugerida && h.libre && <span className="badge text-bg-warning ms-2">elegida</span>}</div>
                    <div className="small">{h.libre ? `${clp(h.precio_noche)} / noche · Total ${clp(h.total)}` : h.motivo}</div>
                  </div>
                  <button className={`btn btn-sm ${h.libre ? "btn-primary" : "btn-outline-secondary"}`} disabled={!h.libre} onClick={() => onReservar(h)}>
                    Reservar
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
      <div className="card-footer small text-secondary d-flex justify-content-between align-items-center">
        <span>{cargando ? "Actualizando…" : actualizado ? `Actualizado ${actualizado}` : "Se actualiza cada 60 s"}</span>
        <button className="btn btn-sm btn-outline-secondary" onClick={onRefrescar}>Actualizar</button>
      </div>
    </div>
  );
}
