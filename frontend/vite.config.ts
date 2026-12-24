import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    // Local-only binding by default for privacy and safety
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
});
