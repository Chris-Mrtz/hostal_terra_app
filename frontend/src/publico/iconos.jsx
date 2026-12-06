import React from "react";

// Iconos de trazo del sitio público (dibujos de Lucide, licencia ISC), en línea para no sumar dependencias.
// Son decorativos: el texto de al lado da el significado.
function Trazo({ tamano = 18, children }) {
  return (
    <svg className="tp-trazo" width={tamano} height={tamano} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {children}
    </svg>
  );
}

export const Gota = () => (
  <Trazo><path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z" /></Trazo>
);
export const CalendarioCheck = () => (
  <Trazo><rect x="3" y="4" width="18" height="18" rx="2" /><path d="M16 2v4M8 2v4M3 10h18m-12 6 2 2 4-4" /></Trazo>
);
export const Porcentaje = () => (
  <Trazo><path d="M19 5 5 19" /><circle cx="6.5" cy="6.5" r="2.5" /><circle cx="17.5" cy="17.5" r="2.5" /></Trazo>
);
export const SelloCheck = () => (
  <Trazo>
    <path d="M3.85 8.62a4 4 0 0 1 4.78-4.77 4 4 0 0 1 6.74 0 4 4 0 0 1 4.78 4.78 4 4 0 0 1 0 6.74 4 4 0 0 1-4.77 4.78 4 4 0 0 1-6.75 0 4 4 0 0 1-4.78-4.77 4 4 0 0 1 0-6.76Z" />
    <path d="m9 12 2 2 4-4" />
  </Trazo>
);
export const Lupa = () => (
  <Trazo><circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" /></Trazo>
);

// Isotipo del hostal: montañas dentro de un círculo.
export function Isotipo() {
  return (
    <svg className="tp-isotipo" width="40" height="40" viewBox="0 0 40 40" fill="none" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <circle cx="20" cy="20" r="18.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M7 27 15.5 15l4.5 6.5" stroke="#FFFFFF" strokeWidth="1.8" />
      <path d="M16 27 25 13l8 14" stroke="currentColor" strokeWidth="1.8" />
      <path d="M9 27h23" stroke="#FFFFFF" strokeWidth="1.5" />
    </svg>
  );
}
