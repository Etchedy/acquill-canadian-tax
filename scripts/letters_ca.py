"""List CRA letters published on taxinterpretations.com: number, title, date, sections and address. Never the letter, its issues or the
site's summaries: CRA's notice on each letter bars redistributing it. One page every 10 seconds (the site's robots.txt).
  python scripts/letters_ca.py build/ca-library.sqlite3 [--weeks 600] [--hst]
"""
import argparse, html as h, re, sys, time
from library import fetch, open_db, put
SITE = 'https://taxinterpretations.com'
p = argparse.ArgumentParser(); p.add_argument('db'); p.add_argument('--weeks', type=int, default=600); p.add_argument('--hst', action='store_true'); a = p.parse_args()
base = '/cra/severed-letters' + ('-hst' if a.hst else '')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
db = open_db(a.db); db.execute('CREATE TABLE IF NOT EXISTS lists_done (page TEXT PRIMARY KEY)'); db.commit()
done = {r[0] for r in db.execute('SELECT page FROM lists_done')}
pages = list(dict.fromkeys(re.findall(r'href="(' + re.escape(base) + r'/\d{4}-\d\d-\d\d)"', fetch(SITE + base))))[:a.weeks]
print(len(pages), 'release dates', flush=True); n = 0
for i, page in enumerate(pages):
    if page in done and i > 3:
        continue
    time.sleep(10)
    try:
        t = fetch(SITE + page)
    except Exception as e:
        print('FAILED', page, e, flush=True); continue
    for m in re.finditer(r'<h4[^>]*field-full-title[^>]*><a href="(/cra/[^"]+)"[^>]*>(.*?)</a></h4>(.*?)(?=<h4[^>]*field-full-title|$)', t, re.S):
        title = re.sub(r'\s+', ' ', h.unescape(re.sub('<[^>]+>', '', m.group(2)))).strip()
        tags = re.search(r'field-unedited-cra-tags"><div class="label-inline">[^<]*</div>(.*?)</div>', m.group(3), re.S)
        tags = re.sub(r'\s+', ' ', h.unescape(re.sub('<[^>]+>', ' ', tags.group(1)))).strip() if tags else ''
        number = re.search(r'\b(\d{4}-\d{7}[A-Z]\d+|\d{4,}[A-Z0-9]*)\b', title.split(' - ')[0].split()[-1]) 
        put(db, 'letter', SITE + m.group(1), title, [('', f'CRA letter {title}. Released {page[-10:]}.' + (f' Sections: {tags}.' if tags else ''))],
            citation=number.group(1) if number else None, modified_=page[-10:]); n += 1
    db.execute('INSERT OR IGNORE INTO lists_done VALUES (?)', (page,)); db.commit()
    if i % 20 == 0:
        print(i + 1, 'pages', n, 'letters', flush=True)
print('finished:', n, 'letters')
