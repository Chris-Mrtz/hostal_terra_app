import React, { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { hoyISO } from "../fechas.js";
import { IconoSitio } from "./componentes.jsx";
import { Isotipo } from "./iconos.jsx";
import { HOSTAL, TEMPORADA_ALTA, urlComoLlegar, urlWhatsApp } from "./contenido.js";
import whatsapp from "bootstrap-icons/icons/whatsapp.svg?raw";

const ENLACES = [
  { a: "/", texto: "Inicio", fin: true },
  { a: "/habitaciones", texto: "Habitaciones" },
  { a: "/nosotros", texto: "Nosotros" },
  { a: "/historia", texto: "Historia" },
  { a: "/ubicacion", texto: "Ubicación" },
  { a: "/contacto", texto: "Contacto" },
];

// Datos del alojamiento para los buscadores (schema.org), tomados de contenido.js. Los campos vacíos se omiten y
// no se publican calificaciones ni reseñas.
function datosEstructurados() {
  return {
    "@context": "https://schema.org",
    "@type": "Hostel",
    name: HOSTAL.nombre,
    url: `${window.location.origin}/`,
    address: {
      "@type": "PostalAddress", streetAddress: HOSTAL.calle || undefined, addressLocality: HOSTAL.localidad,
      addressRegion: HOSTAL.region, addressCountry: "CL",
    },
    email: HOSTAL.email || undefined,
    telephone: HOSTAL.telefono || undefined,
    image: HOSTAL.fotoPortada ? new URL(HOSTAL.fotoPortada, window.location.origin).href : undefined,
    checkinTime: HOSTAL.horaCheckin || undefined,
    checkoutTime: HOSTAL.horaCheckout || undefined,
    geo: HOSTAL.mapa ? { "@type": "GeoCoordinates", latitude: HOSTAL.mapa.lat, longitude: HOSTAL.mapa.lng } : undefined,
    sameAs: HOSTAL.instagram ? [HOSTAL.instagram] : undefined,
  };
}

// Marco del sitio público: cabecera, contenido (Outlet) y pie.
export default function PublicoLayout() {
  const { pathname } = useLocation();
  const [menu, setMenu] = useState(false);
  const principal = useRef(null);
  const primera = useRef(true);
  const temporadaAlta = TEMPORADA_ALTA.meses.includes(Number(hoyISO().slice(5, 7)));

  useEffect(() => {
    const etiqueta = document.createElement("script");
    etiqueta.type = "application/ld+json";
    etiqueta.textContent = JSON.stringify(datosEstructurados()); // JSON.stringify descarta los valores undefined
    document.head.appendChild(etiqueta);
    return () => etiqueta.remove();
  }, []);

  // Al cambiar de página: vuelve arriba y mueve el foco al contenido (teclado y lectores de pantalla).
  useEffect(() => {
    setMenu(false);
    if (primera.current) { primera.current = false; return; }
    window.scrollTo(0, 0);
    principal.current?.focus({ preventScroll: true });
  }, [pathname]);

  return (
    <>
      {/* Foto fija detrás de todo el sitio. Es decorativa: el contenido va encima, en paneles. */}
      {HOSTAL.fotoPortada && (
        <picture className="tp-fondo">
          <img src={HOSTAL.fotoPortada} alt="" width="1500" height="1000" fetchpriority="high" decoding="async" />
        </picture>
      )}
      <a className="tp-saltar" href="#contenido">Saltar al contenido</a>
      <header className="tp-cab tp-oscuro">
        <div className="tp-ancho">
          <Link to="/" className="tp-marca"><Isotipo />{HOSTAL.nombre}</Link>
          <button type="button" className="tp-menu-btn" aria-expanded={menu} aria-controls="tp-nav" onClick={() => setMenu((m) => !m)}>
            {menu ? "Cerrar" : "Menú"}
          </button>
          <nav id="tp-nav" className={`tp-nav ${menu ? "abierto" : ""}`} aria-label="Principal">
            {ENLACES.map((e) => <NavLink key={e.a} to={e.a} end={e.fin}>{e.texto}</NavLink>)}
            <Link to="/reservar" className="tp-btn tp-btn-acento">Reservar</Link>
          </nav>
        </div>
      </header>
      {temporadaAlta && <div className="tp-temporada"><p className="tp-ancho">{TEMPORADA_ALTA.texto}</p></div>}

      <main id="contenido" ref={principal} tabIndex={-1} style={{ outline: "none" }}>
        <Outlet />
      </main>

      <footer className={`tp-pie tp-oscuro ${HOSTAL.whatsapp ? "tp-pie-con-flotante" : ""}`}>
        <div className="tp-ancho">
          <div className="tp-pie-columnas">
            <section>
              <Link to="/" className="tp-marca"><Isotipo />{HOSTAL.nombre}</Link>
              <p>Habitaciones con baño privado en {HOSTAL.localidad}, su base para explorar las Torres del Paine.</p>
              <Link to="/reservar" className="tp-btn tp-btn-acento">Reservar</Link>
            </section>
            <nav aria-label="Secundaria">
              <h2>El sitio</h2>
              <ul className="tp-pie-enlaces">
                {ENLACES.slice(1).map((e) => <li key={e.a}><Link to={e.a}>{e.texto}</Link></li>)}
              </ul>
            </nav>
            <section>
              <h2>Visítenos</h2>
              <ul>
                {HOSTAL.direccion && <li>{HOSTAL.direccion}</li>}
                {HOSTAL.telefono && <li><a href={`tel:${HOSTAL.telefono.replace(/[^+\d]/g, "")}`}>{HOSTAL.telefono}</a></li>}
                {HOSTAL.email && <li><a href={`mailto:${HOSTAL.email}`}>{HOSTAL.email}</a></li>}
                {HOSTAL.horarioRecepcion && <li>Recepción: {HOSTAL.horarioRecepcion}</li>}
                {HOSTAL.horaCheckin && <li>Check-in desde las {HOSTAL.horaCheckin}</li>}
                {HOSTAL.horaCheckout && <li>Check-out hasta las {HOSTAL.horaCheckout}</li>}
                {HOSTAL.instagram && <li><a href={HOSTAL.instagram} target="_blank" rel="noopener noreferrer">Instagram</a></li>}
                {HOSTAL.direccion && (
                  <li><a className="tp-pie-destacado" href={urlComoLlegar(HOSTAL.direccion)} target="_blank" rel="noopener noreferrer">Cómo llegar →<span className="tp-solo-lector"> (se abre en otra pestaña)</span></a></li>
                )}
              </ul>
            </section>
          </div>
          <p className="tp-legal">
            <span>© {new Date().getFullYear()} {HOSTAL.nombre}</span>
            {/* El panel es una página aparte (otra plantilla de Django): enlace normal, no del router. */}
            <Link to="/privacidad">Política de privacidad</Link>
            <a href="/app/">Acceso del personal</a>
          </p>
        </div>
      </footer>

      {/* En /reservar se oculta en pantallas angostas para no tapar los botones de la reserva. */}
      {HOSTAL.whatsapp && (
        <a className={`tp-whatsapp ${pathname === "/reservar" ? "tp-whatsapp-reservar" : ""}`} href={urlWhatsApp(HOSTAL.whatsapp)}
           target="_blank" rel="noopener noreferrer" aria-label="Escribir por WhatsApp (se abre en otra pestaña)">
          <IconoSitio svg={whatsapp} />
        </a>
      )}
    </>
  );
}
