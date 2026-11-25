import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// El build queda en static/app con nombres fijos; Django lo sirve con WhiteNoise y {% static %}.
export default defineConfig({
  plugins: [react()],
  base: "/static/app/",
  build: {
    outDir: "../static/app",
    emptyOutDir: true,
    // Un solo app.css (Bootstrap + panel + sitio público): las plantillas de Django enlazan ese único archivo,
    // aunque el panel se cargue como paquete aparte (import dinámico).
    cssCodeSplit: false,
    rollupOptions: {
      output: { entryFileNames: "app.js", chunkFileNames: "app-[name].js", assetFileNames: "app[extname]" },
    },
  },
  server: { proxy: { "/api": "http://127.0.0.1:8000", "/logout": "http://127.0.0.1:8000" } },
});
