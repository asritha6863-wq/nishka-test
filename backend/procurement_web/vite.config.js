import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, statSync, writeFileSync, existsSync, mkdirSync } from 'node:fs';
import { join, relative } from 'node:path';

/* pt.437 — build stamp. The portal is a prebuilt bundle (dist/) committed to Git and served by the backend, so production
   only shows what was built. `dist/build-stamp.json` records WHEN it was built and a hash of the source it was built from;
   the backend compares that hash with the source it ships with and shows a "screens are older than the saved code" banner
   when somebody forgot to run `yarn build`. The same hash is computed in backend/helpers/build_info.py — keep them identical. */
const ROOT = process.cwd();
const STAMP_INPUTS = ['src', 'index.html', 'package.json', 'vite.config.js', 'tailwind.config.js', 'postcss.config.js'];

function listFiles(p, out) {
  const full = join(ROOT, p);
  if (!existsSync(full)) return out;
  const st = statSync(full);
  if (st.isFile()) { out.push(p); return out; }
  for (const name of readdirSync(full).sort()) listFiles(join(p, name), out);
  return out;
}

export function sourceHash() {
  const files = STAMP_INPUTS.flatMap((p) => listFiles(p, [])).map((f) => relative(ROOT, join(ROOT, f)).split('\\').join('/')).sort();
  const h = createHash('sha1');
  for (const f of files) { h.update(f); h.update('\n'); h.update(readFileSync(join(ROOT, f))); h.update('\n'); }
  return { hash: h.digest('hex'), files: files.length };
}

const BUILT_AT = new Date().toISOString();

function buildStamp() {
  return {
    name: 'nishka-build-stamp',
    closeBundle() {
      const { hash, files } = sourceHash();
      if (!existsSync(join(ROOT, 'dist'))) mkdirSync(join(ROOT, 'dist'));
      writeFileSync(join(ROOT, 'dist', 'build-stamp.json'), JSON.stringify({ built_at: BUILT_AT, src_hash: hash, files }, null, 2));
    },
  };
}

export default defineConfig({
  plugins: [react(), buildStamp()],
  base: '/api/procurement-portal/',
  define: { __BUILD_AT__: JSON.stringify(BUILT_AT) },
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
  server: { port: 5173 },
});
