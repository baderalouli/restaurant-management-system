import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// base './' so the built assets load from file:// inside Electron.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: './',
  server: { port: 5173, host: true },
});
