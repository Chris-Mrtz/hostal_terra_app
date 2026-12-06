import React, { useEffect, useRef, useState } from "react";
import { hoyISO, sumarDias } from "../fechas.js";
import { Lupa } from "./iconos.jsx";
import { conAncho } from "./usoPublico.js";

// Icono decorativo (SVG de Bootstrap Icons importado con ?raw); el texto de al lado da el significado.
// No importe aquí un icono que también use el panel: el build se corta (ver vite.config.js).
export function IconoSitio({ svg }) {
  return <span className="tp-icono" aria-hidden="true" dangerouslySetInnerHTML={{ __html: svg }} />;
}

// Reseñas reales configuradas en contenido.js; con la lista vacía no se muestra nada.
export function Resenas({ resenas, titulo }) {
  if (!resenas.length) return null;
  return (
    <section className="tp-seccion tp-ancho" style={{ paddingTop: 0 }} aria-labelledby="t-resenas">
      <h2 id="t-resenas">{titulo}</h2>
      <ul className="tp-resenas">
        {resenas.map((r) => (
          <li key={`${r.autor}-${r.texto}`}>
            <figure>
              <blockquote><p>{r.texto}</p></blockquote>
              <figcaption>
                <strong>{r.autor}</strong>{r.origen && `, ${r.origen}`}
                {r.fuente && <> · <a href={r.fuente} target="_blank" rel="noopener noreferrer">Ver publicación<span className="tp-solo-lector"> de {r.autor}</span></a></>}
              </figcaption>
            </figure>
          </li>
        ))}
      </ul>
    </section>
  );
}

// Horizonte de Última Esperanza: relieve en tres capas, con las torres de la cordillera al fondo. Decorativo (aria-hidden).
// Se usa cuando la portada no tiene foto.
export function PaisajeHorizonte() {
  return (
    <svg className="tp-paisaje" viewBox="0 0 1440 300" preserveAspectRatio="none" aria-hidden="true" focusable="false">
      <path d="M0 160 L130 132 L250 150 L380 112 L500 146 L620 124 L740 150 L830 70 L850 104 L890 22 L915 84 L950 40 L985 104 L1010 96 L1100 136 L1220 116 L1340 148 L1440 126 L1440 300 L0 300 Z" fill="#1b2a38" />
      <path d="M0 200 L150 168 L260 190 L400 150 L520 186 L650 160 L780 198 L930 154 L1070 190 L1210 166 L1330 196 L1440 172 L1440 300 L0 300 Z" fill="#243747" />
      <path d="M0 248 L180 232 L360 246 L560 228 L760 246 L980 230 L1200 246 L1440 234 L1440 300 L0 300 Z" fill="#2f6f78" opacity=".55" />
    </svg>
  );
}

export function Cargando({ texto = "Cargando…" }) {
  return (
    <div className="tp-cargando" role="status">
      <span className="tp-giro" aria-hidden="true" />
      <span>{texto}</span>
    </div>
  );
}

export function Aviso({ tipo = "info", children }) {
  const clase = tipo === "error" ? "tp-aviso-error" : tipo === "atencion" ? "tp-aviso-atencion" : "";
  return (
    <div className={`tp-aviso ${clase}`} role={tipo === "error" ? "alert" : "status"}>
      <p>{children}</p>
    </div>
  );
}

// Campo de formulario con etiqueta, ayuda y error asociados (para lectores de pantalla).
export function Campo({ id, etiqueta, error, ayuda, children }) {
  return (
    <div className="tp-campo">
      <label htmlFor={id}>{etiqueta}</label>
      {children}
      {ayuda && !error && <span className="tp-ayuda" id={`${id}-ayuda`}>{ayuda}</span>}
      {error && <span className="tp-error-campo" id={`${id}-error`}>{error}</span>}
    </div>
  );
}

export const atributosCampo = (id, error, ayuda) => ({
  id,
  "aria-invalid": error ? "true" : undefined,
  "aria-describedby": error ? `${id}-error` : ayuda ? `${id}-ayuda` : undefined,
});

// Llegada, salida y huéspedes. Se usa en la portada (con botón) y en Reservar (en vivo, sin botón).
export function FormBusqueda({ idp, desde, hasta, huespedes, maxHuespedes = 4, onCambio, onBuscar, textoBoton, plana }) {
  const hoy = hoyISO();
  const cambiarLlegada = (v) => {
    const nuevo = { desde: v, hasta, huespedes };
    if (v && hasta && hasta <= v) nuevo.hasta = sumarDias(v, 1); // la salida siempre es posterior a la llegada
    onCambio(nuevo);
  };
  return (
    <form className={`tp-busqueda ${plana ? "tp-plana" : ""}`} onSubmit={(e) => { e.preventDefault(); onBuscar?.(); }}>
      <Campo id={`${idp}-desde`} etiqueta="Llegada">
        <input id={`${idp}-desde`} type="date" min={hoy} value={desde || ""} onChange={(e) => cambiarLlegada(e.target.value)} required />
      </Campo>
      <Campo id={`${idp}-hasta`} etiqueta="Salida">
        <input id={`${idp}-hasta`} type="date" min={desde ? sumarDias(desde, 1) : sumarDias(hoy, 1)} value={hasta || ""} onChange={(e) => onCambio({ desde, hasta: e.target.value, huespedes })} required />
      </Campo>
      <Contador
        id={`${idp}-huespedes`} etiqueta="Huéspedes" valor={huespedes} min={1} max={Math.max(maxHuespedes, 1)}
        onCambio={(n) => onCambio({ desde, hasta, huespedes: n })}
        ayuda={`Hasta ${Math.max(maxHuespedes, 1)} por habitación`}
      />
      {onBuscar && <button type="submit" className="tp-btn tp-btn-acento">{textoBoton || "Ver habitaciones libres"}<Lupa /></button>}
    </form>
  );
}

// Incrementador (− 2 personas +): más cómodo que una lista, sobre todo en el celular. El máximo lo fija la
// capacidad real de las habitaciones; al llegar al tope el botón "+" se deshabilita y la ayuda explica por qué.
export function Contador({ id, etiqueta, valor, min = 1, max, onCambio, ayuda }) {
  return (
    <div className="tp-campo">
      <span className="tp-etiqueta" id={`${id}-et`}>{etiqueta}</span>
      <div className="tp-contador" role="group" aria-labelledby={`${id}-et`}>
        <button type="button" aria-label="Una persona menos" disabled={valor <= min} onClick={() => onCambio(valor - 1)}>−</button>
        <output id={id} aria-live="polite">{valor} {valor === 1 ? "persona" : "personas"}</output>
        <button type="button" aria-label="Una persona más" disabled={valor >= max} onClick={() => onCambio(valor + 1)}>+</button>
      </div>
      {ayuda && <span className="tp-ayuda">{ayuda}</span>}
    </div>
  );
}

const textoAlt = (foto, nombre, i) => foto.descripcion || `${nombre}, foto ${i + 1}`;

// Galería de una habitación o tipo: foto principal (abre el visor ampliado) y miniaturas.
export function Galeria({ fotos, nombre }) {
  const [i, setI] = useState(0);
  const [visor, setVisor] = useState(false);
  if (!fotos?.length) return null;
  const k = Math.min(i, fotos.length - 1);
  const actual = fotos[k];
  return (
    <div className="tp-galeria">
      <button type="button" className="tp-galeria-principal" onClick={() => setVisor(true)} aria-label={`Ampliar: ${textoAlt(actual, nombre, k)}`}>
        <img src={conAncho(actual.url, 960)} alt={textoAlt(actual, nombre, k)} width="960" height="720" loading="lazy" decoding="async" />
        {fotos.length > 1 && <span className="tp-galeria-cuenta" aria-hidden="true">{k + 1} / {fotos.length}</span>}
      </button>
      {fotos.length > 1 && (
        <ul className="tp-miniaturas">
          {fotos.map((f, n) => (
            <li key={f.id}>
              <button type="button" aria-label={`Ver foto ${n + 1} de ${fotos.length}`} aria-current={n === k ? "true" : undefined} onClick={() => setI(n)}>
                <img src={conAncho(f.url, 480)} alt={textoAlt(f, nombre, n)} width="480" height="360" loading="lazy" decoding="async" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {visor && <VisorFotos fotos={fotos} indice={k} titulo={nombre} onCerrar={() => setVisor(false)} />}
    </div>
  );
}

// Visor ampliado con <dialog> nativo: el foco queda atrapado, Esc lo cierra y devuelve el foco al botón de origen.
// Flechas del teclado para pasar de foto.
export function VisorFotos({ fotos, indice = 0, titulo, onCerrar }) {
  const ref = useRef(null);
  const [i, setI] = useState(Math.min(indice, fotos.length - 1));
  const mover = (d) => setI((x) => (x + d + fotos.length) % fotos.length);

  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    return () => { if (d?.open) d.close(); };
  }, []);

  useEffect(() => {
    const tecla = (e) => {
      if (e.key === "ArrowRight") mover(1);
      if (e.key === "ArrowLeft") mover(-1);
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [fotos.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const foto = fotos[i];
  return (
    <dialog ref={ref} className="tp-visor" aria-label={`Fotos de ${titulo}`} onClose={onCerrar} onClick={(e) => e.target === ref.current && ref.current.close()}>
      <div className="tp-visor-cuerpo">
        <div className="tp-visor-cab">
          <p>{titulo}</p>
          <button type="button" className="tp-visor-cerrar" onClick={() => ref.current?.close()} autoFocus>Cerrar</button>
        </div>
        <div className="tp-visor-imagen">
          <img src={foto.url} alt={textoAlt(foto, titulo, i)} width="1600" height="1200" />
          {fotos.length > 1 && (
            <>
              <button type="button" className="tp-visor-flecha tp-visor-ant" onClick={() => mover(-1)} aria-label="Foto anterior">‹</button>
              <button type="button" className="tp-visor-flecha tp-visor-sig" onClick={() => mover(1)} aria-label="Foto siguiente">›</button>
            </>
          )}
        </div>
        <p className="tp-visor-pie" aria-live="polite">Foto {i + 1} de {fotos.length}{foto.descripcion ? `. ${foto.descripcion}` : ""}</p>
      </div>
    </dialog>
  );
}

// Fotos del hostal (contenido.js): mosaico en el que cada foto abre el mismo visor ampliado.
export function GaleriaHostal({ fotos, titulo }) {
  const [abierta, setAbierta] = useState(null);
  const paraVisor = fotos.map((f) => ({ id: f.src, url: f.src, descripcion: f.alt }));
  return (
    <>
      <div className={`tp-fotos-hostal tp-n${Math.min(fotos.length, 4)}`}>
        {fotos.map((f, n) => (
          <figure key={f.src}>
            <button type="button" onClick={() => setAbierta(n)} aria-label={`Ampliar: ${f.alt}`}>
              <img src={f.src} alt={f.alt} width={f.ancho || 1600} height={f.alto || 1200} loading="lazy" decoding="async" />
            </button>
          </figure>
        ))}
      </div>
      {abierta !== null && <VisorFotos fotos={paraVisor} indice={abierta} titulo={titulo} onCerrar={() => setAbierta(null)} />}
    </>
  );
}

// Espacio reservado para una foto real que aún no existe. Se oculta con ESPACIOS_FOTO = false (contenido.js).
export function MarcoFoto({ etiqueta, mini = false, className = "" }) {
  return (
    <div className={`tp-marco-foto ${mini ? "tp-mini" : ""} ${className}`} role="img" aria-label={`Foto próximamente: ${etiqueta}`}>
      <svg viewBox="0 0 48 48" width={mini ? 22 : 40} height={mini ? 22 : 40} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
        <rect x="5" y="14" width="38" height="26" rx="4" />
        <circle cx="24" cy="27" r="7" />
        <path d="M17 14l2-5h10l2 5" />
      </svg>
      {!mini && <span><strong>Foto próximamente</strong><br />{etiqueta}</span>}
    </div>
  );
}

// Galería vacía con la misma forma que la real (foto principal + tres miniaturas), para ver cómo quedará.
export function GaleriaVacia({ nombre }) {
  return (
    <div className="tp-galeria">
      <MarcoFoto etiqueta={nombre} />
      <ul className="tp-miniaturas" aria-hidden="true">
        {[0, 1, 2].map((i) => <li key={i}><MarcoFoto etiqueta={nombre} mini /></li>)}
      </ul>
    </div>
  );
}
