import React, { useCallback, useEffect, useRef, useState } from "react";

const LARGO_MINIMO = 60; // px de trazo: evita que un toque accidental cuente como firma

// Lienzo para firmar con el dedo o el mouse. Entrega la firma como imagen PNG (Blob) o null si se borra.
export default function FirmaCanvas({ etiqueta, textoVacio, textoBorrar, onCambio, alto = 180, invalido }) {
  const ref = useRef(null);
  const dibujando = useRef(false);
  const ultimo = useRef(null);
  const largo = useRef(0);
  const [hayFirma, setHayFirma] = useState(false);

  const preparar = useCallback(() => {
    const c = ref.current;
    const dpr = window.devicePixelRatio || 1;
    const ancho = c.clientWidth || 300;
    c.width = Math.round(ancho * dpr);
    c.height = Math.round(alto * dpr);
    const ctx = c.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.fillStyle = "#fff"; // fondo blanco: la firma se ve bien al abrir la imagen en cualquier visor
    ctx.fillRect(0, 0, ancho, alto);
    ctx.lineWidth = 2.5;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#111";
  }, [alto]);
  useEffect(() => { preparar(); }, [preparar]);

  const punto = (e) => {
    const r = ref.current.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };
  const empezar = (e) => {
    e.preventDefault();
    ref.current.setPointerCapture?.(e.pointerId);
    dibujando.current = true;
    ultimo.current = punto(e);
  };
  const mover = (e) => {
    if (!dibujando.current) return;
    e.preventDefault();
    const p = punto(e);
    const ctx = ref.current.getContext("2d");
    ctx.beginPath();
    ctx.moveTo(ultimo.current.x, ultimo.current.y);
    ctx.lineTo(p.x, p.y);
    ctx.stroke();
    largo.current += Math.hypot(p.x - ultimo.current.x, p.y - ultimo.current.y);
    ultimo.current = p;
  };
  const terminar = () => {
    if (!dibujando.current) return;
    dibujando.current = false;
    if (largo.current >= LARGO_MINIMO) {
      setHayFirma(true);
      ref.current.toBlob((b) => onCambio(b), "image/png");
    }
  };
  const borrar = () => {
    largo.current = 0;
    preparar();
    setHayFirma(false);
    onCambio(null);
  };

  return (
    <div>
      <div className={`position-relative border rounded bg-white ${invalido ? "border-danger border-2" : ""}`}>
        <canvas ref={ref} role="img" aria-label={etiqueta} style={{ width: "100%", height: alto, display: "block", touchAction: "none", cursor: "crosshair" }}
                onPointerDown={empezar} onPointerMove={mover} onPointerUp={terminar} onPointerCancel={terminar} onPointerLeave={terminar} />
        {!hayFirma && <div className="position-absolute top-50 start-50 translate-middle text-secondary" style={{ pointerEvents: "none" }}>{textoVacio}</div>}
      </div>
      <button type="button" className="btn btn-outline-secondary mt-2" onClick={borrar} disabled={!hayFirma}>{textoBorrar}</button>
    </div>
  );
}
