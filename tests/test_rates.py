import json
import os
import tempfile
import time
import unittest
from unittest import mock

from canadian_tax_mcp import freshness
from canadian_tax_mcp.rates import tax_rates


def rates(*a, **k):
    return tax_rates(*a, check=False, **k)


class Rates(unittest.TestCase):
    def test_ontario_small_business_rate_is_prorated_over_the_july_2026_cut(self):
        r = rates('corporate', 'ON', '2025-11-01', '2026-10-31', today='2026-12-04')
        sb = r['ON']['small_business']
        self.assertEqual([p['rate_pct'] for p in sb['periods']], ['3.2', '2.2'])
        self.assertEqual([p['days'] for p in sb['periods']], [242, 123])
        self.assertEqual(sb['rate_pct_for_the_year'], '2.863')
        self.assertEqual(r['federal']['small_business']['rate_pct_for_the_year'], '9.000')
        self.assertFalse(r['look_up'])

    def test_calendar_2025_is_one_rate(self):
        r = rates('corporate', 'ON', '2025-01-01', '2025-12-31', today='2026-12-04')
        self.assertEqual(r['ON']['small_business']['rate_pct_for_the_year'], '3.200')
        self.assertEqual(r['ON']['general']['rate_pct_for_the_year'], '11.500')
        self.assertEqual(r['federal']['general']['rate_pct_for_the_year'], '15.000')

    def test_late_years_say_look_it_up(self):
        r = rates('corporate', 'BC', '', '2028-06-30', today='2026-12-17')
        self.assertTrue(r['look_up'])
        self.assertTrue(any('2027-12-31' in w for w in r['why_look_up']))

    def test_every_province_is_stored(self):
        for prov in ('NL', 'PE', 'NS', 'NB', 'QC', 'ON', 'MB', 'SK', 'AB', 'BC', 'YT', 'NT', 'NU'):
            r = rates('corporate', prov, '', '2026-12-31', today='2026-12-17')
            self.assertFalse(r['look_up'], (prov, r['why_look_up']))
            self.assertIsNotNone(r[prov]['small_business']['rate_pct_for_the_year'])
        self.assertTrue(rates('corporate', 'XX', '', '2026-12-31', today='2026-12-17')['look_up'])

    def test_quebec_cut_goes_by_when_the_year_starts(self):
        self.assertEqual(rates('corporate', 'QC', '2026-01-01', '2026-12-31', today='2026-12-17')['QC']['small_business']['rate_pct_for_the_year'], '3.200')
        self.assertEqual(rates('corporate', 'QC', '2026-05-01', '2027-04-30', today='2026-12-17')['QC']['small_business']['rate_pct_for_the_year'], '2.200')

    def test_mid_year_changes_elsewhere_are_prorated(self):
        pe = rates('corporate', 'PE', '', '2025-12-31', today='2026-12-17')['PE']
        self.assertEqual(pe['general']['rate_pct_for_the_year'], '15.496')
        self.assertEqual([p['amount'] for p in pe['business_limit_periods']], ['500000', '600000'])
        self.assertEqual(rates('corporate', 'SK', '', '2023-12-31', today='2026-12-17')['SK']['small_business']['rate_pct_for_the_year'], '0.504')

    def test_old_table_says_confirm_with_the_source(self):
        self.assertTrue(rates('corporate', 'ON', '', '2026-12-31', today='2027-09-01')['look_up'])

    def test_cca_and_dividends(self):
        self.assertEqual(rates('cca', today='2026-12-04')['classes']['50']['rate_pct'], '55')
        self.assertEqual(rates('dividends', today='2026-12-04')['dividends']['eligible']['gross_up'], '38')

    def test_missing_year_end_is_refused(self):
        with self.assertRaises(ValueError):
            rates('corporate', 'ON')


class Freshness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {'ACQUILL_TAX_RATES_DIR': self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_check_runs_once_a_week_on_a_normal_call(self):
        calls = []
        with mock.patch.object(freshness, 'run_check', side_effect=lambda now=None: calls.append(1) or {'total_ms': 5}):
            self.assertIsNotNone(freshness.maybe_check())
        json.dump({'checked_at': time.time()}, open(os.path.join(self.tmp.name, 'freshness.json'), 'w'))
        with mock.patch.object(freshness, 'run_check', side_effect=AssertionError('not due')):
            self.assertIsNone(freshness.maybe_check())
        self.assertEqual(len(calls), 1)

    def test_a_changed_page_flags_the_stored_rates(self):
        url = next(iter(freshness.WATCHED))
        json.dump({'checked_at': 0, 'flags': {url: 'changed on 2027-02-01'}}, open(os.path.join(self.tmp.name, 'freshness.json'), 'w'))
        with mock.patch.object(freshness, 'due', return_value=False):
            r = tax_rates('corporate', 'ON', '', '2026-12-31', today='2026-12-04')
        self.assertTrue(r['look_up'])
        self.assertTrue(any('changed on 2027-02-01' in w for w in r['why_look_up']))

    def test_a_failed_check_never_breaks_the_answer(self):
        with mock.patch.object(freshness, 'run_check', side_effect=OSError('offline')):
            r = tax_rates('corporate', 'ON', '', '2026-12-31', today='2026-12-04')
        self.assertEqual(r['ON']['small_business']['rate_pct_for_the_year'], '2.696')
        self.assertIn('offline', r['freshness_check']['error'])

    def test_modified_date_is_read_from_canada_ca_pages(self):
        self.assertEqual(freshness.modified('<meta name="dcterms.modified" title="W3CDTF" content="2026-10-21"/>'), '2026-10-21')
        self.assertEqual(freshness.modified('<gcds-date-modified>\n\t2026-08-31\n</gcds-date-modified>'), '2026-08-31')

    def test_payroll_without_files_says_where_to_read(self):
        with mock.patch.object(freshness, 'due', return_value=False):
            r = tax_rates('payroll', 'ON')
        self.assertTrue(r['look_up'])
        self.assertIn('t4127', ' '.join(r['why_look_up']))


if __name__ == '__main__':
    unittest.main()
