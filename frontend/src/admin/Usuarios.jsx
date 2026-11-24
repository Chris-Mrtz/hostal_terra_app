import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Alerta, Cargando, Casilla, Entrada, Modal, Paginacion, Selector, useDebounce, useEnvio, useListado } from "./crud.jsx";

const ROLES = [["RECEPCIONISTA", "Recepcionista"], ["ADMIN", "Administradora"]];
const NOMBRE_ROL = Object.fromEntries(ROLES);
const FILTROS = [["pendientes", "Solicitudes pendientes"], ["", "Todos"], ["activas", "Activas"], ["inactivas", "Inactivas (incluye pendientes)"]];
const PARAMS_FILTRO = { pendientes: { pendientes: "true" }, "": {}, activas: { is_active: "true" }, inactivas: { is_active: "false" } };
const VACIO = { username: "", first_name: "", last_name: "", email: "", rol: "RECEPCIONISTA", password: "", is_active: true };

const fechaHora = (iso) => (iso ? new Date(iso).toLocaleString("es-CL", { dateStyle: "short", timeStyle: "short" }) : null);

// Gestión de usuarios (solo administradora). Las cuentas creadas desde /registro/ nacen inactivas:
// aquí se aprueban (activar) o se desactivan. Los usuarios no se borran: la bitácora los referencia.
export default function Usuarios({ usuarioActual, onCambio }) {
  const [busqueda, setBusqueda] = useState("");
  const [filtro, setFiltro] = useState("pendientes"); // abre en las solicitudes pendientes
  const [pagina, setPagina] = useState(1);
  const [editando, setEditando] = useState(null); // null | "nuevo" | usuario
  const [mensaje, setMensaje] = useState(null);
  const q = useDebounce(busqueda);
  useEffect(() => setPagina(1), [q, filtro]);
  const { results, count, cargando, error, recargar } = useListado("/api/usuarios/", { search: q, ...PARAMS_FILTRO[filtro], page: pagina });
  const pendientes = useListado("/api/usuarios/", { pendientes: "true" });

  const cambio = () => { recargar(); pendientes.recargar(); onCambio?.(); };

  async function ejecutar(fn, ok) {
    setMensaje(null);
    try {
      await fn();
      setMensaje({ tipo: "success", texto: ok });
      if (results.length === 1 && pagina > 1) setPagina(pagina - 1);
      cambio();
    } catch (e) {
      if (e.name !== "AbortError") setMensaje({ tipo: "danger", texto: e.message });
    }
  }
  const aprobar = (u) => ejecutar(
    () => api(`/api/usuarios/${u.id}/`, { metodo: "PATCH", cuerpo: { is_active: true } }),
    `Cuenta ${u.username} aprobada con rol ${NOMBRE_ROL[u.rol] || u.rol}. Ya puede iniciar sesión.`,
  );
  const desactivar = (u) => window.confirm(`¿Desactivar la cuenta ${u.username}? No podrá iniciar sesión (su historial se conserva).`)
    && ejecutar(() => api(`/api/usuarios/${u.id}/`, { metodo: "DELETE" }), `Cuenta ${u.username} desactivada.`);

  return (
    <section aria-labelledby="t-usuarios">
      <div className="d-flex flex-wrap gap-2 justify-content-between align-items-center mb-3">
        <h1 className="h4 mb-0" id="t-usuarios">Usuarios</h1>
        <button className="btn btn-primary" onClick={() => setEditando("nuevo")}>+ Nuevo usuario</button>
      </div>

      {pendientes.count > 0 && filtro !== "pendientes" && (
        <Alerta tipo="warning">
          Hay <strong>{pendientes.count}</strong> solicitud(es) de cuenta pendientes de aprobación.{" "}
          <button className="btn btn-link btn-sm p-0 align-baseline" onClick={() => setFiltro("pendientes")}>Ver solicitudes</button>
        </Alerta>
      )}

      <div className="row g-2 mb-3">
        <div className="col-md-6">
          <input className="form-control" type="search" placeholder="Buscar por usuario, nombre o email…" aria-label="Buscar usuarios"
                 value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
        </div>
        <div className="col-md-4">
          <select className="form-select" aria-label="Filtrar por estado" value={filtro} onChange={(e) => setFiltro(e.target.value)}>
            {FILTROS.map(([v, t]) => <option key={v} value={v}>{t}{v === "pendientes" ? ` (${pendientes.count})` : ""}</option>)}
          </select>
        </div>
      </div>

      {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      {error && <Alerta>No se pudieron cargar los usuarios: {error}</Alerta>}

      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm table-hover align-middle mb-0">
          <thead className="table-light">
            <tr><th>Usuario</th><th>Nombre</th><th>Email</th><th>Rol</th><th>Estado</th><th>Último ingreso</th><th className="text-end">Acciones</th></tr>
          </thead>
          <tbody>
            {results.map((u) => {
              const yo = u.username === usuarioActual;
              const pendiente = !u.is_active && u.solicitud_registro && !u.last_login;
              return (
                <tr key={u.id}>
                  <td>{u.username} {yo && <span className="badge text-bg-light border ms-1">usted</span>}</td>
                  <td>{[u.first_name, u.last_name].filter(Boolean).join(" ") || "—"}</td>
                  <td>{u.email || "—"}</td>
                  <td>{NOMBRE_ROL[u.rol] || u.rol}</td>
                  <td>
                    {u.is_active ? <span className="badge text-bg-success">Activa</span>
                      : pendiente ? <span className="badge text-bg-warning">Pendiente de aprobación</span>
                      : <span className="badge text-bg-secondary">Desactivada</span>}
                  </td>
                  <td className="text-nowrap">{fechaHora(u.last_login) || <span className="text-secondary">Nunca</span>}</td>
                  <td className="text-end text-nowrap">
                    <div className="btn-group btn-group-sm">
                      {!u.is_active && <button className="btn btn-success" onClick={() => aprobar(u)} aria-label={`Aprobar cuenta ${u.username}`}>Aprobar</button>}
                      <button className="btn btn-outline-primary" onClick={() => setEditando(u)} aria-label={`Editar usuario ${u.username}`}>Editar</button>
                      {u.is_active && !yo && <button className="btn btn-outline-danger" onClick={() => desactivar(u)} aria-label={`Desactivar cuenta ${u.username}`}>Desactivar</button>}
                    </div>
                  </td>
                </tr>
              );
            })}
            {!cargando && !results.length && !error && (
              <tr><td colSpan={7} className="text-center text-secondary py-4">
                {filtro === "pendientes" ? "No hay solicitudes pendientes." : "No hay usuarios con esos filtros."}
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
      {cargando && <Cargando />}
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
      <p className="small text-secondary mt-2 mb-0">Las cuentas nuevas se crean con rol Recepcionista; cámbielo con Editar si corresponde.</p>

      {editando && (
        <FormularioUsuario usuario={editando === "nuevo" ? null : editando} esYo={editando !== "nuevo" && editando.username === usuarioActual}
          onCerrar={() => setEditando(null)}
          onGuardado={(texto) => { setEditando(null); setMensaje({ tipo: "success", texto }); cambio(); }} />
      )}
    </section>
  );
}

function FormularioUsuario({ usuario, esYo, onCerrar, onGuardado }) {
  const edicion = !!usuario;
  const [f, setF] = useState(edicion ? {
    username: usuario.username, first_name: usuario.first_name || "", last_name: usuario.last_name || "", email: usuario.email || "",
    rol: usuario.rol, password: "", is_active: usuario.is_active,
  } : VACIO);
  const { enviando, error, ejecutar } = useEnvio();
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }));
  const campo = (k) => error?.campos?.[k]?.join(" ");

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      const cuerpo = { first_name: f.first_name, last_name: f.last_name, email: f.email, rol: f.rol, is_active: f.is_active };
      if (f.password) cuerpo.password = f.password;
      if (!edicion) cuerpo.username = f.username;
      const r = edicion
        ? await api(`/api/usuarios/${usuario.id}/`, { metodo: "PATCH", cuerpo })
        : await api("/api/usuarios/", { metodo: "POST", cuerpo });
      onGuardado(`Usuario ${r.username} ${edicion ? "actualizado" : "creado"}.`);
    });
  }

  return (
    <Modal titulo={edicion ? `Editar usuario ${usuario.username}` : "Nuevo usuario"} onCerrar={onCerrar} onEnviar={enviar}
           enviando={enviando} textoEnviar={edicion ? "Guardar cambios" : "Crear usuario"}>
      {error && <Alerta>{error.texto}</Alerta>}
      <Entrada id="us-user" etiqueta="Usuario" valor={f.username} onCambio={set("username")} error={campo("username")}
               maxLength={150} disabled={edicion} required autoFocus={!edicion} autoComplete="off" />
      <div className="row">
        <div className="col-md-6"><Entrada id="us-nom" etiqueta="Nombre" valor={f.first_name} onCambio={set("first_name")} error={campo("first_name")} maxLength={150} /></div>
        <div className="col-md-6"><Entrada id="us-ape" etiqueta="Apellido" valor={f.last_name} onCambio={set("last_name")} error={campo("last_name")} maxLength={150} /></div>
      </div>
      <Entrada id="us-mail" etiqueta="Email" tipo="email" valor={f.email} onCambio={set("email")} error={campo("email")} />
      <Selector id="us-rol" etiqueta="Rol" valor={f.rol} onCambio={set("rol")} opciones={ROLES} error={campo("rol")} disabled={esYo} />
      <Entrada id="us-pass" etiqueta={edicion ? "Nueva contraseña (opcional)" : "Contraseña"} tipo="password" valor={f.password} onCambio={set("password")}
               error={campo("password")} autoComplete="new-password" maxLength={128} required={!edicion}
               ayuda="Mínimo 10 caracteres; no puede ser común ni solo numérica." />
      <Casilla id="us-act" etiqueta="Cuenta activa (puede iniciar sesión)" marcado={f.is_active} onCambio={set("is_active")} disabled={esYo} />
    </Modal>
  );
}
