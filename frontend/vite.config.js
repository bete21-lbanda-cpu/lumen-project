import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const healthProxy = {
  "^/local-acquisition-health$": {
    target: "http://192.168.1.140:8010",
    rewrite: () => "/led-status",
    timeout: 4000,
    proxyTimeout: 3500,
    bypass: (request) => {
      const loopback = ["127.0.0.1", "::1", "::ffff:127.0.0.1"];
      if (request.method !== "GET" || !loopback.includes(request.socket.remoteAddress)) return false;
    },
  },
};
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: { proxy: healthProxy },
  preview: { proxy: healthProxy },
})
