import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// En producción la plantilla carga la entrada con nombre hasheado (app.<hash>.js). Si otro paquete la importa como
// "./app.js", el navegador la trata como un módulo distinto y la aplicación se ejecuta dos veces: se corta el build.
const entradaNoSeImporta = {
  name: "entrada-no-se-importa",
  generateBundle(_opciones, paquetes) {
    const todos = Object.values(paquetes).filter((p) => p.type === "chunk");
    const entradas = new Set(todos.filter((p) => p.isEntry).map((p) => p.fileName));
    for (const p of todos) {
      if ([...p.imports, ...p.dynamicImports].some((nombre) => entradas.has(nombre))) {
        this.error(`${p.fileName} importa el archivo de entrada: agregue el módulo compartido a "shared" en manualChunks.`);
      }
    }
  },
};

// El build queda en static/app con nombres fijos; Django lo sirve con WhiteNoise y {% static %}.
export default defineConfig({
  plugins: [react(), entradaNoSeImporta],
  base: "/static/app/",
  build: {
    outDir: "../static/app",
    emptyOutDir: true,
    // Un solo app.css (Bootstrap + panel + sitio público): las plantillas de Django enlazan ese único archivo,
    // aunque el panel se cargue como paquete aparte (import dinámico).
    cssCodeSplit: false,
    rollupOptions: {
      output: {
        entryFileNames: "app.js",
        chunkFileNames: "app-[name].js",
        assetFileNames: "app[extname]",
        // WhiteNoise hashea la entrada; los chunks compartidos evitan que el panel vuelva a cargarla por la ruta original.
        manualChunks(id) {
          // Cada icono se queda en el paquete que lo usa. El panel y el sitio público no deben compartir iconos.
          if (id.includes("/node_modules/") && !id.includes("/bootstrap-icons/")) return "vendor";
          // Estos módulos los usan tanto la entrada pública como los paquetes diferidos del panel.
          if (["api.js", "fechas.js", "formatos.js", "rut.js", "ConsentimientoModal.jsx", "publico/usoPublico.js"].some((archivo) => id.endsWith(`/src/${archivo}`))) {
            return "shared";
          }
        },
      },
    },
  },
  server: { proxy: { "/api": "http://127.0.0.1:8000", "/logout": "http://127.0.0.1:8000" } },
});
