import React, { useEffect, useRef, useState } from "react";
import { Campo, Lista } from "./campos.jsx";
import FirmaCanvas from "./FirmaCanvas.jsx";
import { reducirImagen, tamanoLegible } from "./imagen.js";
import { TIPOS_ARCHIVO } from "./validaciones.js";

const larga = (s) => (s ? s.split("-").reverse().join("-") : "");
const HORAS = (() => {
  const r = [];
  for (let h = 8; h <= 23; h++) for (const m of ["00", "30"]) r.push(`${String(h).padStart(2, "0")}:${m}`);
  return r;
})();

export function Bienvenida({ t, resumen }) {
  return (
    <>
      <p className="lead">{t("intro")}</p>
      <div className="border rounded p-3 bg-body-tertiary mb-3">
        <div className="fw-semibold mb-1">{t("reserva")}</div>
        <dl className="row mb-0 small">
          <dt className="col-5 fw-normal text-secondary">{t("codigo")}</dt><dd className="col-7 mb-1">{resumen.codigo_reserva}</dd>
          <dt className="col-5 fw-normal text-secondary">{t("llegada")}</dt><dd className="col-7 mb-1">{larga(resumen.fecha_inicio)}</dd>
          <dt className="col-5 fw-normal text-secondary">{t("salida")}</dt><dd className="col-7 mb-1">{larga(resumen.fecha_fin)}</dd>
          <dt className="col-5 fw-normal text-secondary">{t("habitacion")}</dt><dd className="col-7 mb-0">{resumen.habitacion}</dd>
        </dl>
      </div>
      <div className="fw-semibold mb-1">{t("necesitara")}</div>
      <ul className="mb-3">
        <li>{t("nec1")}</li><li>{t("nec2")}</li>{resumen.pide_firma && <li>{t("nec3")}</li>}
      </ul>
      <p className="small text-secondary mb-0">{t("privacidad")}</p>
    </>
  );
}

export function Datos({ t, f, set, errores }) {
  return (
    <>
      <Campo id="ck-nombres" etiqueta={t("nombres")} valor={f.nombres} onCambio={set("nombres")} error={errores.nombres} autoComplete="given-name" maxLength={100} />
      <Campo id="ck-apellidos" etiqueta={t("apellidos")} valor={f.apellidos} onCambio={set("apellidos")} error={errores.apellidos} autoComplete="family-name" maxLength={100} />
      <Campo id="ck-nacionalidad" etiqueta={t("nacionalidad")} valor={f.nacionalidad} onCambio={set("nacionalidad")} error={errores.nacionalidad} autoComplete="country-name" maxLength={60} />
      <Campo id="ck-email" etiqueta={t("email")} tipo="email" valor={f.email} onCambio={set("email")} error={errores.email} ayuda={t("emailAyuda")}
             autoComplete="email" inputMode="email" maxLength={254} />
      <Campo id="ck-telefono" etiqueta={t("telefono")} tipo="tel" valor={f.telefono} onCambio={set("telefono")} error={errores.telefono} opcional textoOpcional={t("opcional")}
             autoComplete="tel" inputMode="tel" maxLength={20} />
      <Lista id="ck-hora" etiqueta={t("horaLlegada")} valor={f.hora_llegada_estimada} onCambio={set("hora_llegada_estimada")} error={errores.hora_llegada_estimada} ayuda={t("horaAyuda")}
             opciones={[["", t("horaNose")], ...HORAS.map((h) => [h, h])]} />
    </>
  );
}

export function Documento({ t, f, set, errores, maxMb, onArchivo }) {
  const entrada = useRef(null);
  const [procesando, setProcesando] = useState(false);
  const [vista, setVista] = useState(null);

  useEffect(() => {
    if (!f.archivo?.type?.startsWith("image/")) { setVista(null); return undefined; }
    const url = URL.createObjectURL(f.archivo);
    setVista(url);
    return () => URL.revokeObjectURL(url);
  }, [f.archivo]);

  async function elegir(e) {
    const original = e.target.files?.[0];
    e.target.value = ""; // permite volver a elegir el mismo archivo
    if (!original) return;
    if (!TIPOS_ARCHIVO.includes(original.type)) return onArchivo(null, t("vArchivoTipo"));
    setProcesando(true);
    const final = await reducirImagen(original);
    setProcesando(false);
    if (final.size > maxMb * 1024 * 1024) return onArchivo(null, t("vArchivoGrande", { mb: maxMb }));
    onArchivo(final, null);
  }

  return (
    <>
      <Lista id="ck-tipo" etiqueta={t("tipoDoc")} valor={f.tipo_documento} onCambio={set("tipo_documento")} error={errores.tipo_documento}
             opciones={[["RUT", t("rut")], ["PASAPORTE", t("pasaporte")], ["DNI", t("dni")]]} />
      <Campo id="ck-numero" etiqueta={t("numeroDoc")} valor={f.numero_documento} onCambio={set("numero_documento")} error={errores.numero_documento}
             autoComplete="off" autoCapitalize="characters" maxLength={30} />
      <Campo id="ck-vence" etiqueta={t("vencimiento")} tipo="date" valor={f.fec_vencimiento_doc} onCambio={set("fec_vencimiento_doc")} error={errores.fec_vencimiento_doc}
             opcional textoOpcional={t("opcional")} />
      <div className="mb-3">
        <div className="form-label fw-semibold" id="ck-archivo-etiqueta">{t("archivo")}</div>
        <input ref={entrada} type="file" className="d-none" accept={TIPOS_ARCHIVO.join(",")} onChange={elegir} data-testid="archivo-documento" aria-labelledby="ck-archivo-etiqueta" />
        {f.archivo && (
          <div className="d-flex align-items-center gap-3 border rounded p-2 mb-2">
            {vista ? <img src={vista} alt="" style={{ width: 96, height: 72, objectFit: "cover" }} className="rounded" />
                   : <div className="bg-body-secondary rounded d-flex align-items-center justify-content-center fw-bold" style={{ width: 96, height: 72 }}>PDF</div>}
            <div className="small"><div className="text-break">{f.archivo.name}</div><div className="text-secondary">{tamanoLegible(f.archivo.size)}</div></div>
          </div>
        )}
        <button type="button" className={`btn btn-lg w-100 ${errores.archivo ? "btn-outline-danger" : "btn-outline-primary"}`} onClick={() => entrada.current.click()} disabled={procesando}
                aria-describedby={errores.archivo ? "ck-archivo-error" : "ck-archivo-ayuda"}>
          {procesando ? "…" : f.archivo ? t("archivoCambiar") : t("archivoElegir")}
        </button>
        {errores.archivo && <div className="text-danger small mt-1" id="ck-archivo-error" role="alert">{errores.archivo}</div>}
        <div className="form-text" id="ck-archivo-ayuda">{t("archivoAyuda")} {t("archivoReducido")}</div>
      </div>
    </>
  );
}

export function Consentimiento({ t, f, set, errores, texto, idioma }) {
  return (
    <>
      <div className="border rounded p-3 bg-body-tertiary mb-3 small" style={{ maxHeight: 260, overflowY: "auto" }} tabIndex={0} aria-label={t("consTitulo")}>
        {texto?.[idioma] || texto?.es}
      </div>
      <div className="form-check mb-1">
        <input id="ck-consentimiento" type="checkbox" className={`form-check-input ${errores.consentimiento ? "is-invalid" : ""}`} style={{ width: "1.4em", height: "1.4em" }}
               checked={f.consentimiento} onChange={(e) => set("consentimiento")(e.target.checked)} aria-invalid={!!errores.consentimiento} aria-describedby={errores.consentimiento ? "ck-cons-error" : undefined} />
        <label className="form-check-label ms-2" htmlFor="ck-consentimiento">{t("consAcepto")}</label>
        {errores.consentimiento && <div className="invalid-feedback d-block" id="ck-cons-error">{errores.consentimiento}</div>}
      </div>
    </>
  );
}

export function Firma({ t, errores, onFirma }) {
  return (
    <>
      <p className="text-secondary">{t("firmaAyuda")}</p>
      <FirmaCanvas etiqueta={t("firmaTitulo")} textoVacio={t("firmaVacia")} textoBorrar={t("firmaBorrar")} onCambio={onFirma} invalido={!!errores.firma} />
      {errores.firma && <div className="text-danger small mt-1" role="alert">{errores.firma}</div>}
    </>
  );
}

export function Revision({ t, f, resumen, pasos, ir, errorGeneral }) {
  const fila = (clave, etiqueta, valor, paso) => (
    <div className="d-flex justify-content-between align-items-start py-2 border-bottom" key={clave}>
      <div className="me-2"><div className="small text-secondary">{etiqueta}</div><div className="text-break">{valor || "—"}</div></div>
      {paso && <button type="button" className="btn btn-link btn-sm" onClick={() => ir(paso)}>{t("editar")}</button>}
    </div>
  );
  return (
    <>
      <p className="text-secondary">{t("revAyuda")}</p>
      {errorGeneral && <div className="alert alert-danger" role="alert">{errorGeneral}</div>}
      {fila("n", t("nombres"), `${f.nombres} ${f.apellidos}`, "datos")}
      {fila("na", t("nacionalidad"), f.nacionalidad, "datos")}
      {fila("e", t("email"), f.email, "datos")}
      {fila("t", t("telefono"), f.telefono, "datos")}
      {fila("h", t("horaLlegada"), f.hora_llegada_estimada || t("horaNoIndicada"), "datos")}
      {fila("d", t("numeroDoc"), `${f.tipo_documento} ${f.numero_documento}`, "documento")}
      {fila("a", t("archivoAdjunto"), f.archivo ? `${f.archivo.name} (${tamanoLegible(f.archivo.size)})` : "", "documento")}
      {resumen.pide_firma && pasos.includes("firma") && fila("f", t("firmaTitulo"), f.firma ? t("firmaRegistrada") : "", "firma")}
      {!resumen.pide_firma && fila("f", t("firmaTitulo"), t("sinFirma"))}
    </>
  );
}
