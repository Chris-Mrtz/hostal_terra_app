import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { Alerta, Cargando, Paginacion, useListado } from "./crud.jsx";
import { fechaHora } from "../formatos.js";

// Auditoría (CU-06, solo ADMIN): consulta de las dos tablas inmutables (solo INSERT).
// No hay acciones de edición ni borrado: el servidor tampoco las permite.

const PESTANAS = [["bitacora", "Bitácora de acciones"], ["sincronizacion", "Sincronización con Booking.com"]];

export default function Auditoria() {
  const [parametros] = useSearchParams();
  const [pestana, setPestana] = useState(() => (parametros.get("pestana") === "sincronizacion" ? "sincronizacion" : "bitacora"));
  return (
    <section aria-labelledby="t-auditoria">
      <h1 className="h4 mb-1" id="t-auditoria">Auditoría</h1>
      <p className="small text-secondary">Registros inmutables: no se pueden modificar ni eliminar, ni siquiera desde el panel de administración.</p>
      <ul className="nav nav-tabs mb-3" role="tablist">
        {PESTANAS.map(([id, texto]) => (
          <li className="nav-item" key={id}>
            <button className={`nav-link ${pestana === id ? "active" : ""}`} role="tab" aria-selected={pestana === id} onClick={() => setPestana(id)}>{texto}</button>
          </li>
        ))}
      </ul>
      {pestana === "bitacora" ? <Bitacora /> : <Sincronizacion />}
    </section>
  );
}

function Bitacora() {
  const [usuarios, setUsuarios] = useState([]);
  const [f, setF] = useState({ usuario: "", accion_realizada: "", tabla_afectada: "", desde: "", hasta: "" });
  const [pagina, setPagina] = useState(1);
  const set = (k) => (e) => { setF((x) => ({ ...x, [k]: e.target.value })); setPagina(1); };
  const { results, count, cargando, error } = useListado("/api/auditoria/", { ...f, page: pagina });

  useEffect(() => {
    api("/api/usuarios/").then((r) => setUsuarios(r.results || r)).catch(() => {});
  }, []);

  return (
    <>
      <div className="row g-2 mb-3">
        <div className="col-md-3">
          <select className="form-select" aria-label="Filtrar por usuario" value={f.usuario} onChange={set("usuario")}>
            <option value="">Todos los usuarios</option>
            {usuarios.map((u) => <option key={u.id} value={u.id}>{u.username}</option>)}
          </select>
        </div>
        <div className="col-md-3">
          <input className="form-control" aria-label="Acción exacta" placeholder="Acción (p. ej. CHECKIN)" value={f.accion_realizada}
                 onChange={(e) => { setF((x) => ({ ...x, accion_realizada: e.target.value.toUpperCase().trim() })); setPagina(1); }} />
        </div>
        <div className="col-md-2">
          <input className="form-control" aria-label="Tabla afectada" placeholder="Tabla (p. ej. reserva)" value={f.tabla_afectada}
                 onChange={(e) => { setF((x) => ({ ...x, tabla_afectada: e.target.value.toLowerCase().trim() })); setPagina(1); }} />
        </div>
        <div className="col-6 col-md-2"><input type="date" className="form-control" aria-label="Desde" value={f.desde} onChange={set("desde")} /></div>
        <div className="col-6 col-md-2"><input type="date" className="form-control" aria-label="Hasta" value={f.hasta} onChange={set("hasta")} /></div>
      </div>

      {error && <Alerta>No se pudo cargar la bitácora: {error}</Alerta>}
      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm table-hover align-middle mb-0">
          <thead className="table-light"><tr><th>Fecha y hora</th><th>Usuario</th><th>Acción</th><th>Tabla</th><th className="text-end">ID registro</th></tr></thead>
          <tbody>
            {results.map((b) => (
              <tr key={b.id}>
                <td className="text-nowrap">{fechaHora(b.fecha_hora)}</td>
                <td>{b.usuario}</td>
                <td><code>{b.accion_realizada}</code></td>
                <td>{b.tabla_afectada || "—"}</td>
                <td className="text-end">{b.id_registro_afectado ?? "—"}</td>
              </tr>
            ))}
            {!cargando && !results.length && !error && <tr><td colSpan={5} className="text-center text-secondary py-4">No hay registros con esos filtros.</td></tr>}
          </tbody>
        </table>
      </div>
      {cargando && <Cargando />}
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
    </>
  );
}

function Sincronizacion() {
  const [f, setF] = useState({ estado_sync: "", direccion: "" });
  const [pagina, setPagina] = useState(1);
  const set = (k) => (e) => { setF((x) => ({ ...x, [k]: e.target.value })); setPagina(1); };
  const { results, count, cargando, error } = useListado("/api/sincronizacion/", { ...f, page: pagina });

  return (
    <>
      <div className="row g-2 mb-3">
        <div className="col-md-3">
          <select className="form-select" aria-label="Filtrar por resultado" value={f.estado_sync} onChange={set("estado_sync")}>
            <option value="">Éxitos y errores</option><option value="EXITO">Solo éxitos</option><option value="ERROR">Solo errores</option>
          </select>
        </div>
        <div className="col-md-3">
          <select className="form-select" aria-label="Filtrar por dirección" value={f.direccion} onChange={set("direccion")}>
            <option value="">Entrada y salida</option><option value="SALIDA">Salida (hacia Booking.com)</option><option value="ENTRADA">Entrada (webhook)</option>
          </select>
        </div>
      </div>

      {error && <Alerta>No se pudo cargar el registro de sincronización: {error}</Alerta>}
      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm table-hover align-middle mb-0">
          <thead className="table-light"><tr><th>Fecha y hora</th><th>Dirección</th><th>Resultado</th><th className="text-end">HTTP</th><th>Reserva</th><th>Detalle</th></tr></thead>
          <tbody>
            {results.map((l) => (
              <tr key={l.id}>
                <td className="text-nowrap">{fechaHora(l.fecha_hora)}</td>
                <td>{l.direccion === "ENTRADA" ? "Entrada" : "Salida"}</td>
                <td><span className={`badge ${l.estado_sync === "EXITO" ? "text-bg-success" : "text-bg-danger"}`}>{l.estado_sync === "EXITO" ? "Éxito" : "Error"}</span></td>
                <td className="text-end">{l.codigo_http}</td>
                <td className="text-nowrap">{l.reserva_codigo || "—"}</td>
                <td className="small">{l.mensaje_detalle}</td>
              </tr>
            ))}
            {!cargando && !results.length && !error && <tr><td colSpan={6} className="text-center text-secondary py-4">No hay registros con esos filtros.</td></tr>}
          </tbody>
        </table>
      </div>
      {cargando && <Cargando />}
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
    </>
  );
}
