import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

function document(script, styles = []) {
  return '<!doctype html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<meta name="theme-color" content="#FAFAFA"><title>Vantage | Local Intelligence</title>' +
    styles.map(url => '<link rel="stylesheet" href="' + url + '">').join('') +
    '</head><body><div id="root"></div><script type="module" src="' + script +
    '"></script></body></html>';
}

export default defineConfig({
  plugins: [react(), {
    name: 'vantage-document',
    configureServer(server) {
      return () => server.middlewares.use(async (req, res, next) => {
        if (!req.headers.accept?.includes('text/html')) return next();
        res.setHeader('Content-Type', 'text/html');
        res.end(await server.transformIndexHtml(req.url, document('/src/main.jsx')));
      });
    },
    generateBundle(_, bundle) {
      const entry = Object.values(bundle).find(chunk => chunk.type === 'chunk' && chunk.isEntry);
      const styles = Object.keys(bundle).filter(name => name.endsWith('.css')).map(name => '/' + name);
      this.emitFile({ type: 'asset', fileName: 'index.html', source: document('/' + entry.fileName, styles) });
    },
  }],
  resolve: { alias: { '@fonts': fileURLToPath(new URL('../services/api/static/fonts', import.meta.url)) } },
  build: {
    outDir: '../services/api/static/dist',
    emptyOutDir: true,
    rollupOptions: { input: fileURLToPath(new URL('./src/main.jsx', import.meta.url)) },
  },
  server: {
    proxy: Object.fromEntries(['/api', '/summary', '/sources', '/suggestions', '/health', '/fonts', '/trends', '/entities']
      .map(path => [path, { target: 'http://localhost:8000' }])),
  },
});
