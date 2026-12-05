import React, { useEffect, useRef, useState } from "react";
import { api, ErrorApi } from "../api.js";

// Piezas comunes del CRUD en React: listado paginado, modal, campos y manejo de errores.
// La API (DRF) valida y autoriza; aquí solo se muestran sus mensajes.

export const POR_PAGINA = 25; // PAGE_SIZE de DRF

export function useDebounce(valor, ms = 300) {
  const [v, setV] = useState(valor);
  useEffect(() => {
    const t = setTimeout(() => setV(valor), ms);
    return () => clearTimeout(t);
  }, [valor, ms]);
  return v;
}

// Listado paginado: vuelve a consultar al cambiar filtros, página o al llamar a recargar().
export function useListado(ruta, params) {
  const [datos, setDatos] = useState({ results: [], count: 0 });
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const limpios = Object.fromEntries(Object.entries(params).filter(([, v]) => v !== "" && v != null));
  const clave = JSON.stringify(limpios);

  useEffect(() => {
    const ctl = new AbortController();
    setCargando(true);
    api(ruta, { params: limpios, signal: ctl.signal })
      .then((r) => { setDatos(Array.isArray(r) ? { results: r, count: r.length } : r); setError(""); })
      .catch((e) => { if (e.name !== "AbortError") setError(e.message); })
      .finally(() => { if (!ctl.signal.aborted) setCargando(false); });
    return () => ctl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ruta, clave, tick]);

  return { results: datos.results, count: datos.count, cargando, error, recargar: () => setTick((n) => n + 1) };
}

// Envío de un formulario: true si salió bien; si no, deja el error (texto + errores por campo).
export function useEnvio() {
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState(null);
  const ejecutar = async (fn) => {
    setEnviando(true);
    setError(null);
    try {
      await fn();
      return true;
    } catch (e) {
      if (e.name === "AbortError") return false;
      const e2 = e instanceof ErrorApi ? e : new ErrorApi(0, { detail: "Error inesperado." });
      setError({ texto: e2.message, campos: e2.campos, estado: e2.estado });
      return false;
    } finally {
      setEnviando(false);
    }
  };
  return { enviando, error, ejecutar };
}

export function Alerta({ tipo = "danger", children, onCerrar }) {
  return (
    <div className={`alert alert-${tipo} ${onCerrar ? "alert-dismissible" : ""}`} role={tipo === "danger" ? "alert" : "status"}>
      {children}
      {onCerrar && <button type="button" className="btn-close" aria-label="Cerrar" onClick={onCerrar} />}
    </div>
  );
}

// Esqueleto de carga: las barras son decorativas y el texto queda para los lectores de pantalla.
export function Cargando({ texto = "Cargando…" }) {
  return (
    <div className="placeholder-glow text-secondary py-3" role="status">
      <span className="visually-hidden">{texto}</span>
      {["col-11", "col-9", "col-10"].map((ancho) => <span key={ancho} className={`placeholder esqueleto ${ancho}`} aria-hidden="true" />)}
    </div>
  );
}

export function Paginacion({ pagina, total, onCambiar }) {
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA));
  if (paginas <= 1) return null;
  return (
    <nav aria-label="Paginación" className="d-flex justify-content-between align-items-center mt-2">
      <span className="small text-secondary">{total} registros · página {pagina} de {paginas}</span>
      <div className="acciones">
        <button className="btn btn-outline-secondary" disabled={pagina <= 1} onClick={() => onCambiar(pagina - 1)}>« Anterior</button>
        <button className="btn btn-outline-secondary" disabled={pagina >= paginas} onClick={() => onCambiar(pagina + 1)}>Siguiente »</button>
      </div>
    </nav>
  );
}

// Ventana modal con formulario. Escape cierra. `motivoDeshabilitado` bloquea el envío y explica por qué junto al botón.
export function Modal({ titulo, onCerrar, onEnviar, enviando, textoEnviar = "Guardar", grande, pantallaCompleta, motivoDeshabilitado, children }) {
  useEffect(() => {
    const esc = (e) => e.key === "Escape" && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onCerrar]);
  return (
    <div className="modal d-block modal-fondo" role="dialog" aria-modal="true" aria-labelledby="modal-titulo">
      <div className={`modal-dialog ${grande ? "modal-lg" : ""} ${pantallaCompleta ? "modal-fullscreen-lg-down" : ""}`}>
        <form className="modal-content" onSubmit={onEnviar} noValidate>
          <div className="modal-header">
            <h2 className="modal-title fs-5" id="modal-titulo">{titulo}</h2>
            <button type="button" className="btn-close" aria-label="Cerrar" onClick={onCerrar} />
          </div>
          <div className="modal-body">{children}</div>
          <div className="modal-footer">
            {motivoDeshabilitado && <p className="small text-secondary me-auto mb-0" id="modal-motivo" role="status">{motivoDeshabilitado}</p>}
            <button type="button" className="btn btn-outline-secondary" onClick={onCerrar}>Cancelar</button>
            <button type="submit" className="btn btn-primary" disabled={enviando || !!motivoDeshabilitado}
                    aria-describedby={motivoDeshabilitado ? "modal-motivo" : undefined}>{enviando ? "Guardando…" : textoEnviar}</button>
          </div>
        </form>
      </div>
    </div>
  );
}

// Diálogo sin formulario. Escape cierra; el foco entra en él y, al cerrar, vuelve a donde estaba.
export function Dialogo({ titulo, onCerrar, pie, rol = "dialog", ocupado, children }) {
  const caja = useRef(null);
  useEffect(() => {
    const previo = document.activeElement;
    caja.current?.querySelector("[data-foco]")?.focus();
    return () => { if (previo?.isConnected) previo.focus(); };
  }, []);
  useEffect(() => {
    const esc = (e) => e.key === "Escape" && !ocupado && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [ocupado, onCerrar]);
  return (
    <div ref={caja} className="modal d-block modal-fondo" role={rol} aria-modal="true" aria-labelledby="dialogo-titulo" aria-describedby="dialogo-texto">
      <div className="modal-dialog modal-dialog-centered">
        <div className="modal-content">
          <div className="modal-header"><h2 className="modal-title fs-5" id="dialogo-titulo">{titulo}</h2></div>
          <div className="modal-body" id="dialogo-texto">{children}</div>
          <div className="modal-footer gap-3">{pie}</div>
        </div>
      </div>
    </div>
  );
}

// Confirmación de una acción destructiva. El foco parte en «Volver».
// Si el servidor la rechaza (p. ej. 409: hay registros asociados), muestra su motivo y no deja insistir.
export function ConfirmarModal({ titulo, textoConfirmar, onConfirmar, onCerrar, children }) {
  const { enviando, error, ejecutar } = useEnvio();
  const rechazada = error?.estado === 409;
  return (
    <Dialogo titulo={titulo} onCerrar={onCerrar} ocupado={enviando} rol="alertdialog" pie={
      <>
        <button data-foco type="button" className="btn btn-outline-secondary" onClick={onCerrar} disabled={enviando}>Volver</button>
        <button type="button" className="btn btn-danger" onClick={() => ejecutar(onConfirmar)} disabled={enviando || rechazada}>
          {enviando ? "Procesando…" : textoConfirmar}
        </button>
      </>
    }>
      {children}
      {error && <div className="mt-3"><Alerta>{rechazada && <strong>El servidor no lo permite: </strong>}{error.texto}</Alerta></div>}
    </Dialogo>
  );
}

// Aviso flotante (toast) con el resultado de una acción: `aviso` = null | { tipo: "success" | "warning", texto }.
// Los de éxito se cierran solos tras 8 s (se detienen al pasar el puntero o enfocar); las advertencias esperan.
export function AvisoFlotante({ aviso, onCerrar }) {
  const [pausado, setPausado] = useState(false);
  const cerrar = useRef(onCerrar);
  cerrar.current = onCerrar;
  useEffect(() => {
    if (!aviso?.texto || aviso.tipo !== "success" || pausado) return undefined;
    const t = setTimeout(() => cerrar.current(), 8000);
    return () => clearTimeout(t);
  }, [aviso?.texto, aviso?.tipo, pausado]);
  return (
    <div className="avisos" role="status" aria-live="polite">
      {aviso?.texto && (
        <div className={`toast show w-100 border-2 border-${aviso.tipo}`} onMouseEnter={() => setPausado(true)} onMouseLeave={() => setPausado(false)}
             onFocus={() => setPausado(true)} onBlur={() => setPausado(false)}>
          <div className="toast-body d-flex gap-2 align-items-start">
            <span className="flex-grow-1"><strong>{aviso.tipo === "success" ? "Listo. " : "Atención. "}</strong>{aviso.texto}</span>
            <button type="button" className="btn-close p-3" aria-label="Cerrar aviso" onClick={() => { setPausado(false); onCerrar(); }} />
          </div>
        </div>
      )}
    </div>
  );
}

export function Entrada({ id, etiqueta, valor, onCambio, error, ayuda, tipo = "text", ...resto }) {
  return (
    <div className="mb-3">
      <label className="form-label" htmlFor={id}>{etiqueta}</label>
      <input id={id} type={tipo} className={`form-control ${error ? "is-invalid" : ""}`} value={valor ?? ""}
             onChange={(e) => onCambio(e.target.value)} {...resto} />
      {error && <div className="invalid-feedback">{error}</div>}
      {ayuda && <div className="form-text">{ayuda}</div>}
    </div>
  );
}

export function Selector({ id, etiqueta, valor, onCambio, opciones, error, ...resto }) {
  return (
    <div className="mb-3">
      <label className="form-label" htmlFor={id}>{etiqueta}</label>
      <select id={id} className={`form-select ${error ? "is-invalid" : ""}`} value={valor ?? ""} onChange={(e) => onCambio(e.target.value)} {...resto}>
        {opciones.map(([v, texto, deshabilitada]) => <option key={v} value={v} disabled={deshabilitada}>{texto}</option>)}
      </select>
      {error && <div className="invalid-feedback">{error}</div>}
    </div>
  );
}

export function Casilla({ id, etiqueta, marcado, onCambio, ayuda, ...resto }) {
  return (
    <div className="form-check mb-3">
      <input id={id} type="checkbox" className="form-check-input" checked={!!marcado} onChange={(e) => onCambio(e.target.checked)} {...resto} />
      <label className="form-check-label" htmlFor={id}>{etiqueta}</label>
      {ayuda && <div className="form-text">{ayuda}</div>}
    </div>
  );
}

// Busca un huésped por nombre, apellido o email y devuelve {id, etiqueta}.
export function SelectorHuesped({ valor, onCambio, deshabilitado, error }) {
  const [busqueda, setBusqueda] = useState("");
  const [resultados, setResultados] = useState([]);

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

  if (valor) {
    return (
      <div className="alert alert-success py-2 d-flex justify-content-between align-items-center">
        <span>{valor.etiqueta}</span>
        {!deshabilitado && <button type="button" className="btn btn-sm btn-outline-secondary" onClick={() => onCambio(null)}>Cambiar</button>}
      </div>
    );
  }
  return (
    <div className="mb-3">
      <input className={`form-control ${error ? "is-invalid" : ""}`} placeholder="Buscar por nombre, apellido o email…"
             aria-label="Buscar huésped" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
      {error && <div className="invalid-feedback">{error}</div>}
      <div className="list-group mt-2">
        {resultados.map((h) => (
          <button type="button" key={h.id} className="list-group-item list-group-item-action"
                  onClick={() => onCambio({ id: h.id, etiqueta: `${h.nombres} ${h.apellidos} · ${h.email}` })}>
            {h.nombres} {h.apellidos} <span className="text-secondary small">· {h.email}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
