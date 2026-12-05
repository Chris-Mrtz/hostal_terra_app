import React, { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { clp } from "../fechas.js";
import { fechaHora } from "../formatos.js";
import { Alerta, Cargando, Casilla, Entrada, Modal, Paginacion, Selector, useDebounce, useEnvio, useListado } from "./crud.jsx";

// Servicios secundarios (RF-10, RF-12, HU-08): punto de venta, solicitudes del huésped, arriendos por devolver,
// historial y catálogo. La recepcionista vende y atiende solicitudes; solo la administradora edita el catálogo.
// Las reglas (stock, transiciones, permisos) las aplica el servidor; aquí solo se muestran sus mensajes.

export const CATEGORIAS = [["ARTESANIA", "Artesanía"], ["CAMPING", "Camping"], ["CAFETERIA", "Cafetería"]];
const NOMBRE_CATEGORIA = Object.fromEntries(CATEGORIAS);
const NOMBRE_TIPO = { VENTA: "Venta", ARRIENDO: "Arriendo", SOLICITUD_HUESPED: "Solicitud del huésped" };
const ESTADOS = [["PENDIENTE", "Pendiente"], ["CONFIRMADO", "Confirmado"], ["DEVUELTO", "Devuelto"], ["RECHAZADO", "Rechazado"]];
const NOMBRE_ESTADO = Object.fromEntries(ESTADOS);
const INSIGNIA_ESTADO = { PENDIENTE: "text-bg-warning", CONFIRMADO: "text-bg-success", DEVUELTO: "text-bg-secondary", RECHAZADO: "text-bg-danger" };

const PESTANAS = [
  ["venta", "Punto de venta"],
  ["solicitudes", "Solicitudes"],
  ["arriendos", "Arriendos por devolver"],
  ["historial", "Historial"],
  ["catalogo", "Catálogo"],
];

export default function Servicios({ esAdmin, onCambio }) {
  const [pestana, setPestana] = useState("venta");
  const [tick, setTick] = useState(0); // una operación actualiza el contador de solicitudes
  const cambio = () => { setTick((n) => n + 1); onCambio?.(); };
  const [nSolicitudes, setNSolicitudes] = useState(0);
  useEffect(() => {
    api("/api/consumos/", { params: { estado: "PENDIENTE", tipo_operacion: "SOLICITUD_HUESPED" } })
      .then((r) => setNSolicitudes(r.count ?? 0)).catch(() => {});
  }, [tick, pestana]);

  return (
    <section aria-labelledby="t-servicios">
      <h1 className="h4 mb-3" id="t-servicios">Servicios</h1>
      <ul className="nav nav-tabs mb-3" role="tablist">
        {PESTANAS.map(([id, texto]) => (
          <li className="nav-item" key={id} role="presentation">
            <button type="button" role="tab" aria-selected={pestana === id} className={`nav-link ${pestana === id ? "active" : ""}`} onClick={() => setPestana(id)}>
              {texto}
              {id === "solicitudes" && nSolicitudes > 0 && <span className="badge text-bg-warning ms-1" title="Solicitudes pendientes">{nSolicitudes}</span>}
            </button>
          </li>
        ))}
      </ul>
      {/* Solo hay una pestaña montada a la vez: al cambiar de pestaña sus datos se vuelven a consultar. */}
      {pestana === "venta" && <PuntoVenta onCambio={cambio} />}
      {pestana === "solicitudes" && <Solicitudes onCambio={cambio} />}
      {pestana === "arriendos" && <Arriendos onCambio={cambio} />}
      {pestana === "historial" && <Historial esAdmin={esAdmin} onCambio={cambio} />}
      {pestana === "catalogo" && <Catalogo esAdmin={esAdmin} onCambio={cambio} />}
    </section>
  );
}

// --- Punto de venta -----------------------------------------------------------------------------------------
function PuntoVenta({ onCambio }) {
  const [categoria, setCategoria] = useState("");
  const [busqueda, setBusqueda] = useState("");
  const buscar = useDebounce(busqueda);
  const [tickStock, setTickStock] = useState(0);
  const { results: productos, cargando, error } = useListado("/api/servicios/", { activo: "true", categoria, search: buscar, ordering: "nombre_producto", _: tickStock });
  const { results: enCasa } = useListado("/api/reservas/", { estado_reserva: "CHECKIN", ordering: "fecha_inicio" });
  const [destino, setDestino] = useState(""); // id de reserva | "DIRECTA"
  const [lineas, setLineas] = useState([]); // {servicio, cantidad, tipo}
  const [mensaje, setMensaje] = useState(null);
  const [enviando, setEnviando] = useState(false);

  const total = lineas.reduce((s, l) => s + Number(l.servicio.precio_unitario) * l.cantidad, 0);
  const reservado = (id) => lineas.filter((l) => l.servicio.id === id).reduce((s, l) => s + l.cantidad, 0);

  function agregar(p) {
    setMensaje(null);
    setLineas((ls) => {
      const tipo = p.categoria === "CAMPING" ? "ARRIENDO" : "VENTA"; // el equipo de camping suele arrendarse
      const i = ls.findIndex((l) => l.servicio.id === p.id && l.tipo === tipo);
      if (i >= 0) return ls.map((l, j) => (j === i ? { ...l, cantidad: l.cantidad + 1 } : l));
      return [...ls, { servicio: p, cantidad: 1, tipo }];
    });
  }
  const cambiarLinea = (i, k, v) => setLineas((ls) => ls.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  const quitar = (i) => setLineas((ls) => ls.filter((_, j) => j !== i));

  async function registrar() {
    if (!destino) return setMensaje({ tipo: "warning", texto: "Elija a qué reserva se carga o marque venta directa." });
    setEnviando(true);
    setMensaje(null);
    const fallos = [];
    const pendientes = [];
    let hechas = 0;
    // Una operación por línea: si una falla (p. ej. stock insuficiente), las demás se registran igual.
    for (const l of lineas) {
      try {
        await api("/api/consumos/", {
          metodo: "POST",
          cuerpo: { servicio: l.servicio.id, cantidad: Number(l.cantidad), tipo_operacion: l.tipo, reserva: destino === "DIRECTA" ? null : Number(destino), confirmar: true },
        });
        hechas += 1;
      } catch (e) {
        fallos.push(`${l.servicio.nombre_producto}: ${e.message}`);
        pendientes.push(l);
      }
    }
    setLineas(pendientes);
    setEnviando(false);
    if (hechas) { onCambio(); setTickStock((n) => n + 1); } // el stock mostrado se vuelve a consultar
    setMensaje(fallos.length
      ? { tipo: "danger", texto: `${hechas ? `${hechas} operación(es) registrada(s). ` : ""}No se registró: ${fallos.join(" ")}` }
      : { tipo: "success", texto: destino === "DIRECTA" ? `Venta directa registrada por ${clp(total)}. Cóbrela al momento.` : `${hechas} operación(es) cargada(s) a la cuenta de la reserva.` });
  }

  return (
    <div className="row g-3">
      <div className="col-lg-6 col-xl-7">
        <div className="d-flex flex-wrap gap-2 mb-2">
          <input className="form-control" style={{ maxWidth: 260 }} placeholder="Buscar producto…" aria-label="Buscar producto" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
          <div className="btn-group" role="group" aria-label="Categoría">
            {[["", "Todas"], ...CATEGORIAS].map(([v, t]) => (
              <button key={v} type="button" className={`btn btn-sm ${categoria === v ? "btn-primary" : "btn-outline-primary"}`} onClick={() => setCategoria(v)}>{t}</button>
            ))}
          </div>
        </div>
        {error && <Alerta>No se pudo cargar el catálogo: {error}</Alerta>}
        <div className="row g-2">
          {productos.map((p) => {
            const libre = p.stock_disponible - reservado(p.id);
            return (
              <div className="col-6 col-md-4" key={p.id}>
                <button type="button" className="card h-100 w-100 text-start p-0 border" onClick={() => agregar(p)} disabled={libre <= 0}
                        aria-label={`Agregar ${p.nombre_producto}, ${clp(p.precio_unitario)}, stock ${p.stock_disponible}`}>
                  <div className="ratio ratio-4x3 bg-light rounded-top">
                    {p.fotos?.[0] ? <img src={p.fotos[0].url} alt="" style={{ objectFit: "cover" }} loading="lazy" />
                      : <span className="d-flex align-items-center justify-content-center text-secondary small">{NOMBRE_CATEGORIA[p.categoria]}</span>}
                  </div>
                  <div className="card-body p-2">
                    <div className="fw-semibold small">{p.nombre_producto}</div>
                    <div className="d-flex justify-content-between small">
                      <span>{clp(p.precio_unitario)}</span>
                      <span className={libre <= 0 ? "text-danger" : libre <= 3 ? "text-warning-emphasis" : "text-secondary"}>{libre <= 0 ? "Sin stock" : `Stock ${libre}`}</span>
                    </div>
                  </div>
                </button>
              </div>
            );
          })}
          {!cargando && !productos.length && !error && <p className="text-secondary py-3">No hay productos activos con ese filtro.</p>}
        </div>
        {cargando && <Cargando />}
      </div>

      <div className="col-lg-6 col-xl-5">
        <div className="card">
          <div className="card-header fw-semibold">Operación</div>
          <div className="card-body">
            {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
            <Selector id="pos-destino" etiqueta="Cargar a" valor={destino} onCambio={setDestino}
              opciones={[["", "— Elija —"], ...enCasa.map((r) => [String(r.id), `Hab. ${r.habitacion_numero} · ${r.huesped_nombre} (${r.codigo_reserva})`]), ["DIRECTA", "Venta directa (sin reserva)"]]} />
            {!enCasa.length && <p className="small text-secondary mt-n2">No hay huéspedes con check-in en este momento.</p>}
            {destino === "DIRECTA" && <Alerta tipo="warning">La venta directa descuenta stock y cuenta en los reportes, pero su cobro no queda en el arqueo de caja: cóbrela al momento.</Alerta>}

            {!lineas.length ? <p className="text-secondary small mb-0">Toque un producto para agregarlo.</p> : (
              <table className="table table-sm align-middle">
                <thead><tr><th>Producto</th><th style={{ width: 120 }}>Tipo</th><th style={{ width: 76 }}>Cant.</th><th className="text-end">Subtotal</th><th /></tr></thead>
                <tbody>
                  {lineas.map((l, i) => (
                    <tr key={i}>
                      <td className="small">{l.servicio.nombre_producto}</td>
                      <td>
                        <select className="form-select form-select-sm" aria-label={`Tipo de operación de ${l.servicio.nombre_producto}`} value={l.tipo} onChange={(e) => cambiarLinea(i, "tipo", e.target.value)}>
                          <option value="VENTA">Venta</option><option value="ARRIENDO">Arriendo</option>
                        </select>
                      </td>
                      <td><input type="number" min="1" max={l.servicio.stock_disponible} className="form-control form-control-sm" aria-label={`Cantidad de ${l.servicio.nombre_producto}`}
                                 value={l.cantidad} onChange={(e) => cambiarLinea(i, "cantidad", Math.max(1, Number(e.target.value) || 1))} /></td>
                      <td className="text-end small">{clp(Number(l.servicio.precio_unitario) * l.cantidad)}</td>
                      <td><button type="button" className="btn btn-sm btn-link text-danger" onClick={() => quitar(i)} aria-label={`Quitar ${l.servicio.nombre_producto}`}>✕</button></td>
                    </tr>
                  ))}
                </tbody>
                <tfoot><tr><th colSpan={3}>Total</th><th className="text-end">{clp(total)}</th><th /></tr></tfoot>
              </table>
            )}
            <div className="d-flex gap-2">
              <button className="btn btn-primary flex-grow-1" disabled={!lineas.length || enviando} onClick={registrar}>{enviando ? "Registrando…" : "Registrar"}</button>
              {lineas.length > 0 && <button className="btn btn-outline-secondary" disabled={enviando} onClick={() => setLineas([])}>Vaciar</button>}
            </div>
            <p className="small text-secondary mt-2 mb-0">El arriendo repone el stock al registrar la devolución. Lo cargado a una reserva se cobra desde su cuenta.</p>
          </div>
        </div>
      </div>
    </div>
  );
}

// --- Acciones comunes sobre un consumo ---------------------------------------------------------------------
function useAccionConsumo(onHecho) {
  const [mensaje, setMensaje] = useState(null);
  const [ocupado, setOcupado] = useState(null);
  const ejecutar = async (c, accion, cuerpo, exito) => {
    setOcupado(c.id);
    setMensaje(null);
    try {
      await api(`/api/consumos/${c.id}/${accion}/`, { metodo: "POST", cuerpo });
      setMensaje({ tipo: "success", texto: exito });
      onHecho();
    } catch (e) {
      setMensaje({ tipo: "danger", texto: e.message });
    } finally {
      setOcupado(null);
    }
  };
  return { mensaje, setMensaje, ocupado, ejecutar };
}

function TablaConsumos({ filas, columnasExtra, cargando, vacio }) {
  return (
    <>
      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm table-hover align-middle mb-0">
          <thead className="table-light"><tr><th>Fecha</th><th>Producto</th><th>Reserva</th><th>Tipo</th><th className="text-end">Cant.</th><th className="text-end">Subtotal</th><th>Estado</th>{columnasExtra && <th className="text-end">Acciones</th>}</tr></thead>
          <tbody>
            {filas.map((c) => (
              <tr key={c.id}>
                <td className="small text-nowrap">{fechaHora(c.fecha_solicitud)}</td>
                <td>{c.servicio_nombre}</td>
                <td className="small">{c.reserva_codigo || <span className="text-secondary">Venta directa</span>}</td>
                <td className="small">{NOMBRE_TIPO[c.tipo_operacion]}</td>
                <td className="text-end">{c.cantidad}</td>
                <td className="text-end">{clp(Number(c.subtotal))}</td>
                <td><span className={`badge ${INSIGNIA_ESTADO[c.estado]}`}>{NOMBRE_ESTADO[c.estado]}</span></td>
                {columnasExtra && <td className="text-end text-nowrap">{columnasExtra(c)}</td>}
              </tr>
            ))}
            {!cargando && !filas.length && <tr><td colSpan={columnasExtra ? 8 : 7} className="text-center text-secondary py-4">{vacio}</td></tr>}
          </tbody>
        </table>
      </div>
      {cargando && <Cargando />}
    </>
  );
}

function Solicitudes({ onCambio }) {
  const [pagina, setPagina] = useState(1);
  const { results, count, cargando, error, recargar } = useListado("/api/consumos/", { estado: "PENDIENTE", tipo_operacion: "SOLICITUD_HUESPED", ordering: "fecha_solicitud", page: pagina });
  const { mensaje, setMensaje, ocupado, ejecutar } = useAccionConsumo(() => { recargar(); onCambio(); });
  return (
    <>
      <p className="text-secondary small">Pedidos enviados por los huéspedes desde su portal. Al confirmar se descuenta el stock y se carga a la cuenta de la reserva.</p>
      {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      {error && <Alerta>No se pudieron cargar las solicitudes: {error}</Alerta>}
      <TablaConsumos filas={results} cargando={cargando} vacio="No hay solicitudes pendientes."
        columnasExtra={(c) => (
          <div className="btn-group btn-group-sm">
            <button className="btn btn-outline-success" disabled={ocupado === c.id} onClick={() => ejecutar(c, "confirmar", { tipo_operacion: "VENTA" }, `Solicitud de ${c.servicio_nombre} confirmada como venta.`)}>Confirmar venta</button>
            <button className="btn btn-outline-primary" disabled={ocupado === c.id} onClick={() => ejecutar(c, "confirmar", { tipo_operacion: "ARRIENDO" }, `Solicitud de ${c.servicio_nombre} confirmada como arriendo.`)}>Confirmar arriendo</button>
            <button className="btn btn-outline-danger" disabled={ocupado === c.id} onClick={() => window.confirm("¿Rechazar esta solicitud?") && ejecutar(c, "rechazar", undefined, "Solicitud rechazada.")}>Rechazar</button>
          </div>
        )} />
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
    </>
  );
}

function Arriendos({ onCambio }) {
  const [pagina, setPagina] = useState(1);
  const { results, count, cargando, error, recargar } = useListado("/api/consumos/", { estado: "CONFIRMADO", tipo_operacion: "ARRIENDO", ordering: "fecha_solicitud", page: pagina });
  const { mensaje, setMensaje, ocupado, ejecutar } = useAccionConsumo(() => { recargar(); onCambio(); });
  return (
    <>
      <p className="text-secondary small">Equipos arrendados que aún no vuelven. Registrar la devolución repone el stock.</p>
      {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      {error && <Alerta>No se pudieron cargar los arriendos: {error}</Alerta>}
      <TablaConsumos filas={results} cargando={cargando} vacio="No hay arriendos pendientes de devolución."
        columnasExtra={(c) => (
          <button className="btn btn-sm btn-outline-primary" disabled={ocupado === c.id}
                  onClick={() => window.confirm(`¿Registrar la devolución de ${c.cantidad} × ${c.servicio_nombre}?`) && ejecutar(c, "devolver", undefined, `Devolución de ${c.servicio_nombre} registrada; stock repuesto.`)}>
            Registrar devolución
          </button>
        )} />
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
    </>
  );
}

function Historial({ esAdmin, onCambio }) {
  const [pagina, setPagina] = useState(1);
  const [estado, setEstado] = useState("");
  const [tipo, setTipo] = useState("");
  const [categoria, setCategoria] = useState("");
  const { results, count, cargando, error, recargar } = useListado("/api/consumos/", { estado, tipo_operacion: tipo, servicio__categoria: categoria, ordering: "-fecha_solicitud", page: pagina });
  const [mensaje, setMensaje] = useState(null);
  const filtro = (set) => (v) => { set(v); setPagina(1); };

  async function eliminar(c) {
    if (!window.confirm("¿Eliminar este registro? Solo se pueden eliminar solicitudes que no se concretaron.")) return;
    try {
      await api(`/api/consumos/${c.id}/`, { metodo: "DELETE" });
      setMensaje({ tipo: "success", texto: "Registro eliminado." });
      recargar();
      onCambio();
    } catch (e) {
      setMensaje({ tipo: "danger", texto: e.message });
    }
  }

  return (
    <>
      <div className="row g-2 mb-2">
        <div className="col-sm-4"><Selector id="h-estado" etiqueta="Estado" valor={estado} onCambio={filtro(setEstado)} opciones={[["", "Todos"], ...ESTADOS]} /></div>
        <div className="col-sm-4"><Selector id="h-tipo" etiqueta="Tipo" valor={tipo} onCambio={filtro(setTipo)} opciones={[["", "Todos"], ...Object.entries(NOMBRE_TIPO)]} /></div>
        <div className="col-sm-4"><Selector id="h-cat" etiqueta="Categoría" valor={categoria} onCambio={filtro(setCategoria)} opciones={[["", "Todas"], ...CATEGORIAS]} /></div>
      </div>
      {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      {error && <Alerta>No se pudo cargar el historial: {error}</Alerta>}
      <TablaConsumos filas={results} cargando={cargando} vacio="Sin movimientos con esos filtros."
        columnasExtra={esAdmin ? (c) => ["PENDIENTE", "RECHAZADO"].includes(c.estado) && (
          <button className="btn btn-sm btn-outline-danger" onClick={() => eliminar(c)}>Eliminar</button>
        ) : null} />
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
    </>
  );
}

// --- Catálogo (RF-10) ---------------------------------------------------------------------------------------
const VACIO = { nombre_producto: "", categoria: "CAFETERIA", precio_unitario: "", stock_disponible: 0, activo: true };

function Catalogo({ esAdmin, onCambio }) {
  const [pagina, setPagina] = useState(1);
  const [categoria, setCategoria] = useState("");
  const [busqueda, setBusqueda] = useState("");
  const buscar = useDebounce(busqueda);
  const [editando, setEditando] = useState(null);
  const [fotosDe, setFotosDe] = useState(null);
  const [mensaje, setMensaje] = useState(null);
  const { results, count, cargando, error, recargar } = useListado("/api/servicios/", { categoria, search: buscar, ordering: "nombre_producto", page: pagina });

  async function eliminar(s) {
    if (!window.confirm(`¿Eliminar "${s.nombre_producto}"? Si ya tiene ventas no se podrá; desactívelo.`)) return;
    setMensaje(null);
    try {
      await api(`/api/servicios/${s.id}/`, { metodo: "DELETE" });
      setMensaje({ tipo: "success", texto: `"${s.nombre_producto}" eliminado.` });
      recargar();
      onCambio();
    } catch (e) {
      setMensaje({ tipo: "danger", texto: e.message });
    }
  }

  return (
    <>
      <div className="d-flex flex-wrap gap-2 justify-content-between align-items-end mb-2">
        <div className="d-flex flex-wrap gap-2">
          <input className="form-control" style={{ maxWidth: 240 }} placeholder="Buscar producto…" aria-label="Buscar producto en el catálogo" value={busqueda} onChange={(e) => { setBusqueda(e.target.value); setPagina(1); }} />
          <select className="form-select" style={{ maxWidth: 180 }} aria-label="Filtrar por categoría" value={categoria} onChange={(e) => { setCategoria(e.target.value); setPagina(1); }}>
            <option value="">Todas las categorías</option>
            {CATEGORIAS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
          </select>
        </div>
        {esAdmin && <button className="btn btn-primary" onClick={() => setEditando("nuevo")}>+ Nuevo producto</button>}
      </div>
      {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      {error && <Alerta>No se pudo cargar el catálogo: {error}</Alerta>}
      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm table-hover align-middle mb-0">
          <thead className="table-light"><tr><th>Producto</th><th>Categoría</th><th className="text-end">Precio</th><th className="text-end">Stock</th><th>Activo</th>{esAdmin && <th className="text-end">Acciones</th>}</tr></thead>
          <tbody>
            {results.map((s) => (
              <tr key={s.id} className={s.activo ? "" : "text-secondary"}>
                <td>{s.nombre_producto}</td>
                <td>{NOMBRE_CATEGORIA[s.categoria]}</td>
                <td className="text-end">{clp(Number(s.precio_unitario))}</td>
                <td className={`text-end ${s.stock_disponible === 0 ? "text-danger fw-semibold" : ""}`}>{s.stock_disponible}</td>
                <td>{s.activo ? "Sí" : "No"}</td>
                {esAdmin && (
                  <td className="text-end text-nowrap">
                    <div className="btn-group btn-group-sm">
                      <button className="btn btn-outline-primary" onClick={() => setEditando(s)} aria-label={`Editar ${s.nombre_producto}`}>Editar</button>
                      <button className="btn btn-outline-secondary" onClick={() => setFotosDe(s)} aria-label={`Fotos de ${s.nombre_producto}`}>Fotos ({s.fotos?.length || 0})</button>
                      <button className="btn btn-outline-danger" onClick={() => eliminar(s)} aria-label={`Eliminar ${s.nombre_producto}`}>Eliminar</button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
            {!cargando && !results.length && !error && <tr><td colSpan={esAdmin ? 6 : 5} className="text-center text-secondary py-4">No hay productos en el catálogo.</td></tr>}
          </tbody>
        </table>
      </div>
      {cargando && <Cargando />}
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
      {!esAdmin && <p className="small text-secondary mt-2 mb-0">Solo la administradora puede modificar el catálogo, los precios y el stock.</p>}

      {editando && esAdmin && (
        <FormularioServicio servicio={editando === "nuevo" ? null : editando} onCerrar={() => setEditando(null)}
          onGuardado={(texto) => { setEditando(null); setMensaje({ tipo: "success", texto }); recargar(); onCambio(); }} />
      )}
      {fotosDe && esAdmin && <FotosServicio servicio={fotosDe} onCerrar={() => { setFotosDe(null); recargar(); }} />}
    </>
  );
}

function FormularioServicio({ servicio, onCerrar, onGuardado }) {
  const edicion = !!servicio;
  const [f, setF] = useState(edicion ? {
    nombre_producto: servicio.nombre_producto, categoria: servicio.categoria, precio_unitario: Math.round(Number(servicio.precio_unitario)),
    stock_disponible: servicio.stock_disponible, activo: servicio.activo,
  } : VACIO);
  const { enviando, error, ejecutar } = useEnvio();
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }));
  const campo = (k) => error?.campos?.[k]?.join(" ");

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      const cuerpo = { ...f, precio_unitario: f.precio_unitario === "" ? "" : Number(f.precio_unitario), stock_disponible: Number(f.stock_disponible) };
      const r = edicion
        ? await api(`/api/servicios/${servicio.id}/`, { metodo: "PATCH", cuerpo })
        : await api("/api/servicios/", { metodo: "POST", cuerpo });
      onGuardado(`"${r.nombre_producto}" ${edicion ? "actualizado" : "creado"}.`);
    });
  }

  return (
    <Modal titulo={edicion ? `Editar ${servicio.nombre_producto}` : "Nuevo producto"} onCerrar={onCerrar} onEnviar={enviar} enviando={enviando}
           textoEnviar={edicion ? "Guardar cambios" : "Crear producto"}>
      {error && <Alerta>{error.texto}</Alerta>}
      <Entrada id="sv-nombre" etiqueta="Nombre" valor={f.nombre_producto} onCambio={set("nombre_producto")} error={campo("nombre_producto")} maxLength={120} required autoFocus />
      <Selector id="sv-cat" etiqueta="Categoría" valor={f.categoria} onCambio={set("categoria")} opciones={CATEGORIAS} error={campo("categoria")} />
      <div className="row">
        <div className="col-6"><Entrada id="sv-precio" etiqueta="Precio unitario (CLP)" tipo="number" min="0" step="1" valor={f.precio_unitario} onCambio={set("precio_unitario")} error={campo("precio_unitario")} required /></div>
        <div className="col-6"><Entrada id="sv-stock" etiqueta="Stock disponible" tipo="number" min="0" step="1" valor={f.stock_disponible} onCambio={set("stock_disponible")} error={campo("stock_disponible")} required /></div>
      </div>
      <Casilla id="sv-activo" etiqueta="Activo (visible en el punto de venta y en el portal del huésped)" marcado={f.activo} onCambio={set("activo")} />
    </Modal>
  );
}

function FotosServicio({ servicio, onCerrar }) {
  const [fotos, setFotos] = useState(servicio.fotos || []);
  const [mensaje, setMensaje] = useState(null);
  const [ocupado, setOcupado] = useState(false);
  const siguienteOrden = useMemo(() => fotos.reduce((m, f) => Math.max(m, f.orden + 1), 0), [fotos]);

  useEffect(() => {
    const esc = (e) => e.key === "Escape" && !ocupado && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onCerrar, ocupado]);

  const refrescar = async () => setFotos((await api(`/api/servicios/${servicio.id}/`)).fotos);

  async function subir(e) {
    const archivo = e.target.files?.[0];
    e.target.value = "";
    if (!archivo) return;
    setOcupado(true);
    setMensaje(null);
    const fd = new FormData();
    fd.append("archivo", archivo, archivo.name);
    fd.append("orden", String(siguienteOrden));
    try {
      await api(`/api/servicios/${servicio.id}/fotos/`, { metodo: "POST", cuerpo: fd });
      await refrescar();
      setMensaje({ tipo: "success", texto: "Foto subida." });
    } catch (err) {
      setMensaje({ tipo: "danger", texto: err.message });
    } finally {
      setOcupado(false);
    }
  }

  async function eliminar(f) {
    if (!window.confirm("¿Eliminar esta foto?")) return;
    setOcupado(true);
    try {
      await api(`/api/servicios/${servicio.id}/fotos/${f.id}/`, { metodo: "DELETE" });
      await refrescar();
      setMensaje({ tipo: "success", texto: "Foto eliminada." });
    } catch (err) {
      setMensaje({ tipo: "danger", texto: err.message });
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="modal d-block modal-fondo" role="dialog" aria-modal="true" aria-labelledby="fs-titulo">
      <div className="modal-dialog modal-lg modal-dialog-scrollable">
        <div className="modal-content">
          <div className="modal-header">
            <h2 className="modal-title fs-5" id="fs-titulo">Fotos de {servicio.nombre_producto}</h2>
            <button type="button" className="btn-close" aria-label="Cerrar" onClick={onCerrar} disabled={ocupado} />
          </div>
          <div className="modal-body">
            {mensaje && <Alerta tipo={mensaje.tipo} onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
            <label className="form-label" htmlFor="fs-archivo">Agregar foto (JPG o PNG)</label>
            <input id="fs-archivo" type="file" className="form-control mb-3" accept="image/jpeg,image/png" onChange={subir} disabled={ocupado} />
            {ocupado && <Cargando texto="Procesando…" />}
            {!fotos.length ? <p className="text-secondary text-center py-4 mb-0">Este producto aún no tiene fotos.</p> : (
              <div className="row g-3">
                {fotos.map((f, i) => (
                  <div className="col-6 col-md-4" key={f.id}>
                    <div className="card h-100">
                      <div className="ratio ratio-4x3 bg-light"><img src={f.url} alt={`Foto ${i + 1} de ${servicio.nombre_producto}`} style={{ objectFit: "cover" }} loading="lazy" /></div>
                      <div className="card-footer p-2 d-flex">
                        {i === 0 && <span className="badge text-bg-primary align-self-center">Principal</span>}
                        <button className="btn btn-sm btn-outline-danger ms-auto" onClick={() => eliminar(f)} disabled={ocupado}>Eliminar</button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {!servicio.activo && <p className="small text-secondary mt-2 mb-0">El producto está inactivo: sus fotos no se muestran fuera del panel.</p>}
          </div>
          <div className="modal-footer"><button type="button" className="btn btn-primary" onClick={onCerrar} disabled={ocupado}>Listo</button></div>
        </div>
      </div>
    </div>
  );
}
