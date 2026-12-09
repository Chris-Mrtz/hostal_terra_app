import React, { useEffect, useState } from "react";
import { api, ErrorApi } from "../api.js";
import { useSearchParams } from "react-router-dom";
import { Alerta, AvisoFlotante, Cargando, Casilla, ConfirmarModal, Entrada, Modal, Paginacion, Selector, SelectorHuesped, useDebounce, useEnvio, useListado } from "./crud.jsx";
import { clp, larga, noches, sumarDias } from "../fechas.js";
import { DialogoCheckin, DialogoCheckout } from "./Recepcion.jsx";
import EnlaceCheckin from "../publico/EnlaceCheckin.jsx";
import ConsentimientoModal from "../ConsentimientoModal.jsx";

const ESTADOS = [["", "Todos los estados"], ["PENDIENTE", "Pendiente"], ["CONFIRMADA", "Confirmada"], ["CHECKIN", "Check-in"], ["CHECKOUT", "Check-out"], ["CANCELADA", "Cancelada"]];
const CANALES = [["DIRECTA", "Directa"], ["WEB", "Pre-registro web"], ["BOOKING", "Booking.com"]];
const NOMBRE_CANAL = Object.fromEntries(CANALES);
const INSIGNIA = { PENDIENTE: "text-bg-warning", CONFIRMADA: "text-bg-success", CHECKIN: "text-bg-primary", CHECKOUT: "text-bg-secondary", CANCELADA: "text-bg-danger" };
const NOMBRE_ESTADO = Object.fromEntries(ESTADOS);
const EDITABLES = ["PENDIENTE", "CONFIRMADA", "CHECKIN"];

// CRUD de reservas: listar (con búsqueda, filtro y paginación), crear, editar, confirmar, cancelar y eliminar.
// Las reglas (overbooking, capacidad, transiciones de estado, quién puede borrar) las aplica el servidor.
export default function Reservas({ esAdmin, onCambio, onVerCuenta }) {
  const [parametros] = useSearchParams();
  const [busqueda, setBusqueda] = useState(() => parametros.get("buscar") || ""); // se llega así desde el calendario
  const [estado, setEstado] = useState("");
  const [canal, setCanal] = useState("");
  const [desde, setDesde] = useState("");
  const [hasta, setHasta] = useState("");
  const [pagina, setPagina] = useState(1);
  const [editando, setEditando] = useState(null); // null | "nueva" | reserva
  const [mensaje, setMensaje] = useState(null);
  const [checkin, setCheckin] = useState(null);
  const [enlaceCheckin, setEnlaceCheckin] = useState(null);
  const [checkout, setCheckout] = useState(null);
  const [porConfirmar, setPorConfirmar] = useState(null); // null | { accion: "cancelar" | "eliminar", reserva }
  const q = useDebounce(busqueda);
  const rangoInvertido = Boolean(desde && hasta && desde > hasta);
  useEffect(() => setPagina(1), [q, estado, canal, desde, hasta]);
  // Estadías con alguna noche entre "desde" y "hasta" (ambas incluidas); la API toma "hasta" como límite excluido.
  const { results, count, cargando, error, recargar } = useListado("/api/reservas/", {
    search: q, estado_reserva: estado, canal_origen: canal,
    desde: rangoInvertido ? "" : desde, hasta: rangoInvertido || !hasta ? "" : sumarDias(hasta, 1),
    ordering: "-fecha_inicio", page: pagina,
  });
  const hayFiltros = Boolean(busqueda || estado || canal || desde || hasta);
  const limpiarFiltros = () => { setBusqueda(""); setEstado(""); setCanal(""); setDesde(""); setHasta(""); };

  function trasAccion(ok) {
    setMensaje({ tipo: "success", texto: ok });
    if (results.length === 1 && pagina > 1) setPagina(pagina - 1);
    recargar();
    onCambio?.();
  }
  async function ejecutar(fn, ok) {
    setMensaje(null);
    try {
      await fn();
      trasAccion(ok);
    } catch (e) {
      if (e.name !== "AbortError") setMensaje({ tipo: "danger", texto: e.message });
    }
  }
  const confirmar = (r) => ejecutar(() => api(`/api/reservas/${r.id}/confirmar/`, { metodo: "POST" }), `Reserva ${r.codigo_reserva} confirmada.`);
  const ACCIONES = {
    cancelar: { titulo: "Cancelar reserva", boton: "Cancelar la reserva", texto: "Se liberan las fechas de la habitación.", hecho: "cancelada", ruta: (r) => `/api/reservas/${r.id}/cancelar/`, metodo: "POST" },
    eliminar: { titulo: "Eliminar reserva", boton: "Eliminar definitivamente", texto: "Esta acción no se puede deshacer.", hecho: "eliminada", ruta: (r) => `/api/reservas/${r.id}/`, metodo: "DELETE" },
  };
  const pedirConfirmacion = (accion, reserva) => { setMensaje(null); setPorConfirmar({ accion, reserva }); };
  async function confirmarPendiente() {
    const { accion, reserva } = porConfirmar;
    const a = ACCIONES[accion];
    await api(a.ruta(reserva), { metodo: a.metodo });
    setPorConfirmar(null);
    trasAccion(`Reserva ${reserva.codigo_reserva} ${a.hecho}.`);
  }

  return (
    <section aria-labelledby="t-reservas">
      <div className="d-flex flex-wrap gap-2 justify-content-between align-items-center mb-3">
        <h1 className="h4 mb-0" id="t-reservas">Reservas</h1>
        <button className="btn btn-primary" onClick={() => setEditando("nueva")}>+ Nueva reserva</button>
      </div>

      <div className="row g-2 mb-3">
        <div className="col-md-6">
          <input className="form-control" type="search" placeholder="Buscar por código, huésped o email…" aria-label="Buscar reservas"
                 value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
        </div>
        <div className="col-md-4">
          <select className="form-select" aria-label="Filtrar por estado" value={estado} onChange={(e) => setEstado(e.target.value)}>
            {ESTADOS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
          </select>
        </div>
        <div className="col-md-4">
          <select className="form-select" aria-label="Filtrar por canal" value={canal} onChange={(e) => setCanal(e.target.value)}>
            <option value="">Todos los canales</option>
            {CANALES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
          </select>
        </div>
        <div className="col-6 col-md-3">
          <div className="input-group">
            <label className="input-group-text" htmlFor="rs-desde">Desde</label>
            <input id="rs-desde" type="date" className="form-control" value={desde} onChange={(e) => setDesde(e.target.value)} />
          </div>
        </div>
        <div className="col-6 col-md-3">
          <div className="input-group">
            <label className="input-group-text" htmlFor="rs-hasta">Hasta</label>
            <input id="rs-hasta" type="date" className={`form-control ${rangoInvertido ? "is-invalid" : ""}`} value={hasta} min={desde || undefined} onChange={(e) => setHasta(e.target.value)} />
          </div>
        </div>
        {hayFiltros && <div className="col-md-2"><button className="btn btn-link" onClick={limpiarFiltros}>Limpiar filtros</button></div>}
        {rangoInvertido && <div className="col-12 small text-danger" role="alert">"Hasta" es anterior a "Desde": las fechas no se están filtrando.</div>}
      </div>

      {mensaje?.tipo === "danger" && <Alerta onCerrar={() => setMensaje(null)}>{mensaje.texto}</Alerta>}
      <AvisoFlotante aviso={mensaje?.tipo === "danger" ? null : mensaje} onCerrar={() => setMensaje(null)} />
      {error && <Alerta>No se pudieron cargar las reservas: {error}</Alerta>}

      <div className="table-responsive bg-white border rounded">
        <table className="table table-sm table-hover align-middle mb-0">
          <thead className="table-light">
            <tr><th>Código</th><th>Huésped</th><th>Hab.</th><th>Llegada</th><th>Salida</th><th className="text-end">Noches</th><th>Canal</th><th>Estado</th><th className="text-end col-acciones">Acciones</th></tr>
          </thead>
          <tbody>
            {results.map((r) => (
              <tr key={r.id}>
                <td className="text-nowrap">
                  {r.codigo_reserva}
                  {r.checkin_digital && <span className="badge text-bg-info ms-1">En línea ✓</span>}
                </td>
                <td>{r.huesped_nombre}</td>
                <td>{r.habitacion_numero}</td>
                <td className="text-nowrap">{larga(r.fecha_inicio)}</td>
                <td className="text-nowrap">{larga(r.fecha_fin)}</td>
                <td className="text-end">{r.noches}</td>
                <td>{NOMBRE_CANAL[r.canal_origen] || r.canal_origen}</td>
                <td><span className={`badge ${INSIGNIA[r.estado_reserva]}`}>{NOMBRE_ESTADO[r.estado_reserva]}</span></td>
                <td>
                  <div className="acciones justify-content-end">
                    {onVerCuenta && <button className="btn btn-outline-secondary" onClick={() => onVerCuenta(r.id)} aria-label={`Cuenta de la reserva ${r.codigo_reserva}`}>Cuenta</button>}
                    {EDITABLES.includes(r.estado_reserva) && <button className="btn btn-outline-primary" onClick={() => setEditando(r)} aria-label={`Editar reserva ${r.codigo_reserva}`}>Editar</button>}
                    {r.estado_reserva === "PENDIENTE" && <button className="btn btn-outline-success" onClick={() => confirmar(r)} aria-label={`Confirmar reserva ${r.codigo_reserva}`}>Confirmar</button>}
                    {["PENDIENTE", "CONFIRMADA"].includes(r.estado_reserva) && <button className="btn btn-outline-success" onClick={() => setCheckin(r)} aria-label={`Check-in de la reserva ${r.codigo_reserva}`}>Check-in</button>}
                    {["PENDIENTE", "CONFIRMADA"].includes(r.estado_reserva) && (
                      <button className="btn btn-outline-info" onClick={() => setEnlaceCheckin(r)} aria-label={`Check-in en línea de la reserva ${r.codigo_reserva}`}>
                        Enlace
                      </button>
                    )}
                    {r.estado_reserva === "CHECKIN" && <button className="btn btn-outline-primary" onClick={() => setCheckout(r)} aria-label={`Check-out de la reserva ${r.codigo_reserva}`}>Check-out</button>}
                    {["PENDIENTE", "CONFIRMADA"].includes(r.estado_reserva) && <button className="btn btn-outline-warning accion-separada" onClick={() => pedirConfirmacion("cancelar", r)} aria-label={`Cancelar reserva ${r.codigo_reserva}`}>Cancelar</button>}
                    {esAdmin && r.estado_reserva === "CANCELADA" && <button className="btn btn-outline-danger accion-separada" onClick={() => pedirConfirmacion("eliminar", r)} aria-label={`Eliminar reserva ${r.codigo_reserva}`}>Eliminar</button>}
                  </div>
                </td>
              </tr>
            ))}
            {!cargando && !results.length && !error && <tr><td colSpan={9} className="text-center text-secondary py-4">No hay reservas con esos filtros.</td></tr>}
          </tbody>
        </table>
      </div>
      {cargando && <Cargando />}
      <Paginacion pagina={pagina} total={count} onCambiar={setPagina} />
      {!esAdmin && <p className="small text-secondary mt-2 mb-0">Solo la administradora puede eliminar reservas (únicamente las canceladas).</p>}

      {porConfirmar && (
        <ConfirmarModal titulo={`${ACCIONES[porConfirmar.accion].titulo} ${porConfirmar.reserva.codigo_reserva}`}
          textoConfirmar={ACCIONES[porConfirmar.accion].boton} onConfirmar={confirmarPendiente} onCerrar={() => setPorConfirmar(null)}>
          <p className="mb-1"><strong>{porConfirmar.reserva.huesped_nombre}</strong> · Hab. {porConfirmar.reserva.habitacion_numero} · {larga(porConfirmar.reserva.fecha_inicio)} → {larga(porConfirmar.reserva.fecha_fin)}</p>
          <p className="mb-0">{ACCIONES[porConfirmar.accion].texto}</p>
        </ConfirmarModal>
      )}
      {checkin && <DialogoCheckin reserva={checkin} onCerrar={() => setCheckin(null)}
        onListo={(texto, tipo = "success") => { setCheckin(null); setMensaje({ tipo, texto }); recargar(); onCambio?.(); }} />}
      {enlaceCheckin && <EnlaceCheckin reservaId={enlaceCheckin.id} codigo={enlaceCheckin.codigo_reserva}
        onCerrar={() => setEnlaceCheckin(null)} onCambio={() => { recargar(); onCambio?.(); }} />}
      {checkout && <DialogoCheckout reserva={checkout} onCerrar={() => setCheckout(null)} onVerCuenta={onVerCuenta}
        onListo={(texto, tipo = "success") => { setCheckout(null); setMensaje({ tipo, texto }); recargar(); onCambio?.(); }} />}

      {editando && (
        <FormularioReservaCrud reserva={editando === "nueva" ? null : editando} onCerrar={() => setEditando(null)}
          onGuardado={(texto, tipo = "success") => { setEditando(null); setMensaje({ tipo, texto }); recargar(); onCambio?.(); }} />
      )}
    </section>
  );
}

function FormularioReservaCrud({ reserva, onCerrar, onGuardado }) {
  const edicion = !!reserva;
  const alojado = reserva?.estado_reserva === "CHECKIN"; // con el huésped alojado solo cambian la salida y la cantidad
  const [huesped, setHuesped] = useState(reserva ? { id: reserva.huesped, etiqueta: reserva.huesped_nombre } : null);
  const [f, setF] = useState({
    habitacion: reserva?.habitacion ?? "", fecha_inicio: reserva?.fecha_inicio ?? "", fecha_fin: reserva?.fecha_fin ?? "",
    cantidad_huespedes: reserva?.cantidad_huespedes ?? 2, canal_origen: reserva?.canal_origen ?? "DIRECTA",
  });
  const [confirmarAlCrear, setConfirmarAlCrear] = useState(true);
  const [mostrarConsentimiento, setMostrarConsentimiento] = useState(false);
  const [habitaciones, setHabitaciones] = useState([]);
  const { enviando, error, ejecutar } = useEnvio();
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }));
  const campo = (k) => error?.campos?.[k]?.join(" ");

  useEffect(() => {
    api("/api/habitaciones/", { params: { ordering: "numero" } }).then((r) => setHabitaciones(r.results || r)).catch(() => {});
  }, []);

  const hab = habitaciones.find((h) => String(h.id) === String(f.habitacion));
  const n = f.fecha_inicio && f.fecha_fin && f.fecha_fin > f.fecha_inicio ? noches(f.fecha_inicio, f.fecha_fin) : 0;
  const opcionesHab = [["", "Seleccione una habitación…"], ...habitaciones.map((h) => [
    h.id, `Hab. ${h.numero} · ${h.tipo_habitacion === "DOBLE" ? "Doble" : "Matrimonial"} · ${h.capacidad_plazas} pers. · ${clp(h.precio_noche)}${h.disponible ? "" : " (no disponible)"}`,
    !h.disponible && String(h.id) !== String(reserva?.habitacion),
  ])];

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      if (!huesped) throw new ErrorApi(400, { huesped: "Elija un huésped." });
      if (!f.habitacion) throw new ErrorApi(400, { habitacion: "Elija una habitación." });
      const cuerpo = {
        huesped: huesped.id, habitacion: Number(f.habitacion), fecha_inicio: f.fecha_inicio, fecha_fin: f.fecha_fin,
        cantidad_huespedes: Number(f.cantidad_huespedes), canal_origen: f.canal_origen,
      };
      if (edicion) {
        const parcial = alojado ? { fecha_fin: f.fecha_fin, cantidad_huespedes: Number(f.cantidad_huespedes) } : cuerpo;
        const r = await api(`/api/reservas/${reserva.id}/`, { metodo: "PATCH", cuerpo: parcial });
        onGuardado(`Reserva ${r.codigo_reserva} actualizada.`);
        return;
      }
      const creada = await api("/api/reservas/", { metodo: "POST", cuerpo });
      if (!confirmarAlCrear) return onGuardado(`Reserva ${creada.codigo_reserva} creada (pendiente).`);
      try {
        const final = await api(`/api/reservas/${creada.id}/confirmar/`, { metodo: "POST" });
        onGuardado(`Reserva ${final.codigo_reserva} creada y confirmada.`);
      } catch (err) { // la reserva ya existe: no se reintenta la creación
        onGuardado(`Reserva ${creada.codigo_reserva} creada como pendiente, pero no se pudo confirmar: ${err.message}`, "warning");
      }
    });
  }

  return (
    <>
      <Modal titulo={edicion ? `Editar reserva ${reserva.codigo_reserva}` : "Nueva reserva"} onCerrar={onCerrar} onEnviar={enviar}
             enviando={enviando} textoEnviar={edicion ? "Guardar cambios" : "Crear reserva"} grande>
      {error && <Alerta>{error.texto}</Alerta>}
      {alojado && <Alerta tipo="info">Con el huésped alojado solo se puede cambiar la fecha de salida y la cantidad de huéspedes.</Alerta>}

      {!edicion && (
        <div className="alert alert-info py-2">
          El consentimiento del huésped se registra antes del check-in.{" "}
          <button type="button" className="btn btn-link p-0 align-baseline" onClick={() => setMostrarConsentimiento(true)}>
            Leer consentimiento informado
          </button>
        </div>
      )}

      <h3 className="fs-6">Huésped</h3>
      <SelectorHuesped valor={huesped} onCambio={setHuesped} deshabilitado={alojado} error={campo("huesped")} />

      <div className="row">
        <div className="col-md-6">
          <Selector id="rv-hab" etiqueta="Habitación" valor={f.habitacion} onCambio={set("habitacion")} opciones={opcionesHab}
                    error={campo("habitacion")} disabled={alojado} />
        </div>
        <div className="col-md-6">
          <Selector id="rv-canal" etiqueta="Canal de origen" valor={f.canal_origen} onCambio={set("canal_origen")} opciones={CANALES}
                    error={campo("canal_origen")} disabled={alojado} />
        </div>
        <div className="col-md-4">
          <Entrada id="rv-ini" etiqueta="Llegada" tipo="date" valor={f.fecha_inicio} onCambio={set("fecha_inicio")} error={campo("fecha_inicio")} disabled={alojado} required />
        </div>
        <div className="col-md-4">
          <Entrada id="rv-fin" etiqueta="Salida" tipo="date" valor={f.fecha_fin} onCambio={set("fecha_fin")} error={campo("fecha_fin")} required />
        </div>
        <div className="col-md-4">
          <Entrada id="rv-cant" etiqueta="Huéspedes" tipo="number" min="1" max={hab?.capacidad_plazas} valor={f.cantidad_huespedes}
                   onCambio={set("cantidad_huespedes")} error={campo("cantidad_huespedes")}
                   ayuda={hab ? `Capacidad: ${hab.capacidad_plazas}` : undefined} />
        </div>
      </div>

      {hab && n > 0 && <div className="border rounded p-2 bg-body-tertiary mb-3">{n} noche(s) × {clp(hab.precio_noche)} = <strong>{clp(hab.precio_noche * n)}</strong></div>}
      {!edicion && <Casilla id="rv-conf" etiqueta="Confirmar la reserva al crearla" marcado={confirmarAlCrear} onCambio={setConfirmarAlCrear} />}
      </Modal>
      {mostrarConsentimiento && <ConsentimientoModal modo="panel" onCerrar={() => setMostrarConsentimiento(false)} />}
    </>
  );
}
