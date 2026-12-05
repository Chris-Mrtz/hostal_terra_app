import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, ErrorApi } from "../api.js";
import Calendario, { DIAS_VENTANA } from "./Calendario.jsx";
import Caja from "./Caja.jsx";
import { Alerta } from "./crud.jsx";
import PanelCuenta from "./PanelCuenta.jsx";
import PanelDisponibilidad from "./PanelDisponibilidad.jsx";
import PanelDia from "./Recepcion.jsx";
import Auditoria from "./Auditoria.jsx";
import FormularioReserva from "./FormularioReserva.jsx";
import Reportes from "./Reportes.jsx";
import Reservas from "./Reservas.jsx";
import Huespedes from "./Huespedes.jsx";
import Habitaciones from "./Habitaciones.jsx";
import Usuarios from "./Usuarios.jsx";
import Servicios from "./Servicios.jsx";
import { hoyISO, noches, sumarDias } from "../fechas.js";

const REFRESCO_MS = 60000; // "tiempo real" = consulta al cambiar filtros + refresco cada 60 s (RNF-04, sin WebSockets)
const hora = () => new Date().toLocaleTimeString("es-CL");

// Menú según rol (el servidor vuelve a validar cada permiso). Cada opción es una ruta: /app, /app/reservas, etc.
const rutaDe = (id) => (id === "calendario" ? "/app" : `/app/${id}`);
const MENU = [
  { id: "calendario", texto: "Calendario", listo: true },
  { id: "reservas", texto: "Reservas", listo: true },
  { id: "huespedes", texto: "Huéspedes", listo: true },
  { id: "habitaciones", texto: "Habitaciones", listo: true },
  { id: "servicios", texto: "Servicios", listo: true },
  { id: "caja", texto: "Caja", listo: true },
  { id: "panel", texto: "Panel del día", listo: true },
  { id: "reportes", texto: "Reportes", admin: true, listo: true },
  { id: "usuarios", texto: "Usuarios", admin: true, listo: true },
  { id: "auditoria", texto: "Auditoría", admin: true, listo: true },
];

function useCalendarioYDisponibilidad(inicio, seleccion, huespedes) {
  const [cal, setCal] = useState(null);
  const [disp, setDisp] = useState(null);
  const [errCal, setErrCal] = useState("");
  const [errDisp, setErrDisp] = useState("");
  const [cargando, setCargando] = useState(false);
  const [actualizado, setActualizado] = useState("");
  const [tick, setTick] = useState(0);
  const ctl = useRef(null);

  useEffect(() => {
    const t = setInterval(() => !document.hidden && setTick((n) => n + 1), REFRESCO_MS);
    return () => clearInterval(t);
  }, []);

  const completo = seleccion.desde && seleccion.hasta && seleccion.hasta > seleccion.desde;
  useEffect(() => {
    ctl.current?.abort();
    const c = (ctl.current = new AbortController());
    setCargando(true);
    const pedidoCal = api("/api/calendario/", { params: { desde: inicio, hasta: sumarDias(inicio, DIAS_VENTANA) }, signal: c.signal })
      .then((r) => { setCal(r); setErrCal(""); });
    const pedidoDisp = completo
      ? api("/api/disponibilidad/", { params: { desde: seleccion.desde, hasta: seleccion.hasta, huespedes }, signal: c.signal })
          .then((r) => { setDisp(r); setErrDisp(""); })
      : Promise.resolve(setDisp(null));
    Promise.allSettled([
      pedidoCal.catch((e) => e.name !== "AbortError" && setErrCal(e.message)),
      pedidoDisp.catch((e) => { if (e.name !== "AbortError") { setErrDisp(e.message); setDisp(null); } }),
    ]).then(() => { if (!c.signal.aborted) { setCargando(false); setActualizado(hora()); } });
    return () => c.abort();
  }, [inicio, seleccion.desde, seleccion.hasta, huespedes, tick, completo]);

  return { cal, disp, errCal, errDisp, cargando, actualizado, refrescar: () => setTick((n) => n + 1) };
}

// Alertas (RF-19): reservas pendientes nuevas, llegadas de hoy y solicitudes del portal. Se consultan cada 60 s
// (sin WebSockets); si aumentan las reservas pendientes, se avisa que llegó una nueva.
function useAlertas(vista) {
  const [a, setA] = useState({ llegadas: 0, pendientes: 0, solicitudes: 0 });
  const [nueva, setNueva] = useState(0);
  const previo = useRef(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => !document.hidden && setTick((n) => n + 1), REFRESCO_MS);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    Promise.all([
      api("/api/panel-dia/"),
      api("/api/reservas/", { params: { estado_reserva: "PENDIENTE" } }),
      api("/api/consumos/", { params: { estado: "PENDIENTE", tipo_operacion: "SOLICITUD_HUESPED" } }),
    ]).then(([dia, pend, sol]) => {
      const pendientes = pend.count ?? 0;
      if (previo.current != null && pendientes > previo.current) setNueva(pendientes - previo.current);
      previo.current = pendientes;
      setA({ llegadas: dia.totales.llegadas, pendientes, solicitudes: sol.count ?? 0 });
    }).catch(() => {});
  }, [vista, tick]);
  return { ...a, nueva, descartarNueva: () => setNueva(0) };
}

export default function AdminApp({ sesion }) {
  // La sección activa sale de la URL (React Router): /app → calendario, /app/reservas → reservas, etc.
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const vista = pathname.replace(/^\/app\/?/, "").split("/")[0] || "calendario";
  const [inicio, setInicio] = useState(hoyISO());
  const [seleccion, setSeleccion] = useState({ desde: null, hasta: null });
  const [huespedes, setHuespedes] = useState(2);
  const [habSugerida, setHabSugerida] = useState(null);
  const [reservando, setReservando] = useState(null);
  const [aviso, setAviso] = useState("");
  // Cuenta de una reserva abierta (panel de cobros) y resultado del último cobro online.
  const [cuentaId, setCuentaId] = useState(null);
  const [avisoCobro, setAvisoCobro] = useState(null);
  // Vuelta desde la pasarela de pago: /pagos/retorno/ redirige a /app/?cobro=...&reserva=... Se muestra el
  // resultado y se reabre la cuenta de la reserva.
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const cobro = q.get("cobro");
    if (!cobro) return;
    const textos = {
      PAGADO: ["success", "El cobro con tarjeta fue aprobado."],
      FALLIDO: ["warning", "El cobro con tarjeta no se concretó (rechazado, abandonado o vencido). No se cobró nada."],
      PENDIENTE: ["info", "El cobro con tarjeta sigue pendiente de confirmación."],
      ERROR: ["danger", q.get("detalle") || "No se pudo procesar el retorno de la pasarela de pago."],
    };
    const [tipo, texto] = textos[cobro] || textos.ERROR;
    setAvisoCobro({ tipo, texto });
    const reserva = Number(q.get("reserva"));
    // Quita ?cobro=... de la URL (sin recargar) y, si corresponde, abre Reservas con la cuenta de esa reserva.
    navigate(reserva ? rutaDe("reservas") : pathname, { replace: true });
    if (reserva) setCuentaId(reserva);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // Solicitudes de cuenta pendientes (solo la administradora): contador en el menú, se actualiza al cambiar de pestaña.
  const [pendientes, setPendientes] = useState(0);
  const [tickPend, setTickPend] = useState(0);
  useEffect(() => {
    if (!sesion.es_admin) return;
    api("/api/usuarios/", { params: { pendientes: "true" } }).then((r) => setPendientes(r.count ?? 0)).catch(() => {});
  }, [sesion.es_admin, vista, tickPend]);
  const { cal, disp, errCal, errDisp, cargando, actualizado, refrescar } = useCalendarioYDisponibilidad(inicio, seleccion, huespedes);
  const alertas = useAlertas(vista);

  // Selección en dos clics: llegada y luego salida (las noches son [llegada, salida)).
  const elegirDia = useCallback((d, habId) => {
    setAviso("");
    setSeleccion((s) => {
      if (!s.desde || s.hasta || d <= s.desde) return { desde: d, hasta: null };
      return { desde: s.desde, hasta: d };
    });
    setHabSugerida(habId);
  }, []);

  const setFecha = (cual, valor) => setSeleccion((s) => {
    const n = { ...s, [cual]: valor || null };
    if (n.desde && n.hasta && n.hasta <= n.desde) n.hasta = null;
    return n;
  });
  const mover = (dias) => setInicio((i) => (dias === 0 ? hoyISO() : sumarDias(i, dias)));

  const menu = MENU.filter((m) => !m.admin || sesion.es_admin);
  const nNoches = seleccion.desde && seleccion.hasta ? noches(seleccion.desde, seleccion.hasta) : 0;

  return (
    <>
      <nav aria-label="Secciones del panel">
        <ul className="nav nav-pills mb-3 flex-wrap gap-1">
          {menu.map((m) => (
            <li className="nav-item" key={m.id}>
              <Link to={rutaDe(m.id)} className={`nav-link text-nowrap ${vista === m.id ? "active" : ""}`} aria-current={vista === m.id ? "page" : undefined}>
                {m.texto}{!m.listo && <span className="badge text-bg-light border ms-1">próximo</span>}
                {m.id === "servicios" && alertas.solicitudes > 0 && <span className="badge text-bg-warning ms-1" title="Solicitudes de huéspedes pendientes">{alertas.solicitudes}</span>}
                {m.id === "panel" && alertas.llegadas > 0 && <span className="badge text-bg-info ms-1" title="Llegadas de hoy">{alertas.llegadas}</span>}
                {m.id === "reservas" && alertas.pendientes > 0 && <span className="badge text-bg-warning ms-1" title="Reservas pendientes de confirmar">{alertas.pendientes}</span>}
                {m.id === "usuarios" && pendientes > 0 && <span className="badge text-bg-warning ms-1" title="Cuentas pendientes de aprobación">{pendientes}</span>}
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      {alertas.nueva > 0 && (
        <Alerta tipo="info" onCerrar={alertas.descartarNueva}>
          {alertas.nueva === 1 ? "Llegó una reserva nueva pendiente de confirmar." : `Llegaron ${alertas.nueva} reservas nuevas pendientes de confirmar.`}{" "}
          <Link to={rutaDe("reservas")} onClick={alertas.descartarNueva}>Ver reservas</Link>
        </Alerta>
      )}

      {aviso && <div className="alert alert-success alert-dismissible" role="status">{aviso}<button className="btn-close" aria-label="Cerrar" onClick={() => setAviso("")} /></div>}

      {avisoCobro && <Alerta tipo={avisoCobro.tipo} onCerrar={() => setAvisoCobro(null)}>{avisoCobro.texto}</Alerta>}

      {vista === "reportes" && sesion.es_admin ? (
        <Reportes />
      ) : vista === "panel" ? (
        <PanelDia onVerCuenta={setCuentaId} onCambio={refrescar} />
      ) : vista === "auditoria" && sesion.es_admin ? (
        <Auditoria />
      ) : vista === "servicios" ? (
        <Servicios esAdmin={sesion.es_admin} />
      ) : vista === "caja" ? (
        <Caja esAdmin={sesion.es_admin} />
      ) : vista === "reservas" ? (
        <Reservas esAdmin={sesion.es_admin} onCambio={refrescar} onVerCuenta={setCuentaId} />
      ) : vista === "huespedes" ? (
        <Huespedes esAdmin={sesion.es_admin} />
      ) : vista === "habitaciones" ? (
        <Habitaciones esAdmin={sesion.es_admin} onCambio={refrescar} />
      ) : vista === "usuarios" && sesion.es_admin ? (
        <Usuarios usuarioActual={sesion.usuario} onCambio={() => setTickPend((n) => n + 1)} />
      ) : vista !== "calendario" ? (
        // Ruta desconocida o sección solo para la administradora: vuelve al calendario.
        <Navigate to="/app" replace />
      ) : (
        <>
          {errCal && <div className="alert alert-danger" role="alert">No se pudo cargar el calendario: {errCal}</div>}
          <div className="row g-3">
            <div className="col-lg-8">
              <Calendario inicio={inicio} datos={cal} seleccion={seleccion} onElegirDia={elegirDia} onMover={mover} cargando={cargando} />
            </div>
            <div className="col-lg-4">
              <PanelDisponibilidad seleccion={seleccion} huespedes={huespedes} setHuespedes={setHuespedes} setFecha={setFecha}
                disp={disp} error={errDisp} cargando={cargando} actualizado={actualizado} onRefrescar={refrescar}
                habitacionSugerida={habSugerida} onReservar={(h) => setReservando(h)} />
            </div>
          </div>
        </>
      )}

      {cuentaId && <PanelCuenta reservaId={cuentaId} esAdmin={sesion.es_admin} onCerrar={() => setCuentaId(null)} onCambio={refrescar} />}

      {reservando && (
        <FormularioReserva habitacion={reservando} desde={seleccion.desde} hasta={seleccion.hasta} noches={nNoches} huespedes={huespedes}
          onCerrar={() => setReservando(null)} onConflicto={refrescar}
          onCreada={(r) => { setReservando(null); setSeleccion({ desde: null, hasta: null }); setHabSugerida(null); refrescar(); setAviso(`Reserva ${r.codigo_reserva} creada (${r.estado_reserva.toLowerCase()}).`); }} />
      )}
    </>
  );
}
