import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

// In development the API runs on :8000 and Vite proxies /api, so the app and API share an
// origin (the refresh cookie stays SameSite=Strict and no CORS is needed).
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000", changeOrigin: true } },
  },
  build: {
    sourcemap: false,
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      output: { manualChunks: { react: ["react", "react-dom", "react-router-dom"], query: ["@tanstack/react-query", "axios"] } },
    },
  },
  css: { preprocessorOptions: { scss: { quietDeps: true, silenceDeprecations: ["mixed-decls", "color-functions", "global-builtin", "import"] } } },
});
