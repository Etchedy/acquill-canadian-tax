"""Fetch official pages into a local library file, in the shape of worker/library.sql (documents and their passages, each with a kind).

Used for everything beside the CRA publications: tax treaties, budgets, Finance's explanatory notes, and other countries' sources.
  python scripts/library.py build/ca-library.sqlite3 sources-ca.json
Each source: {"kind","url","title"?,"citation"?}. Pages already there are skipped unless --refresh. One request a second per site.
"""
import argparse, gzip, hashlib, json, re, sqlite3, sys, time, urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from bs4 import BeautifulSoup

HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; AcquillTaxLibrary/1.0; public tax research)', 'Accept': 'text/html,application/xhtml+xml',
           'Accept-Language': 'en', 'Accept-Encoding': 'gzip'}
SCHEMA = (Path(__file__).resolve().parents[1] / 'worker/library.sql')
CHUNK = 1100  # characters a passage aims for: long enough to hold a rule with its exception, short enough to quote


def fetch(url, tries=3):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=40) as r:
                data = r.read()
                return (gzip.decompress(data) if data[:2] == b'\x1f\x8b' else data).decode(r.headers.get_content_charset() or 'utf-8', 'replace')
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(4 * (n + 1))


def words(el):
    return re.sub(r'\s+', ' ', el.get_text(' ', strip=True)).strip()


def table_rows(el):
    out = []
    for tr in el.find_all('tr'):
        cells = [words(c) for c in tr.find_all(['th', 'td'])]
        if any(cells):
            out.append(' | '.join(cells))
    return out


def sections(html, main='main', drop=''):
    """[(heading path, text)]: passages under the nearest headings, paragraphs joined up to CHUNK characters."""
    soup = BeautifulSoup(html, 'lxml')
    root = (soup.select_one(main) if main else None) or soup.find('main') or soup.body or soup
    for el in root.select('script,style,nav,footer,form,noscript,svg,button,.pagedetails,.wb-share' + (',' + drop if drop else '')):
        el.decompose()
    title = words(soup.find('h1')) if soup.find('h1') else (words(soup.title) if soup.title else '')
    path, out, buf = {}, [], []

    def flush():
        if buf:
            out.append((' > '.join(path[k] for k in sorted(path))[:300], '\n'.join(buf)))
            buf.clear()

    for el in root.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'li', 'table', 'dt', 'dd', 'blockquote', 'pre']):
        if el.find_parent(['li', 'table', 'dd', 'blockquote']):
            continue
        if el.name[0] == 'h' and len(el.name) == 2:
            t = words(el)
            if t and el.name != 'h1':
                flush()
                level = int(el.name[1])
                for k in [k for k in path if k >= level]:
                    del path[k]
                path[level] = t[:160]
            continue
        for t in table_rows(el) if el.name == 'table' else [words(el)]:
            if not t:
                continue
            for i in range(0, len(t), 6000):  # a single enormous paragraph still becomes several passages
                if buf and sum(map(len, buf)) + len(t[i:i + 6000]) > CHUNK:
                    flush()
                buf.append(t[i:i + 6000])
    flush()
    return title, out


def modified(html):
    m = re.search(r'<meta[^>]+name="(?:dcterms\.modified|DC\.Date\.modified|last-modified)"[^>]+content="([^"]+)"', html, re.I)
    return m.group(1)[:10] if m else None


def open_db(path):
    db = sqlite3.connect(path, timeout=60)
    db.executescript(SCHEMA.read_text(encoding='utf-8'))
    return db


def ident(kind, url):
    return f'{kind}:{hashlib.sha256(url.encode()).hexdigest()[:16]}'


def put(db, kind, url, title, parts, *, ident_=None, citation=None, modified_=None, retrieved=None):
    """Store one document. parts: [(heading, text)]. Nothing is rewritten when the text is the same."""
    did = ident_ or ident(kind, url)
    digest = hashlib.sha256(json.dumps([title, citation, modified_, parts], ensure_ascii=False).encode()).hexdigest()
    old = db.execute('SELECT hash FROM lib_docs WHERE id=?', (did,)).fetchone()
    today = retrieved or time.strftime('%Y-%m-%d')
    if old and old[0] == digest:
        db.execute('UPDATE lib_docs SET retrieved=? WHERE id=?', (today, did))
    else:
        db.execute('DELETE FROM lib_parts WHERE doc_id=?', (did,))
        db.execute('INSERT OR REPLACE INTO lib_docs (id,kind,title,citation,url,modified,retrieved,hash) VALUES (?,?,?,?,?,?,?,?)',
                   (did, kind, title, citation, url, modified_, today, digest))
        db.executemany('INSERT INTO lib_parts (doc_id,position,kind,title,text) VALUES (?,?,?,?,?)',
                       [(did, i, kind, f'{citation + " " if citation and citation not in title else ""}{title}{" > " + h if h else ""}', t) for i, (h, t) in enumerate(parts)])
    db.commit()
    return did


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(); p.add_argument('db'); p.add_argument('sources'); p.add_argument('--refresh', action='store_true'); p.add_argument('--limit', type=int, default=0)
    a = p.parse_args()
    db, last, failed, n = open_db(a.db), {}, [], 0
    sources = json.loads(Path(a.sources).read_text(encoding='utf-8'))
    have = {r[0] for r in db.execute('SELECT url FROM lib_docs')}
    for s in sources:
        if s['url'] in have and not a.refresh:
            continue
        if a.limit and n >= a.limit:
            break
        host = urlsplit(s['url']).hostname
        time.sleep(max(0, last.get(host, 0) + s.get('delay', 1.0) - time.time()))
        last[host] = time.time()
        try:
            html = fetch(s['url'])
            title, parts = sections(html, s.get('main', 'main'), s.get('drop', ''))
            if sum(len(t) for _, t in parts) < 300:
                raise ValueError('almost no text on the page')
            put(db, s['kind'], s['url'], s.get('title') or title, parts, citation=s.get('citation'), modified_=modified(html))
            n += 1
            if n % 10 == 0:
                print(n, 'stored', flush=True)
        except Exception as e:
            failed.append((s['url'], str(e)[:120]))
    for u, e in failed:
        print('FAILED', u, e)
    print(f'{n} stored, {len(failed)} failed;', dict(db.execute('SELECT kind, count(*) FROM lib_docs GROUP BY kind')), db.execute('SELECT count(*) FROM lib_parts').fetchone()[0], 'passages')


if __name__ == '__main__':
    main()
