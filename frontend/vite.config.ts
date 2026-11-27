import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

// En desarrollo Vite sirve el frontend (5173) y reenvía /api al backend (8000).
export default defineConfig({
  plugins: [svelte()],
  server: { host: true, proxy: { '/api': 'http://localhost:8000' } },
});
