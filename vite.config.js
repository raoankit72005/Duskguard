import { defineConfig } from "vite";
export default defineConfig({
  define: { global: "globalThis" },
  server: {
    proxy: {
      "/demo": {
        target: "http://127.0.0.1:8787",
        rewrite: (path) => path.replace(/^\/demo/, ""),
      },
    },
  },
});

