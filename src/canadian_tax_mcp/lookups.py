"""Saved lookups (2026-12-04, Richard: "yes do the weekly thing").

The rules tax_rates never stores (accelerated CCA, vehicle caps, prescribed interest, other provinces) are looked up
by the model for each question: CRA's page, plus a search for newer law when the page is older than the latest
budget. That took 10-15 s a question. Now the model saves what it found (save_tax_lookup) and tax_rates hands it back
for a week, so later questions skip the reading. A saved lookup is dropped early when:
  - a CRA page it came from shows a newer "date modified" (checked with the weekly freshness check);
  - a federal or Ontario budget came out in the last 14 days: rules announced in a budget reach CRA's pages late, so
    during those two weeks every question looks up fresh and nothing is saved. A new budget is spotted by its own
    page appearing (budget.canada.ca/<year>/..., budget.ontario.ca/<year>/...), looked for at most once a day.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import json
import re
import time

import httpx

from . import freshness

KEEP_S = 7 * 86400
BUDGET_QUIET_DAYS = 14
DAY_S = 86400
TOPICS = ('accelerated_cca', 'vehicles', 'prescribed_interest')   # plus 'province:XX'
BUDGET_PAGE = {'federal': 'https://budget.canada.ca/{year}/home-accueil-en.html',
               'ontario': 'https://budget.ontario.ca/{year}/index.html'}
# The latest budgets when this was written (checked 2026-12-04): federal Budget 2026 published 2026-11-05 (its page's
# datePublished), Ontario's 2026 Budget on 2026-03-26.
KNOWN_BUDGETS = {'federal': {'year': 2026, 'published': '2026-11-05'}, 'ontario': {'year': 2026, 'published': '2026-03-26'}}


def _file():
    return freshness.home() / 'lookups.json'


def _load() -> dict:
    try:
        return json.loads(_file().read_text(encoding='utf-8'))
    except Exception:
        return {}


def _save(s: dict) -> None:
    _file().write_text(json.dumps(s, indent=1), encoding='utf-8')


def topic_ok(topic: str) -> bool:
    return topic in TOPICS or bool(re.fullmatch(r'province:[A-Z]{2}', topic or ''))


def budgets(s: dict) -> dict:
    out = {k: dict(v) for k, v in KNOWN_BUDGETS.items()}
    for k, v in (s.get('budgets') or {}).items():
        if v.get('year', 0) >= out.get(k, {}).get('year', 0):
            out[k] = v
    return out


def _probe_budget(client, juris: str, year: int) -> dict | None:
    """Next year's budget page: None while it isn't out (404), else when it was published."""
    r = client.get(BUDGET_PAGE[juris].format(year=year))
    if r.status_code != 200 or 'Not Found' in r.text[:3000]:
        return None
    m = re.search(r'"datePublished":\s*"([\d-]{10})"', r.text)
    return {'year': year, 'published': m.group(1) if m else dt.date.today().isoformat(), 'seen': dt.date.today().isoformat()}


def check_budgets(now: float | None = None, force: bool = False) -> dict:
    """Look for a new federal or Ontario budget, at most once a day (two page requests in parallel)."""
    now = now or time.time()
    s = _load()
    if not force and now - s.get('budget_checked_at', 0) < DAY_S:
        return {'ran': False}
    t = time.time()
    found = {}
    known = budgets(s)
    try:
        with httpx.Client(headers=freshness.UA, follow_redirects=True, timeout=10) as client, cf.ThreadPoolExecutor(2) as ex:
            futs = {ex.submit(_probe_budget, client, j, known[j]['year'] + 1): j for j in BUDGET_PAGE}
            for f, j in futs.items():
                try:
                    b = f.result()
                except Exception:
                    b = None
                if b:
                    found[j] = b
    except Exception as e:
        s['budget_checked_at'] = now
        _save(s)
        return {'ran': True, 'error': f'{type(e).__name__}: {e}'[:200]}
    s['budget_checked_at'] = now
    if found:
        s.setdefault('budgets', {}).update(found)
        s['saved'] = {}   # a new budget: nothing saved before it is trusted
    _save(s)
    return {'ran': True, 'ms': int((time.time() - t) * 1000), 'new_budgets': found}


def quiet_until(s: dict, today: dt.date) -> str:
    """The end of a budget's two quiet weeks, when today falls inside them, else ''."""
    for b in budgets(s).values():
        end = dt.date.fromisoformat(b['published']) + dt.timedelta(days=BUDGET_QUIET_DAYS)
        if dt.date.fromisoformat(b['published']) <= today < end:
            return end.isoformat()
    return ''


def saved(now: float | None = None, today: dt.date | None = None) -> dict:
    """The lookups still good to use, and why the rest aren't offered."""
    now = now or time.time()
    today = today or dt.date.today()
    budget = check_budgets(now)
    s = _load()
    quiet = quiet_until(s, today)
    out = {'saved': {}, 'budget_check': budget}
    if quiet:
        out['not_offered'] = f'a budget came out recently: look everything up fresh until {quiet}'
        return out
    for topic, e in (s.get('saved') or {}).items():
        if now - e.get('saved_at', 0) < KEEP_S:
            out['saved'][topic] = {k: e[k] for k in ('finding', 'applies_to', 'sources', 'saved_on') if k in e}
    return out


def save(topic: str, finding: str, applies_to: str, sources: list[str], now: float | None = None,
         today: dt.date | None = None) -> dict:
    now = now or time.time()
    today = today or dt.date.today()
    if not topic_ok(topic):
        raise ValueError('topic is accelerated_cca, vehicles, prescribed_interest or province:XX (two letters)')
    finding = (finding or '').strip()
    if not finding or len(finding) > 4000:
        raise ValueError('finding: the rule found, with its dates and conditions, in up to 4,000 characters')
    sources = [u for u in (sources or []) if isinstance(u, str) and u.startswith('http')][:8]
    if not sources:
        raise ValueError('sources: the pages the finding came from (URLs)')
    s = _load()
    quiet = quiet_until(s, today)
    if quiet:
        return {'saved': False, 'why': f'a budget came out recently: lookups are not kept until {quiet}'}
    # The date modified of each CRA page it came from, so the weekly check can drop it when the page changes.
    pages = {}
    cra = [u for u in sources if u.startswith('https://www.canada.ca/')]
    if cra:
        try:
            with httpx.Client(headers=freshness.UA, follow_redirects=True, timeout=10) as client, cf.ThreadPoolExecutor(4) as ex:
                for u, r in zip(cra, ex.map(client.get, cra)):
                    if r.status_code == 200:
                        pages[u] = freshness.modified(r.text)
        except Exception:
            pass
    s.setdefault('saved', {})[topic] = {'finding': finding, 'applies_to': (applies_to or '').strip()[:500], 'sources': sources,
                                        'pages': pages, 'saved_at': now, 'saved_on': today.isoformat()}
    _save(s)
    return {'saved': True, 'topic': topic, 'kept_until': (today + dt.timedelta(days=7)).isoformat()}


def weekly(client) -> dict:
    """Part of the weekly freshness check: drop saved lookups whose CRA page changed since they were saved."""
    s = _load()
    entries = s.get('saved') or {}
    urls = sorted({u for e in entries.values() for u in (e.get('pages') or {})})
    if not urls:
        return {'pages': 0, 'dropped': []}
    now_mod = {}
    with cf.ThreadPoolExecutor(4) as ex:
        for u, r in zip(urls, ex.map(client.get, urls)):
            if r.status_code == 200:
                now_mod[u] = freshness.modified(r.text)
    dropped = [t for t, e in entries.items() if any(now_mod.get(u) and m and now_mod[u] > m for u, m in (e.get('pages') or {}).items())]
    for t in dropped:
        entries.pop(t, None)
    s['saved'] = entries
    _save(s)
    return {'pages': len(urls), 'dropped': dropped}
