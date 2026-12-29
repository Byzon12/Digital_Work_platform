import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'VITE_');
  if (mode === 'production' && !env.VITE_API_URL?.trim()) {
    throw new Error('VITE_API_URL must be set for a production admin build.');
  }
  return { plugins: [react()], server: {
    host: '0.0.0.0', port: 5174,
    watch: process.env.DWP_WATCH_POLLING === '1'
      ? { usePolling: true, interval: 1000 }
      : undefined,
  } };
});
