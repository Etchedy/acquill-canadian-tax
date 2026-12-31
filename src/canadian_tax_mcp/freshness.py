"""Keeps the stored rates honest (2026-12-04).

Once a week has passed since the last check, the next tax_rates call checks, in parallel:
  - each CRA page the stored table came from: its "date modified" (dcterms.modified). A page changed after the table
    was checked is flagged (look_up) until the table is updated: the change may be a new rate;
  - CRA's payroll formulas (T4127): the January edition's CSV files (federal and provincial brackets, constants, CPP,
    EI) are downloaded when a new edition is out, and the July edition's from July on, when CRA publishes one.
No timer runs: the check rides on a call the person makes anyway. A check that failed, whole or in part (offline, CRA
down), is noted in the answers and tried again the next day.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import csv
import io
import json
import os
import re
import time
from pathlib import Path

import httpx

WEEK_S = 7 * 86400
RETRY_S = 86400  # after a check that failed
BRACKETS = 'rtsncmtrshldcnstnt'  # Table 8.1's file: an edition without it is of no use
# canada.ca drops requests that carry no Accept/Accept-Language headers (seen 2026-12-17): send what a browser sends.
UA = {'User-Agent': 'Mozilla/5.0 (compatible; Acquill tax rates check)', 'Accept': 'text/html,application/xhtml+xml,*/*;q=0.8',
      'Accept-Language': 'en-CA,en;q=0.9,fr-CA;q=0.8'}
CRA = 'https://www.canada.ca'
T4127 = CRA + '/en/revenue-agency/services/forms-publications/payroll/t4127-payroll-deductions-formulas/t4127-{half}.html'

# Pages the stored table was taken from, with the date modified each showed when the table was checked (2026-12-17).
_PROV = 'https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/provincial-territorial-corporation-tax/'
WATCHED = {
    'https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/corporation-tax-rates.html': '2026-10-21',
    'https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/provincial-territorial-corporation-tax.html': '2026-10-28',
    'https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/sole-proprietorships-partnerships/report-business-income-expenses/claiming-capital-cost-allowance/classes-depreciable-property.html': '2026-12-23',  # read 2026-12-29: every rate as stored
    _PROV + 'ontario-provincial-corporation-tax.html': '2026-10-20',
    **{_PROV + page: '2026-10-28' for page in (
        'british-columbia-provincial-corporation-tax.html', 'manitoba-provincial-corporation-tax.html',
        'new-brunswick-provincial-corporation-tax.html', 'newfoundland-labrador-provincial-corporation-tax.html',
        'northwest-territories-territorial-corporation-tax.html', 'nova-scotia-provincial-corporation-tax.html',
        'nunavut-territorial-corporation-tax.html', 'prince-edward-island-provincial-corporation-tax.html',
        'saskatchewan-provincial-corporation-tax.html', 'yukon-territorial-corporation-tax.html')},
}
# topic personal (rates.PERSONAL, checked 2026-12-18): canada.ca's personal rates pages and indexation table, and the
# provincial pages that show a date modified. Revenu Quebec refuses scripted requests, so its page is not watched.
# A change here flags only topic personal; a change above flags the other topics.
PERSONAL_WATCHED = {
    'https://www.canada.ca/en/revenue-agency/services/tax/individuals/tax-rates-brackets.html': '2026-01-20',
    'https://www.canada.ca/en/revenue-agency/services/tax/individuals/tax-rates-brackets/current-year.html': '2026-06-25',
    'https://www.canada.ca/en/revenue-agency/services/tax/individuals/frequently-asked-questions-individuals/adjustment-personal-income-tax-benefit-amounts.html': '2026-12-14',
    'https://www2.gov.bc.ca/gov/content/taxes/income-taxes/personal/tax-rates': '2026-04-15',
    'https://www2.gov.bc.ca/gov/content/taxes/income-taxes/personal/credits/basic': '2026-04-20',
    'https://www.ontario.ca/page/ontario-dividend-tax-credit': '2026-04-27',
    'https://www2.gnb.ca/content/gnb/en/departments/finance/taxes/dividend_tax_credit.html': '2018-01-23',
}
WATCHED.update(PERSONAL_WATCHED)


def home() -> Path:
    d = os.environ.get('ACQUILL_TAX_RATES_DIR') or str(Path(os.environ.get('TAX_DB', 'data/cra.sqlite3')).resolve().parent / 'rates')
    p = Path(d)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _state_file() -> Path:
    return home() / 'freshness.json'


def state() -> dict:
    try:
        return json.loads(_state_file().read_text(encoding='utf-8'))
    except Exception:
        return {}


def _save(s: dict) -> None:
    _state_file().write_text(json.dumps(s, indent=1), encoding='utf-8')


def modified(html: str) -> str:
    # canada.ca (dcterms.modified or <gcds-date-modified>), gov.bc.ca (DCTERMS.modified), gnb.ca (a date-time), ontario.ca
    # (article:modified_time)
    m = (re.search(r'(?:dcterms\.modified|article:modified_time)"[^>]*content="(\d{4}-\d{2}-\d{2})', html, re.I)
         or re.search(r'<gcds-date-modified>\s*([\d-]{10})', html))
    return m.group(1) if m else ''


def _get(client, url):
    t = time.time()
    r = client.get(url)
    return r, int((time.time() - t) * 1000)


def check_page(client, url: str, baseline: str | None) -> dict:
    r, ms = _get(client, url)
    if r.status_code != 200:
        return {'url': url, 'ms': ms, 'error': f'HTTP {r.status_code}'}
    m = modified(r.text)
    return {'url': url, 'ms': ms, 'modified': m, 'changed': bool(baseline and m and m > baseline)}


def _iso(effective: str) -> str:
    return dt.datetime.strptime(effective, '%B %d, %Y').date().isoformat()


def _download(client, links: list, folder: Path) -> list:
    """The names of the files that came."""
    folder.mkdir(parents=True, exist_ok=True)
    got = []
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for link, resp in zip(links, ex.map(client.get, [CRA + link for link in links])):
            if resp.status_code == 200 and not resp.content.lstrip().startswith(b'<'):
                name = link.rsplit('/', 1)[1]
                (folder / name).write_bytes(resp.content)
                got.append(name)
    return got


def _whole(folder: Path, files: int, changed: str) -> bool:
    """Whether a kept edition can stay: every file is there (one of 21 used to count as all of them), and they came after
    the page last changed (CRA corrects editions: January 2027's twice in November 2026)."""
    kept = [f.stat().st_mtime for f in folder.glob('*.csv')]
    return len(kept) >= files and dt.date.fromtimestamp(min(kept, default=0)).isoformat() > changed


def check_t4127(client, half: str, have: dict, today: dt.date) -> dict:
    """Download an edition's CSV files when it isn't kept yet. half: 'jan' or 'jul'. have: effective date -> folder.
    CRA posts next January's edition in late November, so the January check also keeps the edition in force today
    (same file names, the year's last two digits changed)."""
    r, ms = _get(client, T4127.format(half=half))
    if r.status_code == 404:
        return {'edition': half, 'ms': ms, 'published': False, 'new': {}}
    if r.status_code != 200:
        return {'edition': half, 'ms': ms, 'error': f'HTTP {r.status_code}', 'new': {}}
    eff = re.search(r'Effective ([A-Z][a-z]+ \d{1,2}, \d{4})', r.text)
    if not eff:
        return {'edition': half, 'ms': ms, 'error': 'no effective date on the page', 'new': {}}
    iso = _iso(eff.group(1))
    links = sorted(set(re.findall(r'href="(/content/dam/cra-arc/formspubs/pub/t4127-' + half + r'/[^"]+\.csv)"', r.text)))
    wanted = {iso: links}
    if half == 'jan' and int(iso[:4]) > today.year:
        new_yy, old_yy = iso[2:4], str(today.year)[2:]
        wanted[f'{today.year}-01-01'] = [link.replace(f'-01-{new_yy}e', f'-01-{old_yy}e') for link in links]
    out = {'edition': half, 'effective': iso, 'ms': ms, 'files': len(links), 'new': {}}
    t = time.time()
    for e_iso, ls in wanted.items():
        if not ls or (e_iso in have and (e_iso != iso or _whole(Path(have[e_iso]), len(ls), modified(r.text)))):
            continue
        folder = home() / 't4127' / e_iso
        got = _download(client, ls, folder)
        # The page's own edition must be whole. This year's, under names worked out from next year's, may lack a file
        # CRA has renamed since.
        if len(got) == len(ls) or (e_iso != iso and any(n.startswith(BRACKETS) for n in got)):
            out['new'][e_iso] = str(folder)
        elif e_iso == iso:
            out['error'] = f'{len(got)} of {len(ls)} files came'
    if out['new']:
        out['download_ms'] = int((time.time() - t) * 1000)
    return out


def due(now: float | None = None) -> bool:
    return (now or time.time()) - state().get('checked_at', 0) >= WEEK_S


def run_check(now: float | None = None, timeout: float = 20.0) -> dict:
    """The weekly check itself. Returns what it found and how long each part took."""
    now = now or time.time()
    s = state()
    t0 = time.time()
    flags = {u: why for u, why in (s.get('flags') or {}).items() if u in WATCHED}
    results = {'pages': [], 't4127': []}
    with httpx.Client(headers=UA, follow_redirects=True, timeout=timeout) as client, cf.ThreadPoolExecutor(max_workers=6) as ex:
        pages = {ex.submit(check_page, client, u, b): u for u, b in WATCHED.items()}
        halves = ['jan'] + (['jul'] if time.localtime(now).tm_mon >= 7 else [])
        have = {k: v for k, v in (s.get('t4127') or {}).items() if isinstance(v, str)}
        today = dt.date.fromtimestamp(now)
        eds = {ex.submit(check_t4127, client, h, dict(have), today): h for h in halves}
        from . import lookups
        saved_check = ex.submit(lookups.weekly, client)
        for f, u in pages.items():
            try:
                p = f.result()
            except Exception as e:
                p = {'url': u, 'error': f'{type(e).__name__}: {e}'[:200]}
            results['pages'].append(p)
            if p.get('changed'):
                flags[u] = f"changed on {p['modified']} (the stored rates were checked {WATCHED[u]}): confirm on the page"
            elif p.get('modified'):  # the stored table has been checked since that change
                flags.pop(u, None)
        t4 = dict(have)
        for f, h in eds.items():
            try:
                e = f.result()
            except Exception as ex_:
                e = {'edition': h, 'error': f'{type(ex_).__name__}: {ex_}'[:200]}
            results['t4127'].append(e)
            t4.update(e.get('new') or {})
        try:
            results['saved_lookups'] = saved_check.result()
        except Exception as e:
            results['saved_lookups'] = {'error': f'{type(e).__name__}: {e}'[:200]}
    failed = [p for p in results['pages'] + results['t4127'] if p.get('error')]
    results['error'] = (f'{len(failed)} of {len(pages) + len(eds)} CRA pages could not be checked '
                        f'({failed[0]["error"]}): tried again tomorrow') if failed else None
    s.update(checked_at=now - WEEK_S + RETRY_S if failed else now, last_error=results['error'], flags=flags, t4127=t4,
             last=results, last_ms=int((time.time() - t0) * 1000))
    try:
        _save(s)
    except Exception:
        pass
    results['total_ms'] = s['last_ms']
    return results


def maybe_check(now: float | None = None) -> dict | None:
    """Run the check when a week has passed since the last one; otherwise nothing (no network)."""
    if not due(now):
        return None
    try:
        return run_check(now)
    except Exception as e:  # a failed check never breaks the answer; try again tomorrow
        s = state()
        s.update(checked_at=(now or time.time()) - WEEK_S + RETRY_S, last_error=f'{type(e).__name__}: {e}'[:200])
        try:
            _save(s)
        except Exception:
            pass
        return {'error': s['last_error']}


def payroll_tables(province: str = '', on: str = '') -> dict:
    """The T4127 edition in force on `on` (default today): Table 8.1 rows for federal and the province, CPP and EI."""
    kept = {k: v for k, v in (state().get('t4127') or {}).items() if isinstance(v, str)}
    day = on or dt.date.today().isoformat()
    usable = sorted(k for k in kept if k <= day)
    if not usable:
        return {}
    eff = usable[-1]
    folder = Path(kept[eff])
    out = {'edition_effective': eff, 'source': T4127.format(half='jan' if eff[5:7] == '01' else 'jul'),
           'newer_edition_kept': [k for k in sorted(kept) if k > day]}
    for f in sorted(folder.glob('*.csv')):
        rows = [r for r in csv.reader(io.StringIO(f.read_bytes().decode('cp1252', 'replace'))) if any(c.strip() for c in r)]
        name = f.name
        if name.startswith(BRACKETS):
            keep, current = rows[:2], ''
            for r in rows[2:]:
                current = r[0] or current
                if current == 'Federal' or current.upper() == (province or '').upper():
                    keep.append(r)
            out['brackets'] = keep
        elif name.startswith('thrrtsmnts'):  # Table 8.2: basic personal amounts and other credits
            keep, current = rows[:2], ''
            for r in rows[2:]:
                current = r[0] or current
                if current == 'Federal' or current.upper() == (province or '').upper():
                    keep.append(r)
            out['other_rates_and_amounts'] = keep
        elif name.startswith(('cpp-qpp-ttl', 'ei-')):
            out[name.split('-0')[0]] = rows
    return out
