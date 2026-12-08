import React, { useEffect, useRef } from "react";
import { HOSTAL } from "./publico/contenido.js";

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
      aria-describedby="r-consentimiento-intro"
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
          <p id="r-consentimiento-intro">
            {HOSTAL.nombre} tratará sus datos personales para gestionar su solicitud de reserva y su estadía,
            y para cumplir las obligaciones legales de registro de huéspedes.
          </p>
          <h3>Datos que utilizamos</h3>
          <p>
            Nombre y apellidos, nacionalidad, correo electrónico, teléfono si lo proporciona y datos del documento
            de identidad. También usamos las fechas, habitación y cantidad de personas de la reserva. El número
            de documento se guarda cifrado.
          </p>
          <h3>Uso y conservación</h3>
          <p>
            Los datos se utilizan para coordinar y administrar su alojamiento y no para otros fines. Se conservan
            durante el plazo de retención aplicable y el necesario para cumplir obligaciones legales; vencido ese
            plazo, se eliminan o se anonimizan.
          </p>
          <h3>Sus derechos</h3>
          <p>
            Puede solicitar acceso, rectificación, supresión u oponerse al tratamiento de sus datos en la recepción
            del establecimiento. Este tratamiento se rige por las Leyes N° 19.628 y N° 21.719.
          </p>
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
