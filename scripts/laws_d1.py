"""Load federal tax law (Income Tax Act, Excise Tax Act, Income Tax Regulations) into the Cloudflare D1 database from
Justice Canada's XML on GitHub, writing only what changed.

Each section is stored as versions: in_force_from is the day its wording came into force (the XML's lastAmendedDate),
in_force_to the day a newer wording replaced it (empty for the current one). Text is split into parts under D1's
100 KB statement limit.

  # weekly: only acts whose file changed since the last load
  npx wrangler d1 execute acquill-tax-cra --remote --json --command "SELECT act, sha FROM law_files" > files.json
  npx wrangler d1 execute acquill-tax-cra --remote --json --command \
      "SELECT act, section, in_force_from, in_force_to, hash FROM law_sections" > known.json
  python scripts/laws_d1.py --files files.json --known known.json --out worker/build/laws.sql

  # once: rebuild with every consolidation since February 2021 (the file history on GitHub)
  python scripts/laws_d1.py --history --out worker/build/laws.sql

Writes nothing (and an empty SQL file) when no file changed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

try:  # use the system's certificate store where available (some PCs inspect HTTPS with their own certificate)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from canadian_tax_mcp import laws  # noqa: E402

PART = 30_000          # characters per stored part (3 bytes a character at most, so under 100 KB with SQL around it)
LIMIT = 95_000         # bytes per statement
API = 'https://api.github.com/repos/' + laws.REPO


def q(v):
    if v is None:
        return 'NULL'
    if isinstance(v, (int, bool)):
        return str(int(v))
    return "'" + str(v).replace('\x00', '').replace("'", "''") + "'"


def get(url: str, accept: str = '') -> bytes:
    headers = {'User-Agent': 'acquill-tax-law-loader'}
    if accept:
        headers['Accept'] = accept
    if os.environ.get('GITHUB_TOKEN') and url.startswith(API):
        headers['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
                return r.read()
        except Exception:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError('unreachable')


def commits(path: str, since: str = '') -> list:
    """[(sha, committed date)] newest first."""
    out, page = [], 1
    while True:
        url = f'{API}/commits?path={urllib.request.quote(path)}&per_page=100&page={page}' + (f'&since={since}' if since else '')
        batch = json.loads(get(url))
        out += [(c['sha'], c['commit']['committer']['date']) for c in batch]
        if len(batch) < 100:
            return out
        page += 1


def rows_of(path: str | None) -> list:
    if not path:
        return []
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    rows = []
    for part in data if isinstance(data, list) else [data]:
        rows.extend(part.get('results', []) if isinstance(part, dict) else [])
    return rows


class Plan:
    """The known D1 rows for one act, kept in step with the statements written."""

    def __init__(self, act: str, known: list):
        self.act, self.sql = act, []
        self.versions = {(r['section'], r['in_force_from']): dict(r) for r in known if r['act'] == act}

    def current(self) -> dict:
        return {s: r for (s, _), r in self.versions.items() if not r.get('in_force_to')}

    def _drop(self, section: str, frm: str):
        self.sql.append(f'DELETE FROM law_parts WHERE act={q(self.act)} AND section={q(section)} AND in_force_from={q(frm)};')
        self.sql.append(f'DELETE FROM law_sections WHERE act={q(self.act)} AND section={q(section)} AND in_force_from={q(frm)};')
        self.versions.pop((section, frm), None)

    def _close(self, section: str, frm: str, to: str):
        self.sql.append(f'UPDATE law_sections SET in_force_to={q(to)} WHERE act={q(self.act)} AND section={q(section)} AND in_force_from={q(frm)};')
        self.versions[(section, frm)]['in_force_to'] = to

    def apply(self, meta: dict) -> int:
        """One consolidation: new or changed sections become new versions; returns how many changed."""
        cons, cur, changed = meta['consolidated'], self.current(), 0
        present = set()
        for sec in meta['sections']:
            s, h = sec['section'], laws.digest(sec)
            frm = sec['in_force_from'] or cons
            present.add(s)
            old = cur.get(s)
            if old and old['hash'] == h:
                continue
            changed += 1
            if old:
                if frm > old['in_force_from']:
                    self._close(s, old['in_force_from'], frm)
                else:  # same or earlier date: a correction of the same wording period
                    self._drop(s, old['in_force_from'])
            if (s, frm) in self.versions:
                self._drop(s, frm)
            parts = [sec['text'][i:i + PART] for i in range(0, len(sec['text']), PART)] or ['']
            self.sql.append('INSERT INTO law_sections (act, section, in_force_from, in_force_to, consolidated, heading, '
                            'marginal_note, history, repealed, hash, parts) VALUES '
                            f"({q(self.act)}, {q(s)}, {q(frm)}, NULL, {q(cons)}, {q(sec['heading'])}, {q(sec['marginal_note'])}, "
                            f"{q(sec['history'][:20000])}, {q(sec['repealed'])}, {q(h)}, {len(parts)});")
            for i, p in enumerate(parts):
                self.sql.append(f'INSERT INTO law_parts (act, section, in_force_from, part, text) VALUES '
                                f'({q(self.act)}, {q(s)}, {q(frm)}, {i}, {q(p)});')
            self.versions[(s, frm)] = {'act': self.act, 'section': s, 'in_force_from': frm, 'in_force_to': None, 'hash': h}
        for s, r in cur.items():
            if s not in present:  # dropped from the consolidation (renumbered or removed)
                self._close(s, r['in_force_from'], cons)
        return changed


def file_row(act: str, sha: str, meta: dict, earliest: str) -> str:
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return ('INSERT OR REPLACE INTO law_files (act, sha, consolidated, last_amended, checked, earliest_consolidation, sections) VALUES '
            f"({q(act)}, {q(sha)}, {q(meta['consolidated'])}, {q(meta['last_amended'])}, {q(now)}, {q(earliest)}, {len(meta['sections'])});")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--files', help='JSON from SELECT act, sha FROM law_files')
    ap.add_argument('--known', help='JSON from SELECT act, section, in_force_from, in_force_to, hash FROM law_sections')
    ap.add_argument('--history', action='store_true', help='rebuild from every consolidation since --since')
    ap.add_argument('--since', default='2021-01-01T00:00:00Z')
    ap.add_argument('--acts', default=','.join(laws.ACTS))
    ap.add_argument('--out', default='worker/build/laws.sql')
    args = ap.parse_args()
    files = {r['act']: r for r in rows_of(args.files)}
    known = [] if args.history else rows_of(args.known)
    statements, report = [], []
    for act in args.acts.split(','):
        path = laws.ACTS[act][0]
        history = commits(path, args.since if args.history else '')
        if not args.history:
            history = history[:1]
        latest_sha = history[0][0]
        if not args.history and files.get(act, {}).get('sha') == latest_sha:
            report.append(f'{act}: unchanged ({latest_sha[:10]})')
            continue
        plan = Plan(act, known)
        if args.history:
            plan.sql += [f'DELETE FROM law_parts WHERE act={q(act)};', f'DELETE FROM law_sections WHERE act={q(act)};']
        earliest = files.get(act, {}).get('earliest_consolidation') or ''
        meta = None
        for sha, when in reversed(history):  # oldest first
            meta = laws.parse(get(laws.RAW.format(ref=sha, path=urllib.request.quote(path))))
            n = plan.apply(meta)
            earliest = earliest or meta['consolidated']
            if args.history:
                earliest = min(earliest, meta['consolidated'])
            report.append(f"{act}: consolidation {meta['consolidated']} ({sha[:10]}, {when[:10]}): {n} sections new or changed")
        statements += plan.sql + [file_row(act, latest_sha, meta, earliest)]
    too_long = [s for s in statements if len(s.encode()) > LIMIT]
    assert not too_long, f'{len(too_long)} statements exceed {LIMIT} bytes'
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(statements) + ('\n' if statements else ''), encoding='utf-8')
    print('\n'.join(report))
    print(f'{len(statements)} statements -> {out}')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
            f.write(f"changed={'true' if statements else 'false'}\n")


if __name__ == '__main__':
    main()
