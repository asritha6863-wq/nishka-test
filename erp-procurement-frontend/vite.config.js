import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  base: '/api/procurement-portal/',
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
  server: { port: 5173 },
});
