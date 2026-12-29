"""Build a local SQLite copy of the hosted database (worker/schema.sql) for testing: python scripts/local_db.py out.sqlite3 --cra data/cra.sqlite3 [--sql laws.sql ...]"""
import argparse, json, sqlite3
from pathlib import Path

p = argparse.ArgumentParser(); p.add_argument('out'); p.add_argument('--cra'); p.add_argument('--sql', nargs='*', default=[])
a = p.parse_args()
Path(a.out).unlink(missing_ok=True)
db = sqlite3.connect(a.out)
db.executescript((Path(__file__).resolve().parents[1] / 'worker/schema.sql').read_text(encoding='utf-8'))
if a.cra:
    for d in sqlite3.connect(a.cra).execute('SELECT id, url, title, modified, retrieved, blocks FROM documents ORDER BY id'):
        db.execute('INSERT INTO documents (id, url, title, modified, retrieved) VALUES (?,?,?,?,?)', d[:5])
        db.executemany('INSERT INTO blocks (doc_id, position, title, text) VALUES (?,?,?,?)', [(d[0], i, d[2], t) for i, t in enumerate(json.loads(d[5]))])
for f in a.sql:
    db.executescript(Path(f).read_text(encoding='utf-8'))
db.commit()
for t in ('documents', 'blocks', 'law_sections'):
    print(t, db.execute(f'SELECT count(*) FROM {t}').fetchone()[0])
