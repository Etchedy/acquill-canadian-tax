"""Dated Canadian tax rates for quick, exact answers (2026-12-04).

Stored here: what is stable or changes on announced dates (federal and every province's and territory's corporate rates
and business limits, CCA class rates, dividend gross-ups). Never stored: what changes often or has many conditions
(accelerated CCA incentives, vehicle caps, provincial credits): the answer names the page to read instead. Every stored figure carries the day it
applies from, its source and the day it was last checked; a figure past CHECK_AFTER_DAYS or a year past COVERS_UNTIL
comes back with look_up=True, so a change the table hasn't caught is read from the source (one get_cra_publication call).
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal, ROUND_HALF_UP

from . import freshness

CHECKED = '2026-12-17'
COVERS_UNTIL = '2027-12-31'      # year-ends after this: look the rates up
CHECK_AFTER_DAYS = 180           # a table older than this: confirm with the source before relying on it

CRA_CORP = 'https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/corporation-tax-rates.html'
CRA_PROV = ('https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/'
            'provincial-territorial-corporation-tax.html')
CRA_CCA = ('https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/sole-proprietorships-partnerships/'
           'report-business-income-expenses/claiming-capital-cost-allowance/classes-depreciable-property.html')
ON_BUDGET_2026 = 'https://budget.ontario.ca/2026/annex.html'
_PROV = ('https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/'
         'provincial-territorial-corporation-tax/')
_TT = 'https://www.taxtips.ca/smallbusiness/corporatetax/corporate-tax-rates-'
_DT1519 = 'https://www.deloitte.com/content/dam/Deloitte/ca/Documents/tax/ca-en-tax-2015-2019-Corporate-income-tax-rates_AODA.pdf'
_DT1620 = 'https://www.deloitte.com/content/dam/Deloitte/ca/Documents/tax/ca-en-2016-2020-corporate-income-tax-rates-aoda.pdf'
_QC2021 = 'https://forvismazars.com/ca/en/content/download/1042959/file/Mazars_2021-2022%20Qu%C3%A9bec%20Budget%20Summary.pdf'
_QC2026 = 'https://cdn-contenu.quebec.ca/cdn-contenu/adm/min/finances/publications-adm/Bulletins/EN/BULEN_2026-3.pdf'
_SK = 'https://saskatchewan.ca/business/taxes-licensing-and-reporting/provincial-taxes-policies-and-bulletins/corporation-income-tax'
_AB = 'https://www.alberta.ca/about-tax-levy-rates-prescribed-interest-rates'
_BC = 'https://www2.gov.bc.ca/gov/content/taxes/income-taxes/corporate/tax-rates'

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
    # Other provinces and territories (2026-12-17): CRA's provincial pages, the provinces' own budget papers and
    # bulletins, and Deloitte/TaxTips rate tables for the history. Stored from 2018; earlier years say look_up.
    'NL': {
        'small_business': [('3', '2018-01-01', '2023-12-31', _TT + '2018.htm'), ('2.5', '2024-01-01', '2025-12-31', _PROV + 'newfoundland-labrador-provincial-corporation-tax.html'),
                           ('2', '2026-01-01', '2026-12-31', _PROV + 'newfoundland-labrador-provincial-corporation-tax.html'),
                           ('1.5', '2027-01-01', '2027-12-31', _PROV + 'newfoundland-labrador-provincial-corporation-tax.html'),
                           ('1', '2028-01-01', None, _PROV + 'newfoundland-labrador-provincial-corporation-tax.html')],
        'general': [('15', '2016-01-01', None, _DT1519)],
        'business_limit': '500000',
        'notes': ['Scheduled small business cuts (CRA): 2.5% from 2024, 2% from 2026, 1.5% from 2027, 1% from 2028; prorated by days.',
                  'No separate M&P rate since 2016 (15%). Same rates for the offshore area.'],
    },
    'PE': {
        'small_business': [('4', '2018-01-01', '2018-12-31', _DT1519), ('3.5', '2019-01-01', '2019-12-31', _DT1519),
                           ('3', '2020-01-01', '2020-12-31', _DT1620), ('2', '2021-01-01', '2021-12-31', _TT + '2021.htm'),
                           ('1', '2022-01-01', None, _PROV + 'prince-edward-island-provincial-corporation-tax.html')],
        'general': [('16', '2018-01-01', '2025-06-30', _PROV + 'prince-edward-island-provincial-corporation-tax.html'),
                    ('15', '2025-07-01', None, _PROV + 'prince-edward-island-provincial-corporation-tax.html')],
        'business_limit': '600000',
        'business_limit_periods': [('500000', '2009-01-01', '2025-06-30', _PROV + 'prince-edward-island-provincial-corporation-tax.html'),
                                   ('600000', '2025-07-01', None, _PROV + 'prince-edward-island-provincial-corporation-tax.html')],
        'notes': ['Business limit $600,000 from July 1, 2025 (was $500,000): income between the federal $500,000 and $600,000 '
                  'gets the PEI small business rate but the federal general rate.'],
    },
    'NS': {
        'small_business': [('3', '2018-01-01', '2020-03-31', _TT + '2020.htm'), ('2.5', '2020-04-01', '2025-03-31', _TT + '2020.htm'),
                           ('1.5', '2025-04-01', None, _PROV + 'nova-scotia-provincial-corporation-tax.html')],
        'general': [('16', '2018-01-01', '2020-03-31', _TT + '2020.htm'), ('14', '2020-04-01', None, _TT + '2020.htm')],
        'business_limit': '700000',
        'business_limit_periods': [('500000', '2017-01-01', '2025-03-31', _DT1519),
                                   ('700000', '2025-04-01', None, _PROV + 'nova-scotia-provincial-corporation-tax.html')],
        'notes': ['Business limit $700,000 from April 1, 2025 (was $500,000): income between the federal $500,000 and $700,000 '
                  'gets the NS small business rate but the federal general rate. Same rates for the offshore area.'],
    },
    'NB': {
        'small_business': [('3', '2017-04-01', '2018-03-31', _DT1519), ('2.5', '2018-04-01', None, _DT1519)],
        'general': [('14', '2016-04-01', None, _DT1519)],
        'business_limit': '500000',
        'notes': ['New Brunswick does NOT follow the federal passive-income grind (like Ontario): the NB small business '
                  'rate can apply when the federal limit is ground down by investment income.'],
    },
    'QC': {
        'small_business': [('8', '2018-01-01', '2018-03-27', _DT1519), ('7', '2018-03-28', '2018-12-31', _DT1519),
                           ('6', '2019-01-01', '2019-12-31', _DT1519), ('5', '2020-01-01', '2020-12-31', _TT + '2020.htm'),
                           ('4', '2021-01-01', '2021-03-25', _QC2021), ('3.2', '2021-03-26', '2026-04-29', _QC2021),
                           ('2.2', '2026-04-30', None, _QC2026, 'year_start')],
        'general': [('11.7', '2018-01-01', '2018-12-31', _DT1519), ('11.6', '2019-01-01', '2019-12-31', _DT1519),
                    ('11.5', '2020-01-01', None, _QC2026)],
        'business_limit': '500000',
        'notes': ["Quebec's small business deduction needs 5,500 paid hours in the year (or the prior year with associated "
                  'corporations; nil at 5,000 or fewer, linear between), or primary/manufacturing activity of 25% or more. '
                  'Without it, income is taxed at 11.5%.',
                  '2.2% applies to taxation years that BEGIN after April 29, 2026 (not prorated by days): a year that began '
                  'on or before that day keeps 3.2% for the whole year.',
                  'Revenu Quebec administers Quebec corporate tax (CO-17), not the CRA.'],
    },
    'MB': {
        'small_business': [('0', '2018-01-01', None, _PROV + 'manitoba-provincial-corporation-tax.html')],
        'general': [('12', '2018-01-01', None, _PROV + 'manitoba-provincial-corporation-tax.html')],
        'business_limit': '500000',
        'business_limit_periods': [('450000', '2016-01-01', '2018-12-31', _DT1519), ('500000', '2019-01-01', None, _DT1519)],
        'notes': ['Manitoba small business rate 0%. Business limit $450,000 until 2018, $500,000 from 2019.'],
    },
    'SK': {
        'small_business': [('2', '2018-01-01', '2020-09-30', _SK), ('0', '2020-10-01', '2023-06-30', _SK), ('1', '2023-07-01', None, _SK)],
        'general': [('12', '2018-01-01', None, _SK)],
        'business_limit': '600000',
        'business_limit_periods': [('600000', '2018-01-01', None, _SK)],
        'notes': ['Temporary 0% from Oct 1, 2020 to June 30, 2023; 1% since (made permanent in 2024-25).',
                  'Business limit $600,000: income between the federal $500,000 and $600,000 gets 1% SK but the federal '
                  'general rate. Manufacturing and processing profits get up to a 2-point reduction of the general rate.'],
    },
    'AB': {
        'small_business': [('2', '2017-01-01', None, _AB)],
        'general': [('12', '2015-07-01', '2019-06-30', _DT1519), ('11', '2019-07-01', '2019-12-31', _TT + '2019.htm'),
                    ('10', '2020-01-01', '2020-06-30', _TT + '2020.htm'), ('8', '2020-07-01', None, _AB)],
        'business_limit': '500000',
        'notes': ['Alberta administers its own corporate tax (AT1 return), not the CRA.'],
    },
    'BC': {
        'small_business': [('2', '2017-04-01', None, _BC)],
        'general': [('12', '2018-01-01', None, _BC)],
        'business_limit': '500000',
        'notes': [],
    },
    'YT': {
        'small_business': [('2', '2017-07-01', '2020-12-31', _DT1519), ('0', '2021-01-01', None, _PROV + 'yukon-territorial-corporation-tax.html')],
        'general': [('12', '2017-07-01', None, _PROV + 'yukon-territorial-corporation-tax.html')],
        'business_limit': '500000',
        'notes': ['Manufacturing and processing profits taxed at 2.5% instead of 12% (Yukon M&P credit).'],
    },
    'NT': {
        'small_business': [('4', '2018-01-01', '2020-12-31', _TT + '2020.htm'), ('2', '2021-01-01', None, _TT + '2021.htm')],
        'general': [('11.5', '2018-01-01', None, _PROV + 'northwest-territories-territorial-corporation-tax.html')],
        'business_limit': '500000',
        'notes': [],
    },
    'NU': {
        'small_business': [('4', '2018-01-01', '2019-06-30', _TT + '2019.htm'), ('3', '2019-07-01', None, _DT1620)],
        'general': [('12', '2018-01-01', None, _PROV + 'nunavut-territorial-corporation-tax.html')],
        'business_limit': '500000',
        'notes': [],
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
    'province:XX': {'what': "a province's credits, manufacturing and processing reductions and other special rates (the stored "
                            'table has only the small business and general rates and business limits)',
                    'page': CRA_PROV},
    'personal': {'what': 'personal tax brackets and credits (not saved: use the payroll tables)',
                 'page': 'tax_rates(topic="payroll") once the T4127 files are loaded, else '
                         'https://www.canada.ca/en/revenue-agency/services/tax/individuals/tax-rates-brackets.html'},
}


def _d(s):
    return dt.date.fromisoformat(s)


def _by_year_start(periods, start):
    """A period marked 'year_start' applies only to taxation years that begin on or after its first day (Quebec's 2.2%):
    for a year that began before, the previous rate runs on to the end instead of being prorated."""
    out = []
    for p in periods:
        if len(p) > 4 and p[4] == 'year_start' and start < _d(p[1]) and out:
            prev = out.pop()
            out.append((prev[0], prev[1], p[2], prev[3]))
            continue
        out.append(tuple(p[:4]))
    return out


def _prorate(periods, start, end):
    """Each period's share of the taxation year by days, and the day-weighted rate."""
    days = (end - start).days + 1
    parts, total = [], Decimal(0)
    for rate, frm, to, src in _by_year_start(periods, start):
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
        limits = [p for p in data.get('business_limit_periods', []) if _d(p[1]) <= end and (not p[2] or _d(p[2]) >= start)]
        if limits:
            entry['business_limit'] = limits[-1][0]
            if len(limits) > 1:
                entry['business_limit_periods'] = [{'amount': a, 'from': f, 'to': t, 'source': u} for a, f, t, u in limits]
                entry['business_limit_note'] = 'The business limit changed during this taxation year: prorate it by days unless the province says otherwise.'
        elif data.get('business_limit_periods') and _d(data['business_limit_periods'][0][1]) > start:
            entry['business_limit'] = None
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
