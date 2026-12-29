// Run a connector's Worker in plain Node against a local SQLite file, for the question test (no Cloudflare, no wrangler):
//   node tests/questions/serve.mjs worker/src/index.js worker/build/ca.sqlite3 8790
import http from 'node:http';
import { DatabaseSync } from 'node:sqlite';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
const [entry, file, port = '8790'] = process.argv.slice(2);
const sqlite = new DatabaseSync(file);
export const DB = { prepare(sql) {
  const make = args => ({ bind: (...a) => make(a), all: async () => ({ results: sqlite.prepare(sql).all(...args).map(r => ({ ...r })) }),
    first: async () => { const r = sqlite.prepare(sql).get(...args); return r ? { ...r } : null; }, run: async () => sqlite.prepare(sql).run(...args) });
  return make([]);
}, batch: async list => Promise.all(list.map(s => s.run())) };
globalThis.caches ??= { default: { match: async () => undefined, put: async () => {} } };
const worker = (await import(pathToFileURL(resolve(entry)).href)).default;
http.createServer(async (req, res) => {
  const chunks = []; for await (const c of req) chunks.push(c);
  const r = await worker.fetch(new Request(`http://localhost:${port}${req.url}`, { method: req.method, headers: req.headers, body: chunks.length ? Buffer.concat(chunks) : undefined }),
    { DB, ALLOW_LOCAL_ORIGINS: '1' }, { waitUntil: p => Promise.resolve(p).catch(() => {}) });
  res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(Buffer.from(await r.arrayBuffer()));
}).listen(+port, () => console.log('ready on ' + port));
