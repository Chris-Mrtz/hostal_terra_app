import React from "react";
import { Link } from "react-router-dom";
import { COMO_LLEGAR, HISTORIA, HOSTAL, NOSOTROS, PREGUNTAS, PRIVACIDAD, urlComoLlegar, urlWhatsApp } from "./contenido.js";
import { useTitulo } from "./usoPublico.js";

function Pagina({ titulo, bajada, children }) {
  return (
    <div className="tp-ancho tp-panel">
      <div className="tp-cabecera-pagina">
        <h1>{titulo}</h1>
        {bajada && <p className="tp-tenue">{bajada}</p>}
      </div>
      <div>{children}</div>
    </div>
  );
}

const soloDigitos = (s) => s.replace(/[^+\d]/g, "");

export function Nosotros() {
  useTitulo("Nosotros");
  return (
    <Pagina titulo="Acerca de nosotros">
      <div className="tp-texto">{NOSOTROS.map((t) => <p key={t}>{t}</p>)}</div>
      <p><Link to="/habitaciones" className="tp-btn tp-btn-sec">Ver habitaciones</Link></p>
    </Pagina>
  );
}

export function Historia() {
  useTitulo("Historia");
  return (
    <Pagina titulo="Nuestra historia">
      <div className="tp-texto">{HISTORIA.map((t) => <p key={t}>{t}</p>)}</div>
    </Pagina>
  );
}

export function Privacidad() {
  useTitulo("Política de privacidad");
  return (
    <Pagina titulo="Política de privacidad" bajada={`Cómo ${HOSTAL.nombre} trata sus datos personales.`}>
      <div className="tp-texto">
        {PRIVACIDAD.map((s) => (
          <section key={s.titulo}>
            <h2>{s.titulo}</h2>
            <p>{s.texto}</p>
          </section>
        ))}
        <p>Para ejercer sus derechos escriba a <a href={`mailto:${HOSTAL.email}`}>{HOSTAL.email}</a> o consulte en recepción.</p>
      </div>
    </Pagina>
  );
}

export function Ubicacion() {
  useTitulo("Ubicación");
  const { lat, lng } = HOSTAL.mapa || {};
  const mapa = HOSTAL.mapa && `https://www.openstreetmap.org/export/embed.html?bbox=${lng - 0.008}%2C${lat - 0.005}%2C${lng + 0.008}%2C${lat + 0.005}&layer=mapnik&marker=${lat}%2C${lng}`;
  const indicaciones = COMO_LLEGAR.filter((i) => i.texto);
  return (
    <Pagina titulo="Ubicación" bajada={HOSTAL.ciudad}>
      <div className={mapa ? "tp-dos-col" : ""}>
        <div>
          {HOSTAL.direccion
            ? <p style={{ fontSize: "1.2rem" }}>{HOSTAL.direccion}</p>
            : <p className="tp-tenue">Estamos en {HOSTAL.ciudad}. Publicaremos aquí la dirección exacta.</p>}
          {HOSTAL.horarioRecepcion && <p className="tp-tenue">Recepción: {HOSTAL.horarioRecepcion}</p>}
          <section className="tp-llegar" aria-labelledby="t-llegar">
            <h2 id="t-llegar">Cómo llegar</h2>
            {indicaciones.map((i) => (
              <div key={i.desde}>
                <h3>{i.desde}</h3>
                <p>{i.texto}</p>
              </div>
            ))}
            {indicaciones.length < COMO_LLEGAR.length && (
              <p>¿Necesita indicaciones desde el terminal de buses o el aeropuerto? <Link to="/contacto">Escríbanos</Link>.</p>
            )}
            {HOSTAL.direccion && (
              <p><a className="tp-btn" href={urlComoLlegar(HOSTAL.direccion)} target="_blank" rel="noopener noreferrer">Ver en el mapa<span className="tp-solo-lector"> (se abre en otra pestaña)</span></a></p>
            )}
          </section>
        </div>
        {mapa && <iframe className="tp-mapa" title={`Mapa de ${HOSTAL.nombre}`} src={mapa} loading="lazy" referrerPolicy="no-referrer" />}
      </div>
    </Pagina>
  );
}

export function Contacto() {
  useTitulo("Contacto");
  const hayDatos = HOSTAL.telefono || HOSTAL.whatsapp || HOSTAL.email || HOSTAL.direccion;
  return (
    <Pagina titulo="Contacto" bajada="Para consultas, estadías de más de 30 noches o cambios en una reserva.">
      <div className="tp-dos-col">
        <div>
          {hayDatos ? (
            <ul className="tp-contacto-lista">
              {HOSTAL.telefono && <li><strong>Teléfono</strong><a href={`tel:${soloDigitos(HOSTAL.telefono)}`}>{HOSTAL.telefono}</a></li>}
              {HOSTAL.whatsapp && <li><strong>WhatsApp</strong><a href={urlWhatsApp(HOSTAL.whatsapp)} target="_blank" rel="noopener noreferrer">Escribir por WhatsApp</a></li>}
              {HOSTAL.email && <li><strong>Correo</strong><a href={`mailto:${HOSTAL.email}`}>{HOSTAL.email}</a></li>}
              {HOSTAL.direccion && <li><strong>Dirección</strong>{HOSTAL.direccion}</li>}
              {HOSTAL.horarioRecepcion && <li><strong>Recepción</strong>{HOSTAL.horarioRecepcion}</li>}
              {(HOSTAL.horaCheckin || HOSTAL.horaCheckout) && (
                <li><strong>Llegada y salida</strong>{HOSTAL.horaCheckin && `Check-in desde las ${HOSTAL.horaCheckin}`}{HOSTAL.horaCheckin && HOSTAL.horaCheckout && ". "}{HOSTAL.horaCheckout && `Check-out hasta las ${HOSTAL.horaCheckout}`}</li>
              )}
              {HOSTAL.instagram && <li><strong>Instagram</strong><a href={HOSTAL.instagram} target="_blank" rel="noopener noreferrer">Ver perfil</a></li>}
            </ul>
          ) : (
            <p className="tp-tenue">Publicaremos aquí nuestros datos de contacto. Mientras tanto, puede enviar una solicitud desde la página de reservas.</p>
          )}
          <p style={{ marginTop: "1.6rem" }}><Link to="/reservar" className="tp-btn">Reservar</Link></p>
        </div>
        <div className="tp-faq">
          <h2 style={{ fontSize: "1.5rem" }}>Preguntas frecuentes</h2>
          {PREGUNTAS.map((q) => (
            <details key={q.p}>
              <summary>{q.p}</summary>
              <p>{q.r}</p>
            </details>
          ))}
        </div>
      </div>
    </Pagina>
  );
}

export function NoEncontrada() {
  useTitulo("Página no encontrada");
  return (
    <Pagina titulo="No encontramos esa página" bajada="El enlace puede estar mal escrito o la página ya no existe.">
      <p><Link to="/" className="tp-btn">Volver al inicio</Link></p>
    </Pagina>
  );
}
