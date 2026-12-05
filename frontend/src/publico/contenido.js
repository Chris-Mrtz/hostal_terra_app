// Contenido editable del sitio público. Un solo lugar para cambiar textos y datos de contacto.
//
// IMPORTANTE: los datos de contacto que queden vacíos ("") NO se muestran en el sitio (no se inventan).
// Los textos de Historia y Nosotros son BORRADORES sin datos verificables: reemplácelos por los reales.

// Ruta base de los archivos estáticos (en producción: "/static/app/").
const BASE = import.meta.env.BASE_URL;

export const HOSTAL = {
  nombre: "Hostal Terra",
  ciudad: "Puerto Natales, Región de Magallanes y de la Antártica Chilena",
  direccion: "", // EDITAR. Ej.: "Calle 123, Puerto Natales". Activa el mapa y el botón "Cómo llegar".
  telefono: "", // EDITAR. Ej.: "+56 61 222 3344"
  whatsapp: "", // EDITAR. Solo dígitos con código de país. Ej.: "56912345678"
  email: "", // EDITAR
  horarioRecepcion: "", // EDITAR. Ej.: "Todos los días, de 8:00 a 22:00"
  horaCheckin: "", // EDITAR. Ej.: "15:00"
  horaCheckout: "", // EDITAR. Ej.: "12:00"
  instagram: "", // EDITAR. URL completa
  // Coordenadas para el mapa. Por defecto, el centro de Puerto Natales: AJUSTAR a la ubicación real del hostal.
  mapa: { lat: -51.7309, lng: -72.4977 },
  // Foto grande de la portada (horizontal, mínimo 1600 px de ancho). Vacía = se usa la foto principal de una
  // habitación y, si ninguna tiene fotos, la ilustración de relieve.
  // Ej.: `${BASE}fotos/portada.jpg`  (el archivo va en frontend/public/fotos/portada.jpg)
  fotoPortada: "",
};

export const PORTADA = {
  titulo: "Habitaciones con baño privado en Puerto Natales",
  bajada: "Su base en Puerto Natales para visitar Torres del Paine. Reserve directo con el hostal y vea en el momento qué habitaciones están libres.",
};

// Franja bajo el buscador de la portada. "id" elige el icono (ver Inicio.jsx).
export const CONFIANZA = [
  { id: "bano", texto: "Baño privado" },
  { id: "directa", texto: "Reserva directa" },
  { id: "comision", texto: "Sin comisión de intermediarios" },
  { id: "confirmacion", texto: "Confirmación del hostal" },
];

// Fotos del hostal en general (fachada, living, desayunador, entorno...). Se muestran en la portada.
// Copie los archivos a frontend/public/fotos/ y descomente/agregue líneas. "alt" describe la imagen
// para quien no puede verla: es obligatorio. "ancho" y "alto" (opcionales, en píxeles) evitan saltos de diseño.
// Las fotos de cada HABITACIÓN se suben desde el panel (Habitaciones > Fotos).
export const FOTOS_HOSTAL = [
  // { src: `${BASE}fotos/fachada.jpg`, alt: "Fachada del hostal con la cordillera al fondo", ancho: 1600, alto: 1200 },
  // { src: `${BASE}fotos/living.jpg`, alt: "Sala de estar con sillones y ventanal" },
  // { src: `${BASE}fotos/desayuno.jpg`, alt: "Mesa del desayuno" },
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

export const urlComoLlegar = (direccion) =>
  `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${direccion}, Puerto Natales, Chile`)}`;
