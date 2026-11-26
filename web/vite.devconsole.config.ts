import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath, URL } from 'node:url';

/** The developer console (spec 032): a second, separate build.
 *
 *  Output goes to `web/dist-dev`, which only `engine/tools/dev_console.py` on
 *  the owner's PC serves. It is never copied to a box, and the site console's
 *  own build (`vite.config.ts` -> `web/dist`) never imports anything under
 *  `src/devconsole/`. `publicDir: false` keeps the site's manifest, service
 *  worker and icons out of it. */
export default defineConfig({
  base: '/',
  publicDir: false,
  plugins: [react()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  build: {
    outDir: 'dist-dev',
    emptyOutDir: true,
    rollupOptions: {
      input: fileURLToPath(new URL('./dev-console.html', import.meta.url)),
    },
  },
  server: {
    port: 5175,
    proxy: { '/local': { target: 'http://127.0.0.1:8765', changeOrigin: true } },
  },
});
