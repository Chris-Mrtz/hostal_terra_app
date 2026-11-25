// Reduce las fotos del celular (de 3 a 10 MB) antes de enviarlas: máx. 1600 px de lado, JPEG 85 %.
// Un PDF se envía tal cual. Si algo falla (navegador antiguo), se devuelve el archivo original.
export async function reducirImagen(archivo, { maxLado = 1600, calidad = 0.85 } = {}) {
  if (!archivo?.type?.startsWith("image/")) return archivo;
  try {
    const bitmap = await createImageBitmap(archivo);
    const escala = Math.min(1, maxLado / Math.max(bitmap.width, bitmap.height));
    const lienzo = document.createElement("canvas");
    lienzo.width = Math.round(bitmap.width * escala);
    lienzo.height = Math.round(bitmap.height * escala);
    const ctx = lienzo.getContext("2d");
    ctx.fillStyle = "#fff"; // el JPEG no tiene transparencia
    ctx.fillRect(0, 0, lienzo.width, lienzo.height);
    ctx.drawImage(bitmap, 0, 0, lienzo.width, lienzo.height);
    bitmap.close?.();
    const blob = await new Promise((ok) => lienzo.toBlob(ok, "image/jpeg", calidad));
    if (!blob || blob.size >= archivo.size) return archivo; // no empeorar un archivo que ya era liviano
    return new File([blob], "documento.jpg", { type: "image/jpeg" });
  } catch {
    return archivo;
  }
}

export const tamanoLegible = (bytes) => (bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`);
