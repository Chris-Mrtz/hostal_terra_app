// Contenido editable del sitio público. Un solo lugar para cambiar textos y datos de contacto.
//
// IMPORTANTE: los datos de contacto que queden vacíos ("") NO se muestran en el sitio (no se inventan).
// Los textos de Historia y Nosotros son BORRADORES sin datos verificables: reemplácelos por los reales.

// Ruta base de los archivos estáticos (en producción: "/static/app/").
const BASE = import.meta.env.BASE_URL;

export const HOSTAL = {
  nombre: "Hostal Terra",
  calle: "Blanco Encalada 974", // calle, localidad y región: datos estructurados para los buscadores
  localidad: "Puerto Natales",
  region: "Magallanes y de la Antártica Chilena",
  ciudad: "Puerto Natales, Región de Magallanes y de la Antártica Chilena",
  direccion: "Blanco Encalada 974, Puerto Natales", // activa el botón "Cómo llegar"
  telefono: "", // EDITAR. Ej.: "+56 61 222 3344"
  whatsapp: "", // EDITAR. Solo dígitos con código de país. Ej.: "56912345678"
  email: "contacto@hostalterra.cl",
  horarioRecepcion: "", // EDITAR. Ej.: "Todos los días, de 8:00 a 22:00"
  horaCheckin: "", // EDITAR. Ej.: "15:00"
  horaCheckout: "", // EDITAR. Ej.: "12:00"
  instagram: "", // EDITAR. URL completa
  // TODO: coordenadas reales del hostal (en Google Maps: clic derecho sobre el lugar). Mientras sea null no se
  // muestra el mapa incrustado, para no marcar un punto equivocado. Ej.: { lat: -51.7300, lng: -72.5000 }
  mapa: null,
  // Foto de fondo de todo el sitio (horizontal, idealmente 1600 px de ancho o más). Vacía = fondo liso oscuro.
  // El archivo va en frontend/public/fotos/.
  fotoPortada: `${BASE}fotos/portada.webp`,
};

export const PORTADA = {
  titulo: "Disfrute la Patagonia como si estuviera en casa",
  bajada: "Puerto Natales le espera para descubrir sus mágicos rincones, con un descanso reconfortante y placentero. ¿Ya programó su viaje? Revise la disponibilidad y descubra nuestras habitaciones.",
};

// Franja bajo el buscador de la portada. "id" elige el icono (ver Inicio.jsx).
export const CONFIANZA = [
  { id: "bano", texto: "Baño privado" },
  { id: "directa", texto: "Reserva directa" },
  { id: "comision", texto: "Sin comisión de intermediarios" },
  { id: "confirmacion", texto: "Confirmación del hostal" },
];

// Indicaciones de llegada (página Ubicación). Las que tengan el texto vacío no se muestran.
export const COMO_LLEGAR = [
  { desde: "Desde el terminal de buses", texto: "" }, // TODO: cómo llegar desde el terminal de buses
  { desde: "Desde el aeropuerto", texto: "" }, // TODO: cómo llegar desde el aeropuerto
];

// Reseñas REALES de huéspedes. Con la lista vacía la sección no se muestra. No invente reseñas ni notas.
// "fuente" es el enlace a la publicación original (opcional).
export const RESENAS = [
  // { autor: "Nombre", origen: "Ciudad o país", texto: "Texto tal como lo escribió", fuente: "https://..." },
];

// Aviso de temporada alta: meses (1 a 12) en que se muestra.
export const TEMPORADA_ALTA = {
  meses: [10, 11, 12, 1, 2, 3],
  texto: "Temporada alta (octubre a marzo): le recomendamos reservar con anticipación.",
};

// Fotos del hostal en general (fachada, living, desayunador, entorno...). Se muestran en la portada.
// Copie los archivos a frontend/public/fotos/ y agregue líneas. "alt" describe la imagen
// para quien no puede verla: es obligatorio. "ancho" y "alto" (opcionales, en píxeles) evitan saltos de diseño.
// La primera foto se muestra grande; con 6 fotos el mosaico de escritorio queda sin huecos.
// Las fotos de cada HABITACIÓN se suben desde el panel (Habitaciones > Fotos).
export const FOTOS_HOSTAL = [
  { src: `${BASE}fotos/fachada.jpg`, alt: "Fachada del hostal, revestida en madera, con portón de entrada", ancho: 1024, alto: 768 },
  { src: `${BASE}fotos/recepcion.jpg`, alt: "Mesón de recepción junto a la escalera de madera", ancho: 1024, alto: 683 },
  { src: `${BASE}fotos/comedor.jpg`, alt: "Comedor con mesas de madera, sillón y escalera", ancho: 1024, alto: 768 },
  { src: `${BASE}fotos/desayunador.jpg`, alt: "Comedor con mesas y mesón de servicio", ancho: 1024, alto: 683 },
  { src: `${BASE}fotos/sala.jpg`, alt: "Sala con mesa junto a la ventana y puerta de madera", ancho: 1024, alto: 768 },
  { src: `${BASE}fotos/juegos.jpg`, alt: "Estante con juegos de mesa junto a un pasillo", ancho: 1024, alto: 683 },
];

export const DESCRIPCION_TIPO = {
  DOBLE: "Habitación para dos personas, con baño privado.",
  MATRIMONIAL: "Habitación con cama matrimonial y baño privado.",
};

// Mientras no haya fotos reales, el sitio reserva el espacio donde irán (marcos con el texto "Foto próximamente").
// Cuando termine de subir las fotos, o si prefiere no mostrar nada donde falte una, ponga false.
export const ESPACIOS_FOTO = true;

// Etiquetas de los espacios de la sección "El hostal" (hasta 4). Se reemplazan solos al llenar FOTOS_HOSTAL.
export const ESPACIOS_FOTO_HOSTAL = ["Fachada", "Interior del hostal", "Alrededores"];

export const COMO_RESERVAR = [
  { titulo: "Elija sus fechas", texto: "Indique llegada, salida y cuántas personas viajan. Las habitaciones libres se consultan en el momento." },
  { titulo: "Escoja la habitación", texto: "Ve el precio por noche y el total de la estadía antes de dejar sus datos." },
  { titulo: "Deje sus datos", texto: "Nombre, correo y teléfono. El hostal revisa la solicitud y confirma la reserva." },
];

// BORRADOR: sustituir por la historia real del hostal.
export const HISTORIA = [
  "Quien llega a Puerto Natales suele venir de lejos y con ganas de salir a caminar. Pensamos el hostal para ese momento, antes de partir o al volver de la ruta: una cama firme y un baño propio.",
  "Esta página contará cómo nació Hostal Terra, quiénes lo levantaron y qué ha cambiado desde entonces.",
];

// BORRADOR: sustituir por el equipo y la forma de atender reales.
export const NOSOTROS = [
  "Hostal Terra ofrece habitaciones dobles y matrimoniales con baño privado en Puerto Natales.",
  "Trabajamos con reserva directa: usted ve en tiempo real qué habitaciones están libres y el hostal confirma cada solicitud.",
];

export const PREGUNTAS = [
  { p: "¿La reserva queda confirmada al enviar el formulario?", r: "No. Queda pendiente hasta que el hostal la revise y la confirme. Con el código que recibe puede consultar por ella." },
  { p: "Somos más personas de las que caben en una habitación. ¿Qué hago?", r: "Cada habitación tiene su propia capacidad. Puede hacer una solicitud por cada habitación que necesite o contactarnos para coordinar el grupo." },
  { p: "¿Puedo reservar más de 30 noches?", r: "Por esta web se reservan hasta 30 noches. Para estadías más largas, contáctenos directamente." },
  { p: "¿Qué pasa con mis datos personales?", r: "Los usamos solo para gestionar su estadía, según las Leyes N° 19.628 y N° 21.719. Se conservan por el plazo legal y luego se anonimizan." },
];

// Política de privacidad. TEXTO BASE: debe revisarlo la asesoría legal del hostal antes de abrir reservas reales.
// El plazo de conservación debe coincidir con HUESPED_RETENCION_DIAS (365 días).
export const PRIVACIDAD = [
  { titulo: "Qué datos pedimos", texto: "Nombre y apellidos, correo, teléfono si lo proporciona, nacionalidad y documento de identidad, además de las fechas, la habitación y la cantidad de personas de su reserva. En el check-in también la imagen del documento y su firma." },
  { titulo: "Para qué los usamos", texto: "Para gestionar su reserva y alojamiento y cumplir las obligaciones legales de registro de huéspedes. No los usamos para otros fines." },
  { titulo: "Cómo los protegemos", texto: "El número de documento, la imagen del documento y la firma se guardan cifrados. Solo accede el personal autorizado del hostal." },
  { titulo: "Cuánto tiempo los conservamos", texto: "Hasta un año después de su estadía. Luego se eliminan o anonimizan; los registros contables se conservan según exige la ley." },
  { titulo: "Dónde se alojan", texto: "En un proveedor de servicios en la nube que puede estar fuera de Chile." },
  { titulo: "Sus derechos", texto: "Puede pedir acceso, rectificación, supresión u oposición sobre sus datos, según la Ley N° 19.628 y su reforma, la Ley N° 21.719." },
];

export const urlComoLlegar = (direccion) =>
  `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${direccion}, Chile`)}`;

export const urlWhatsApp = (numero) => `https://wa.me/${numero.replace(/\D/g, "")}`;
