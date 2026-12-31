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
ITA_125 = 'https://laws-lois.justice.gc.ca/eng/acts/I-3.3/section-125.html'
SHORT_YEAR_DAYS = 51 * 7  # a tax year shorter than this prorates the federal business limit by days/365: ITA 125(5)(b)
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

# ---------------------------------------------------------------- personal income tax, by tax year (checked 2026-12-18)
# The ANNUAL figures for a T1 (what the return uses), not CRA's T4127 payroll withholding tables: T4127 keeps a province's
# January figures when the province changes a rate later in the year (BC's 2026 first rate is 5.6%, T4127 January 2026
# shows 5.06%). Brackets: (taxable income over, rate %). Amounts in dollars, rates in %, both as strings like the rest.
# Dividend tax credits are % of the grossed-up (taxable) dividend. The worker's salary_vs_dividend and the free tools
# read this table (scripts/build_worker_rates.py -> worker/src/rates-data.js).
PERSONAL_CHECKED = '2026-12-18'
CRA_PERSONAL_INDEX = 'https://www.canada.ca/en/revenue-agency/services/tax/individuals/tax-rates-brackets.html'
CRA_PERSONAL_2026 = 'https://www.canada.ca/en/revenue-agency/services/tax/individuals/tax-rates-brackets/current-year.html'
CRA_INDEXATION = ('https://www.canada.ca/en/revenue-agency/services/tax/individuals/frequently-asked-questions-individuals/'
                  'adjustment-personal-income-tax-benefit-amounts.html')
T4127_2026_PDF = 'https://www.canada.ca/content/dam/cra-arc/formspubs/pub/t4127-jan/t4127-01-26e.pdf'
T4127_2027 = ('https://www.canada.ca/en/revenue-agency/services/forms-publications/payroll/t4127-payroll-deductions-formulas/'
              't4127-jan/t4127-jan-payroll-deductions-formulas-computer-programs.html')
ITA_117 = 'https://laws-lois.justice.gc.ca/eng/acts/I-3.3/section-117.html'
ITA_121 = 'https://laws-lois.justice.gc.ca/eng/acts/I-3.3/section-121.html'
CRA_LIMITS = 'https://www.canada.ca/en/revenue-agency/services/tax/registered-plans-administrators/pspa/mp-rrsp-dpsp-tfsa-limits-ympe.html'
RQ_RATES = 'https://www.revenuquebec.ca/en/citizens/income-tax-return/completing-your-income-tax-return/income-tax-rates/'
_BC_RATES = 'https://www2.gov.bc.ca/gov/content/taxes/income-taxes/personal/tax-rates'
_BC_CREDITS = 'https://www2.gov.bc.ca/gov/content/taxes/income-taxes/personal/credits/basic'
_ON_DTC = 'https://www.ontario.ca/page/ontario-dividend-tax-credit'
_ON428 = ('https://www.canada.ca/en/revenue-agency/services/forms-publications/tax-packages-years/general-income-tax-benefit-package/'
          'ontario/5006-c.html')
_AB_ACT = 'https://kings-printer.alberta.ca/documents/Acts/a30.pdf'
_SK = 'https://www.saskatchewan.ca/residents/taxes-and-investments/personal-income-tax/personal-income-tax-structure'
_MB_ACT = 'https://web2.gov.mb.ca/laws/statutes/ccsm/i010.php'
_NB_DTC = 'https://www2.gnb.ca/content/gnb/en/departments/finance/taxes/dividend_tax_credit.html'
_NS_BILL68 = 'https://nslegislature.ca/legc/bills/65th_1st/1st_read/b068.htm'
_PE_ACT = 'https://www.princeedwardisland.ca/sites/default/files/0432/I-01-Income%20Tax%20Act_1.pdf'
_NL_ACT = 'https://www.assembly.nl.ca/legislation/sr/statutes/i01-1.htm'
_YT = 'https://yukon.ca/en/yukon-income-tax'
_DTC_FORMS = ('https://www.canada.ca/en/revenue-agency/services/tax/individuals/topics/about-your-tax-return/tax-return/'
              'completing-a-tax-return/deductions-credits-expenses/line-40425-federal-dividend-tax-credit.html')

PERSONAL = {
    '2026': {
        'federal': {
            'brackets': [('0', '14'), ('58523', '20.5'), ('117045', '26'), ('181440', '29'), ('258482', '33')],
            'credit_rate_pct': '14',
            # BPA: the maximum up to the 29% threshold, falling evenly to the minimum at the 33% threshold (ITA 118(1)(c))
            'basic_personal_amount': {'max': '16452', 'min': '14829', 'reduced_from': '181440', 'reduced_to': '258482'},
            'canada_employment_amount': '1501',
            'dividend_tax_credit': {'eligible': '6/11 of the gross-up (15.0198% of the grossed-up dividend)',
                                    'non_eligible': '9/13 of the gross-up (9.0301% of the grossed-up dividend)'},
            'sources': [CRA_PERSONAL_2026, CRA_INDEXATION, ITA_117, ITA_121],
        },
        'provinces': {
            'ON': {'name': 'Ontario', 'brackets': [('0', '5.05'), ('53891', '9.15'), ('107785', '11.16'), ('150000', '12.16'), ('220000', '13.16')],
                   'credit_rate_pct': '5.05', 'basic_personal_amount': '12989',
                   'dividend_tax_credit_pct': {'eligible': '10', 'non_eligible': '2.9863'},
                   # surtax on Ontario tax after credits, before the dividend tax credit (ON428 lines 62 to 71)
                   'surtax': [('5818', '20'), ('7446', '36')],
                   'tax_reduction': {'basic': '300', 'how': '2 x the basic amount minus Ontario tax (ON428 line 79), more with dependants'},
                   # Ontario Health Premium on taxable income: (over, up to, base, rate %, cap)
                   'health_premium': [('20000', '36000', '0', '6', '300'), ('36000', '48000', '300', '6', '450'), ('48000', '72000', '450', '25', '600'),
                                      ('72000', '200000', '600', '25', '750'), ('200000', None, '750', '25', '900')],
                   'sources': [CRA_PERSONAL_2026, T4127_2026_PDF, _ON428, _ON_DTC]},
            'BC': {'name': 'British Columbia', 'brackets': [('0', '5.6'), ('50363', '7.7'), ('100728', '10.5'), ('115648', '12.29'), ('140430', '14.7'),
                                                          ('190405', '16.8'), ('265545', '20.5')],
                   'credit_rate_pct': '5.6', 'basic_personal_amount': '13216',
                   'dividend_tax_credit_pct': {'eligible': '12', 'non_eligible': '1.96'},
                   'tax_reduction': {'max': '690', 'reduced_from': '25570', 'reduction_rate_pct': '3.56'},
                   'notes': ['BC Budget 2026 raised the first rate to 5.6% for 2026 and the BC tax reduction to $690; CRA\'s T4127 January 2026 '
                             'payroll tables still show 5.06% (withholding only).'],
                   'sources': [CRA_PERSONAL_2026, _BC_RATES, _BC_CREDITS]},
            'AB': {'name': 'Alberta', 'brackets': [('0', '8'), ('61200', '10'), ('154259', '12'), ('185111', '13'), ('246813', '14'), ('370220', '15')],
                   'credit_rate_pct': '8', 'basic_personal_amount': '22769',
                   'dividend_tax_credit_pct': {'eligible': '8.12', 'non_eligible': '2.18'},
                   'sources': [CRA_PERSONAL_2026, T4127_2026_PDF, _AB_ACT]},
            'SK': {'name': 'Saskatchewan', 'brackets': [('0', '10.5'), ('54532', '12.5'), ('155805', '14.5')],
                   'credit_rate_pct': '10.5', 'basic_personal_amount': '20381',
                   'dividend_tax_credit_pct': {'eligible': '11', 'non_eligible': '2.519'},
                   'sources': [CRA_PERSONAL_2026, T4127_2026_PDF, _SK]},
            'MB': {'name': 'Manitoba', 'brackets': [('0', '10.8'), ('47000', '12.75'), ('100000', '17.4')],
                   'credit_rate_pct': '10.8',
                   'basic_personal_amount': {'max': '15780', 'min': '0', 'reduced_from': '200000', 'reduced_to': '400000'},
                   'dividend_tax_credit_pct': {'eligible': '8', 'non_eligible': '0.7835'},
                   'notes': ["Thresholds $47,000 and $100,000 for 2024 and later years, no longer indexed: Manitoba Income Tax Act s. 4.1(2) "
                             "and (3) (read 2026-12-18). canada.ca's 2026 page shows $47,564 and $101,200; the Act is used here."],
                   'sources': [_MB_ACT, CRA_PERSONAL_2026]},
            'NB': {'name': 'New Brunswick', 'brackets': [('0', '9.4'), ('52333', '14'), ('104666', '16'), ('193861', '19.5')],
                   'credit_rate_pct': '9.4', 'basic_personal_amount': '13664',
                   'dividend_tax_credit_pct': {'eligible': '14', 'non_eligible': '2.75'},
                   'sources': [CRA_PERSONAL_2026, T4127_2026_PDF, _NB_DTC]},
            'NS': {'name': 'Nova Scotia', 'brackets': [('0', '8.79'), ('30995', '14.95'), ('61991', '16.67'), ('97417', '17.5'), ('157124', '21')],
                   'credit_rate_pct': '8.79', 'basic_personal_amount': '11932',
                   'dividend_tax_credit_pct': {'eligible': '8.85', 'non_eligible': '1.5'},
                   'sources': [CRA_PERSONAL_2026, T4127_2026_PDF, _NS_BILL68]},
            'PE': {'name': 'Prince Edward Island', 'brackets': [('0', '9.5'), ('33928', '13.47'), ('65820', '16.6'), ('106890', '17.62'), ('142520', '19'),
                                                              ('200000', '20')],
                   'credit_rate_pct': '9.5', 'basic_personal_amount': '15000',
                   'dividend_tax_credit_pct': {'eligible': '10.5', 'non_eligible': '1.3'},
                   'notes': ["The 20% bracket over $200,000 is on canada.ca's 2026 page and in PEI's Income Tax Act (2026 c. 12), not in "
                             "CRA's T4127 January 2026 payroll tables."],
                   'sources': [CRA_PERSONAL_2026, _PE_ACT]},
            'NL': {'name': 'Newfoundland and Labrador', 'brackets': [('0', '8.7'), ('44678', '14.5'), ('89354', '15.8'), ('159528', '17.8'), ('223340', '19.8'),
                                                                   ('285319', '20.8'), ('570638', '21.3'), ('1141275', '21.8')],
                   'credit_rate_pct': '8.7', 'basic_personal_amount': '13094',
                   'dividend_tax_credit_pct': {'eligible': '6.3', 'non_eligible': '3.2'},
                   'notes': ["Basic personal amount $13,094 for 2026 (CRA's T4127 January 2027 edition, What's new); the January 2026 "
                             'payroll tables still had $11,188.'],
                   'sources': [CRA_PERSONAL_2026, T4127_2027, _NL_ACT]},
            'YT': {'name': 'Yukon', 'brackets': [('0', '6.4'), ('58523', '9'), ('117045', '10.9'), ('181440', '12.8'), ('500000', '15')],
                   'credit_rate_pct': '6.4', 'basic_personal_amount': 'federal', 'canada_employment_amount': 'federal',
                   'dividend_tax_credit_pct': {'eligible': '12.02', 'non_eligible': '0.67'},
                   'notes': ['Yukon uses the federal basic personal amount (with its reduction) and the Canada employment amount.'],
                   'sources': [CRA_PERSONAL_2026, T4127_2026_PDF, _YT]},
            'NT': {'name': 'Northwest Territories', 'brackets': [('0', '5.9'), ('53003', '8.6'), ('106009', '12.2'), ('172346', '14.05')],
                   'credit_rate_pct': '5.9', 'basic_personal_amount': '18198',
                   'dividend_tax_credit_pct': {'eligible': '11.5', 'non_eligible': '6'},
                   'notes': ['Dividend tax credit rates from the 2025 NT428 (no 2026 source found; the 2026 budget announced no tax changes).'],
                   'sources': [CRA_PERSONAL_2026, T4127_2026_PDF, _DTC_FORMS]},
            'NU': {'name': 'Nunavut', 'brackets': [('0', '4'), ('55801', '7'), ('111602', '9'), ('181439', '11.5')],
                   'credit_rate_pct': '4', 'basic_personal_amount': '19659',
                   'dividend_tax_credit_pct': {'eligible': '5.51', 'non_eligible': '2.61'},
                   'notes': ['Dividend tax credit rates from the 2025 NU428 (no 2026 source found; the 2026 budget announced no tax changes).'],
                   'sources': [CRA_PERSONAL_2026, T4127_2026_PDF, _DTC_FORMS]},
            'QC': {'name': 'Quebec', 'brackets': [('0', '14'), ('54345', '19'), ('108680', '24'), ('132245', '25.75')],
                   'notes': ['Brackets only (Revenu Quebec): Quebec credits, the QPP, QPIP and the federal Quebec abatement (T1 line 44000) '
                             'are not stored. Quebec residents file a Quebec return (TP-1) with Revenu Quebec.'],
                   'sources': [RQ_RATES]},
        },
        # each of employee and employer pays these (T4127 tables 8.3 to 8.6; YMPE/YAMPE from the CRA limits page)
        'cpp': {'ympe': '74600', 'yampe': '85000', 'basic_exemption': '3500', 'rate_pct': '5.95', 'base_rate_pct': '4.95',
                'first_additional_rate_pct': '1', 'cpp2_rate_pct': '4', 'max_contribution': '4230.45', 'cpp2_max_contribution': '416',
                'sources': [T4127_2026_PDF, CRA_LIMITS]},
        # RRSP room earned in the year: 18% of earned income, up to the next year's dollar limit
        'rrsp': {'rate_pct': '18', 'limit_this_year': '33810', 'limit_next_year': '35390', 'sources': [CRA_LIMITS]},
    },
    '2027': {
        'federal': {
            'brackets': [('0', '14'), ('60044', '20.5'), ('120088', '26'), ('186157', '29'), ('265203', '33')],
            'credit_rate_pct': '14',
            'basic_personal_amount': {'max': '16879', 'min': '15214', 'reduced_from': '186157', 'reduced_to': '265203'},
            'canada_employment_amount': '1540',
            'dividend_tax_credit': {'eligible': '6/11 of the gross-up', 'non_eligible': '9/13 of the gross-up'},
            'sources': [CRA_INDEXATION, ITA_117, ITA_121],
        },
        'provinces': {},
        'not_yet': ("Provincial and territorial 2027 figures are not stored: canada.ca publishes the 2027 rates page in January 2027. "
                    "Until then, CRA's T4127 January 2027 payroll tables (tax_rates topic payroll) show the provinces' indexed "
                    'withholding figures; check the province\'s budget for changes.'),
    },
}
PERSONAL_NOTES = [
    'Annual figures for the T1 return for the tax year. The rate for a year is the one in force for the whole calendar year '
    '(the province of residence on December 31).',
    "CRA's T4127 payroll tables (topic payroll) are for WITHHOLDING: they keep a province's January figures when the province "
    'changes a rate or credit later in the year, so they can differ from these.',
    'Not stored: credits other than the basic personal amount and Canada employment amount (age, pension, spouse, dependants, '
    'medical, donations...), the alternative minimum tax, the Quebec abatement, provincial low-income reductions other than '
    "Ontario's and BC's tax reductions.",
]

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
    'personal': {'what': 'personal tax for a year or province not in tax_rates(topic="personal"), and personal credits other than '
                         'the basic personal and Canada employment amounts (topic personal stores annual brackets and those '
                         'amounts; topic payroll is the T4127 withholding table, not annual tax)',
                 'page': CRA_PERSONAL_INDEX},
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
        elif freshness.state().get('last_error'):
            out['freshness_check'] = {'error': freshness.state()['last_error']}
        for url, why in (freshness.state().get('flags') or {}).items():
            if topic == 'payroll' or (url in freshness.PERSONAL_WATCHED) != (topic == 'personal'):
                continue  # a personal-tax page flags only topic personal, the other pages the other topics; none is payroll's source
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
        day = year_end or today_d.isoformat()
        tables = freshness.payroll_tables(province, day)
        if not tables:
            out['look_up'] = True
            out['why_look_up'].append('the T4127 payroll files are not loaded yet: read ' + freshness.T4127.format(half='jan'))
        elif tables['edition_effective'][:4] != day[:4]:
            # A new edition takes effect every January 1 (T4127-JAN, 124th edition: "Effective January 1, 2027").
            out['look_up'] = True
            out['why_look_up'].append(f"these are the {tables['edition_effective'][:4]} tables, not {day[:4]}'s (not "
                                      'loaded here): read ' + freshness.T4127.format(half='jan'))
        elif 'brackets' not in tables:
            out['look_up'] = True
            out['why_look_up'].append('the file with the tax brackets is missing: read ' + tables['source'])
        if tables:
            tables['withholding_only'] = PAYROLL_NOTE
        out['payroll'] = tables
        return out
    if topic == 'personal':
        return personal(out, province, year_end, today_d)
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
        raise ValueError('topic is corporate, cca, dividends, payroll or personal')
    if not year_end:
        raise ValueError('year_end (YYYY-MM-DD) is needed for corporate rates')
    end = _d(year_end)
    if year_start:
        start = _d(year_start)
    elif (after := end + dt.timedelta(days=1)).day == 1:  # a month's last day: February's is the 28th or the 29th
        start = after.replace(year=after.year - 1)
    else:
        start = end.replace(year=end.year - 1) + dt.timedelta(days=1)
    if end > _d(COVERS_UNTIL):
        out['look_up'] = True
        out['why_look_up'].append(f'year-end after {COVERS_UNTIL}: rates may have changed; read {CRA_CORP} and {CRA_PROV}')
    prov = (province or '').upper()
    days = (end - start).days + 1
    out['taxation_year'] = {'start': start.isoformat(), 'end': end.isoformat(), 'days': days}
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
        if juris == 'federal' and days < SHORT_YEAR_DAYS:
            limit = (Decimal(entry['business_limit']) * days / 365).quantize(Decimal(1), ROUND_HALF_UP)
            entry['business_limit_short_year'] = {
                'amount': str(limit), 'source': ITA_125,
                'note': f'Tax year of {days} days, under 51 weeks: the business limit (or the share of it allocated to '
                        f'this corporation) is multiplied by {days}/365 (ITA 125(5)(b), T2 line 410). Use this, not '
                        'business_limit. For the province, check its schedule: not stored here.'}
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


PAYROLL_NOTE = ("T4127 is CRA's payroll WITHHOLDING table: it keeps a province's January figures when the province changes a rate "
                'or credit later in the year (BC 2026: 5.06% in T4127, 5.6% for the year). For the tax on a T1 return use '
                'tax_rates(topic="personal").')


def personal(out: dict, province: str, year_end: str, today_d: dt.date) -> dict:
    """Annual personal tax figures for the tax year of year_end (default this year): federal and the province."""
    year = (_d(year_end) if year_end else today_d).year
    prov = (province or '').upper()
    out['checked'] = PERSONAL_CHECKED
    out['tax_year'] = year
    out['notes'] = PERSONAL_NOTES
    data = PERSONAL.get(str(year))
    if (today_d - _d(PERSONAL_CHECKED)).days > CHECK_AFTER_DAYS:
        out['look_up'] = True
        out['why_look_up'].append(f'this table was last checked {PERSONAL_CHECKED}: confirm with the source before relying on it')
    if not data:
        out['look_up'] = True
        out['why_look_up'].append(f'{year} personal figures are not stored (stored: {", ".join(sorted(PERSONAL))}): read {CRA_PERSONAL_INDEX}')
        out['personal'] = None
        return out
    entry = {'federal': data['federal']}
    if prov == 'FEDERAL' or not prov:
        pass
    elif prov in data['provinces']:
        entry[prov] = data['provinces'][prov]
        if prov == 'QC':
            out['look_up'] = True
            out['why_look_up'].append(f'Quebec: only the brackets are stored; read {RQ_RATES} for credits')
    else:
        out['look_up'] = True
        out['why_look_up'].append(data.get('not_yet') or f'{prov} is not stored for {year}: read {CRA_PERSONAL_INDEX}')
    if prov and prov != 'FEDERAL' and prov != 'QC' and 'cpp' in data:
        entry['cpp'] = data['cpp']
        entry['rrsp'] = data['rrsp']
    entry['how_to_read'] = ('brackets: (taxable income over, rate %), applied band by band. Non-refundable credits = credit rate x '
                            'amount. Dividend tax credits: % of the grossed-up dividend (gross-up: topic dividends).')
    out['personal'] = entry
    return out
