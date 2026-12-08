"""Saved lookups: kept a week, not during a budget's two quiet weeks, dropped when their CRA page changes."""
import datetime as dt
import json
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ['ACQUILL_TAX_RATES_DIR'] = tempfile.mkdtemp()

from canadian_tax_mcp import lookups  # noqa: E402

DAY = 86400
NOW = time.time()
TODAY = dt.date(2026, 12, 4)
SRC = ['https://www.canada.ca/en/revenue-agency/x.html', 'https://example.org/bill']


def fresh():
    lookups._file().unlink(missing_ok=True)
    # Budget checks and page fetches are network calls: stubbed.
    s = {'budget_checked_at': NOW}
    lookups._save(s)


class Resp:
    def __init__(self, text, code=200):
        self.text, self.status_code = text, code


def page(modified):
    return Resp(f'<meta name="dcterms.modified" title="W3CDTF" content="{modified}">')


class FakeClient:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url):
        return self.pages.get(url, Resp('', 404))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class SavedLookups(unittest.TestCase):
    def setUp(self):
        fresh()
        self.client = FakeClient({SRC[0]: page('2025-07-21')})
        patcher = mock.patch.object(lookups.httpx, 'Client', lambda *a, **k: self.client)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_saved_then_offered_for_a_week(self):
        r = lookups.save('accelerated_cca', '1.5x first year for property available for use before 2028', '2024-2027',
                         SRC, now=NOW, today=TODAY)
        self.assertTrue(r['saved'])
        got = lookups.saved(now=NOW + 3 * DAY, today=TODAY + dt.timedelta(days=3))['saved']
        self.assertIn('accelerated_cca', got)
        self.assertEqual(got['accelerated_cca']['saved_on'], '2026-12-04')
        self.assertEqual(json.loads(lookups._file().read_text())['saved']['accelerated_cca']['pages'], {SRC[0]: '2025-07-21'})
        self.assertNotIn('accelerated_cca', lookups.saved(now=NOW + 8 * DAY, today=TODAY + dt.timedelta(days=8))['saved'])

    def test_not_kept_in_a_budgets_quiet_weeks(self):
        quiet_day = dt.date(2026, 11, 10)   # federal Budget 2026 came out 2026-11-05
        r = lookups.save('vehicles', 'cap 38,000', '2026', SRC, now=NOW, today=quiet_day)
        self.assertFalse(r['saved'])
        self.assertIn('2026-11-19', r['why'])
        lookups.save('vehicles', 'cap 38,000', '2026', SRC, now=NOW, today=TODAY)
        out = lookups.saved(now=NOW, today=quiet_day)
        self.assertEqual(out['saved'], {})
        self.assertIn('2026-11-19', out['not_offered'])

    def test_a_new_budget_clears_what_was_saved(self):
        lookups.save('prescribed_interest', '6% Q1 2027', 'Q1 2027', SRC, now=NOW, today=TODAY)
        self.client.pages['https://budget.ontario.ca/2027/index.html'] = Resp('<title>2027 Ontario Budget</title>')
        r = lookups.check_budgets(now=NOW + 2 * DAY)
        self.assertEqual(list(r['new_budgets']), ['ontario'])
        self.assertEqual(lookups.saved(now=NOW + 2 * DAY + 1, today=TODAY + dt.timedelta(days=30))['saved'], {})
        self.assertFalse(lookups.check_budgets(now=NOW + 2 * DAY + 60)['ran'], 'once a day at most')

    def test_weekly_check_drops_a_lookup_whose_page_changed(self):
        lookups.save('accelerated_cca', 'x', 'y', SRC, now=NOW, today=TODAY)
        lookups.save('province:BC', 'BC small business 2%', '2026', ['https://example.org/bc'], now=NOW, today=TODAY)
        self.client.pages[SRC[0]] = page('2026-12-20')
        r = lookups.weekly(self.client)
        self.assertEqual(r['dropped'], ['accelerated_cca'])
        self.assertEqual(sorted(lookups.saved(now=NOW, today=TODAY)['saved']), ['province:BC'])

    def test_bad_topic_and_missing_sources_refused(self):
        with self.assertRaises(ValueError):
            lookups.save('everything', 'x', 'y', SRC)
        with self.assertRaises(ValueError):
            lookups.save('vehicles', 'x', 'y', [])


if __name__ == '__main__':
    unittest.main()
