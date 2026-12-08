import React, { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { Consentimiento, Datos, Documento, Firma, Bienvenida, Revision } from "./Pasos.jsx";
import { crearSolicitud, enviarCheckin, obtenerCatalogo, obtenerResumen, obtenerSolicitudes } from "./portalApi.js";
import { correoValido, documentoValido, fechaValida, vencido } from "./validaciones.js";
import { IDIOMAS, idiomaInicial, traductor } from "./i18n.js";

// Se descargan solo si el huésped abre esas pestañas. Reciben todo por props: no deben importar módulos
// del paquete principal (app.js), porque el navegador lo cargaría dos veces.
const CatalogoHuesped = lazy(() => import("./CatalogoHuesped.jsx"));
const PedidosHuesped = lazy(() => import("./PedidosHuesped.jsx"));
const PESTANAS = ["checkin", "servicios", "pedidos"];

const PASOS = ["datos", "documento", "consentimiento", "firma", "revision"];
const CLAVES_DATOS = ["nombres", "apellidos", "nacionalidad", "email", "telefono", "hora_llegada_estimada"];
const CLAVES_DOCUMENTO = ["tipo_documento", "numero_documento", "fec_vencimiento_doc", "documento"];

function archivoDeBlob(blob, nombre) {
  return blob ? new File([blob], nombre, { type: blob.type || "image/png" }) : null;
}

export default function Portal({ datos = {} }) {
  const token = datos.token || "";
  const [idioma, setIdioma] = useState(() => {
    try {
      return localStorage.getItem("portal-idioma") || idiomaInicial();
    } catch {
      return idiomaInicial();
    }
  });
  const t = useMemo(() => traductor(idioma), [idioma]);
  const [resumen, setResumen] = useState(null);
  const [cargando, setCargando] = useState(Boolean(token));
  const [estado, setEstado] = useState(token ? "" : "sin-enlace");
  const [paso, setPaso] = useState(-1);
  const [formulario, setFormulario] = useState({
    nombres: "", apellidos: "", nacionalidad: "", email: "", telefono: "",
    hora_llegada_estimada: "", tipo_documento: "RUT", numero_documento: "",
    fec_vencimiento_doc: "", archivo: null, consentimiento: false, firma: null,
  });
  const [errores, setErrores] = useState({});
  const [errorGeneral, setErrorGeneral] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [pestana, setPestana] = useState("checkin");
  const [catalogoAbierto, setCatalogoAbierto] = useState(false); // una vez abierto se conserva: no se vuelve a pedir
  const [resultado, setResultado] = useState(null);

  async function cargarResumen() {
    if (!token) {
      setEstado("sin-enlace");
      setCargando(false);
      return;
    }
    setCargando(true);
    setEstado("");
    try {
      const datosReserva = await obtenerResumen(token);
      setResumen(datosReserva);
      if (datosReserva.puede_pedir) abrirPestana("servicios"); // ya alojado: lo útil son los pedidos
      setFormulario((anterior) => ({
        ...anterior,
        nombres: datosReserva.nombres || "",
        apellidos: datosReserva.apellidos || "",
        nacionalidad: datosReserva.nacionalidad || "",
      }));
      if (datosReserva.checkin_digital_completo) setEstado("completo");
      else if (!datosReserva.preregistro_abierto) setEstado("cerrado");
    } catch (error) {
      setEstado(error.estado === 404 ? "invalido" : error.estado === 429 ? "limite" : "conexion");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    cargarResumen();
  }, [token]);

  useEffect(() => {
    try {
      localStorage.setItem("portal-idioma", idioma);
    } catch {
      // El idioma sigue funcionando aunque el navegador bloquee el almacenamiento local.
    }
  }, [idioma]);

  const pasos = useMemo(
    () => PASOS.filter((nombre) => nombre !== "firma" || resumen?.pide_firma),
    [resumen?.pide_firma],
  );
  const pasoActual = pasos[paso];
  const set = (campo) => (valor) => setFormulario((anterior) => ({ ...anterior, [campo]: valor }));

  useEffect(() => {
    const escrito = formulario.email || formulario.telefono || formulario.numero_documento || formulario.archivo;
    if (!escrito || estado === "listo") return undefined;
    const prevenirSalida = (evento) => {
      evento.preventDefault();
      evento.returnValue = "";
    };
    window.addEventListener("beforeunload", prevenirSalida);
    return () => window.removeEventListener("beforeunload", prevenirSalida);
  }, [formulario, estado]);

  function abrirPestana(nombre) {
    setPestana(nombre);
    if (nombre === "servicios") setCatalogoAbierto(true);
  }

  function cambiarIdioma(evento) {
    setIdioma(evento.target.value);
  }

  function validarPaso() {
    const nuevos = {};
    if (pasoActual === "datos") {
      if (!formulario.email.trim()) nuevos.email = t("requerido");
      else if (!correoValido(formulario.email)) nuevos.email = t("vEmail");
    } else if (pasoActual === "documento") {
      if (!formulario.numero_documento.trim()) nuevos.numero_documento = t("requerido");
      else if (!documentoValido(formulario.tipo_documento, formulario.numero_documento)) {
        nuevos.numero_documento = formulario.tipo_documento === "RUT" ? t("vRut") : t("vDoc");
      }
      if (formulario.fec_vencimiento_doc && !fechaValida(formulario.fec_vencimiento_doc)) {
        nuevos.fec_vencimiento_doc = t("vFecha");
      } else if (vencido(formulario.fec_vencimiento_doc)) nuevos.fec_vencimiento_doc = t("vVencido");
      if (!formulario.archivo) nuevos.archivo = t("vArchivo");
    } else if (pasoActual === "consentimiento" && !formulario.consentimiento) {
      nuevos.consentimiento = t("vConsentimiento");
    } else if (pasoActual === "firma" && !formulario.firma) {
      nuevos.firma = t("vFirma");
    }
    setErrores(nuevos);
    return Object.keys(nuevos).length === 0;
  }

  function avanzar() {
    if (paso >= 0 && !validarPaso()) return;
    setErrores({});
    setErrorGeneral("");
    setPaso((actual) => Math.min(actual + 1, pasos.length - 1));
  }

  function retroceder() {
    setErrores({});
    setErrorGeneral("");
    setPaso((actual) => Math.max(actual - 1, -1));
  }

  function elegirArchivo(archivo, error) {
    setFormulario((anterior) => ({ ...anterior, archivo }));
    setErrores((anterior) => ({ ...anterior, archivo: error || "" }));
  }

  function posicionError(error) {
    const campos = error.campos || {};
    const clave = Object.keys(campos)[0];
    if (!clave) {
      setErrorGeneral(error.message);
      return;
    }
    const mensaje = Array.isArray(campos[clave]) ? campos[clave][0] : campos[clave];
    if (CLAVES_DATOS.includes(clave)) {
      setPaso(pasos.indexOf("datos"));
      setErrores({ [clave]: mensaje });
    } else if (CLAVES_DOCUMENTO.includes(clave)) {
      setPaso(pasos.indexOf("documento"));
      setErrores({ [clave === "documento" ? "archivo" : clave]: mensaje });
    } else if (clave === "consentimiento") {
      setPaso(pasos.indexOf("consentimiento"));
      setErrores({ consentimiento: mensaje });
    } else if (clave === "firma" && pasos.includes("firma")) {
      setPaso(pasos.indexOf("firma"));
      setErrores({ firma: mensaje });
    } else {
      setErrorGeneral(mensaje || error.message);
    }
  }

  async function enviar(evento) {
    evento?.preventDefault();
    if (enviando || !validarPasoFinal()) return;
    setEnviando(true);
    setErrorGeneral("");
    const cuerpo = new FormData();
    for (const campo of ["nombres", "apellidos", "nacionalidad", "email", "telefono", "tipo_documento", "numero_documento"]) {
      cuerpo.append(campo, formulario[campo] || "");
    }
    if (formulario.fec_vencimiento_doc) cuerpo.append("fec_vencimiento_doc", formulario.fec_vencimiento_doc);
    if (formulario.hora_llegada_estimada) cuerpo.append("hora_llegada_estimada", formulario.hora_llegada_estimada);
    cuerpo.append("consentimiento", String(formulario.consentimiento));
    if (formulario.archivo) cuerpo.append("documento", formulario.archivo, formulario.archivo.name);
    if (formulario.firma) cuerpo.append("firma", formulario.firma, "firma.png");
    try {
      const respuesta = await enviarCheckin(token, cuerpo);
      setResultado(respuesta);
      setEstado("listo");
    } catch (error) {
      if (error.estado === 409) setEstado("completo");
      else if (error.estado === 404) setEstado("invalido");
      else if (error.estado === 429) setErrorGeneral(t("muchosIntentos"));
      else if (!error.estado) setErrorGeneral(t("sinConexion"));
      else posicionError(error);
    } finally {
      setEnviando(false);
    }
  }

  function validarPasoFinal() {
    setErrores({});
    return Boolean(formulario.archivo && formulario.consentimiento && formulario.email.trim());
  }

  const titulo = resumen?.establecimiento || "Hostal Terra";
  let contenido;
  if (cargando) {
    contenido = <div className="alert alert-info" role="status">{t("cargando")}</div>;
  } else if (estado === "sin-enlace") {
    contenido = (
      <div className="alert alert-info">
        <h1 className="h4">Acceso al check-in en línea</h1>
        <p className="mb-0">Para completar su check-in, abra el enlace personal que recibió por correo o solicítelo a recepción.</p>
      </div>
    );
  } else if (estado === "invalido" || estado === "cerrado" || estado === "completo" || estado === "conexion" || estado === "limite") {
    const texto = {
      invalido: ["enlaceInvalido", "enlaceInvalidoTexto"],
      cerrado: ["cerrado", "cerradoTexto"],
      completo: ["yaCompleto", "yaCompletoTexto"],
      conexion: ["sinConexion", null],
      limite: ["muchosIntentos", null],
    }[estado];
    contenido = (
      <div className={`alert ${estado === "conexion" ? "alert-warning" : "alert-info"}`} role="alert">
        <h1 className="h4">{t(texto[0])}</h1>
        {texto[1] && <p className="mb-0">{t(texto[1])}</p>}
        {estado === "conexion" && <button className="btn btn-outline-primary mt-3" onClick={cargarResumen}>{t("reintentar")}</button>}
      </div>
    );
  } else if (estado === "listo") {
    const nombre = formulario.nombres.trim().split(/\s+/)[0] || formulario.nombres;
    const pendienteFirma = resultado?.pendiente_en_recepcion?.includes("firma");
    contenido = (
      <div className="alert alert-success" role="status">
        <h1 className="h4">{t("listoTitulo", { nombre })}</h1>
        <p>{t("listoTexto")}</p>
        <p>{pendienteFirma ? t("listoFirma") : t("listoVerifica")}</p>
        <p className="mb-0">{t("listoGuardar")}</p>
      </div>
    );
  } else if (paso < 0) {
    contenido = (
      <>
        <h1 className="h3">{t("hola", { nombre: resumen?.huesped || formulario.nombres })}</h1>
        <p className="text-secondary">{titulo}</p>
        <Bienvenida t={t} resumen={resumen} />
        <div className="d-grid mt-4">
          <button type="button" className="btn btn-primary btn-lg" onClick={avanzar}>{t("comenzar")}</button>
        </div>
      </>
    );
  } else {
    contenido = (
      <form onSubmit={pasoActual === "revision" ? enviar : (e) => { e.preventDefault(); avanzar(); }}>
        <div className="d-flex justify-content-between align-items-center gap-3 mb-3">
          <h1 className="h4 mb-0">{t(`nombrePaso.${pasoActual}`)}</h1>
          <span className="small text-secondary text-nowrap">{t("paso", { n: paso + 1, total: pasos.length })}</span>
        </div>
        {pasoActual === "datos" && <Datos t={t} f={formulario} set={set} errores={errores} />}
        {pasoActual === "documento" && (
          <Documento t={t} f={formulario} set={set} errores={errores} maxMb={resumen.archivo_max_mb || 5} onArchivo={elegirArchivo} />
        )}
        {pasoActual === "consentimiento" && (
          <Consentimiento t={t} f={formulario} set={set} errores={errores} texto={resumen.consentimiento} idioma={idioma} />
        )}
        {pasoActual === "firma" && <Firma t={t} errores={errores} onFirma={(blob) => set("firma")(archivoDeBlob(blob, "firma.png"))} />}
        {pasoActual === "revision" && (
          <Revision t={t} f={formulario} resumen={resumen} pasos={pasos} ir={(nombre) => setPaso(pasos.indexOf(nombre))} errorGeneral={errorGeneral} />
        )}
        {errorGeneral && pasoActual !== "revision" && <div className="alert alert-danger" role="alert">{errorGeneral}</div>}
        <div className="d-flex gap-2 mt-4">
          <button type="button" className="btn btn-outline-secondary btn-lg flex-fill" onClick={retroceder} disabled={enviando}>{t("atras")}</button>
          {pasoActual === "revision" ? (
            <button type="submit" className="btn btn-primary btn-lg flex-fill" disabled={enviando}>
              {enviando ? t("enviando") : t("enviar")}
            </button>
          ) : (
            <button type="submit" className="btn btn-primary btn-lg flex-fill">{t("siguiente")}</button>
          )}
        </div>
      </form>
    );
  }

  return (
    <main className="container py-4 portal" style={{ maxWidth: 640 }}>
      <div className="d-flex justify-content-end mb-3">
        <label className="d-flex align-items-center gap-2 small">
          <span>{t("idioma")}</span>
          <select className="form-select form-select-sm w-auto" aria-label={t("idioma")} value={idioma} onChange={cambiarIdioma}>
            {IDIOMAS.map(([valor, nombre]) => <option key={valor} value={valor}>{nombre}</option>)}
          </select>
        </label>
      </div>
      {resumen && (
        <ul className="nav nav-pills nav-fill mb-3" role="tablist">
          {PESTANAS.map((nombre) => (
            <li className="nav-item" key={nombre} role="presentation">
              <button type="button" role="tab" aria-selected={pestana === nombre}
                      className={`nav-link ${pestana === nombre ? "active" : ""}`} onClick={() => abrirPestana(nombre)}>
                {t(`pestanas.${nombre}`)}
              </button>
            </li>
          ))}
        </ul>
      )}
      {/* El formulario solo se oculta: así no se pierde lo escrito ni la firma al mirar el catálogo. */}
      <div hidden={pestana !== "checkin"}>{contenido}</div>
      <Suspense fallback={<div className="text-secondary" role="status">{t("cargandoLista")}</div>}>
        {catalogoAbierto && (
          <div hidden={pestana !== "servicios"}>
            <CatalogoHuesped t={t} puedePedir={Boolean(resumen?.puede_pedir)}
                             cargar={() => obtenerCatalogo(token)} pedir={(id, cantidad) => crearSolicitud(token, id, cantidad)} />
          </div>
        )}
        {pestana === "pedidos" && <PedidosHuesped t={t} cargar={() => obtenerSolicitudes(token)} />}
      </Suspense>
    </main>
  );
}
