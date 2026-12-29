"""Copy library files (library.py, letters_ca.py) into one database: python scripts/merge_library.py target.sqlite3 part.sqlite3 ..."""
import sqlite3, sys
from library import SCHEMA
db = sqlite3.connect(sys.argv[1], timeout=60); db.executescript(SCHEMA.read_text(encoding='utf-8'))
for f in sys.argv[2:]:
    db.execute('ATTACH ? AS part', (f,))
    ids = "(SELECT p.id FROM part.lib_docs p LEFT JOIN main.lib_docs m ON m.id=p.id WHERE m.hash IS NOT p.hash)"
    db.execute(f'DELETE FROM main.lib_parts WHERE doc_id IN {ids}')
    db.execute(f'INSERT INTO main.lib_parts (doc_id,position,kind,title,text) SELECT doc_id,position,kind,title,text FROM part.lib_parts WHERE doc_id IN {ids}')
    db.execute('INSERT OR REPLACE INTO main.lib_docs SELECT * FROM part.lib_docs'); db.commit(); db.execute('DETACH part')
print(dict(db.execute('SELECT kind, count(*) FROM lib_docs GROUP BY kind')), db.execute('SELECT count(*) FROM lib_parts').fetchone()[0], 'passages')
