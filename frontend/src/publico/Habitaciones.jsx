import React from "react";
import { Link } from "react-router-dom";
import { clp } from "../fechas.js";
import { Aviso, Cargando, Galeria, GaleriaVacia } from "./componentes.jsx";
import { DESCRIPCION_TIPO, ESPACIOS_FOTO } from "./contenido.js";
import { agruparPorTipo, useCatalogo, useTitulo } from "./usoPublico.js";

// Tipos de habitación con precio y capacidad, tomados del catálogo real (/api/publico/habitaciones/).
export function ListaTipos({ catalogo, nivel: Nivel = "h3" }) {
  const { cargando, error, habitaciones, reintentar } = catalogo;
  if (cargando) return <Cargando texto="Cargando habitaciones…" />;
  if (error) {
    return (
      <>
        <Aviso tipo="error">{error}</Aviso>
        <button type="button" className="tp-btn tp-btn-sec" onClick={reintentar}>Reintentar</button>
      </>
    );
  }
  const tipos = agruparPorTipo(habitaciones);
  if (!tipos.length) return <p className="tp-tenue">Por ahora no hay habitaciones publicadas. Escríbanos desde la página de contacto.</p>;
  return (
    <div>
      {tipos.map((t) => {
        // Fotos reales si ya se subieron; si no, un espacio reservado con la misma forma (ver ESPACIOS_FOTO).
        const media = t.fotos.length ? <Galeria fotos={t.fotos} nombre={t.nombre} /> : ESPACIOS_FOTO ? <GaleriaVacia nombre={t.nombre} /> : null;
        return (
        <article className={`tp-tipo ${media ? "tp-con-fotos" : ""}`} key={t.tipo}>
          {media}
          <div className="tp-tipo-cuerpo">
            <div>
              <Nivel>{t.nombre}</Nivel>
              <p>{DESCRIPCION_TIPO[t.tipo] || ""}</p>
              <Link to={`/reservar?tipo=${t.tipo}`} className="tp-btn tp-btn-sec">Reservar {t.nombre}</Link>
            </div>
            <dl className="tp-datos">
              <dt>Precio por noche</dt>
              <dd>
                {t.desde !== t.hasta && <span className="tp-tenue">desde </span>}
                <span className="tp-precio">{clp(t.desde)}</span>
              </dd>
              <dt>Capacidad</dt>
              <dd>Hasta {t.capacidadMax} {t.capacidadMax === 1 ? "persona" : "personas"}</dd>
              <dt>Habitaciones</dt>
              <dd>{t.cantidad}</dd>
            </dl>
          </div>
        </article>
        );
      })}
    </div>
  );
}

export default function Habitaciones() {
  useTitulo("Habitaciones");
  const catalogo = useCatalogo();
  return (
    <div className="tp-ancho tp-panel">
      <div className="tp-cabecera-pagina">
        <h1>Habitaciones</h1>
        <p className="tp-tenue">Todas con baño privado. Precios en pesos chilenos, por noche.</p>
      </div>
      <ListaTipos catalogo={catalogo} nivel="h2" />
      <p style={{ margin: "2rem 0 0" }}>
        <Link to="/reservar" className="tp-btn">Consultar disponibilidad</Link>
      </p>
    </div>
  );
}
