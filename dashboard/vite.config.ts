import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The built dashboard is written into the Python package and served by `pramana live`.
// During development (`npm run dev`), API and WebSocket calls go to the running Pramana server.
export default defineConfig({
  plugins: [react()],
  base: "/",
  build: {
    outDir: "../src/pramana/web/app",
    emptyOutDir: true,
    sourcemap: false,
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/video.mjpg": "http://127.0.0.1:8000",
      "/phone-qr.svg": "http://127.0.0.1:8000",
      "/guide": "http://127.0.0.1:8000",
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
    },
  },
});
