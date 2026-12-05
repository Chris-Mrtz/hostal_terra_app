import React, { useEffect, useState } from "react";
import { clp } from "../../fechas.js";

const CATEGORIAS = ["ARTESANIA", "CAMPING", "CAFETERIA"];
const CANTIDADES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];

// Catálogo del huésped (RF-13). El servidor decide si puede pedir y valida cada solicitud.
export default function CatalogoHuesped({ t, puedePedir, cargar, pedir }) {
  const [productos, setProductos] = useState(null);
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [enviando, setEnviando] = useState(null); // id del producto que se está pidiendo
  const [cantidades, setCantidades] = useState({});

  function consultar() {
    setError("");
    cargar().then(setProductos).catch((e) => setError(e.estado === 429 ? t("muchosIntentos") : e.message));
  }
  useEffect(consultar, []);

  async function solicitar(p) {
    setEnviando(p.id);
    setError("");
    setAviso("");
    try {
      await pedir(p.id, cantidades[p.id] || 1);
      setAviso(t("pedidoEnviado", { nombre: p.nombre_producto }));
    } catch (e) {
      setError(e.estado === 429 ? t("muchosIntentos") : e.message);
    } finally {
      setEnviando(null);
    }
  }

  return (
    <section>
      <p className="text-secondary small">{puedePedir ? t("serviciosAyuda") : t("serviciosSoloVer")}</p>
      <div aria-live="polite">
        {aviso && <div className="alert alert-success" role="status">{aviso}</div>}
        {error && (
          <div className="alert alert-danger d-flex justify-content-between align-items-center gap-2" role="alert">
            <span>{error}</span>
            {!productos && <button type="button" className="btn btn-sm btn-outline-danger" onClick={consultar}>{t("reintentar")}</button>}
          </div>
        )}
      </div>
      {!productos && !error && <div className="text-secondary" role="status">{t("cargandoLista")}</div>}
      {productos && !productos.length && <p className="text-secondary">{t("sinServicios")}</p>}
      {CATEGORIAS.map((categoria) => {
        const lista = (productos || []).filter((p) => p.categoria === categoria);
        if (!lista.length) return null;
        return (
          <div key={categoria} className="mb-3">
            <h2 className="h6 text-uppercase text-secondary">{t(`categoria.${categoria}`)}</h2>
            <div className="row g-2">
              {lista.map((p) => (
                <div className="col-6" key={p.id}>
                  <div className="card h-100">
                    {p.fotos?.[0] && <img src={p.fotos[0]} alt="" className="card-img-top" style={{ height: 120, objectFit: "cover" }} loading="lazy" />}
                    <div className="card-body p-2 d-flex flex-column">
                      <div className="fw-semibold small">{p.nombre_producto}</div>
                      <div className="mb-2">{clp(p.precio_unitario)}</div>
                      {!p.disponible && <span className="badge text-bg-secondary mt-auto align-self-start">{t("agotado")}</span>}
                      {p.disponible && puedePedir && (
                        <div className="d-flex gap-2 mt-auto">
                          <select className="form-select form-select-sm w-auto" aria-label={`${t("cantidad")}: ${p.nombre_producto}`}
                                  value={cantidades[p.id] || 1} onChange={(e) => setCantidades((c) => ({ ...c, [p.id]: Number(e.target.value) }))}>
                            {CANTIDADES.map((n) => <option key={n} value={n}>{n}</option>)}
                          </select>
                          <button type="button" className="btn btn-primary btn-sm flex-fill" disabled={enviando !== null} onClick={() => solicitar(p)}>
                            {enviando === p.id ? t("pidiendo") : t("pedir")}
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </section>
  );
}
