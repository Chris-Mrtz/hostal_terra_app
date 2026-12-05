import React, { useEffect, useState } from "react";
import { clp } from "../../fechas.js";

const INSIGNIA = { PENDIENTE: "text-bg-warning", CONFIRMADO: "text-bg-success", DEVUELTO: "text-bg-secondary", RECHAZADO: "text-bg-danger" };

// Pedidos de la reserva del enlace. Se consultan al abrir la pestaña (sin refresco periódico: el portal tiene límite de peticiones).
export default function PedidosHuesped({ t, cargar }) {
  const [pedidos, setPedidos] = useState(null);
  const [error, setError] = useState("");

  function consultar() {
    setError("");
    cargar().then(setPedidos).catch((e) => setError(e.estado === 429 ? t("muchosIntentos") : e.message));
  }
  useEffect(consultar, []);

  return (
    <section>
      <div className="d-flex justify-content-end mb-2">
        <button type="button" className="btn btn-sm btn-outline-secondary" onClick={consultar}>{t("actualizar")}</button>
      </div>
      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {!pedidos && !error && <div className="text-secondary" role="status">{t("cargandoLista")}</div>}
      {pedidos && !pedidos.length && <p className="text-secondary">{t("sinPedidos")}</p>}
      <ul className="list-group">
        {(pedidos || []).map((s) => (
          <li key={s.id} className="list-group-item d-flex justify-content-between align-items-center gap-2">
            <div>
              <div className="fw-semibold">{s.cantidad} × {s.servicio_nombre}</div>
              {Number(s.subtotal) > 0 && <div className="small text-secondary">{clp(s.subtotal)}</div>}
            </div>
            <span className={`badge ${INSIGNIA[s.estado] || "text-bg-light"}`}>{t(`estadoPedido.${s.estado}`)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
