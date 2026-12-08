import React, { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ErrorApi } from "../api.js";
import { clp, diaSemana, hoyISO, larga } from "../fechas.js";
import { Aviso, Campo, Cargando, FormBusqueda, MarcoFoto, VisorFotos, atributosCampo } from "./componentes.jsx";
import { errorRut, formatearRut } from "../rut.js";
import ConsentimientoModal from "../ConsentimientoModal.jsx";
import { ESPACIOS_FOTO, HOSTAL } from "./contenido.js";
import { conAncho, useCatalogo, useDisponibilidad, usePaises, useTitulo } from "./usoPublico.js";

const CAMPOS_FORM = ["nombres", "apellidos", "email", "telefono", "nacionalidad", "tipo_documento", "numero_documento", "consentimiento"];
const VACIO = { nombres: "", apellidos: "", email: "", telefono: "", nacionalidad: "", tipo_documento: "RUT", numero_documento: "", consentimiento: false };

const TIPOS_DOC = [["RUT", "RUT (Chile)"], ["PASAPORTE", "Pasaporte"], ["DNI", "DNI o cédula de identidad"]];
const ETIQUETA_DOC = { RUT: "RUT", PASAPORTE: "Número de pasaporte", DNI: "Número de documento" };
const PRIVACIDAD_DOC = "Se guarda cifrado y solo lo usa el hostal para registrar su estadía.";
const AYUDA_DOC = {
  RUT: `Con o sin puntos y guion. ${PRIVACIDAD_DOC}`,
  PASAPORTE: `De 5 a 20 letras o números. ${PRIVACIDAD_DOC}`,
  DNI: `De 5 a 20 letras o números. ${PRIVACIDAD_DOC}`,
};

// Mismas reglas que el servidor (gestion/seguridad.py): RUT con dígito verificador; otros, 5 a 20 letras o números.
function errorDocumento(tipo, valor) {
  const v = (valor || "").trim();
  if (!v) return "Ingrese su número de documento.";
  if (tipo === "RUT") return errorRut(v);
  return /^[A-Za-z0-9]{5,20}$/.test(v.replace(/[\s.\-]/g, "")) ? "" : "Documento inválido: use de 5 a 20 letras o números.";
}
const esFecha = (s) => /^\d{4}-\d{2}-\d{2}$/.test(s);
const nNoches = (n) => `${n} ${n === 1 ? "noche" : "noches"}`;
const nPersonas = (n) => `${n} ${n === 1 ? "persona" : "personas"}`;
const fechaCompleta = (s) => `${diaSemana(s)} ${larga(s)}`;

// Reserva directa desde el sitio. La disponibilidad se consulta en vivo (y se refresca sola), pero la verdad
// la decide el servidor al guardar: si otra persona tomó la habitación mientras tanto, responde 409 y aquí
// se vuelve a consultar y se pide elegir otra. Nunca se confirma "a ciegas".
export default function Reservar() {
  useTitulo("Reservar");
  const [params, setParams] = useSearchParams();
  const hoy = hoyISO();

  // Fechas y huéspedes viven en la URL: se pueden compartir y sobreviven a recargar la página.
  let desde = params.get("desde") || "";
  let hasta = params.get("hasta") || "";
  if (!esFecha(desde) || desde < hoy) desde = "";
  if (!esFecha(hasta) || hasta <= desde) hasta = "";
  const huespedes = Math.min(Math.max(Number(params.get("huespedes")) || 2, 1), 10);
  const periodoValido = Boolean(desde && hasta);

  const { habitaciones: catalogo } = useCatalogo();
  const maxHuespedes = catalogo.length ? Math.max(...catalogo.map((h) => h.capacidad_plazas)) : 4;

  const disp = useDisponibilidad(periodoValido ? desde : "", periodoValido ? hasta : "", huespedes);
  // Si se llegó desde el botón «Reservar» de un tipo, esas habitaciones van primero (no se ocultan las demás).
  const tipo = params.get("tipo");
  const libres = [...(disp.datos?.habitaciones ?? [])].sort((a, b) => Number(b.tipo_habitacion === tipo) - Number(a.tipo_habitacion === tipo));

  const [habId, setHabId] = useState(null);
  const [datos, setDatos] = useState(VACIO);
  const [errores, setErrores] = useState({});
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState(null);
  const [enviando, setEnviando] = useState(false);
  const [creada, setCreada] = useState(null);
  const [visor, setVisor] = useState(null); // { fotos, titulo } de la habitación cuyas fotos se están viendo
  const [mostrarConsentimiento, setMostrarConsentimiento] = useState(false);
  const tituloConfirmacion = useRef(null);
  const tituloDatos = useRef(null);
  const tipoElegidoAMano = useRef(false); // si la persona ya escogió el tipo de documento, no se lo cambiamos al elegir país
  const { paises, error: errorPaises } = usePaises();

  const elegida = libres.find((h) => h.id === habId) || null;

  // Si al refrescar la disponibilidad la habitación elegida ya no está libre, se avisa y se pide elegir de nuevo.
  useEffect(() => {
    if (habId && disp.estado === "ok" && !elegida) {
      setHabId(null);
      setAviso("La habitación que había elegido ya no está libre para esas fechas. Elija otra de la lista.");
    }
  }, [habId, disp.estado, elegida]);

  useEffect(() => { if (creada) tituloConfirmacion.current?.focus(); }, [creada]);

  // Baja al formulario y le entrega el foco (con un botón, para no mover la pantalla al recorrer opciones con el teclado).
  function irADatos() {
    const sinMovimiento = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    tituloDatos.current?.scrollIntoView({ behavior: sinMovimiento ? "auto" : "smooth", block: "start" });
    tituloDatos.current?.focus({ preventScroll: true });
  }

  const cambiarBusqueda = ({ desde: d, hasta: h, huespedes: n }) => {
    const p = new URLSearchParams();
    if (tipo) p.set("tipo", tipo);
    if (d) p.set("desde", d);
    if (h) p.set("hasta", h);
    p.set("huespedes", String(n));
    setParams(p, { replace: true });
    setAviso(null);
  };

  const campo = (nombre) => ({
    value: datos[nombre],
    onChange: (e) => { setDatos((x) => ({ ...x, [nombre]: e.target.value })); setErrores((x) => ({ ...x, [nombre]: undefined })); },
    ...atributosCampo(`r-${nombre}`, errores[nombre]?.[0]),
  });

  // Al elegir el país se sugiere el documento más probable (RUT para Chile, pasaporte para el resto), salvo que
  // la persona ya haya escogido uno. El número se reformatea según el tipo.
  const ajustarNumero = (tipo, numero) => (tipo === "RUT" ? formatearRut(numero) : numero);
  function cambiarNacionalidad(pais) {
    setDatos((x) => {
      const tipo = tipoElegidoAMano.current || !pais ? x.tipo_documento : pais === "Chile" ? "RUT" : "PASAPORTE";
      return { ...x, nacionalidad: pais, tipo_documento: tipo, numero_documento: ajustarNumero(tipo, x.numero_documento) };
    });
    setErrores((x) => ({ ...x, nacionalidad: undefined, numero_documento: undefined }));
  }
  function cambiarTipoDocumento(tipo) {
    tipoElegidoAMano.current = true;
    setDatos((x) => ({ ...x, tipo_documento: tipo, numero_documento: ajustarNumero(tipo, x.numero_documento) }));
    setErrores((x) => ({ ...x, tipo_documento: undefined, numero_documento: undefined }));
  }
  function cambiarNumeroDocumento(e) {
    const v = e.target.value;
    setDatos((x) => ({ ...x, numero_documento: x.tipo_documento === "RUT" ? formatearRut(v) : v.toUpperCase() }));
    setErrores((x) => ({ ...x, numero_documento: undefined }));
  }
  function validarNumeroDocumento() {
    if (!datos.numero_documento) return;
    const msg = errorDocumento(datos.tipo_documento, datos.numero_documento);
    setErrores((x) => ({ ...x, numero_documento: msg ? [msg] : undefined }));
  }

  async function enviar(e) {
    e.preventDefault();
    if (!elegida || enviando) return;
    // Validación previa en el navegador (el servidor repite las mismas reglas y es quien decide).
    const previos = {};
    if (!datos.nacionalidad) previos.nacionalidad = ["Elija su país."];
    const msgDoc = errorDocumento(datos.tipo_documento, datos.numero_documento);
    if (msgDoc) previos.numero_documento = [msgDoc];
    if (Object.keys(previos).length) {
      setErrores(previos);
      setError("Revise los campos marcados.");
      return;
    }
    setEnviando(true);
    setErrores({});
    setError("");
    setAviso(null);
    try {
      const r = await api("/api/publico/reservas/", {
        metodo: "POST",
        cuerpo: {
          habitacion: elegida.id, fecha_inicio: desde, fecha_fin: hasta, cantidad_huespedes: huespedes,
          nombres: datos.nombres.trim(), apellidos: datos.apellidos.trim(), nacionalidad: datos.nacionalidad,
          tipo_documento: datos.tipo_documento, numero_documento: datos.numero_documento.trim(),
          email: datos.email.trim(), telefono: datos.telefono.trim(), consentimiento: datos.consentimiento,
        },
      });
      setCreada(r);
    } catch (err) {
      if (!(err instanceof ErrorApi)) { setError("No se pudo enviar la solicitud. Intente de nuevo."); return; }
      if (err.estado === 409) {
        // Otra persona tomó la habitación primero: se suelta la elección, se avisa y se vuelve a consultar lo libre.
        setHabId(null);
        setAviso(err.message);
        disp.refrescar();
        return;
      }
      if (err.estado === 429) {
        setError("Hicimos demasiados intentos seguidos desde su conexión. Espere unos minutos e intente de nuevo.");
      } else {
        const campos = err.campos || {};
        setErrores(campos);
        const conCampo = new Set(Object.values(campos).flat());
        const generales = err.mensajes.filter((m) => !conCampo.has(m));
        const deOtros = Object.entries(campos).filter(([k]) => !CAMPOS_FORM.includes(k)).flatMap(([, v]) => v);
        const textos = [...deOtros, ...generales];
        if (Object.keys(campos).some((k) => CAMPOS_FORM.includes(k))) textos.unshift("Revise los campos marcados.");
        setError(textos.join(" ") || err.message);
      }
    } finally {
      setEnviando(false);
    }
  }

  function otraReserva() {
    setCreada(null); setDatos(VACIO); setHabId(null); setErrores({}); setError(""); setAviso(null);
    setParams(new URLSearchParams(), { replace: true });
  }

  if (creada) {
    return (
      <div className="tp-ancho tp-panel">
        <div className="tp-confirmacion">
          <h1 ref={tituloConfirmacion} tabIndex={-1} style={{ outline: "none" }}>Recibimos su solicitud</h1>
          <p>Su código de reserva es <span className="tp-codigo">{creada.codigo_reserva}</span></p>
          <p>La reserva queda <strong>pendiente</strong> hasta que el hostal la revise y la confirme. Guarde el código para cualquier consulta.</p>
          <dl className="tp-datos" style={{ margin: "1.5rem 0" }}>
            <dt>Habitación</dt><dd>{creada.habitacion.tipo_nombre} (N° {creada.habitacion.numero})</dd>
            <dt>Llegada</dt><dd>{fechaCompleta(creada.fecha_inicio)}</dd>
            <dt>Salida</dt><dd>{fechaCompleta(creada.fecha_fin)}</dd>
            <dt>Estadía</dt><dd>{nNoches(creada.noches)}, {nPersonas(creada.cantidad_huespedes)}</dd>
            <dt>Total</dt><dd><strong>{clp(creada.total)}</strong></dd>
          </dl>
          {(HOSTAL.telefono || HOSTAL.email) && (
            <p>
              ¿Dudas? Escríbanos{HOSTAL.email && <> a <a href={`mailto:${HOSTAL.email}`}>{HOSTAL.email}</a></>}
              {HOSTAL.telefono && <> o llámenos al <a href={`tel:${HOSTAL.telefono.replace(/[^+\d]/g, "")}`}>{HOSTAL.telefono}</a></>}.
            </p>
          )}
          <p style={{ display: "flex", gap: ".8rem", flexWrap: "wrap" }}>
            <Link to="/" className="tp-btn">Volver al inicio</Link>
            <button type="button" className="tp-btn tp-btn-sec" onClick={otraReserva}>Hacer otra reserva</button>
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="tp-ancho tp-panel">
      <div className="tp-cabecera-pagina">
        <h1>Reservar</h1>
        <p className="tp-tenue">Elija sus fechas y vea al instante qué habitaciones están libres. El hostal confirma cada solicitud.</p>
      </div>

      <div className="tp-reservar">
        <div>
          <section className="tp-bloque" aria-labelledby="r-t-fechas">
            <h2 id="r-t-fechas">Fechas y huéspedes</h2>
            <FormBusqueda idp="r" plana desde={desde} hasta={hasta} huespedes={huespedes} maxHuespedes={maxHuespedes} onCambio={cambiarBusqueda} />
            {catalogo.length > 0 && huespedes >= maxHuespedes && (
              <p className="tp-estado" style={{ color: "inherit" }}>
                <span>Cada habitación admite hasta {maxHuespedes} personas. Si son más, haga una solicitud por cada habitación o <Link to="/contacto">contáctenos</Link>.</span>
              </p>
            )}
            {periodoValido && disp.consultado && (
              <p className="tp-estado">
                <span>Disponibilidad consultada: {disp.consultado} · se actualiza sola</span>
                <button type="button" className="tp-enlace-btn" onClick={disp.refrescar}>Actualizar ahora</button>
              </p>
            )}
          </section>

          <section className="tp-bloque" aria-labelledby="r-t-hab">
            <h2 id="r-t-hab">Habitación</h2>
            {aviso && <Aviso tipo="atencion">{aviso}</Aviso>}
            {!periodoValido && <p className="tp-tenue">Indique llegada y salida para ver las habitaciones libres.</p>}
            {periodoValido && disp.estado === "cargando" && !disp.datos && <Cargando texto="Consultando disponibilidad…" />}
            {periodoValido && disp.estado === "error" && (
              <>
                <Aviso tipo="error">{disp.error}</Aviso>
                <button type="button" className="tp-btn tp-btn-sec" onClick={disp.refrescar}>Reintentar</button>
              </>
            )}
            {periodoValido && disp.datos && disp.estado !== "error" && (
              <>
                <p aria-live="polite" style={{ marginBottom: 0 }}>
                  {libres.length === 0
                    ? "No quedan habitaciones libres para esas fechas."
                    : `${libres.length} ${libres.length === 1 ? "habitación libre" : "habitaciones libres"} para ${nNoches(disp.datos.noches)} y ${nPersonas(huespedes)}.`}
                </p>
                {libres.length === 0 ? (
                  <p>Pruebe con otras fechas o <Link to="/contacto">contáctenos</Link>.</p>
                ) : (
                  <fieldset className="tp-opciones" style={{ border: 0, padding: 0, minWidth: 0 }}>
                    <legend className="tp-solo-lector">Habitaciones libres</legend>
                    {libres.map((h) => (
                      <div className="tp-opcion-caja" key={h.id}>
                        <label className={`tp-opcion ${h.fotos.length || ESPACIOS_FOTO ? "tp-con-miniatura" : ""}`}>
                          <input type="radio" name="habitacion" checked={habId === h.id} onChange={() => { setHabId(h.id); setAviso(null); }} />
                          {h.fotos.length > 0
                            ? <img className="tp-miniatura" src={conAncho(h.fotos[0].url, 480)} alt="" width="480" height="360" loading="lazy" decoding="async" />
                            : ESPACIOS_FOTO && <MarcoFoto mini etiqueta={`${h.tipo_nombre}, habitación ${h.numero}`} />}
                          <span>
                            <span className="tp-nombre">{h.tipo_nombre}</span><br />
                            <span className="tp-tenue">Habitación {h.numero}, hasta {nPersonas(h.capacidad_plazas)}</span>
                          </span>
                          <span className="tp-total">{clp(h.total)}<small>{clp(h.precio_noche)} por noche</small></span>
                        </label>
                        {habId === h.id && <button type="button" className="tp-btn tp-continuar" onClick={irADatos}>Continuar con mis datos</button>}
                        {h.fotos.length > 0 && (
                          <button type="button" className="tp-enlace-btn tp-ver-fotos" onClick={() => setVisor({ fotos: h.fotos, titulo: `${h.tipo_nombre}, habitación ${h.numero}` })}>
                            Ver {h.fotos.length} {h.fotos.length === 1 ? "foto" : "fotos"} de esta habitación
                          </button>
                        )}
                      </div>
                    ))}
                  </fieldset>
                )}
              </>
            )}
          </section>

          {elegida && (
            <section className="tp-bloque" aria-labelledby="r-t-datos">
              <h2 id="r-t-datos" ref={tituloDatos} tabIndex={-1}>Sus datos</h2>
              {error && <Aviso tipo="error">{error}</Aviso>}
              <form onSubmit={enviar} noValidate>
                <div className="tp-grilla-2">
                  <Campo id="r-nombres" etiqueta="Nombres" error={errores.nombres?.[0]}>
                    <input type="text" autoComplete="given-name" maxLength={100} required {...campo("nombres")} />
                  </Campo>
                  <Campo id="r-apellidos" etiqueta="Apellidos" error={errores.apellidos?.[0]}>
                    <input type="text" autoComplete="family-name" maxLength={100} required {...campo("apellidos")} />
                  </Campo>
                  <Campo id="r-email" etiqueta="Correo electrónico" error={errores.email?.[0]} ayuda="Aquí le escribiremos sobre su reserva.">
                    <input type="email" autoComplete="email" maxLength={254} required {...campo("email")} />
                  </Campo>
                  <Campo id="r-telefono" etiqueta="Teléfono (opcional)" error={errores.telefono?.[0]} ayuda="Con código de país si viaja desde fuera de Chile.">
                    <input type="tel" autoComplete="tel" maxLength={20} {...campo("telefono")} />
                  </Campo>
                  <Campo id="r-nacionalidad" etiqueta="Nacionalidad (país)" error={errores.nacionalidad?.[0]}>
                    <select autoComplete="off" required {...campo("nacionalidad")} onChange={(e) => cambiarNacionalidad(e.target.value)}>
                      <option value="">Elija un país</option>
                      {paises.map((p) => (
                        <React.Fragment key={p}>
                          <option value={p}>{p}</option>
                          {p === "Chile" && <option disabled>──────────</option>}
                        </React.Fragment>
                      ))}
                    </select>
                  </Campo>
                  <Campo id="r-tipo_documento" etiqueta="Tipo de documento" error={errores.tipo_documento?.[0]}>
                    <select autoComplete="off" {...campo("tipo_documento")} onChange={(e) => cambiarTipoDocumento(e.target.value)}>
                      {TIPOS_DOC.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
                    </select>
                  </Campo>
                  <Campo id="r-numero_documento" etiqueta={ETIQUETA_DOC[datos.tipo_documento]} error={errores.numero_documento?.[0]} ayuda={AYUDA_DOC[datos.tipo_documento]}>
                    <input
                      type="text" autoComplete="off" maxLength={24} required spellCheck={false}
                      placeholder={datos.tipo_documento === "RUT" ? "12.345.678-5" : undefined}
                      {...campo("numero_documento")} onChange={cambiarNumeroDocumento} onBlur={validarNumeroDocumento}
                    />
                  </Campo>
                </div>
                {errorPaises && <Aviso tipo="error">No pudimos cargar la lista de países. Recargue la página e intente de nuevo.</Aviso>}

                <div className="tp-campo" style={{ marginTop: "1.4rem" }}>
                  <div className="tp-casilla">
                    <input
                      id="r-consentimiento" type="checkbox" checked={datos.consentimiento}
                      onChange={(e) => { setDatos((x) => ({ ...x, consentimiento: e.target.checked })); setErrores((x) => ({ ...x, consentimiento: undefined })); }}
                      aria-invalid={errores.consentimiento ? "true" : undefined}
                      aria-describedby={errores.consentimiento ? "r-consentimiento-error" : undefined}
                    />
                    <label htmlFor="r-consentimiento">
                      Acepto que {HOSTAL.nombre} use mis datos para gestionar mi estadía, según las Leyes N° 19.628 y N° 21.719.
                    </label>
                  </div>
                  <p className="tp-consentimiento-ayuda">
                    Revise qué datos usamos y cómo los protegemos:{" "}
                    <button type="button" className="tp-enlace-btn" onClick={() => setMostrarConsentimiento(true)}>
                      leer el consentimiento informado
                    </button>
                  </p>
                  {errores.consentimiento && <span className="tp-error-campo" id="r-consentimiento-error">{errores.consentimiento[0]}</span>}
                </div>

                <p style={{ marginTop: "1.6rem" }}>
                  <button type="submit" className="tp-btn" disabled={enviando}>{enviando ? "Enviando…" : "Enviar solicitud de reserva"}</button>
                </p>
                <p className="tp-ayuda tp-tenue" style={{ fontSize: ".9rem" }}>
                  Al enviar, la habitación queda reservada para usted mientras el hostal revisa la solicitud. No se cobra nada en este paso.
                </p>
              </form>
            </section>
          )}
        </div>

        <aside className="tp-resumen" aria-labelledby="r-t-resumen">
          {elegida && !elegida.fotos?.length && ESPACIOS_FOTO && <MarcoFoto etiqueta={`${elegida.tipo_nombre}, habitación ${elegida.numero}`} />}
          {elegida?.fotos?.length > 0 && <img className="tp-resumen-foto" src={conAncho(elegida.fotos[0].url, 480)} width="480" height="360" loading="lazy" alt={elegida.fotos[0].descripcion || `${elegida.tipo_nombre}, habitación ${elegida.numero}`} />}
          <h2 id="r-t-resumen">Su estadía</h2>
          <dl className="tp-datos">
            <dt>Llegada</dt><dd>{desde ? fechaCompleta(desde) : "Sin elegir"}</dd>
            <dt>Salida</dt><dd>{hasta ? fechaCompleta(hasta) : "Sin elegir"}</dd>
            {periodoValido && disp.datos && <><dt>Estadía</dt><dd>{nNoches(disp.datos.noches)}</dd></>}
            <dt>Personas</dt><dd>{huespedes}</dd>
            <dt>Habitación</dt><dd>{elegida ? `${elegida.tipo_nombre}, N° ${elegida.numero}` : "Sin elegir"}</dd>
          </dl>
          <p className="tp-tenue" style={{ margin: 0 }}>Total</p>
          <p className="tp-gran-total" style={{ margin: 0 }}>{elegida ? clp(elegida.total) : "—"}</p>
        </aside>
      </div>
      {visor && <VisorFotos fotos={visor.fotos} titulo={visor.titulo} onCerrar={() => setVisor(null)} />}
      {mostrarConsentimiento && <ConsentimientoModal onCerrar={() => setMostrarConsentimiento(false)} />}
    </div>
  );
}
