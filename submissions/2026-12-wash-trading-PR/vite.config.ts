import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } },
  build: { outDir: "frontend-dist", emptyOutDir: true },
  server: {
    proxy: Object.fromEntries(["/api", "/example.csv", "/samples", "/case-study"].map(path => [path, {
      target: "http://127.0.0.1:8766", changeOrigin: true,
      configure(proxy) { proxy.on("proxyReq", req => req.removeHeader("origin")); }
    }]))
  }
});
