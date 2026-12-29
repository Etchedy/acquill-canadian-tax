"""Finish the 0.6.0 load of CRA pages within D1's free 100,000 row writes a day (see GO-LIVE-0.6.0.md).

  python scripts/load_cra_daily.py [--budget 80000] [--dry]

Each run asks the live database which publications it already has, then writes new ones first and changed ones after, whole
publications only, until the day's budget is used. A publication's row is written last, so one that was cut short is done
again. Rows are counted from what D1 reports. Exits 0 with "ALL DONE" when nothing is left. The day starts at 00:00 UTC."""
import argparse, datetime, hashlib, json, re, sqlite3, subprocess, sys
from pathlib import Path
from export_d1 import LIMIT, q
W = Path(__file__).resolve().parent.parent / 'worker'
STATE = W / 'build' / 'load-cra-state.json'
p = argparse.ArgumentParser(); p.add_argument('--budget', type=int, default=80_000); p.add_argument('--dry', action='store_true'); a = p.parse_args()

def d1(*args):
    r = subprocess.run(['npx.cmd' if sys.platform == 'win32' else 'npx', 'wrangler', 'd1', 'execute', 'acquill-tax-cra', '--remote', '--json', '-y', *args],
                       cwd=W, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    if r.returncode: raise SystemExit('D1 refused: ' + (r.stdout + r.stderr)[-400:])
    return r.stdout

out = d1('--command', 'SELECT id, hash FROM documents')
known = {r['id']: r['hash'] for part in json.loads(out[out.index('['):]) for r in part['results']}
today = f'{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d}'
state = json.loads(STATE.read_text()) if STATE.exists() else {}
used = state.get('used', 0) if state.get('day') == today else 0
new, changed = [], []
for d in sqlite3.connect(f'file:{(W / "build" / "cra-more.sqlite3").as_posix()}?mode=ro', uri=True).execute('SELECT id,url,title,modified,retrieved,blocks FROM documents ORDER BY id'):
    blocks = json.loads(d[5]); h = hashlib.sha256(json.dumps([d[2], d[3], blocks], ensure_ascii=False).encode()).hexdigest()
    if known.get(d[0]) != h: (changed if d[0] in known else new).append((d, blocks, h))
print(f'{len(new)} new and {len(changed)} changed publications left; {used} rows written today')
if not new and not changed: print('ALL DONE'); sys.exit(0)
sql, est, docs = [], 0, 0
for kind, group in (('new', new), ('changed', changed)):
    for d, blocks, h in sorted(group, key=lambda x: len(x[1])):
        cost = len(blocks) * (3 if kind == 'new' else 6) + 4          # rows + full-text index, twice when the old text goes first
        if used + est + cost > a.budget: continue
        sql.append(f'DELETE FROM blocks WHERE doc_id={q(d[0])};')
        head, rows = 'INSERT INTO blocks (doc_id, position, title, text) VALUES ', []
        for i, text in enumerate(blocks):
            row = f'({q(d[0])}, {i}, {q(d[2])}, {q(text)})'
            if rows and len(head) + sum(len(r.encode()) + 2 for r in rows) + len(row.encode()) > LIMIT: sql.append(head + ', '.join(rows) + ';'); rows = []
            rows.append(row)
        if rows: sql.append(head + ', '.join(rows) + ';')
        sql.append('INSERT OR REPLACE INTO documents (id, url, title, modified, retrieved, hash) VALUES (' + ', '.join(q(v) for v in (*d[:5], h)) + ');')
        est += cost; docs += 1
print(f'writing {docs} publications, about {est} rows')
if a.dry or not sql: sys.exit(0)
f = W / 'build' / 'cra-today.sql'; f.write_text('\n'.join(sql), encoding='utf-8', newline='\n')
wrote = sum(map(int, re.findall(r'"rows_written": *(\d+)', d1('--file', str(f)))))
STATE.write_text(json.dumps({'day': today, 'used': used + wrote}))
print(f'wrote {wrote} rows; {len(new) + len(changed) - docs} publications left')
if docs == len(new) + len(changed): print('ALL DONE')
