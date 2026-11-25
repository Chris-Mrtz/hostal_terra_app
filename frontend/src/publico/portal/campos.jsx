import React from "react";

// Campos grandes y cómodos para el celular. Cada uno muestra su error y lo asocia con aria-describedby.
export function Campo({ id, etiqueta, valor, onCambio, error, ayuda, opcional, textoOpcional, tipo = "text", ...resto }) {
  const desc = [error && `${id}-error`, ayuda && `${id}-ayuda`].filter(Boolean).join(" ") || undefined;
  return (
    <div className="mb-3">
      <label className="form-label fw-semibold" htmlFor={id}>
        {etiqueta} {opcional && <span className="text-secondary fw-normal">({textoOpcional})</span>}
      </label>
      <input id={id} type={tipo} className={`form-control form-control-lg ${error ? "is-invalid" : ""}`} value={valor ?? ""}
             onChange={(e) => onCambio(e.target.value)} aria-invalid={!!error} aria-describedby={desc} {...resto} />
      {error && <div className="invalid-feedback" id={`${id}-error`}>{error}</div>}
      {ayuda && <div className="form-text" id={`${id}-ayuda`}>{ayuda}</div>}
    </div>
  );
}

export function Lista({ id, etiqueta, valor, onCambio, opciones, error, ayuda, ...resto }) {
  const desc = [error && `${id}-error`, ayuda && `${id}-ayuda`].filter(Boolean).join(" ") || undefined;
  return (
    <div className="mb-3">
      <label className="form-label fw-semibold" htmlFor={id}>{etiqueta}</label>
      <select id={id} className={`form-select form-select-lg ${error ? "is-invalid" : ""}`} value={valor ?? ""}
              onChange={(e) => onCambio(e.target.value)} aria-invalid={!!error} aria-describedby={desc} {...resto}>
        {opciones.map(([v, texto]) => <option key={v} value={v}>{texto}</option>)}
      </select>
      {error && <div className="invalid-feedback" id={`${id}-error`}>{error}</div>}
      {ayuda && <div className="form-text" id={`${id}-ayuda`}>{ayuda}</div>}
    </div>
  );
}
