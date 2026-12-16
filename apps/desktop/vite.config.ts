import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// base './' so the built assets load from file:// inside Electron.
// Single-origin: /api and /ws are proxied to the backend, so one URL
// (LAN IP or Cloudflare quick-tunnel) serves frontend + API + WebSocket.
// allowedHosts: true lets the tunnel hostname (trycloudflare.com) through.
const proxy = {
  '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
  '/ws': { target: 'ws://127.0.0.1:8000', ws: true },
};
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: './',
  server: { port: 5173, host: true, allowedHosts: true, proxy },
  preview: { port: 5173, host: true, allowedHosts: true, proxy },
});
