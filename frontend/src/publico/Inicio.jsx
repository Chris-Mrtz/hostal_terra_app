import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { clp } from "../fechas.js";
import { PaisajeHorizonte, FormBusqueda, IconoSitio, MarcoFoto } from "./componentes.jsx";
import { ListaTipos } from "./Habitaciones.jsx";
import { COMO_RESERVAR, CONFIANZA, ESPACIOS_FOTO, ESPACIOS_FOTO_HOSTAL, FOTOS_HOSTAL, HOSTAL, PORTADA } from "./contenido.js";
import { conAncho, useCatalogo, useTitulo } from "./usoPublico.js";
import bano from "bootstrap-icons/icons/droplet.svg?raw";
import directa from "bootstrap-icons/icons/calendar2-check.svg?raw";
import comision from "bootstrap-icons/icons/percent.svg?raw";
import confirmacion from "bootstrap-icons/icons/patch-check.svg?raw";

const ICONOS = { bano, directa, comision, confirmacion };

// Foto de portada: la configurada en contenido.js o, si no hay, la principal de una habitación (la versión de
// 960 px en pantallas angostas y la original en las anchas). Es decorativa: el título ya dice lo que importa.
function FotoPortada({ habitaciones }) {
  const [fallida, setFallida] = useState("");
  const deHabitacion = habitaciones.find((h) => h.fotos?.length)?.fotos[0].url;
  const url = HOSTAL.fotoPortada || deHabitacion;
  if (!url || url === fallida) return <PaisajeHorizonte />;
  return (
    <picture className="tp-portada">
      {!HOSTAL.fotoPortada && <source media="(max-width: 960px)" srcSet={conAncho(url, 960)} />}
      <img src={url} alt="" width="1600" height="1200" decoding="async" onError={() => setFallida(url)} />
    </picture>
  );
}

export default function Inicio() {
  useTitulo("");
  const navigate = useNavigate();
  const catalogo = useCatalogo();
  const [b, setB] = useState({ desde: "", hasta: "", huespedes: 2 });
  const maxHuespedes = catalogo.habitaciones.length ? Math.max(...catalogo.habitaciones.map((h) => h.capacidad_plazas)) : 4;

  const precioMinimo = catalogo.habitaciones.length ? Math.min(...catalogo.habitaciones.map((h) => h.precio_noche)) : null;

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
      <section className="tp-hero tp-oscuro" aria-labelledby="t-hero">
        <FotoPortada habitaciones={catalogo.habitaciones} />
        <div className="tp-ancho">
          <h1 id="t-hero">{PORTADA.titulo}</h1>
          <p className="tp-bajada">{PORTADA.bajada}</p>
          {precioMinimo !== null && <p className="tp-desde">Desde <strong>{clp(precioMinimo)}</strong> por noche</p>}
          <FormBusqueda idp="h" {...b} maxHuespedes={maxHuespedes} onCambio={setB} onBuscar={buscar} />
          <ul className="tp-confianza">
            {CONFIANZA.map((c) => <li key={c.id}><IconoSitio svg={ICONOS[c.id]} />{c.texto}</li>)}
          </ul>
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
