import { defineConfig } from "vite";

// The backend runs on its own port (`make run`). In development the page calls
// `/api/...` on the Vite server, which forwards it to the backend without the
// `/api` prefix, so the browser sees one origin and no CORS is needed.
export default defineConfig({
  server: {
    // Same loopback address as the backend; plain "localhost" may resolve to ::1.
    host: "127.0.0.1",
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
