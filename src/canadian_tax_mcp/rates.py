"""Dated Canadian tax rates for quick, exact answers (2026-12-04).

Stored here: what is stable or changes on announced dates (federal and Ontario corporate rates, the business limit, CCA
class rates, dividend gross-ups). Never stored: what changes often or has many conditions (accelerated CCA incentives,
vehicle caps, other provinces): the answer names the page to read instead. Every stored figure carries the day it
applies from, its source and the day it was last checked; a figure past CHECK_AFTER_DAYS or a year past COVERS_UNTIL
comes back with look_up=True, so a change the table hasn't caught is read from the source (one get_cra_publication call).
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal, ROUND_HALF_UP

from . import freshness

CHECKED = '2026-12-04'
COVERS_UNTIL = '2027-12-31'      # year-ends after this: look the rates up
CHECK_AFTER_DAYS = 180           # a table older than this: confirm with the source before relying on it

CRA_CORP = 'https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/corporation-tax-rates.html'
CRA_PROV = ('https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/'
            'provincial-territorial-corporation-tax.html')
CRA_CCA = ('https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/sole-proprietorships-partnerships/'
           'report-business-income-expenses/claiming-capital-cost-allowance/classes-depreciable-property.html')
ON_BUDGET_2026 = 'https://budget.ontario.ca/2026/annex.html'

# (rate %, from, to or None, source). Rates are net of the federal abatement.
CORPORATE = {
    'federal': {
        'small_business': [('10.5', '2016-01-01', '2017-12-31', CRA_CORP), ('10', '2018-01-01', '2018-12-31', CRA_CORP),
                           ('9', '2019-01-01', None, CRA_CORP)],
        'general': [('15', '2012-01-01', None, CRA_CORP)],
        'business_limit': '500000',
        'notes': ['The business limit is shared by associated corporations and shrinks with taxable capital over $10M '
                  '(gone at $50M; ITA 125(5.1), for taxation years beginning after April 6, 2022) and with passive (investment) income over $50,000 ($5 for each $1; gone at $150,000).',
                  'Investment income of a CCPC: 38 2/3% federal, of which 10 2/3% is refundable; dividend refund 38 1/3% '
                  'of taxable dividends paid.'],
    },
    'ON': {
        'small_business': [('4.5', '2010-07-01', '2017-12-31', CRA_PROV), ('3.5', '2018-01-01', '2019-12-31', CRA_PROV),
                           ('3.2', '2020-01-01', '2026-06-30', CRA_PROV), ('2.2', '2026-07-01', None, ON_BUDGET_2026)],
        'general': [('11.5', '2011-07-01', None, CRA_PROV)],
        'business_limit': '500000',
        'notes': ['Ontario follows the federal taxable-capital grind but NOT the federal passive-income grind: a CCPC '
                  'can lose the federal small business rate on its income and still have the Ontario one.'],
    },
}

CCA_CLASSES = {
    '1': ('4', 'Buildings acquired after 1987 (6% or 10% for eligible non-residential buildings when elected)'),
    '3': ('5', 'Buildings acquired before 1988, some additions'),
    '6': ('10', 'Frame, log, stucco buildings; fences, greenhouses'),
    '8': ('20', 'Furniture, fixtures, equipment and machinery not in another class'),
    '10': ('30', 'Motor vehicles, general-purpose electronic data processing before 2004'),
    '10.1': ('30', 'Passenger vehicles over the cost cap (one per class; cap: look up)'),
    '12': ('100', 'Software (not systems software), tools and dies under $500, linen, uniforms'),
    '13': ('straight-line', 'Leasehold improvements, over the lease term plus the first renewal (5 to 40 years)'),
    '14.1': ('5', 'Goodwill and other eligible capital property (after 2016)'),
    '17': ('8', 'Roads, parking lots, sidewalks'),
    '43': ('30', 'Manufacturing and processing machinery not in class 53'),
    '46': ('30', 'Data network infrastructure equipment'),
    '50': ('55', 'Computers and systems software acquired after March 18, 2007'),
    '53': ('50', 'Manufacturing and processing machinery acquired after 2015 and before 2026'),
    '54': ('30', 'Zero-emission vehicles (cap: look up)'),
}

DIVIDENDS = {
    'eligible': {'gross_up': '38', 'federal_credit_of_grossed_up': '15.0198', 'from': '2019-01-01'},
    'non_eligible': {'gross_up': '15', 'federal_credit_of_grossed_up': '9.0301', 'from': '2019-01-01'},
}

CRA_CCA_BASE = ('https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/sole-proprietorships-partnerships/'
                'report-business-income-expenses/claiming-capital-cost-allowance/')
# Never stored in this table: changes often or has conditions. Looked up for the year in question (the page, plus a
# search for newer law when the page is older than the latest budget); the finding can be saved for a week
# (save_tax_lookup with the key as topic; 'province:XX' for a province), see lookups.py.
LOOK_UP = {
    'accelerated_cca': {'what': 'accelerated CCA (Accelerated Investment Incentive, immediate expensing, first-year rules)',
                        'page': CRA_CCA_BASE + 'accelerated-investment-incentive.html'},
    'vehicles': {'what': 'vehicle cost caps (classes 10.1 and 54), interest and lease limits',
                 'page': 'https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/sole-proprietorships-partnerships/'
                         'business-expenses/motor-vehicle-expenses/type-vehicle.html'},
    'prescribed_interest': {'what': 'prescribed interest rates (change every quarter: shareholder loans, taxable benefits, '
                                    'instalment interest)',
                            'page': 'https://www.canada.ca/en/revenue-agency/services/tax/prescribed-interest-rates.html'},
    'province:XX': {'what': 'other provinces and territories (corporate)', 'page': CRA_CORP + ' (table of provincial rates)'},
    'personal': {'what': 'personal tax brackets and credits (not saved: use the payroll tables)',
                 'page': 'tax_rates(topic="payroll") once the T4127 files are loaded, else '
                         'https://www.canada.ca/en/revenue-agency/services/tax/individuals/tax-rates-brackets.html'},
}


def _d(s):
    return dt.date.fromisoformat(s)


def _prorate(periods, start, end):
    """Each period's share of the taxation year by days, and the day-weighted rate."""
    days = (end - start).days + 1
    parts, total = [], Decimal(0)
    for rate, frm, to, src in periods:
        a, b = max(start, _d(frm)), min(end, _d(to) if to else end)
        if a > b:
            continue
        n = (b - a).days + 1
        parts.append({'rate_pct': rate, 'from': a.isoformat(), 'to': b.isoformat(), 'days': n, 'source': src})
        total += Decimal(rate) * n
    covered = sum(p['days'] for p in parts)
    weighted = (total / covered).quantize(Decimal('0.001'), ROUND_HALF_UP) if covered else None
    return parts, (str(weighted) if weighted is not None else None), covered == days


def tax_rates(topic: str = 'corporate', province: str = 'ON', year_start: str = '', year_end: str = '',
              today: str = '', check: bool = True) -> dict:
    today_d = _d(today) if today else dt.date.today()
    out = {'checked': CHECKED, 'look_up': False, 'why_look_up': [], 'always_look_up': LOOK_UP}
    if check:
        ran = freshness.maybe_check()
        if ran is not None:
            out['freshness_check'] = {'ms': ran.get('total_ms'), 'error': ran.get('error')}
        for url, why in (freshness.state().get('flags') or {}).items():
            out['look_up'] = True
            out['why_look_up'].append(f'{url} {why}')
        try:
            from . import lookups
            kept = lookups.saved(today=today_d)
        except Exception as e:  # saved lookups are a speed-up only: never break the answer
            kept = {'saved': {}, 'error': f'{type(e).__name__}: {e}'[:200]}
        if kept.get('saved'):
            out['saved_lookups'] = kept['saved']
            out['saved_lookups_note'] = ('Found in an earlier lookup within the last 7 days and still current: use these '
                                         'instead of reading the pages again; name the source and the date found.')
        elif kept.get('not_offered'):
            out['saved_lookups_note'] = kept['not_offered']
    if topic == 'payroll':
        tables = freshness.payroll_tables(province, year_end or today_d.isoformat())
        if not tables:
            out['look_up'] = True
            out['why_look_up'].append('the T4127 payroll files are not loaded yet: read ' + freshness.T4127.format(half='jan'))
        out['payroll'] = tables
        return out
    if (today_d - _d(CHECKED)).days > CHECK_AFTER_DAYS:
        out['look_up'] = True
        out['why_look_up'].append(f'this table was last checked {CHECKED}: confirm with the source before relying on it')
    if topic == 'cca':
        out['classes'] = {k: {'rate_pct': r, 'what': w} for k, r_w in CCA_CLASSES.items() for r, w in [r_w]}
        out['notes'] = ['Declining balance; the half-year rule applies to net additions unless an incentive replaces '
                        'it (look up). Class per asset, not per account.']
        out['source'] = CRA_CCA
        return out
    if topic == 'dividends':
        out['dividends'] = DIVIDENDS
        out['source'] = CRA_CORP
        return out
    if topic != 'corporate':
        raise ValueError('topic is corporate, cca, dividends or payroll')
    if not year_end:
        raise ValueError('year_end (YYYY-MM-DD) is needed for corporate rates')
    end = _d(year_end)
    start = _d(year_start) if year_start else end.replace(year=end.year - 1) + dt.timedelta(days=1)
    if end > _d(COVERS_UNTIL):
        out['look_up'] = True
        out['why_look_up'].append(f'year-end after {COVERS_UNTIL}: rates may have changed; read {CRA_CORP} and {CRA_PROV}')
    prov = (province or '').upper()
    out['taxation_year'] = {'start': start.isoformat(), 'end': end.isoformat(), 'days': (end - start).days + 1}
    for juris in ('federal', prov):
        data = CORPORATE.get(juris)
        if not data:
            out['look_up'] = True
            out['why_look_up'].append(f'{prov or "the province"} is not stored: read {CRA_PROV}')
            continue
        entry = {'business_limit': data['business_limit'], 'notes': data['notes']}
        for kind in ('small_business', 'general'):
            parts, weighted, full = _prorate(data[kind], start, end)
            entry[kind] = {'rate_pct_for_the_year': weighted, 'periods': parts}
            if len(parts) > 1:
                entry[kind]['note'] = 'The rate changed during this taxation year: prorated by days.'
            if not full:
                out['look_up'] = True
                out['why_look_up'].append(f'{juris} {kind}: no stored rate for part of the year')
        out[juris] = entry
    return out
