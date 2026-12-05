import React from "react";

// Icono decorativo de Bootstrap Icons. Se importa cada SVG por separado (`...svg?raw`) para no cargar la fuente
// completa; el contenido viene del paquete, nunca de datos del usuario. El nombre accesible lo da quien lo usa.
export default function Icono({ svg, className = "" }) {
  return <span className={`icono ${className}`} aria-hidden="true" dangerouslySetInnerHTML={{ __html: svg }} />;
}
