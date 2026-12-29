import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'VITE_');
  if (mode === 'production' && !env.VITE_API_URL?.trim()) {
    throw new Error('VITE_API_URL must be set for a production web build.');
  }
  return {
    plugins: [react()],
    server: {
      // Docker Desktop bind mounts may not forward Windows file events.
      watch: process.env.DWP_WATCH_POLLING === '1'
        ? { usePolling: true, interval: 1000 }
        : undefined,
    },
  };
});
