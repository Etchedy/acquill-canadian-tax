"""The hosted connector's weekly check (run by .github/workflows/weekly-tax-check.yml), the same as the Python server's
freshness check but written to D1 for the Worker:
  - each CRA page the stored rates came from (freshness.WATCHED): its date modified. A page changed after the table was
    checked makes tax_rates say look_up until rates.py is updated (the workflow also opens an issue);
  - CRA's payroll formulas (T4127): the January edition (and from July the July one, when published), kept per edition:
    federal and provincial brackets and constants (Table 8.1), other rates and amounts, CPP/QPP and EI.

  python scripts/weekly_check.py --out worker/build/weekly.sql
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import sys
import tempfile
from pathlib import Path

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import httpx  # noqa: E402

from canadian_tax_mcp import freshness, rates  # noqa: E402

KEEP = ('rtsncmtrshldcnstnt', 'thrrtsmnts', 'cpp-qpp-ttl', 'ei-')


def q(v):
    return 'NULL' if v is None else "'" + str(v).replace("'", "''") + "'"


def edition(folder: Path, effective: str) -> dict:
    out = {'edition_effective': effective, 'source': freshness.T4127.format(half='jan' if effective[5:7] == '01' else 'jul'),
           'note': 'Quebec is not in T4127 (Revenu Quebec publishes its own payroll formulas, TP-1015.F); QPP and QPIP apply there.',
           'tables': {}}
    for f in sorted(folder.glob('*.csv')):
        if not f.name.startswith(KEEP):
            continue
        rows = [r for r in csv.reader(io.StringIO(f.read_bytes().decode('cp1252', 'replace'))) if any(c.strip() for c in r)]
        out['tables'][f.name.split('-0')[0].rstrip('-')] = rows
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default='worker/build/weekly.sql')
    args = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime('%Y-%m-%dT%H:%M:%SZ')
    sql, changed = [], []
    with httpx.Client(headers=freshness.UA, follow_redirects=True, timeout=30) as client:
        pages = []
        for url, baseline in freshness.WATCHED.items():
            try:
                p = freshness.check_page(client, url, baseline)
            except Exception as e:
                p = {'url': url, 'error': f'{type(e).__name__}: {e}'[:200]}
            p['baseline'] = baseline
            pages.append(p)
            if p.get('changed'):
                changed.append(p)
        sql.append(f"INSERT OR REPLACE INTO watch (key, value, checked) VALUES ('pages', {q(json.dumps({'table_checked': rates.CHECKED, 'pages': pages}))}, {q(stamp)});")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ['ACQUILL_TAX_RATES_DIR'] = tmp
            halves = ['jan'] + (['jul'] if now.month >= 7 else [])
            for half in halves:
                e = freshness.check_t4127(client, half, {}, now.date())
                for eff, folder in (e.get('new') or {}).items():
                    data = edition(Path(folder), eff)
                    if data['tables']:
                        sql.append(f"INSERT OR REPLACE INTO watch (key, value, checked) VALUES ({q('t4127:' + eff)}, {q(json.dumps(data))}, {q(stamp)});")
                        print(f't4127 {eff}: {len(data["tables"])} tables')
                if e.get('error'):
                    print(f't4127 {half}: {e["error"]}')
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(sql) + '\n', encoding='utf-8')
    errors = [p for p in pages if p.get('error')]
    print(f'{len(pages)} pages checked, {len(changed)} changed, {len(errors)} errors -> {out}')
    for p in changed + errors:
        print(' ', p['url'], p.get('modified') or p.get('error'))
    if os.environ.get('GITHUB_OUTPUT'):
        body = '\n'.join(f"- {p['url']}: date modified {p['modified']} (rates checked against {p['baseline']})" for p in changed)
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(f"changed={'true' if changed else 'false'}\n")
            f.write('pages<<EOF\n' + body + '\nEOF\n')


if __name__ == '__main__':
    main()
