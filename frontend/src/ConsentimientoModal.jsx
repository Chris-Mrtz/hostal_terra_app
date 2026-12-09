import React, { useEffect, useRef } from "react";
import { HOSTAL, PRIVACIDAD } from "./publico/contenido.js";

// Texto único de privacidad: lo muestran este cuadro y la página /privacidad.
export function TextoPrivacidad({ Titulo }) {
  return (
    <>
      {PRIVACIDAD.map((s) => (
        <section key={s.titulo}>
          <Titulo>{s.titulo}</Titulo>
          <p>{s.texto}</p>
        </section>
      ))}
      <p>Para ejercer sus derechos escriba a <a href={`mailto:${HOSTAL.email}`}>{HOSTAL.email}</a> o consulte en recepción.</p>
    </>
  );
}

export default function ConsentimientoModal({ modo = "web", onCerrar }) {
  const ref = useRef(null);

  useEffect(() => {
    const dialogo = ref.current;
    if (dialogo && !dialogo.open) dialogo.showModal();
    return () => { if (dialogo?.open) dialogo.close(); };
  }, []);

  return (
    <dialog
      ref={ref}
      className={`tp-consentimiento${modo === "panel" ? " tp-consentimiento-panel" : ""}`}
      aria-labelledby="r-consentimiento-titulo"
      onClose={onCerrar}
      onClick={(e) => { if (e.target === ref.current) ref.current.close(); }}
      onKeyDown={(e) => { if (e.key === "Escape") e.stopPropagation(); }}
    >
      <div className="tp-consentimiento-cuerpo">
        <header className="tp-consentimiento-cab">
          <div>
            <p className="tp-consentimiento-etiqueta">Protección de sus datos personales</p>
            <h2 id="r-consentimiento-titulo">Consentimiento informado</h2>
          </div>
          <button type="button" className="tp-consentimiento-cerrar" onClick={() => ref.current?.close()} autoFocus>
            Cerrar
          </button>
        </header>
        <div className="tp-consentimiento-texto">
          <TextoPrivacidad Titulo="h3" />
          <p className="tp-consentimiento-nota">
            {modo === "panel"
              ? "Este cuadro es informativo: no registra la aceptación en nombre del huésped. El huésped debe otorgar y registrar su consentimiento antes del check-in."
              : "Cerrar este cuadro no marca la casilla. Para enviar la solicitud debe aceptar el consentimiento."}
          </p>
        </div>
        <footer className="tp-consentimiento-pie">
          <button
            type="button"
            className={modo === "panel" ? "btn btn-primary" : "tp-btn"}
            onClick={() => ref.current?.close()}
          >
            Entendido
          </button>
        </footer>
      </div>
    </dialog>
  );
}
