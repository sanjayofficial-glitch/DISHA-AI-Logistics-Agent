import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

/**
 * The browser must never call 127.0.0.1:8000 directly — in a hosted preview the
 * user's browser is not the sandbox. All API traffic goes to the relative
 * `/api` path and Vite proxies it to the DISHA FastAPI service.
 *
 * Set DISHA_API_PROXY (e.g. https://my-api.example.com) to point the proxy at a
 * deployed backend instead of the local one.
 */
const API_TARGET = process.env.DISHA_API_PROXY ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    // Preview hosts are dynamic (*.e2b.app), so allow any Host header.
    allowedHosts: true,
    proxy: {
      "/api": {
        target: API_TARGET,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  preview: {
    host: "0.0.0.0",
    port: 4173,
    allowedHosts: true,
    proxy: {
      "/api": {
        target: API_TARGET,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
