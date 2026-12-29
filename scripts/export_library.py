"""SQL for D1 from a library file, new and changed documents only: python scripts/export_library.py part.sqlite3 out.sql [--known known.json]
known.json: `wrangler d1 execute acquill-tax-cra --remote --json --command "SELECT id, hash FROM lib_docs"`. D1's free plan writes
100,000 rows a day and each passage counts about four (row, index, full-text index), so --max-parts stops a file at that many passages."""
import argparse, sqlite3
from pathlib import Path
from export_d1 import LIMIT, known_hashes, q
p = argparse.ArgumentParser(); p.add_argument('db'); p.add_argument('out'); p.add_argument('--known'); p.add_argument('--max-parts', type=int, default=20000)
a = p.parse_args(); known, db, out, n, docs, left = known_hashes(a.known), sqlite3.connect(a.db), [], 0, 0, 0
for d in db.execute('SELECT id,kind,title,citation,url,modified,retrieved,hash FROM lib_docs ORDER BY kind DESC, id').fetchall():
    if known.get(d[0]) == d[7]:
        continue
    parts = db.execute('SELECT doc_id,position,kind,title,text FROM lib_parts WHERE doc_id=? ORDER BY position', (d[0],)).fetchall()
    if n + len(parts) > a.max_parts:
        left += 1; continue
    if d[0] in known: out.append(f'DELETE FROM lib_parts WHERE doc_id={q(d[0])};')
    head, rows = 'INSERT INTO lib_parts (doc_id,position,kind,title,text) VALUES ', []
    for r in parts:
        row = '(' + ','.join(q(v) for v in r) + ')'
        if rows and len(head) + sum(len(x.encode()) + 1 for x in rows) + len(row.encode()) > LIMIT:
            out.append(head + ','.join(rows) + ';'); rows = []
        rows.append(row)
    if rows: out.append(head + ','.join(rows) + ';')
    # The document row last: a load cut short is seen as missing and done again.
    out.append('INSERT OR REPLACE INTO lib_docs (id,kind,title,citation,url,modified,retrieved,hash) VALUES (' + ','.join(q(v) for v in d) + ');')
    n += len(parts); docs += 1
Path(a.out).write_text('\n'.join(out), encoding='utf-8', newline='\n')
print(docs, 'documents,', n, 'passages ->', a.out, f'({left} left for the next day)' if left else '')
