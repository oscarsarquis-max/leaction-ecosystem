import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

function inicioDirectoryIndex() {
  const rewrite = (req) => {
    const [path, query] = (req.url || '').split('?');
    const target =
      path === '/inicio' || path === '/inicio/'
        ? '/inicio/index.html'
        : path === '/inicio/educacao' || path === '/inicio/educacao/'
          ? '/inicio/educacao/index.html'
          : null;
    if (target) req.url = query ? `${target}?${query}` : target;
  };
  return {
    name: 'inicio-directory-index',
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        rewrite(req);
        next();
      });
    },
    configurePreviewServer(server) {
      server.middlewares.use((req, _res, next) => {
        rewrite(req);
        next();
      });
    },
  };
}

export default defineConfig({
  plugins: [inicioDirectoryIndex(), react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_PROXY_TARGET || 'http://127.0.0.1:5010',
        changeOrigin: true,
      },
    },
  },
});
