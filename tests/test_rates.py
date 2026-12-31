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

    def test_personal_2026_annual_figures(self):
        r = rates('personal', 'BC', '', '2026-12-31', today='2026-12-18')
        self.assertFalse(r['look_up'])
        self.assertEqual(r['tax_year'], 2026)
        self.assertEqual(r['personal']['BC']['brackets'][0], ('0', '5.6'))  # annual rate, not T4127's 5.06%
        self.assertEqual(r['personal']['federal']['basic_personal_amount']['max'], '16452')
        self.assertEqual(r['personal']['cpp']['ympe'], '74600')
        on = rates('personal', 'ON', '', '2026-06-30', today='2026-12-18')['personal']['ON']
        self.assertEqual(on['surtax'][0], ('5818', '20'))
        mb = rates('personal', 'MB', '', '2026-12-31', today='2026-12-18')['personal']['MB']
        self.assertEqual([b[0] for b in mb['brackets']], ['0', '47000', '100000'])
        for prov in ('AB', 'BC', 'MB', 'NB', 'NL', 'NS', 'NT', 'NU', 'ON', 'PE', 'SK', 'YT'):
            r = rates('personal', prov, '', '2026-12-31', today='2026-12-18')
            self.assertFalse(r['look_up'], prov)
            self.assertTrue(r['personal'][prov]['basic_personal_amount'], prov)

    def test_personal_quebec_2027_and_other_years_say_look_up(self):
        qc = rates('personal', 'QC', '', '2026-12-31', today='2026-12-18')
        self.assertTrue(qc['look_up'])
        self.assertEqual(qc['personal']['QC']['brackets'][1], ('54345', '19'))
        r27 = rates('personal', 'ON', '', '2027-12-31', today='2026-12-18')
        self.assertTrue(r27['look_up'])
        self.assertEqual(r27['personal']['federal']['brackets'][1], ('60044', '20.5'))
        self.assertNotIn('ON', r27['personal'])
        r25 = rates('personal', 'ON', '', '2025-12-31', today='2026-12-18')
        self.assertTrue(r25['look_up'])
        self.assertIsNone(r25['personal'])

    def test_february_year_ends_start_on_march_1(self):
        for end, start, days in (('2028-02-29', '2027-03-01', 366), ('2025-02-28', '2024-03-01', 365),
                                 ('2024-02-28', '2023-03-01', 365), ('2025-12-31', '2025-01-01', 365),
                                 ('2026-09-15', '2025-09-16', 365)):
            self.assertEqual(rates('corporate', 'ON', '', end, today='2026-12-17')['taxation_year'],
                             {'start': start, 'end': end, 'days': days})

    def test_a_short_year_prorates_the_federal_business_limit(self):
        """ITA 125(5)(b): under 51 weeks, the limit times days/365 (https://laws-lois.justice.gc.ca/eng/acts/I-3.3/
        section-125.html, consolidation 2026-11-12). CRA's T2 guide (T4012) says the same for line 410."""
        f = rates('corporate', 'ON', '2026-10-01', '2026-12-31', today='2026-12-17')['federal']
        self.assertEqual(f['business_limit_short_year']['amount'], '126027')  # 500,000 x 92 / 365
        f = rates('corporate', 'ON', '2026-01-10', '2026-12-31', today='2026-12-17')['federal']  # 356 days
        self.assertEqual(f['business_limit_short_year']['amount'], '487671')
        f = rates('corporate', 'ON', '2026-01-09', '2026-12-31', today='2026-12-17')['federal']  # 357 days = 51 weeks
        self.assertNotIn('business_limit_short_year', f)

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

    def test_a_personal_page_flags_only_topic_personal(self):
        url = next(iter(freshness.PERSONAL_WATCHED))
        json.dump({'checked_at': 0, 'flags': {url: 'changed on 2027-01-20'}}, open(os.path.join(self.tmp.name, 'freshness.json'), 'w'))
        with mock.patch.object(freshness, 'due', return_value=False):
            self.assertFalse(tax_rates('corporate', 'ON', '', '2026-12-31', today='2026-12-04')['look_up'])
            self.assertTrue(tax_rates('personal', 'ON', '', '2026-12-31', today='2026-12-04')['look_up'])

    def test_modified_date_is_read_from_canada_ca_pages(self):
        self.assertEqual(freshness.modified('<meta name="dcterms.modified" title="W3CDTF" content="2026-10-21"/>'), '2026-10-21')
        self.assertEqual(freshness.modified('<gcds-date-modified>\n\t2026-08-31\n</gcds-date-modified>'), '2026-08-31')
        # provincial pages: gov.bc.ca, gnb.ca (a date-time), ontario.ca
        self.assertEqual(freshness.modified('<meta name="DCTERMS.modified" content="2026-04-15"/>'), '2026-04-15')
        self.assertEqual(freshness.modified('<meta name="dcterms.modified" title="W3CDTF" content="2018-01-23T14:07:49.973-04:00" />'), '2018-01-23')
        self.assertEqual(freshness.modified('<meta property="article:modified_time" content="2026-04-27" />'), '2026-04-27')

    def test_payroll_without_files_says_where_to_read(self):
        with mock.patch.object(freshness, 'due', return_value=False):
            r = tax_rates('payroll', 'ON')
        self.assertTrue(r['look_up'])
        self.assertIn('t4127', ' '.join(r['why_look_up']))


class Page:
    def __init__(self, status, text=''):
        self.status_code, self.text, self.content = status, text, text.encode()


class Weekly(unittest.TestCase):
    """The weekly check against a CRA that this test plays."""
    NOW = time.mktime((2027, 3, 2, 12, 0, 0, 0, 0, -1))
    FILES = ('rtsncmtrshldcnstnt-01-27e.csv', 'ei-01-27e.csv')
    setUp, tearDown = Freshness.setUp, Freshness.tearDown

    def check(self, now=NOW, page_date='2026-01-01', gone=()):
        def get(client, url, **k):
            if url in gone or url.rsplit('/', 1)[1] in gone:
                return Page(503)
            if url.endswith('.csv'):
                return Page(200, 'h\nh\nFederal,1\n')
            if 't4127' in url:
                return Page(200, f'<meta name="dcterms.modified" content="{page_date}"/>Effective January 1, 2027' + ''.join(
                    f'<a href="/content/dam/cra-arc/formspubs/pub/t4127-jan/{f}">' for f in self.FILES))
            return Page(200, f'<meta name="dcterms.modified" content="{page_date}"/>')
        from canadian_tax_mcp import lookups
        with mock.patch('httpx.Client.get', get), mock.patch.object(lookups, 'weekly', lambda c: {}):
            return freshness.run_check(now)

    def test_a_flag_goes_once_the_stored_table_is_newer_than_the_change(self):
        url = next(iter(freshness.WATCHED))
        self.check(page_date='2027-02-01')
        self.assertIn(url, freshness.state()['flags'])
        with mock.patch.dict(freshness.WATCHED, {u: '2027-02-02' for u in freshness.WATCHED}):
            self.check(page_date='2027-02-01')
        self.assertEqual(freshness.state()['flags'], {})

    def test_a_check_that_failed_says_so_and_is_tried_again_the_next_day(self):
        r = self.check(gone=[next(iter(freshness.WATCHED))])
        self.assertIn('could not be checked', r['error'])
        self.assertFalse(freshness.due(self.NOW + 3600))
        self.assertTrue(freshness.due(self.NOW + 86401))
        with mock.patch.object(freshness, 'due', return_value=False):
            self.assertIn('could not be checked', tax_rates('dividends')['freshness_check']['error'])
        self.assertIsNone(self.check()['error'])
        self.assertFalse(freshness.due(self.NOW + 6 * 86400))

    def test_a_payroll_edition_with_a_file_missing_is_fetched_again(self):
        self.assertIn('1 of 2 files', self.check(gone=['ei-01-27e.csv'])['error'])
        self.assertEqual(freshness.state()['t4127'], {})
        folder = freshness.home() / 't4127' / '2027-01-01'  # as an older version kept it: one file, taken for all
        s = freshness.state()
        s['t4127'] = {'2027-01-01': str(folder)}
        freshness._save(s)
        self.check()
        self.assertEqual(sorted(f.name for f in folder.glob('*.csv')), sorted(self.FILES))

    def test_a_payroll_edition_cra_corrected_is_fetched_again(self):
        folder = freshness.home() / 't4127' / '2027-01-01'

        def fetched(page_date, came):
            self.check()
            for f in folder.glob('*.csv'):
                f.write_text('old')
                os.utime(f, (came, came))
            self.check(page_date=page_date)
            return [f.read_text() != 'old' for f in folder.glob('*.csv')]
        nov25 = time.mktime((2026, 11, 25, 12, 0, 0, 0, 0, -1))
        self.assertEqual(fetched('2026-11-20', nov25), [False, False])
        self.assertEqual(fetched('2026-11-30', nov25), [True, True])

    def test_payroll_for_a_year_without_its_tables_says_look_it_up(self):
        self.check()
        with mock.patch.object(freshness, 'due', return_value=False):
            self.assertFalse(tax_rates('payroll', 'ON', '', '2027-06-30')['look_up'])
            r = tax_rates('payroll', 'ON', '', '2028-06-30')
            self.assertTrue(r['look_up'])
            self.assertIn("2027 tables, not 2028's", r['why_look_up'][0])
            os.remove(freshness.home() / 't4127' / '2027-01-01' / self.FILES[0])
            self.assertTrue(tax_rates('payroll', 'ON', '', '2027-06-30')['look_up'])


if __name__ == '__main__':
    unittest.main()
