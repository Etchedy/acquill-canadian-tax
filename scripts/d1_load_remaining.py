"""Load the CRA publications that are not yet in the live D1 index, within one day's free write budget.

D1's free plan allows 100,000 row writes a day (reset at 00:00 UTC). Each passage costs about 3 writes (the row plus
its full-text index), so the whole index (~205,000 writes) needs more than one day. This script reads the full export
(worker/build/cra-wide.sql: per publication a DELETE, the document row and its passages), skips publications listed in
worker/build/loaded.ids.json, packs the rest into one batch under --budget writes, runs it with wrangler, and records
what went in. Run it once a day until it reports nothing left.

    python scripts/d1_load_remaining.py            # load today's share
    python scripts/d1_load_remaining.py --dry-run  # show what would load
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / 'worker' / 'build'
DOC_START = re.compile(r"^DELETE FROM blocks WHERE doc_id='([^']+)';")
PASSAGE = re.compile(r"\('cra:[0-9a-f]+', \d+, ")


def split_docs(sql_text):
    """[(doc_id, sql_chunk, passages)] in file order."""
    docs, cur_id, cur_lines = [], None, []
    for line in sql_text.splitlines(keepends=True):
        m = DOC_START.match(line)
        if m:
            if cur_id:
                chunk = ''.join(cur_lines)
                docs.append((cur_id, chunk, len(PASSAGE.findall(chunk))))
            cur_id, cur_lines = m.group(1), [line]
        elif cur_id:
            cur_lines.append(line)
    if cur_id:
        chunk = ''.join(cur_lines)
        docs.append((cur_id, chunk, len(PASSAGE.findall(chunk))))
    return docs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sql', default=str(BUILD / 'cra-wide.sql'))
    ap.add_argument('--loaded', default=str(BUILD / 'loaded.ids.json'))
    ap.add_argument('--budget', type=int, default=88000, help='row writes to use (free plan: 100,000/day)')
    ap.add_argument('--per-passage', type=float, default=3.0)
    ap.add_argument('--db', default='acquill-tax-cra')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    loaded = set(json.loads(Path(a.loaded).read_text(encoding='utf-8')))
    docs = [d for d in split_docs(Path(a.sql).read_text(encoding='utf-8')) if d[0] not in loaded]
    if not docs:
        print('Nothing left to load: all publications are in D1.')
        return 0

    batch, cost = [], 0
    for doc_id, chunk, passages in sorted(docs, key=lambda d: d[2]):
        c = int(passages * a.per_passage) + 3
        if cost + c > a.budget:
            continue
        batch.append((doc_id, chunk)); cost += c
    left = len(docs) - len(batch)
    print(f'{len(docs)} publications left; loading {len(batch)} now (~{cost:,} writes); {left} after this.')
    if not batch:
        print('The smallest remaining publication is over the budget; raise --budget or use Workers Paid.')
        return 1
    if a.dry_run:
        return 0

    out = BUILD / 'remaining-batch.sql'
    out.write_text(''.join(chunk for _, chunk in batch), encoding='utf-8')
    r = subprocess.run(f'npx wrangler d1 execute {a.db} --remote --file "{out}" --yes',
                       cwd=ROOT / 'worker', shell=True)
    if r.returncode != 0:
        print('wrangler failed; nothing recorded as loaded.', file=sys.stderr)
        return r.returncode
    loaded.update(doc_id for doc_id, _ in batch)
    Path(a.loaded).write_text(json.dumps(sorted(loaded), indent=0), encoding='utf-8')
    print(f'Loaded {len(batch)}. {left} publications left.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
