import React, { lazy, Suspense, useEffect } from "react";
import { Route, Routes } from "react-router-dom";
import PublicoLayout from "./publico/PublicoLayout.jsx";
import Inicio from "./publico/Inicio.jsx";
import Habitaciones from "./publico/Habitaciones.jsx";
import Reservar from "./publico/Reservar.jsx";
import { Contacto, Historia, NoEncontrada, Nosotros, Privacidad, Ubicacion } from "./publico/Paginas.jsx";
import { Cargando } from "./publico/componentes.jsx";

// El panel del personal es un paquete aparte (carga diferida): quien visita el sitio público nunca lo descarga.
const AdminApp = lazy(() => import("./admin/AdminApp.jsx"));

// Segmentación público / administrador:
//  - Django decide qué página entrega: /app/... (spa.html) exige sesión y trae `sesion`; el resto (publico.html) no.
//  - Aquí, React Router reparte las rutas: /app/* es el panel; todo lo demás es el sitio público.
//  - La seguridad real está en el servidor (LoginRequiredMixin + permisos por rol de la API); esto solo ordena la interfaz.
function RutaPersonal({ sesion, children }) {
  useEffect(() => {
    if (!sesion) window.location.replace("/login/?next=/app/"); // sin datos de sesión: se pasa por el login
  }, [sesion]);
  return sesion ? children : null;
}

export default function App({ sesion }) {
  return (
    <Routes>
      <Route
        path="/app/*"
        element={(
          <RutaPersonal sesion={sesion}>
            <Suspense fallback={<Cargando texto="Cargando el panel…" />}>
              <AdminApp sesion={sesion} />
            </Suspense>
          </RutaPersonal>
        )}
      />
      <Route element={<PublicoLayout />}>
        <Route index element={<Inicio />} />
        <Route path="habitaciones" element={<Habitaciones />} />
        <Route path="reservar" element={<Reservar />} />
        <Route path="nosotros" element={<Nosotros />} />
        <Route path="historia" element={<Historia />} />
        <Route path="ubicacion" element={<Ubicacion />} />
        <Route path="contacto" element={<Contacto />} />
        <Route path="privacidad" element={<Privacidad />} />
        <Route path="*" element={<NoEncontrada />} />
      </Route>
    </Routes>
  );
}
