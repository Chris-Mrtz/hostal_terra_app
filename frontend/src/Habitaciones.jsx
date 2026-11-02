import React, { useState } from "react";
import { api } from "./api.js";
import { Alerta, Cargando, Casilla, Entrada, Modal, Paginacion, Selector, useEnvio, useListado } from "./crud.jsx";
import { clp } from "./fechas.js";

const TIPOS = [["DOBLE", "Doble con baño privado"], ["MATRIMONIAL", "Matrimonial con baño privado"]];
const LIMPIEZA = [["LIMPIA", "Limpia"], ["SUCIA", "Sucia"], ["MANTENIMIENTO", "Mantenimiento"]];
const NOMBRE_TIPO = Object.fromEntries(TIPOS);
const NOMBRE_LIMPIEZA = Object.fromEntries(LIMPIEZA);
const INSIGNIA_LIMPIEZA = { LIMPIA: "text-bg-success", SUCIA: "text-bg-warning", MANTENIMIENTO: "text-bg-danger" };
const VACIO = { numero: "", tipo_habitacion: "DOBLE", capacidad_plazas: 2, precio_noche: "", estado_limpieza: "LIMPIA", disponible: true };

// CRUD de habitaciones. Todo el personal las ve; solo la administradora las crea, edita o elimina
// (el servidor lo exige; aquí además se ocultan los botones).
export default function Habitaciones({ esAdmin, onCambio }) {
  const [pagina, setPagina] = useState(1);
  const [editando, setEditando] = useState(null); // null | "nueva" | habitación
  const [mensaje, setMensaje] = useState(null);
  const { results, count, cargando, error, recargar } = useListado("/api/habitaciones/", { ordering: "numero", page: pagina });

  async function eliminar(h) {
    if (!window.confirm(`¿Eliminar la habitación ${h.numero}? Si tiene reservas no se podrá; márquela como no disponible.`)) return;
    setMensaje(null);
    try {
      await api(`/api/habitaciones/${h.id}/`, { metodo: "DELETE" });
      setMensaje({ tipo: "success", texto: `Habitación ${h.numero} eliminada.` });
      if (results.length === 1 && pagina > 1) setPagina(pagina - 1);
      recargar();
      onCambio?.();
    } catch (e) {
      setMensaje({ tipo: "danger", texto: e.message });
    }
  }

  return (
    <section aria-labelledby="t-habitaciones">
      <div className="d-flex flex-wrap gap-2 justify-content-between align-items-center mb-3">
        <h1 className="h4 mb-0" id="t-habitaciones">Habitaciones</h1>
        {esAdmin && <button className="btn btn-primary" onClick={() => setEditando("nueva")}>+ Nueva habitación</button>}
      </div>

      {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      {error && <Alerta>No se pudieron cargar las habitaciones: {error}</Alerta>}

      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm table-hover align-middle mb-0">
          <thead className="table-light">
            <tr><th>N°</th><th>Tipo</th><th className="text-end">Capacidad</th><th className="text-end">Precio por noche</th><th>Limpieza</th><th>Disponible</th>{esAdmin && <th className="text-end">Acciones</th>}</tr>
          </thead>
          <tbody>
            {results.map((h) => (
              <tr key={h.id}>
                <td>{h.numero}</td>
                <td>{NOMBRE_TIPO[h.tipo_habitacion] || h.tipo_habitacion}</td>
                <td className="text-end">{h.capacidad_plazas}</td>
                <td className="text-end">{clp(h.precio_noche)}</td>
                <td><span className={`badge ${INSIGNIA_LIMPIEZA[h.estado_limpieza]}`}>{NOMBRE_LIMPIEZA[h.estado_limpieza]}</span></td>
                <td>{h.disponible ? "Sí" : <span className="text-danger">No</span>}</td>
                {esAdmin && (
                  <td className="text-end text-nowrap">
                    <div className="btn-group btn-group-sm">
                      <button className="btn btn-outline-primary" onClick={() => setEditando(h)} aria-label={`Editar habitación ${h.numero}`}>Editar</button>
                      <button className="btn btn-outline-danger" onClick={() => eliminar(h)} aria-label={`Eliminar habitación ${h.numero}`}>Eliminar</button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
            {!cargando && !results.length && !error && <tr><td colSpan={esAdmin ? 7 : 6} className="text-center text-secondary py-4">No hay habitaciones registradas.</td></tr>}
          </tbody>
        </table>
      </div>
      {cargando && <Cargando />}
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
      {!esAdmin && <p className="small text-secondary mt-2 mb-0">Solo la administradora puede crear, editar o eliminar habitaciones.</p>}

      {editando && esAdmin && (
        <FormularioHabitacion habitacion={editando === "nueva" ? null : editando} onCerrar={() => setEditando(null)}
          onGuardado={(texto) => { setEditando(null); setMensaje({ tipo: "success", texto }); recargar(); onCambio?.(); }} />
      )}
    </section>
  );
}

function FormularioHabitacion({ habitacion, onCerrar, onGuardado }) {
  const edicion = !!habitacion;
  const [f, setF] = useState(edicion ? {
    numero: habitacion.numero, tipo_habitacion: habitacion.tipo_habitacion, capacidad_plazas: habitacion.capacidad_plazas,
    precio_noche: Math.round(Number(habitacion.precio_noche)), estado_limpieza: habitacion.estado_limpieza, disponible: habitacion.disponible,
  } : VACIO);
  const { enviando, error, ejecutar } = useEnvio();
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }));
  const campo = (k) => error?.campos?.[k]?.join(" ");

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      const cuerpo = { ...f, capacidad_plazas: Number(f.capacidad_plazas), precio_noche: f.precio_noche === "" ? "" : Number(f.precio_noche) };
      const r = edicion
        ? await api(`/api/habitaciones/${habitacion.id}/`, { metodo: "PATCH", cuerpo })
        : await api("/api/habitaciones/", { metodo: "POST", cuerpo });
      onGuardado(`Habitación ${r.numero} ${edicion ? "actualizada" : "creada"}.`);
    });
  }

  return (
    <Modal titulo={edicion ? `Editar habitación ${habitacion.numero}` : "Nueva habitación"} onCerrar={onCerrar} onEnviar={enviar}
           enviando={enviando} textoEnviar={edicion ? "Guardar cambios" : "Crear habitación"}>
      {error && <Alerta>{error.texto}</Alerta>}
      <Entrada id="ha-num" etiqueta="Número" valor={f.numero} onCambio={set("numero")} error={campo("numero")} maxLength={10} required autoFocus />
      <Selector id="ha-tipo" etiqueta="Tipo" valor={f.tipo_habitacion} onCambio={set("tipo_habitacion")} opciones={TIPOS} error={campo("tipo_habitacion")} />
      <div className="row">
        <div className="col-6"><Entrada id="ha-cap" etiqueta="Capacidad (personas)" tipo="number" min="1" valor={f.capacidad_plazas} onCambio={set("capacidad_plazas")} error={campo("capacidad_plazas")} required /></div>
        <div className="col-6"><Entrada id="ha-precio" etiqueta="Precio por noche (CLP)" tipo="number" min="0" step="1" valor={f.precio_noche} onCambio={set("precio_noche")} error={campo("precio_noche")} required /></div>
      </div>
      <Selector id="ha-limp" etiqueta="Estado de limpieza" valor={f.estado_limpieza} onCambio={set("estado_limpieza")} opciones={LIMPIEZA} error={campo("estado_limpieza")} />
      <Casilla id="ha-disp" etiqueta="Disponible para reservar" marcado={f.disponible} onCambio={set("disponible")} />
    </Modal>
  );
}
