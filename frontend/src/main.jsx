import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "bootstrap/dist/css/bootstrap.min.css";
import "./estilos.css";
import "./publico/publico.css";
import App from "./App.jsx";

// Solo la plantilla del panel (spa.html) entrega datos de sesión. El sitio público (publico.html) no los tiene.
function leerSesion() {
  const el = document.getElementById("datos-sesion");
  if (!el) return null;
  try {
    return JSON.parse(el.textContent);
  } catch {
    return null;
  }
}

createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <App sesion={leerSesion()} />
  </BrowserRouter>
);
