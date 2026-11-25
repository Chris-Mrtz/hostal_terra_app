import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Alerta, Cargando, Casilla, Entrada, Modal, Paginacion, Selector, useEnvio, useListado } from "./crud.jsx";
import { clp } from "../fechas.js";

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
  const [fotosDe, setFotosDe] = useState(null); // null | habitación cuyas fotos se están gestionando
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
                      <button className="btn btn-outline-secondary" onClick={() => setFotosDe(h)} aria-label={`Fotos de la habitación ${h.numero}`}>Fotos ({h.fotos?.length || 0})</button>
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

      {fotosDe && esAdmin && <FotosHabitacion habitacion={fotosDe} onCerrar={() => setFotosDe(null)} onCambio={() => { recargar(); onCambio?.(); }} />}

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

// --- Fotos de la habitación (se muestran en el sitio público) ---------------------------------------------
const LADO_MAX_SUBIDA = 2000;

// Las fotos de celular pesan 4 a 10 MB y el servidor acepta hasta ARCHIVO_MAX_MB: se reducen aquí antes de subirlas.
// Si el navegador no puede (p. ej. HEIC), se envía el original y el servidor explica qué formatos acepta.
async function reducirFoto(archivo) {
  if (!/^image\/(jpeg|png)$/.test(archivo.type)) return archivo;
  try {
    const bmp = await createImageBitmap(archivo, { imageOrientation: "from-image" });
    const escala = Math.min(1, LADO_MAX_SUBIDA / Math.max(bmp.width, bmp.height));
    const lienzo = document.createElement("canvas");
    lienzo.width = Math.round(bmp.width * escala);
    lienzo.height = Math.round(bmp.height * escala);
    const ctx = lienzo.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, lienzo.width, lienzo.height);
    ctx.drawImage(bmp, 0, 0, lienzo.width, lienzo.height);
    bmp.close?.();
    const blob = await new Promise((resolver) => lienzo.toBlob(resolver, "image/jpeg", 0.88));
    if (!blob || blob.size >= archivo.size) return archivo; // ya era liviana
    return new File([blob], archivo.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
  } catch {
    return archivo;
  }
}

function FotosHabitacion({ habitacion, onCerrar, onCambio }) {
  const [fotos, setFotos] = useState(habitacion.fotos || []);
  const [descripcion, setDescripcion] = useState("");
  const [mensaje, setMensaje] = useState(null);
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    const esc = (e) => e.key === "Escape" && !ocupado && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onCerrar, ocupado]);

  async function refrescar() {
    const h = await api(`/api/habitaciones/${habitacion.id}/`);
    setFotos(h.fotos);
    onCambio();
  }

  async function subir(e) {
    const archivos = Array.from(e.target.files || []);
    e.target.value = "";
    if (!archivos.length) return;
    setOcupado(true);
    setMensaje(null);
    const fallos = [];
    let subidas = 0;
    for (const original of archivos) {
      const archivo = await reducirFoto(original);
      const fd = new FormData();
      fd.append("archivo", archivo, archivo.name);
      if (descripcion.trim()) fd.append("descripcion", descripcion.trim());
      try {
        await api(`/api/habitaciones/${habitacion.id}/fotos/`, { metodo: "POST", cuerpo: fd });
        subidas += 1;
      } catch (err) {
        fallos.push(`${original.name}: ${err.message}`);
      }
    }
    try { await refrescar(); } catch { /* la lista se actualiza al reabrir */ }
    setDescripcion("");
    setOcupado(false);
    setMensaje(fallos.length
      ? { tipo: "danger", texto: `${subidas ? `${subidas} subida(s). ` : ""}No se pudo subir: ${fallos.join(" ")}` }
      : { tipo: "success", texto: subidas === 1 ? "Foto subida." : `${subidas} fotos subidas.` });
  }

  async function accion(ejecutar, exito) {
    setOcupado(true);
    setMensaje(null);
    try {
      await ejecutar();
      await refrescar();
      setMensaje({ tipo: "success", texto: exito });
    } catch (err) {
      setMensaje({ tipo: "danger", texto: err.message });
    } finally {
      setOcupado(false);
    }
  }

  const eliminar = (f) => window.confirm("¿Eliminar esta foto? No se puede deshacer.")
    && accion(() => api(`/api/habitaciones/${habitacion.id}/fotos/${f.id}/`, { metodo: "DELETE" }), "Foto eliminada.");
  const hacerPrincipal = (f) => accion(() => api(`/api/habitaciones/${habitacion.id}/fotos/${f.id}/principal/`, { metodo: "POST" }), "Esa foto ahora es la principal.");

  return (
    <div className="modal d-block modal-fondo" role="dialog" aria-modal="true" aria-labelledby="fotos-titulo">
      <div className="modal-dialog modal-lg modal-dialog-scrollable">
        <div className="modal-content">
          <div className="modal-header">
            <h2 className="modal-title fs-5" id="fotos-titulo">Fotos de la habitación {habitacion.numero}</h2>
            <button type="button" className="btn-close" aria-label="Cerrar" onClick={onCerrar} disabled={ocupado} />
          </div>
          <div className="modal-body">
            {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
            {!habitacion.disponible && (
              <Alerta tipo="warning">Esta habitación está marcada como no disponible: no se publica en el sitio y sus fotos no se verán hasta que la marque como disponible.</Alerta>
            )}

            <div className="border rounded p-3 mb-3 bg-light">
              <div className="mb-2">
                <label className="form-label" htmlFor="foto-desc">Descripción de la foto (opcional)</label>
                <input id="foto-desc" className="form-control" maxLength={120} value={descripcion} onChange={(e) => setDescripcion(e.target.value)}
                       placeholder="Ej.: Cama matrimonial con ventana al jardín" disabled={ocupado} aria-describedby="foto-desc-ayuda" />
                <div className="form-text" id="foto-desc-ayuda">La leen los lectores de pantalla y aparece si la imagen no carga. Se aplica a las fotos que suba ahora.</div>
              </div>
              <label className="form-label" htmlFor="foto-archivo">Agregar fotos (JPG o PNG; puede elegir varias)</label>
              <input id="foto-archivo" type="file" className="form-control" accept="image/jpeg,image/png" multiple onChange={subir} disabled={ocupado || fotos.length >= 12} />
              <div className="form-text">Hasta 12 fotos por habitación. Se optimizan solas para que el sitio cargue rápido, y se elimina la ubicación GPS que guardan los celulares.</div>
              {ocupado && <Cargando texto="Procesando…" />}
            </div>

            {!fotos.length ? (
              <p className="text-secondary text-center py-4 mb-0">Esta habitación aún no tiene fotos. Las habitaciones con fotos reciben más reservas.</p>
            ) : (
              <div className="row g-3">
                {fotos.map((f, i) => (
                  <div className="col-6 col-md-4" key={f.id}>
                    <div className="card h-100">
                      <div className="ratio ratio-4x3 bg-light">
                        <img src={`${f.url}?w=480`} alt={f.descripcion || `Foto ${i + 1} de la habitación ${habitacion.numero}`} style={{ objectFit: "cover" }} loading="lazy" />
                      </div>
                      <div className="card-body p-2 small">
                        {i === 0 && <span className="badge text-bg-primary me-1">Principal</span>}
                        <span className="text-secondary">{f.descripcion || "Sin descripción"}</span>
                      </div>
                      <div className="card-footer p-2 d-flex gap-1 flex-wrap">
                        {i > 0 && <button className="btn btn-sm btn-outline-primary" onClick={() => hacerPrincipal(f)} disabled={ocupado}>Hacer principal</button>}
                        <button className="btn btn-sm btn-outline-danger ms-auto" onClick={() => eliminar(f)} disabled={ocupado}>Eliminar</button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="modal-footer">
            <button type="button" className="btn btn-primary" onClick={onCerrar} disabled={ocupado}>Listo</button>
          </div>
        </div>
      </div>
    </div>
  );
}
