import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { clp } from "../fechas.js";
import { FormBusqueda, GaleriaHostal, MarcoFoto, Resenas } from "./componentes.jsx";
import { CalendarioCheck, Gota, Porcentaje, SelloCheck } from "./iconos.jsx";
import { ListaTipos } from "./Habitaciones.jsx";
import { COMO_RESERVAR, CONFIANZA, ESPACIOS_FOTO, ESPACIOS_FOTO_HOSTAL, FOTOS_HOSTAL, HOSTAL, PORTADA, RESENAS } from "./contenido.js";
import { useCatalogo, useTitulo } from "./usoPublico.js";

const ICONOS = { bano: Gota, directa: CalendarioCheck, comision: Porcentaje, confirmacion: SelloCheck };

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
        <div className="tp-ancho">
          <div className="tp-hero-texto">
            <h1 id="t-hero">{PORTADA.titulo}</h1>
            <p className="tp-bajada">{PORTADA.bajada}</p>
            {precioMinimo !== null && <p className="tp-desde">Desde <strong>{clp(precioMinimo)}</strong> CLP / noche</p>}
          </div>
          <FormBusqueda idp="h" {...b} maxHuespedes={maxHuespedes} onCambio={setB} onBuscar={buscar} />
          <ul className="tp-confianza">
            {CONFIANZA.map((c) => {
              const Icono = ICONOS[c.id];
              return <li key={c.id}><Icono />{c.texto}</li>;
            })}
          </ul>
        </div>
      </section>

      <section className="tp-ancho tp-panel" aria-labelledby="t-hab">
        <h2 id="t-hab">Nuestras habitaciones</h2>
        <ListaTipos catalogo={catalogo} />
      </section>

      {(FOTOS_HOSTAL.length > 0 || ESPACIOS_FOTO) && (
        <section className="tp-ancho tp-panel" aria-labelledby="t-hostal">
          <h2 id="t-hostal">El hostal</h2>
          {FOTOS_HOSTAL.length > 0 ? (
            <GaleriaHostal fotos={FOTOS_HOSTAL} titulo="El hostal" />
          ) : (
            <div className={`tp-fotos-hostal tp-n${Math.min(ESPACIOS_FOTO_HOSTAL.length, 4)}`}>
              {ESPACIOS_FOTO_HOSTAL.slice(0, 4).map((etiqueta) => (
                <figure key={etiqueta}><MarcoFoto etiqueta={etiqueta} /></figure>
              ))}
            </div>
          )}
        </section>
      )}

      <Resenas resenas={RESENAS} titulo="Lo que dicen quienes se han alojado" />

      <section className="tp-ancho tp-panel" aria-labelledby="t-como">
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
    </>
  );
}
