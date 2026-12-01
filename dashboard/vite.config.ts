import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The built dashboard is written into the Python package and served by `pramana live`.
// During development (`npm run dev`), API and WebSocket calls go to the running Pramana server.
// `npm run build:pages` builds the replay-only version for GitHub Pages (no server needed).
export default defineConfig(({ mode }) => {
  const pages = mode === "pages";
  return {
    plugins: [react()],
    base: pages ? "/pramana/" : "/",
    define: pages ? { "import.meta.env.VITE_REPLAY": JSON.stringify("demo") } : {},
    build: {
      outDir: pages ? "dist/pages" : "../src/pramana/web/app",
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
  };
});
