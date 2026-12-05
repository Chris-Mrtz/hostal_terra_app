// Textos del formulario de check-in (español / inglés). Los mensajes de validación que llegan del servidor
// están en español; los de este archivo se muestran en el idioma elegido.
export const IDIOMAS = [["es", "Español"], ["en", "English"]];

const TEXTOS = {
  es: {
    idioma: "Idioma", paso: "Paso {n} de {total}", siguiente: "Siguiente", atras: "Atrás", comenzar: "Comenzar", enviar: "Enviar check-in", enviando: "Enviando…",
    cargando: "Cargando su reserva…", opcional: "opcional", requerido: "Este dato es obligatorio.",
    nombrePaso: { bienvenida: "Bienvenida", datos: "Sus datos", documento: "Documento", consentimiento: "Consentimiento", firma: "Firma", revision: "Revisión" },
    // bienvenida
    hola: "Hola, {nombre}", introTitulo: "Check-in en línea", intro: "Complete este formulario antes de llegar y su ingreso será mucho más rápido.",
    reserva: "Su reserva", codigo: "Código", llegada: "Llegada", salida: "Salida", habitacion: "Habitación",
    necesitara: "Qué necesitará", nec1: "Su cédula de identidad o pasaporte (una foto o un PDF).", nec2: "Unos 3 minutos.", nec3: "Dibujar su firma con el dedo.",
    privacidad: "Sus datos se guardan cifrados y solo se usan para su alojamiento.",
    // datos
    datosTitulo: "Sus datos", nombres: "Nombres", apellidos: "Apellidos", nacionalidad: "Nacionalidad", email: "Correo electrónico", telefono: "Teléfono",
    emailAyuda: "Le enviaremos la confirmación a este correo.", horaLlegada: "Hora estimada de llegada", horaNose: "Aún no lo sé", horaAyuda: "Nos ayuda a recibirlo.",
    // documento
    docTitulo: "Su documento de identidad", tipoDoc: "Tipo de documento", rut: "RUT (cédula chilena)", pasaporte: "Pasaporte", dni: "DNI / otro documento",
    numeroDoc: "Número de documento", vencimiento: "Fecha de vencimiento", archivo: "Foto o PDF del documento", archivoElegir: "Tomar o elegir una foto",
    archivoCambiar: "Cambiar archivo", archivoAyuda: "Que se vea completo y legible. JPG, PNG o PDF.", archivoReducido: "Reducimos el tamaño de la foto automáticamente.",
    // consentimiento
    consTitulo: "Consentimiento informado", consAcepto: "He leído y acepto el tratamiento de mis datos personales.",
    // firma
    firmaTitulo: "Su firma", firmaAyuda: "Dibuje su firma con el dedo en el recuadro.", firmaBorrar: "Borrar y volver a firmar", firmaVacia: "Dibuje su firma aquí",
    // revisión
    revTitulo: "Revise y envíe", revAyuda: "Verifique que sus datos estén correctos.", editar: "Editar", firmaRegistrada: "Firma registrada", sinFirma: "Se tomará en recepción",
    archivoAdjunto: "Archivo adjunto", horaNoIndicada: "No indicada",
    // listo
    listoTitulo: "¡Listo, {nombre}!", listoTexto: "Su check-in en línea quedó registrado. ¡Nos vemos pronto!", listoFirma: "Al llegar, recepción le pedirá su firma y verificará su documento.",
    listoVerifica: "Al llegar, recepción verificará su documento.", listoGuardar: "Puede cerrar esta página.",
    // estados
    yaCompleto: "Ya completó su check-in en línea", yaCompletoTexto: "No necesita hacer nada más. Si desea corregir algún dato, avise a recepción.",
    cerrado: "El check-in ya está registrado", cerradoTexto: "Su ingreso ya fue registrado en recepción. ¡Disfrute su estadía!",
    enlaceInvalido: "Este enlace no es válido o ya venció", enlaceInvalidoTexto: "Pida un enlace nuevo a recepción.",
    sinConexion: "No hay conexión con el servidor. Revise su internet e intente de nuevo.", muchosIntentos: "Demasiados intentos. Espere un minuto e intente de nuevo.",
    errorEnvio: "No pudimos enviar su check-in.", reintentar: "Reintentar",
    // validación
    vEmail: "Escriba un correo válido, por ejemplo nombre@correo.com.", vRut: "El RUT no es válido. Revise el número y el dígito verificador.",
    vDoc: "Use entre 5 y 20 letras o números.", vVencido: "El documento está vencido.", vArchivo: "Adjunte una foto o PDF de su documento.",
    vArchivoGrande: "El archivo es muy pesado (máximo {mb} MB).", vArchivoTipo: "Use una foto JPG o PNG, o un PDF.", vConsentimiento: "Debe aceptar para continuar.", vFirma: "Dibuje su firma para continuar.",
    vFecha: "Use una fecha válida.", revisePaso: "Revise los campos marcados.",
    // servicios y pedidos
    pestanas: { checkin: "Check-in", servicios: "Servicios", pedidos: "Mis pedidos" },
    categoria: { ARTESANIA: "Artesanía", CAMPING: "Camping", CAFETERIA: "Cafetería" },
    serviciosAyuda: "Lo que pida se confirma en recepción y se suma a la cuenta de su reserva.",
    serviciosSoloVer: "Puede mirar el catálogo. Podrá pedir cuando recepción registre su llegada.",
    sinServicios: "Por ahora no hay productos disponibles.", cantidad: "Cantidad", pedir: "Pedir", pidiendo: "Enviando…", agotado: "Agotado",
    pedidoEnviado: "Pedido enviado: {nombre}. Recepción lo confirmará.", sinPedidos: "Todavía no ha hecho pedidos.", actualizar: "Actualizar",
    estadoPedido: { PENDIENTE: "Por confirmar", CONFIRMADO: "Confirmado", DEVUELTO: "Devuelto", RECHAZADO: "Rechazado" },
    cargandoLista: "Cargando…",
  },
  en: {
    idioma: "Language", paso: "Step {n} of {total}", siguiente: "Next", atras: "Back", comenzar: "Start", enviar: "Submit check-in", enviando: "Sending…",
    cargando: "Loading your booking…", opcional: "optional", requerido: "This field is required.",
    nombrePaso: { bienvenida: "Welcome", datos: "Your details", documento: "ID document", consentimiento: "Consent", firma: "Signature", revision: "Review" },
    hola: "Hello, {nombre}", introTitulo: "Online check-in", intro: "Complete this form before you arrive and your check-in will be much faster.",
    reserva: "Your booking", codigo: "Code", llegada: "Arrival", salida: "Departure", habitacion: "Room",
    necesitara: "What you will need", nec1: "Your ID card or passport (a photo or a PDF).", nec2: "About 3 minutes.", nec3: "To draw your signature with your finger.",
    privacidad: "Your data is stored encrypted and only used for your stay.",
    datosTitulo: "Your details", nombres: "First names", apellidos: "Last names", nacionalidad: "Nationality", email: "Email", telefono: "Phone",
    emailAyuda: "We will send the confirmation to this email.", horaLlegada: "Estimated arrival time", horaNose: "I don't know yet", horaAyuda: "It helps us welcome you.",
    docTitulo: "Your ID document", tipoDoc: "Document type", rut: "RUT (Chilean ID)", pasaporte: "Passport", dni: "National ID / other", numeroDoc: "Document number",
    vencimiento: "Expiry date", archivo: "Photo or PDF of the document", archivoElegir: "Take or choose a photo", archivoCambiar: "Change file",
    archivoAyuda: "The whole document must be visible and readable. JPG, PNG or PDF.", archivoReducido: "We shrink the photo automatically.",
    consTitulo: "Informed consent", consAcepto: "I have read and accept the processing of my personal data.",
    firmaTitulo: "Your signature", firmaAyuda: "Draw your signature with your finger in the box.", firmaBorrar: "Clear and sign again", firmaVacia: "Draw your signature here",
    revTitulo: "Review and submit", revAyuda: "Please check that your details are correct.", editar: "Edit", firmaRegistrada: "Signature captured", sinFirma: "Will be taken at reception",
    archivoAdjunto: "Attached file", horaNoIndicada: "Not provided",
    listoTitulo: "All set, {nombre}!", listoTexto: "Your online check-in has been recorded. See you soon!", listoFirma: "On arrival, reception will ask for your signature and check your document.",
    listoVerifica: "On arrival, reception will check your document.", listoGuardar: "You can close this page.",
    yaCompleto: "You have already completed your online check-in", yaCompletoTexto: "Nothing else to do. If you need to correct any detail, tell reception.",
    cerrado: "Check-in is already registered", cerradoTexto: "Your arrival was already registered at reception. Enjoy your stay!",
    enlaceInvalido: "This link is not valid or has expired", enlaceInvalidoTexto: "Ask reception for a new link.",
    sinConexion: "Cannot reach the server. Check your internet and try again.", muchosIntentos: "Too many attempts. Wait a minute and try again.",
    errorEnvio: "We could not submit your check-in.", reintentar: "Try again",
    vEmail: "Enter a valid email, for example name@mail.com.", vRut: "The RUT is not valid. Check the number and check digit.",
    vDoc: "Use between 5 and 20 letters or numbers.", vVencido: "The document has expired.", vArchivo: "Attach a photo or PDF of your document.",
    vArchivoGrande: "The file is too large (maximum {mb} MB).", vArchivoTipo: "Use a JPG or PNG photo, or a PDF.", vConsentimiento: "You must accept to continue.", vFirma: "Draw your signature to continue.",
    vFecha: "Enter a valid date.", revisePaso: "Please review the highlighted fields.",
    pestanas: { checkin: "Check-in", servicios: "Services", pedidos: "My orders" },
    categoria: { ARTESANIA: "Handicrafts", CAMPING: "Camping", CAFETERIA: "Café" },
    serviciosAyuda: "Reception confirms your order and adds it to your booking account.",
    serviciosSoloVer: "You can browse the catalogue. Ordering opens once reception registers your arrival.",
    sinServicios: "There are no products available right now.", cantidad: "Quantity", pedir: "Order", pidiendo: "Sending…", agotado: "Sold out",
    pedidoEnviado: "Order sent: {nombre}. Reception will confirm it.", sinPedidos: "You have not ordered anything yet.", actualizar: "Refresh",
    estadoPedido: { PENDIENTE: "Awaiting confirmation", CONFIRMADO: "Confirmed", DEVUELTO: "Returned", RECHAZADO: "Declined" },
    cargandoLista: "Loading…",
  },
};

// Idioma inicial: el del navegador si es inglés; en cualquier otro caso, español.
export const idiomaInicial = () => ((globalThis.navigator?.language || "es").toLowerCase().startsWith("en") ? "en" : "es");

export function traductor(idioma) {
  const dic = TEXTOS[idioma] || TEXTOS.es;
  return (clave, vars = {}) => {
    if (!clave) return "";
    const base = clave.split(".").reduce((o, k) => o?.[k], dic) ?? clave.split(".").reduce((o, k) => o?.[k], TEXTOS.es) ?? clave;
    return typeof base === "string" ? base.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? `{${k}}`) : base;
  };
}
