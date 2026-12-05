import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Alerta, Cargando, Casilla, Entrada, Modal, Paginacion, Selector, useDebounce, useEnvio, useListado } from "./crud.jsx";
import { larga } from "../fechas.js";
import { errorRut, formatearRut } from "../rut.js";
import { usePaises } from "../publico/usoPublico.js";

const TIPOS = [["RUT", "RUT"], ["PASAPORTE", "Pasaporte"], ["DNI", "DNI"]];
const VACIO = { nombres: "", apellidos: "", tipo_documento: "RUT", numero_documento: "", fec_vencimiento_doc: "", nacionalidad: "", email: "", telefono: "", consentimiento_ley: false };

// CRUD de huéspedes. El número de documento se envía en texto plano solo al guardar: el servidor lo
// cifra (AES-256-GCM) y la lista muestra únicamente la versión enmascarada.
export default function Huespedes({ esAdmin }) {
  const [busqueda, setBusqueda] = useState("");
  const [pagina, setPagina] = useState(1);
  const [editando, setEditando] = useState(null); // null | "nuevo" | huésped
  const [mensaje, setMensaje] = useState(null);
  const [soloVencidos, setSoloVencidos] = useState(false);
  const q = useDebounce(busqueda);
  useEffect(() => setPagina(1), [q, soloVencidos]);
  const { results, count, cargando, error, recargar } = useListado("/api/huespedes/", {
    search: q, vencidos: soloVencidos ? "true" : "", ordering: soloVencidos ? "fecha_retencion_max" : "apellidos", page: pagina,
  });

  async function eliminar(h) {
    if (!window.confirm(`¿Eliminar al huésped ${h.nombres} ${h.apellidos}? Solo es posible si no tiene reservas ni documentos.`)) return;
    setMensaje(null);
    try {
      await api(`/api/huespedes/${h.id}/`, { metodo: "DELETE" });
      setMensaje({ tipo: "success", texto: `Huésped ${h.nombres} ${h.apellidos} eliminado.` });
      if (results.length === 1 && pagina > 1) setPagina(pagina - 1);
      recargar();
    } catch (e) {
      setMensaje({ tipo: "danger", texto: e.message });
    }
  }

  // RF-22 (Leyes N° 19.628 y N° 21.719): borra los datos personales y los documentos; conserva reservas y pagos.
  async function anonimizar(h) {
    if (!window.confirm(`¿Anonimizar a ${h.nombres} ${h.apellidos}? Se borran sus datos personales y documentos de forma irreversible; sus reservas y pagos se conservan.`)) return;
    setMensaje(null);
    try {
      await api(`/api/huespedes/${h.id}/anonimizar/`, { metodo: "POST" });
      setMensaje({ tipo: "success", texto: "Huésped anonimizado: sus datos personales fueron eliminados." });
      recargar();
    } catch (e) {
      setMensaje({ tipo: "danger", texto: e.message });
    }
  }

  return (
    <section aria-labelledby="t-huespedes">
      <div className="d-flex flex-wrap gap-2 justify-content-between align-items-center mb-3">
        <h1 className="h4 mb-0" id="t-huespedes">Huéspedes</h1>
        <button className="btn btn-primary" onClick={() => setEditando("nuevo")}>+ Nuevo huésped</button>
      </div>
      <input className="form-control mb-3" type="search" placeholder="Buscar por nombre, apellido o email…" aria-label="Buscar huéspedes"
             value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
      {esAdmin && <Casilla id="hu-vencidos" etiqueta="Solo con la retención de datos vencida (por anonimizar)" marcado={soloVencidos} onCambio={setSoloVencidos} />}

      {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      {error && <Alerta>No se pudieron cargar los huéspedes: {error}</Alerta>}

      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm table-hover align-middle mb-0">
          <thead className="table-light">
            <tr><th>Nombre</th><th>Documento</th><th>Nacionalidad</th><th>Email</th><th>Teléfono</th><th>Consentimiento</th><th className="text-end">Acciones</th></tr>
          </thead>
          <tbody>
            {results.map((h) => (
              <tr key={h.id}>
                <td>{h.nombres} {h.apellidos} {h.anonimizado && <span className="badge text-bg-secondary ms-1">Anonimizado</span>}
                  {soloVencidos && <div className="small text-secondary">Retención vencida el {larga(h.fecha_retencion_max)}</div>}
                </td>
                <td className="text-nowrap">{h.documento_enmascarado ? `${h.tipo_documento} ${h.documento_enmascarado}` : <span className="text-secondary">Sin documento</span>}</td>
                <td>{h.nacionalidad}</td>
                <td>{h.email}</td>
                <td>{h.telefono || "—"}</td>
                <td>{h.consentimiento_ley ? "Sí" : "No"}</td>
                <td className="text-end text-nowrap">
                  <div className="btn-group btn-group-sm">
                    {!h.anonimizado && <button className="btn btn-outline-primary" onClick={() => setEditando(h)} aria-label={`Editar a ${h.nombres} ${h.apellidos}`}>Editar</button>}
                    {esAdmin && !h.anonimizado && <button className="btn btn-outline-warning" onClick={() => anonimizar(h)} aria-label={`Anonimizar a ${h.nombres} ${h.apellidos}`}>Anonimizar</button>}
                    {esAdmin && <button className="btn btn-outline-danger" onClick={() => eliminar(h)} aria-label={`Eliminar a ${h.nombres} ${h.apellidos}`}>Eliminar</button>}
                  </div>
                </td>
              </tr>
            ))}
            {!cargando && !results.length && !error && <tr><td colSpan={7} className="text-center text-secondary py-4">No hay huéspedes con esa búsqueda.</td></tr>}
          </tbody>
        </table>
      </div>
      {cargando && <Cargando />}
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
      {!esAdmin && <p className="small text-secondary mt-2 mb-0">Solo la administradora puede eliminar o anonimizar huéspedes.</p>}

      {editando && (
        <FormularioHuesped huesped={editando === "nuevo" ? null : editando} onCerrar={() => setEditando(null)}
          onGuardado={(texto) => { setEditando(null); setMensaje({ tipo: "success", texto }); recargar(); }} />
      )}
    </section>
  );
}

function FormularioHuesped({ huesped, onCerrar, onGuardado }) {
  const edicion = !!huesped;
  const { paises, error: errorPaises } = usePaises();
  const [f, setF] = useState(edicion ? {
    ...VACIO, nombres: huesped.nombres, apellidos: huesped.apellidos, tipo_documento: huesped.tipo_documento,
    fec_vencimiento_doc: huesped.fec_vencimiento_doc || "", nacionalidad: huesped.nacionalidad, email: huesped.email,
    telefono: huesped.telefono || "", consentimiento_ley: !!huesped.consentimiento_ley,
  } : VACIO);
  const { enviando, error, ejecutar } = useEnvio();
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }));
  const [docTocado, setDocTocado] = useState(false);
  const errorDoc = f.tipo_documento === "RUT" && f.numero_documento.trim() ? errorRut(f.numero_documento) : "";
  const campo = (k) => (k === "numero_documento" && docTocado && errorDoc) || error?.campos?.[k]?.join(" ");
  const opcionesNacionalidad = [
    ["", "Elija un país"],
    ...paises.map((pais) => [pais, pais]),
    ...(f.nacionalidad && !paises.includes(f.nacionalidad) ? [[f.nacionalidad, `${f.nacionalidad} (actual)`]] : []),
  ];
  // En RUT el número se formatea al escribir (12.345.678-5); al cambiar el tipo se vuelve a normalizar.
  const cambiarDoc = (v) => set("numero_documento")(f.tipo_documento === "RUT" ? formatearRut(v) : v);
  const cambiarTipo = (t) => setF((x) => ({ ...x, tipo_documento: t, numero_documento: t === "RUT" ? formatearRut(x.numero_documento) : x.numero_documento }));

  async function enviar(e) {
    e.preventDefault();
    if (errorDoc) { setDocTocado(true); return; }
    await ejecutar(async () => {
      const cuerpo = {
        nombres: f.nombres, apellidos: f.apellidos, tipo_documento: f.tipo_documento, nacionalidad: f.nacionalidad, email: f.email,
        telefono: f.telefono, fec_vencimiento_doc: f.fec_vencimiento_doc || null, consentimiento_ley: f.consentimiento_ley,
      };
      if (f.numero_documento.trim()) cuerpo.numero_documento = f.numero_documento.trim();
      const r = edicion
        ? await api(`/api/huespedes/${huesped.id}/`, { metodo: "PATCH", cuerpo })
        : await api("/api/huespedes/", { metodo: "POST", cuerpo });
      onGuardado(`Huésped ${r.nombres} ${r.apellidos} ${edicion ? "actualizado" : "creado"}.`);
    });
  }

  return (
    <Modal titulo={edicion ? `Editar a ${huesped.nombres} ${huesped.apellidos}` : "Nuevo huésped"} onCerrar={onCerrar} onEnviar={enviar}
           enviando={enviando} textoEnviar={edicion ? "Guardar cambios" : "Crear huésped"} grande>
      {error && <Alerta>{error.texto}</Alerta>}
      <div className="row">
        <div className="col-md-6"><Entrada id="hu-nom" etiqueta="Nombres" valor={f.nombres} onCambio={set("nombres")} error={campo("nombres")} maxLength={100} required autoFocus /></div>
        <div className="col-md-6"><Entrada id="hu-ape" etiqueta="Apellidos" valor={f.apellidos} onCambio={set("apellidos")} error={campo("apellidos")} maxLength={100} required /></div>
        <div className="col-md-4"><Selector id="hu-tipo" etiqueta="Tipo de documento" valor={f.tipo_documento} onCambio={cambiarTipo} opciones={TIPOS} error={campo("tipo_documento")} /></div>
        <div className="col-md-4">
          <Entrada id="hu-doc" etiqueta="N° de documento" valor={f.numero_documento} onCambio={cambiarDoc} error={campo("numero_documento")}
                   autoComplete="off" maxLength={30} onBlur={() => setDocTocado(true)}
                   placeholder={f.tipo_documento === "RUT" ? "12.345.678-5" : ""}
                   ayuda={edicion && huesped.documento_enmascarado ? `Actual: ${huesped.documento_enmascarado}. Déjelo vacío para no cambiarlo.` : "Se guarda cifrado; es opcional hasta el check-in."} />
        </div>
        <div className="col-md-4"><Entrada id="hu-venc" etiqueta="Vencimiento del documento" tipo="date" valor={f.fec_vencimiento_doc} onCambio={set("fec_vencimiento_doc")} error={campo("fec_vencimiento_doc")} /></div>
        <div className="col-md-6">
          <Selector id="hu-nac" etiqueta="Nacionalidad" valor={f.nacionalidad} onCambio={set("nacionalidad")} opciones={opcionesNacionalidad}
                   error={campo("nacionalidad")} required disabled={errorPaises || !paises.length} />
          {errorPaises && <p className="form-text text-danger">No se pudo cargar la lista de países. Recargue la página e intente nuevamente.</p>}
        </div>
        <div className="col-md-6"><Entrada id="hu-mail" etiqueta="Email" tipo="email" valor={f.email} onCambio={set("email")} error={campo("email")} required /></div>
        <div className="col-md-6"><Entrada id="hu-tel" etiqueta="Teléfono (opcional)" valor={f.telefono} onCambio={set("telefono")} error={campo("telefono")} maxLength={20} /></div>
      </div>
      <Casilla id="hu-cons" etiqueta="El huésped otorgó su consentimiento informado (Ley N° 19.628 y 21.719)" marcado={f.consentimiento_ley} onCambio={set("consentimiento_ley")} />
      {edicion && huesped.fecha_retencion_max && <p className="small text-secondary mb-0">Sus datos se conservan hasta el {larga(huesped.fecha_retencion_max)}.</p>}
    </Modal>
  );
}
