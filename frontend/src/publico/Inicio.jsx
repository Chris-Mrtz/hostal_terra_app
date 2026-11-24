import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { PaisajeHorizonte, FormBusqueda, MarcoFoto } from "./componentes.jsx";
import { ListaTipos } from "./Habitaciones.jsx";
import { COMO_RESERVAR, ESPACIOS_FOTO, ESPACIOS_FOTO_HOSTAL, FOTOS_HOSTAL, HOSTAL } from "./contenido.js";
import { useCatalogo, useTitulo } from "./usoPublico.js";

export default function Inicio() {
  useTitulo("");
  const navigate = useNavigate();
  const catalogo = useCatalogo();
  const [b, setB] = useState({ desde: "", hasta: "", huespedes: 2 });
  const maxHuespedes = catalogo.habitaciones.length ? Math.max(...catalogo.habitaciones.map((h) => h.capacidad_plazas)) : 4;

  // La búsqueda de la portada solo lleva las fechas a /reservar (que consulta la disponibilidad real).
  const buscar = () => {
    const p = new URLSearchParams();
    if (b.desde) p.set("desde", b.desde);
    if (b.hasta) p.set("hasta", b.hasta);
    p.set("huespedes", String(b.huespedes));
    navigate(`/reservar?${p}`);
  };

  return (
    <>
      <section
        className={`tp-hero tp-oscuro ${HOSTAL.fotoPortada ? "tp-hero-foto" : ""}`} aria-labelledby="t-hero"
        style={HOSTAL.fotoPortada ? { backgroundImage: `linear-gradient(180deg, rgba(42,38,80,.74), rgba(42,38,80,.9)), url("${HOSTAL.fotoPortada}")` } : undefined}
      >
        {!HOSTAL.fotoPortada && <PaisajeHorizonte />}
        <div className="tp-ancho">
          <h1 id="t-hero">Habitaciones con baño privado en Puerto Natales</h1>
          <p className="tp-bajada">Reserve directo con el hostal. Vea en el momento qué habitaciones están libres para sus fechas.</p>
          <FormBusqueda idp="h" {...b} maxHuespedes={maxHuespedes} onCambio={setB} onBuscar={buscar} />
        </div>
      </section>

      <section className="tp-seccion tp-ancho" aria-labelledby="t-hab">
        <h2 id="t-hab">Nuestras habitaciones</h2>
        <ListaTipos catalogo={catalogo} />
      </section>

      {(FOTOS_HOSTAL.length > 0 || ESPACIOS_FOTO) && (
        <section className="tp-seccion tp-ancho" style={{ paddingTop: 0 }} aria-labelledby="t-hostal">
          <h2 id="t-hostal">El hostal</h2>
          {FOTOS_HOSTAL.length > 0 ? (
            <div className={`tp-fotos-hostal tp-n${Math.min(FOTOS_HOSTAL.length, 4)}`}>
              {FOTOS_HOSTAL.slice(0, 4).map((f) => (
                <figure key={f.src}><img src={f.src} alt={f.alt} loading="lazy" decoding="async" /></figure>
              ))}
            </div>
          ) : (
            <div className={`tp-fotos-hostal tp-n${Math.min(ESPACIOS_FOTO_HOSTAL.length, 4)}`}>
              {ESPACIOS_FOTO_HOSTAL.slice(0, 4).map((etiqueta) => (
                <figure key={etiqueta}><MarcoFoto etiqueta={etiqueta} /></figure>
              ))}
            </div>
          )}
        </section>
      )}

      <section className="tp-seccion tp-ancho" style={{ paddingTop: 0 }} aria-labelledby="t-como">
        <h2 id="t-como">Cómo reservar</h2>
        <ol className="tp-pasos">
          {COMO_RESERVAR.map((p) => (
            <li key={p.titulo}>
              <h3>{p.titulo}</h3>
              <p>{p.texto}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="tp-banda tp-oscuro tp-seccion" aria-labelledby="t-donde">
        <div className="tp-ancho">
          <div>
            <h2 id="t-donde">Estamos en Puerto Natales</h2>
            <p style={{ margin: 0 }}>{HOSTAL.direccion || HOSTAL.ciudad}</p>
          </div>
          <div style={{ display: "flex", gap: ".8rem", flexWrap: "wrap" }}>
            <Link to="/ubicacion" className="tp-btn tp-btn-sec" style={{ color: "var(--tp-escarcha)", borderColor: "var(--tp-escarcha)" }}>Ver ubicación</Link>
            <Link to="/reservar" className="tp-btn tp-btn-pampa">Reservar</Link>
          </div>
        </div>
      </section>
    </>
  );
}
