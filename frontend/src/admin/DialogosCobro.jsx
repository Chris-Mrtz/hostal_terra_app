import React, { useRef, useState } from "react";
import { api } from "../api.js";
import { Alerta, Casilla, Entrada, Modal, Selector, useEnvio } from "./crud.jsx";
import { OPCIONES_MONEDA, dinero } from "../formatos.js";

const METODOS = [["EFECTIVO", "Efectivo"], ["TRANSFERENCIA", "Transferencia"], ["TARJETA", "Tarjeta (terminal físico)"]];
const TIPOS_TARJETA = [["CREDITO", "Crédito"], ["DEBITO", "Débito"]];

// Clave que identifica ESTE intento de cobro: si se pulsa dos veces o se reintenta, el servidor no duplica el pago.
const nuevaClave = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
const sinVacios = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== "" && v != null));

// Webpay Plus se abre con un formulario POST que lleva el token (no se puede con un simple enlace).
export function irAPasarela(url, token) {
  const form = document.createElement("form");
  form.method = "POST";
  form.action = url;
  const campo = document.createElement("input");
  campo.type = "hidden";
  campo.name = "token_ws";
  campo.value = token;
  form.appendChild(campo);
  document.body.appendChild(form);
  form.submit();
}

// ---------------------------------------------------------------------------
// Registrar un pago ya cobrado: efectivo, transferencia o tarjeta en el terminal físico
// ---------------------------------------------------------------------------
export function DialogoPago({ reservaId, saldo, cajas, esAdmin, onCerrar, onGuardado, onAbrirCaja }) {
  const clave = useRef(nuevaClave());
  const [f, setF] = useState({
    metodo_pago: "EFECTIVO", moneda: "CLP", monto: saldo > 0 ? Math.round(saldo) : "", monto_moneda_original: "", tipo_cambio: "",
    tipo_tarjeta: "CREDITO", marca_tarjeta: "", ultimos_4: "", codigo_autorizacion: "", num_voucher_pos: "", cuotas: 1,
    banco: "", num_operacion: "", permitir_sobrepago: false,
  });
  const { enviando, error, ejecutar } = useEnvio();
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }));
  const campo = (k) => error?.campos?.[k]?.join(" ");

  const esCLP = f.moneda === "CLP";
  const esTarjeta = f.metodo_pago === "TARJETA";
  const equivalente = !esCLP && f.monto_moneda_original && f.tipo_cambio ? Math.round(Number(f.monto_moneda_original) * Number(f.tipo_cambio)) : null;
  const montoClp = esCLP ? Number(f.monto || 0) : equivalente ?? 0;
  const excede = montoClp > Math.max(saldo, 0);
  const sinCaja = f.metodo_pago === "EFECTIVO" && !cajas[f.moneda];

  const cambiarMetodo = (v) => setF((x) => ({ ...x, metodo_pago: v, moneda: v === "TARJETA" ? "CLP" : x.moneda })); // el terminal cobra en pesos

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      const cuerpo = { metodo_pago: f.metodo_pago, moneda: f.moneda, clave_idempotencia: clave.current };
      if (esCLP) cuerpo.monto = f.monto === "" ? undefined : Number(f.monto);
      else Object.assign(cuerpo, { monto_moneda_original: f.monto_moneda_original, tipo_cambio: f.tipo_cambio });
      if (esTarjeta) {
        Object.assign(cuerpo, sinVacios({
          tipo_tarjeta: f.tipo_tarjeta, marca_tarjeta: f.marca_tarjeta, ultimos_4: f.ultimos_4,
          codigo_autorizacion: f.codigo_autorizacion, num_voucher_pos: f.num_voucher_pos,
        }));
        cuerpo.cuotas = f.tipo_tarjeta === "CREDITO" ? Number(f.cuotas) || 1 : 1;
      }
      if (f.metodo_pago === "TRANSFERENCIA") Object.assign(cuerpo, sinVacios({ banco: f.banco, num_operacion: f.num_operacion }));
      if (esAdmin && f.permitir_sobrepago) cuerpo.permitir_sobrepago = true;
      const cuenta = await api(`/api/reservas/${reservaId}/cuenta/pagos/`, { metodo: "POST", cuerpo });
      onGuardado(cuenta, `Pago de ${dinero(montoClp)} registrado.`);
    });
  }

  return (
    <Modal titulo="Registrar pago" onCerrar={onCerrar} onEnviar={enviar} enviando={enviando} textoEnviar="Registrar pago" grande>
      {error && <Alerta>{error.texto}</Alerta>}
      <p className="small text-secondary">Saldo pendiente de la cuenta: <strong>{dinero(Math.max(saldo, 0))}</strong></p>

      <div className="row">
        <div className="col-md-6"><Selector id="pg-metodo" etiqueta="Método de pago" valor={f.metodo_pago} onCambio={cambiarMetodo} opciones={METODOS} error={campo("metodo_pago")} /></div>
        <div className="col-md-6"><Selector id="pg-moneda" etiqueta="Moneda" valor={f.moneda} onCambio={set("moneda")} opciones={OPCIONES_MONEDA} disabled={esTarjeta} error={campo("moneda")} /></div>
      </div>

      {esCLP ? (
        <Entrada id="pg-monto" etiqueta="Monto (CLP)" tipo="number" min="1" step="1" valor={f.monto} onCambio={set("monto")}
                 error={campo("monto") || campo("monto_total")} required autoFocus />
      ) : (
        <div className="row">
          <div className="col-md-6"><Entrada id="pg-monto-orig" etiqueta={`Monto recibido (${f.moneda})`} tipo="number" min="0.01" step="0.01"
                   valor={f.monto_moneda_original} onCambio={set("monto_moneda_original")} error={campo("monto_moneda_original")} required autoFocus /></div>
          <div className="col-md-6"><Entrada id="pg-cambio" etiqueta={`Tipo de cambio (CLP por 1 ${f.moneda})`} tipo="number" min="0.0001" step="0.0001"
                   valor={f.tipo_cambio} onCambio={set("tipo_cambio")} error={campo("tipo_cambio")} required /></div>
          {equivalente !== null && <div className="col-12 mb-3" aria-live="polite"><div className="border rounded p-2 bg-body-tertiary">Equivale a <strong>{dinero(equivalente)}</strong> en pesos.</div></div>}
          {campo("monto_total") && <div className="col-12 text-danger small mb-2">{campo("monto_total")}</div>}
        </div>
      )}

      {excede && (
        <Alerta tipo="warning">
          El monto ({dinero(montoClp)}) es mayor al saldo pendiente ({dinero(Math.max(saldo, 0))}).{" "}
          {esAdmin ? <Casilla id="pg-sobrepago" etiqueta="Permitir pagar más que el saldo (queda a favor del huésped)" marcado={f.permitir_sobrepago} onCambio={set("permitir_sobrepago")} />
                   : "Solo la administradora puede registrar un pago mayor al saldo."}
        </Alerta>
      )}

      {sinCaja && (
        <Alerta tipo="warning">
          No tiene una <strong>caja {f.moneda}</strong> abierta: el efectivo no quedaría en el cuadre del turno.{" "}
          <button type="button" className="btn btn-link btn-sm p-0 align-baseline" onClick={() => onAbrirCaja(f.moneda)}>Abrir caja {f.moneda}</button>
        </Alerta>
      )}

      {esTarjeta && (
        <div className="row">
          <div className="col-md-4"><Selector id="pg-tipo-tarjeta" etiqueta="Tipo de tarjeta" valor={f.tipo_tarjeta} onCambio={set("tipo_tarjeta")} opciones={TIPOS_TARJETA} error={campo("tipo_tarjeta")} /></div>
          <div className="col-md-4"><Entrada id="pg-marca" etiqueta="Marca (opcional)" valor={f.marca_tarjeta} onCambio={set("marca_tarjeta")} maxLength={20} error={campo("marca_tarjeta")} /></div>
          <div className="col-md-4"><Entrada id="pg-ult4" etiqueta="Últimos 4 dígitos" valor={f.ultimos_4} onCambio={(v) => set("ultimos_4")(v.replace(/\D/g, "").slice(0, 4))}
                   inputMode="numeric" maxLength={4} autoComplete="off" error={campo("ultimos_4")} ayuda="Nunca ingrese el número completo ni el CVV." /></div>
          <div className="col-md-4"><Entrada id="pg-auth" etiqueta="Código de autorización" valor={f.codigo_autorizacion} onCambio={set("codigo_autorizacion")} maxLength={30} error={campo("codigo_autorizacion")} /></div>
          <div className="col-md-4"><Entrada id="pg-voucher" etiqueta="N° de voucher del terminal" valor={f.num_voucher_pos} onCambio={set("num_voucher_pos")} maxLength={30} error={campo("num_voucher_pos")} /></div>
          {f.tipo_tarjeta === "CREDITO" && <div className="col-md-4"><Entrada id="pg-cuotas" etiqueta="Cuotas" tipo="number" min="1" max="48" valor={f.cuotas} onCambio={set("cuotas")} error={campo("cuotas")} /></div>}
        </div>
      )}

      {f.metodo_pago === "TRANSFERENCIA" && (
        <div className="row">
          <div className="col-md-6"><Entrada id="pg-banco" etiqueta="Banco de origen" valor={f.banco} onCambio={set("banco")} maxLength={60} error={campo("banco")} /></div>
          <div className="col-md-6"><Entrada id="pg-operacion" etiqueta="N° de operación" valor={f.num_operacion} onCambio={set("num_operacion")} maxLength={40} error={campo("num_operacion")} /></div>
        </div>
      )}
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// Cobro online con tarjeta (Webpay Plus): se crea la transacción y se lleva al cliente a pagar
// ---------------------------------------------------------------------------
export function DialogoCobroOnline({ reservaId, saldo, pasarela, onCerrar }) {
  const clave = useRef(nuevaClave());
  const [monto, setMonto] = useState(saldo > 0 ? Math.round(saldo) : "");
  const [cobro, setCobro] = useState(null); // respuesta del servidor: {url, token, pago, simulada}
  const { enviando, error, ejecutar } = useEnvio();
  const campo = (k) => error?.campos?.[k]?.join(" ");
  const simulada = cobro ? cobro.simulada : pasarela === "SIMULADA";

  async function enviar(e) {
    e.preventDefault();
    if (cobro) { // 2.º paso: llevar al cliente a pagar
      if (cobro.simulada) window.location.assign(`/pagos/retorno/?${new URLSearchParams({ token_ws: cobro.token })}`);
      else irAPasarela(cobro.url, cobro.token);
      return;
    }
    await ejecutar(async () => {
      setCobro(await api(`/api/reservas/${reservaId}/cuenta/cobro-online/`, {
        metodo: "POST", cuerpo: { monto: Number(monto), clave_idempotencia: clave.current },
      }));
    });
  }
  const simularAbandono = () =>
    window.location.assign(`/pagos/retorno/?${new URLSearchParams({ TBK_TOKEN: cobro.token, TBK_ORDEN_COMPRA: "simulada", TBK_ID_SESION: "simulada" })}`);

  return (
    <Modal titulo="Cobrar con tarjeta (online)" onCerrar={() => onCerrar(!!cobro)} onEnviar={enviar} enviando={enviando}
           textoEnviar={!cobro ? "Iniciar cobro" : cobro.simulada ? "Simular pago aprobado" : "Ir a pagar"}>
      {error && <Alerta>{error.texto}</Alerta>}
      {simulada && <Alerta tipo="info"><strong>Pasarela en modo simulado.</strong> No se cobra dinero real; sirve para probar el flujo.</Alerta>}

      {!cobro ? (
        <>
          <p className="small text-secondary">
            Se abrirá la página de pago de la pasarela en esta ventana. Al terminar volverá a la cuenta de la reserva con el resultado.
          </p>
          <Entrada id="co-monto" etiqueta="Monto a cobrar (CLP)" tipo="number" min="1" step="1" valor={monto} onCambio={setMonto}
                   error={campo("monto") || campo("monto_total")} required autoFocus ayuda={`Saldo pendiente: ${dinero(Math.max(saldo, 0))}. Solo pesos chilenos.`} />
        </>
      ) : (
        <>
          <Alerta tipo="success">Cobro de {dinero(monto)} iniciado. El pago queda <strong>pendiente</strong> hasta que el cliente complete la operación.</Alerta>
          {cobro.simulada && (
            <button type="button" className="btn btn-outline-secondary btn-sm" onClick={simularAbandono}>Simular que el cliente abandona el pago</button>
          )}
        </>
      )}
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// Reembolso (solo administradora)
// ---------------------------------------------------------------------------
export function DialogoReembolso({ pago, onCerrar, onHecho, onActualizar }) {
  const maximo = Number(pago.monto_reembolsable);
  const [monto, setMonto] = useState(maximo);
  const [motivo, setMotivo] = useState("");
  const { enviando, error, ejecutar } = useEnvio();
  const campo = (k) => error?.campos?.[k]?.join(" ");
  const online = pago.proveedor !== "MANUAL";

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      try {
        const r = await api(`/api/pagos/${pago.id}/reembolsar/`, { metodo: "POST", cuerpo: { monto: Number(monto), motivo } });
        onHecho(`Reembolso de ${dinero(r.monto)} registrado.`);
      } catch (err) {
        onActualizar(); // si la pasarela no respondió, el reembolso quedó pendiente y debe verse en la cuenta
        throw err;
      }
    });
  }

  return (
    <Modal titulo={`Reembolsar pago ${pago.num_comprobante}`} onCerrar={onCerrar} onEnviar={enviar} enviando={enviando} textoEnviar="Reembolsar">
      {error && <Alerta>{error.texto}</Alerta>}
      <p className="small text-secondary mb-3">
        Pagado {dinero(pago.monto_total)}. Se puede devolver hasta <strong>{dinero(maximo)}</strong>.
        {pago.moneda !== "CLP" && ` El pago fue en ${pago.moneda}: la devolución se calcula en proporción.`}
        {online && " El dinero se devuelve a través de la pasarela."}
      </p>
      <Entrada id="rb-monto" etiqueta="Monto a reembolsar (CLP)" tipo="number" min="1" max={maximo} step="1" valor={monto} onCambio={setMonto}
               error={campo("monto")} required autoFocus />
      <Entrada id="rb-motivo" etiqueta="Motivo" valor={motivo} onCambio={setMotivo} maxLength={255} error={campo("motivo")} required />
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// Anular un pago
// ---------------------------------------------------------------------------
export function DialogoAnular({ pago, onCerrar, onHecho }) {
  const [motivo, setMotivo] = useState("");
  const { enviando, error, ejecutar } = useEnvio();
  const campo = (k) => error?.campos?.[k]?.join(" ");

  async function enviar(e) {
    e.preventDefault();
    await ejecutar(async () => {
      await api(`/api/pagos/${pago.id}/anular/`, { metodo: "POST", cuerpo: { motivo } });
      onHecho(`Pago ${pago.num_comprobante} anulado.`);
    });
  }

  return (
    <Modal titulo={`Anular pago ${pago.num_comprobante}`} onCerrar={onCerrar} onEnviar={enviar} enviando={enviando} textoEnviar="Anular pago">
      {error && <Alerta>{error.texto}</Alerta>}
      <p>
        El pago de <strong>{dinero(pago.monto_total)}</strong> dejará de contar en la cuenta y su comprobante quedará anulado.
        Esta acción queda registrada en la auditoría.
      </p>
      <Entrada id="an-motivo" etiqueta="Motivo (opcional)" valor={motivo} onCambio={setMotivo} maxLength={60} error={campo("motivo")} autoFocus />
    </Modal>
  );
}
