import React from "react";
import { createRoot } from "react-dom/client";
import "bootstrap/dist/css/bootstrap.min.css";
import "./estilos.css";
import App from "./App.jsx";

const sesion = JSON.parse(document.getElementById("datos-sesion").textContent);
createRoot(document.getElementById("root")).render(<App sesion={sesion} />);
