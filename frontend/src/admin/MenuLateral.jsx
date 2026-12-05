import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import Icono from "./Icono.jsx";
import calendario from "bootstrap-icons/icons/calendar3.svg?raw";
import panel from "bootstrap-icons/icons/clipboard-check.svg?raw";
import reservas from "bootstrap-icons/icons/journal-bookmark.svg?raw";
import huespedes from "bootstrap-icons/icons/people.svg?raw";
import habitaciones from "bootstrap-icons/icons/door-closed.svg?raw";
import servicios from "bootstrap-icons/icons/bag.svg?raw";
import caja from "bootstrap-icons/icons/cash-stack.svg?raw";
import reportes from "bootstrap-icons/icons/bar-chart.svg?raw";
import usuarios from "bootstrap-icons/icons/person-gear.svg?raw";
import auditoria from "bootstrap-icons/icons/shield-check.svg?raw";
import lista from "bootstrap-icons/icons/list.svg?raw";

// Menú agrupado según rol; ocultar una opción no protege nada: el servidor vuelve a validar cada permiso.
const GRUPOS = [
  { titulo: "Recepción", opciones: [["panel", "Panel del día", panel], ["calendario", "Calendario", calendario], ["reservas", "Reservas", reservas], ["huespedes", "Huéspedes", huespedes]] },
  { titulo: "Operación", opciones: [["habitaciones", "Habitaciones", habitaciones], ["servicios", "Servicios", servicios], ["caja", "Caja", caja]] },
  { titulo: "Administración", soloAdmin: true, opciones: [["reportes", "Reportes", reportes], ["usuarios", "Usuarios", usuarios], ["auditoria", "Auditoría", auditoria]] },
];

// /app abre el calendario a la administradora y el panel del día a recepción.
export const seccionInicial = (esAdmin) => (esAdmin ? "calendario" : "panel");
export const rutaDe = (id, esAdmin) => (id === "calendario" && esAdmin ? "/app" : `/app/${id}`);

// Escritorio: menú lateral con texto. Tablet (<992 px): solo iconos. Móvil (<768 px): menú desplegable.
// `insignias` = { id: { n, texto } }: el número se ve y el texto completa el nombre accesible.
export default function MenuLateral({ activa, esAdmin, insignias }) {
  const [abierto, setAbierto] = useState(false);
  const boton = useRef(null);
  useEffect(() => setAbierto(false), [activa]);
  const grupos = GRUPOS.filter((g) => !g.soloAdmin || esAdmin);
  const actual = grupos.flatMap((g) => g.opciones).find(([id]) => id === activa);
  const hayAlertas = Object.values(insignias).some((i) => i.n > 0);

  const escape = (e) => {
    if (e.key !== "Escape" || !abierto) return;
    setAbierto(false);
    boton.current?.focus();
  };

  return (
    <nav className="menu-panel" aria-label="Secciones del panel" onKeyDown={escape}>
      <button ref={boton} type="button" className="btn btn-outline-primary menu-boton" aria-expanded={abierto} aria-controls="menu-secciones" onClick={() => setAbierto((v) => !v)}>
        <Icono svg={lista} />
        <span>Menú{actual ? ` · ${actual[1]}` : ""}</span>
        {hayAlertas && <span className="badge text-bg-warning ms-auto">Avisos</span>}
      </button>
      <div id="menu-secciones" className={`menu-lista ${abierto ? "abierto" : ""}`}>
        {grupos.map((g) => (
          <div className="menu-grupo" key={g.titulo}>
            <h2 className="menu-titulo">{g.titulo}</h2>
            <ul className="nav nav-pills flex-column">
              {g.opciones.map(([id, texto, svg]) => {
                const aviso = insignias[id]?.n > 0 ? insignias[id] : null;
                const nombre = aviso ? `${texto}, ${aviso.texto}: ${aviso.n}` : texto;
                return (
                  <li className="nav-item" key={id}>
                    <Link to={rutaDe(id, esAdmin)} className={`nav-link menu-enlace ${activa === id ? "active" : ""}`}
                          aria-current={activa === id ? "page" : undefined} aria-label={nombre} title={nombre} onClick={() => setAbierto(false)}>
                      <Icono svg={svg} />
                      <span className="menu-texto">{texto}</span>
                      {aviso && <span className={`badge menu-insignia ${aviso.clase || "text-bg-warning"}`}>{aviso.n}</span>}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
    </nav>
  );
}
