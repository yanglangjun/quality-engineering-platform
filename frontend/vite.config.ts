import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "QEP_");
  const qepTarget = env.QEP_API_TARGET || "http://127.0.0.1:8765";

  return {
    plugins: [react()],
    server: {
      proxy: {
        "/api": {
          target: qepTarget,
          changeOrigin: true,
          configure(proxy) {
            proxy.on("proxyReq", (request) => request.removeHeader("origin"));
          },
        },
      },
    },
    preview: {
      proxy: {
        "/api": {
          target: qepTarget,
          changeOrigin: true,
          configure(proxy) {
            proxy.on("proxyReq", (request) => request.removeHeader("origin"));
          },
        },
      },
    },
  };
});
