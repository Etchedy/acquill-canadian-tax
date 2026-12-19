// The calculator tools: Acquill's free tools (acquill.com) as MCP tools, on the hosted Worker only (the Python stdio server
// doesn't have them). The math is free-tools-bundle.js, generated from the free tools' own files by
// scripts/build_free_tools.mjs and pointed at this server's rate table (rates-data.js, from rates.py): one copy, so a tool
// here and its web page give the same answer. Each tool returns the calculator's plain-English summary as text and the
// numbers as structuredContent. Nothing is stored and nothing leaves the Worker: no network, no D1.
import { z } from 'zod';
import { AcqCalc as C } from './free-tools-bundle.js';
import { RATES } from './rates-data.js';

const PROVINCES = ['AB', 'BC', 'MB', 'NB', 'NL', 'NS', 'NT', 'NU', 'ON', 'PE', 'QC', 'SK', 'YT'];
const CALC = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const ESTIMATE = 'An estimate from published rules and rates (sources in the answer), not tax advice.';
export const MAX_CSV = 2 * 1024 * 1024; // gifi_map: characters of CSV
export const MAX_ROWS = 1000; // gifi_map: rows of the trial balance (keeps CPU low on the Workers free plan; the web page has no limit)
const TEXT_ACCOUNTS = 500; // gifi_map: above this many accounts the text leaves out the account-by-account list

class CalcInput extends Error {}
const bad = m => { throw new CalcInput(m); };

// ---------------------------------------------------------------- input pieces
const prov = z.enum(PROVINCES).default('ON').describe('Province or territory code (two letters), e.g. ON');
const isoDate = s => { if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false; const t = Date.parse(s + 'T00:00:00Z'); return !Number.isNaN(t) && new Date(t).toISOString().slice(0, 10) === s; };
const date = what => z.string().describe(`${what} (YYYY-MM-DD)`);
const optDate = what => z.string().default('').describe(`${what} (YYYY-MM-DD; optional)`);
const money = (what, max = 1e10) => z.number().min(0).max(max).describe(what);
const optMoney = (what, max = 1e10) => z.number().min(0).max(max).default(0).describe(what);
function checkDate(name, s, { optional = false, from = '1990-01-01', to = '2100-12-31' } = {}) {
  if (!s) return optional ? '' : bad(`${name} is needed (YYYY-MM-DD)`);
  if (!isoDate(s)) bad(`${name} is not a date (YYYY-MM-DD): ${s}`);
  if (s < from || s > to) bad(`${name} must be between ${from} and ${to}`);
  return s;
}
function checkYear(start, end) {
  if (start && start > end) bad('year_start is after year_end');
  if (start && (Date.parse(end) - Date.parse(start)) / 86400000 + 1 > 378) bad('A taxation year can be at most 53 weeks (year_start to year_end)');
}

// Structured results: the calculator's object without the bulky copies it keeps for its page (the rate tables, the
// input echo, nested scenario details), as plain JSON (Infinity becomes null).
const DROP = new Set(['rates', 'corp', 'personal', 'blocks', 'kindSrc', 'kindStrong', 'cum', 'pieces']);
const lean = (o, drop = DROP) => JSON.parse(JSON.stringify(o, (k, v) => (drop.has(k) ? undefined : v)));

// ---------------------------------------------------------------- the tools
const CCA_KEYS = C.cca.CLASSES.map(c => c.key);
const classList = C.cca.CLASSES.map(c => `${c.key} = class ${c.cls} ${c.rate}% (${c.short})`).join('; ');

const TOOLS = [
  {
    name: 'corporate_tax', title: 'Corporate tax for a small business (CCPC)',
    description: `Estimates federal plus provincial or territorial income tax on a Canadian-controlled private corporation's active
business income for one taxation year: the small business rate up to the business limit and the general rate above it, every
rate prorated by day when it changed during the year (the same dated table as tax_rates). The business limit is the federal
and provincial one (e.g. SK $600,000, NS $700,000), times share_of_business_limit, prorated for a year under 365 days, and cut by
the federal taxable-capital grind (over $10M) and passive-income grind (over $50,000 of adjusted aggregate investment income);
Ontario and New Brunswick don't apply the passive-income grind to their own limit. income = taxable active business income
(after deductions). Leaves out: investment income and refundable taxes, manufacturing and processing and other provincial
credits or reductions, Quebec's 5,500-hour rule (flagged), Ontario's own capital phase-out (flagged), non-CCPCs, losses.
${ESTIMATE}`,
    input: {
      province: prov, year_end: date('Last day of the taxation year'), year_start: optDate('First day of the taxation year (default: 12 months before year_end)'),
      income: money('Active business income for the year, before income tax'),
      share_of_business_limit: z.number().min(0).max(100).default(100).describe('% of the business limit this corporation uses (associated corporations share it)'),
      taxable_capital: optMoney('Taxable capital employed in Canada of the associated group, prior year'),
      passive_income: optMoney('Adjusted aggregate investment income of the associated group, prior year'),
    },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end), yearStart = checkDate('year_start', a.year_start, { optional: true });
      checkYear(yearStart, yearEnd);
      const o = C.corporateTax({ province: a.province, yearStart, yearEnd, income: a.income, share: a.share_of_business_limit, taxableCapital: a.taxable_capital, aaii: a.passive_income });
      return { text: C.corporateTaxText(o), data: { ...lean(o), sources: [RATES.CRA_CORP, RATES.CRA_PROV], rates_checked: o.rates.checked } };
    },
  },
  {
    name: 'salary_vs_dividend', title: 'Salary vs dividend for an owner-manager',
    description: `Compares how the owner-manager of a CCPC can pay themselves from one year's business income: all salary, all
dividends and the best mix, with corporate tax (prorated rates, small business limit), CPP and CPP2 on both sides (no EI: an
owner with over 40% of the votes doesn't pay it) and 2026 federal plus provincial personal tax for a single person with no
dependants living in the same province (brackets, basic personal and Canada employment amounts, dividend gross-ups and tax
credits, Ontario surtax, health premium and tax reduction, BC tax reduction: tax_rates topic personal). goal "all" finds the
salary/dividend split that puts the most cash in the owner's pocket when everything is paid out; goal "need" finds the split
that gives need_in_pocket while leaving the most in the company. Salaries are tried in $1,000 steps (coarser for very large
incomes), then $100 steps around the best. Eligible dividends only if eligible_dividends is true (up to 72% of the income taxed
at the general rate). Personal tax uses 2026 figures whatever the year-end. Not covered: Quebec. Leaves out: the value of CPP
benefits and RRSP room (RRSP room is shown), OAS clawback, alternative minimum tax, other credits and deductions, employer
health taxes (e.g. Ontario EHT), investment income in the company. ${ESTIMATE}`,
    input: {
      province: prov, income: money('Business income before any pay to the owner (and before corporate tax)', 1e8),
      year_end: z.string().default('2026-12-31').describe('Company year-end (YYYY-MM-DD), 2026-01-01 to 2027-12-31; default 2026-12-31'),
      goal: z.enum(['all', 'need']).default('all').describe('"all": take everything out; "need": get need_in_pocket, keep the rest in the company'),
      need_in_pocket: optMoney('Cash the owner wants after personal tax (goal "need")', 1e8),
      eligible_dividends: z.boolean().default(false).describe('Pay eligible dividends from income taxed at the general rate'),
      other_income: optMoney('The owner\'s other taxable income for 2026 (taxed as ordinary income)', 1e8),
      share_of_business_limit: z.number().min(0).max(100).default(100).describe('% of the business limit this corporation uses'),
    },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end, { from: '2026-01-01', to: '2027-12-31' });
      if (a.goal === 'need' && !(a.need_in_pocket > 0)) bad('goal "need" needs need_in_pocket (the cash wanted after tax)');
      const o = C.salaryVsDividend({ province: a.province, income: a.income, yearEnd, goal: a.goal, need: a.need_in_pocket, eligible: a.eligible_dividends, otherIncome: a.other_income, share: a.share_of_business_limit });
      if (!o.supported) bad(o.message);
      return { text: C.salaryVsDividendText(o), data: { ...lean(o), personal_tax_source: 'tax_rates(topic="personal", year 2026)', personal_checked: o.checked } };
    },
  },
  {
    name: 'cca_schedule', title: 'CCA schedule for one asset',
    description: `Capital cost allowance for one asset: this year's CCA under the first-year rule that applies and a schedule of
the next years (up to 10), with recapture or terminal loss if it is sold. First-year rules: the half-year rule; the Accelerated
Investment Incentive (bought before 2025); the reaccelerated investment incentive (bought after 2024, available for use before
2034: no half-year rule and a higher first-year factor for some classes, Reg. 1100(2) as amended by S.C. 2026, c. 3); class
12 in full. Vehicles ("car" or "zev"): class 10, 10.1 or 54 from the price before tax and the cost cap for the purchase date
($39,000 class 10.1 for 2026, $61,000 class 54); class 10.1 has no recapture or terminal loss. A short year prorates CCA by
days. Classes (asset_class): car, zev, mp (M&P machinery: 53 or 43 by date), ${classList}. Leaves out: immediate expensing
(only for property available for use before 2024, or 2025 for individuals), personal-use portions, rules for rental and
leasing property, and choices to claim less than the maximum (the schedule claims the maximum). ${ESTIMATE}`,
    input: {
      asset_class: z.enum(['car', 'zev', 'mp', ...CCA_KEYS]).default('8').describe('What the asset is: car, zev, mp or a class key (see the description)'),
      cost: optMoney('Cost of the asset (not vehicles), including sales tax you cannot claim back'),
      price: optMoney('Vehicles: price before sales tax'), tax_rate_pct: z.number().min(0).max(20).default(0).describe('Vehicles: % of sales tax you cannot claim back'),
      year_end: date('Last day of the taxation year the asset became available for use'), year_start: optDate('First day of that taxation year (default: 12 months)'),
      available_for_use: optDate('Day it became available for use (default year_end)'), acquired: optDate('Day it was acquired (default: available_for_use)'),
      eligible_for_incentive: z.boolean().default(true).describe('false if bought from a non-arm\'s length person who owned it, or received on a tax-deferred rollover'),
      opening_ucc: optMoney('UCC of other property already in the class at the start of the year'),
      other_proceeds: optMoney('Proceeds from other property of the class sold this year (up to its cost)'),
      sell_in_year: z.number().int().min(0).max(10).default(0).describe('Schedule year (1 = this year) in which the asset is sold; 0 = not sold'),
      sell_price: optMoney('Sale price, if sold'), years: z.number().int().min(1).max(10).default(6).describe('Years to show'),
    },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end), yearStart = checkDate('year_start', a.year_start, { optional: true });
      checkYear(yearStart, yearEnd);
      const afu = checkDate('available_for_use', a.available_for_use, { optional: true }), acquired = checkDate('acquired', a.acquired, { optional: true });
      const vehicle = ['car', 'zev'].includes(a.asset_class);
      if (vehicle && !(a.price > 0)) bad('For a vehicle give price (before sales tax), and tax_rate_pct for tax you cannot claim back');
      if (!vehicle && !(a.cost > 0)) bad('cost is needed (the asset\'s cost, including sales tax you cannot claim back)');
      const o = C.cca.asset({ key: a.asset_class, cost: a.cost, price: a.price, taxRate: a.tax_rate_pct, afu: afu || undefined, acquired: acquired || undefined, yearStart, yearEnd,
        eligible: a.eligible_for_incentive, opening: a.opening_ucc, proceeds: a.other_proceeds, sellYear: a.sell_in_year, sellPrice: a.sell_price, years: a.years });
      return { text: C.cca.assetText(o), data: { ...lean(o), sources: C.cca.SOURCES } };
    },
  },
  {
    name: 'schedule_8', title: 'Schedule 8 CCA for every class',
    description: `Works out the T2 Schedule 8 (capital cost allowance) for every class from the year's opening UCC, additions,
disposals and adjustments, column by column as the T4012 lays it out (columns 1 to 22): half-year rule, Accelerated Investment
Incentive property (aiip, bought before 2025) and reaccelerated investment incentive property (riip, bought after 2024) with
their first-year factors, short-year proration, recapture and terminal loss when a class is emptied, class 10.1 one line per
vehicle. Rows with the same class are combined. Classes (asset_class): ${classList}. Leaves out: assistance and repayments
after disposition (columns 7 and 8 are 0), claiming less than the maximum, separate-class elections other than the building
keys, rental and leasing property restrictions. ${ESTIMATE}`,
    input: {
      year_end: date('Last day of the taxation year'), year_start: optDate('First day (default: 12 months before year_end)'),
      rows: z.array(z.object({
        asset_class: z.enum(CCA_KEYS).describe('Class key (see the description)'),
        opening_ucc: optMoney('UCC at the start of the year'), additions: optMoney('Cost of acquisitions in the year'),
        aiip: optMoney('Part of additions that is AIIP (bought before 2025)'), riip: optMoney('Part of additions that is RIIP (bought after 2024)'),
        proceeds: optMoney('Proceeds of disposition (up to cost)'), adjustments: z.number().min(-1e10).max(1e10).default(0).describe('Adjustments and transfers (+/-)'),
        class_empty_at_year_end: z.boolean().default(false).describe('No property left in the class at year-end (for terminal loss)'),
        available_for_use_year: z.number().int().min(2018).max(2040).optional().describe('Calendar year the incentive additions became available for use (default: year of year_end)'),
        description: z.string().max(200).default(''),
      })).min(1).max(200).describe('One row per class (or per vehicle for class 10.1)'),
    },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end), yearStart = checkDate('year_start', a.year_start, { optional: true });
      checkYear(yearStart, yearEnd);
      const o = C.cca.schedule8({ yearStart, yearEnd, rows: a.rows.map(r => ({ key: r.asset_class, opening: r.opening_ucc, additions: r.additions, aiip: r.aiip, riip: r.riip,
        proceeds: r.proceeds, adjustments: r.adjustments, empty: r.class_empty_at_year_end, afuYear: r.available_for_use_year, desc: r.description })) });
      return { text: C.cca.schedule8Text(o), data: { ...lean(o), sources: C.cca.SOURCES } };
    },
  },
  {
    name: 'auto_benefit', title: 'Automobile standby charge and operating benefit',
    description: `The taxable benefit for an employee or shareholder who has a company car (ITA 6(1)(e), 6(1)(k), 6(2)): the standby
charge (2% a month of the cost for an owned car, 1.5% for automobile salespeople; 2/3 of the lease cost less insurance for a
leased car), reduced when business driving is over 50% and personal driving is under 1,667 km per 30 days; less amounts
repaid for its use; and the operating expense benefit at the prescribed rate (34 cents a personal km in 2025 and 2026, 31
cents for salespeople) or, by written election when business use is over 50%, half the standby charge; less operating
costs repaid within 45 days after the year and the personal share of costs the employee paid. Leaves out: GST/HST on the
benefit, the employer's T4 coding, cars shared by several employees, and years other than 2025 and 2026. ${ESTIMATE}`,
    input: {
      year: z.union([z.literal(2025), z.literal(2026)]).default(2026), owned: z.boolean().default(true).describe('true = the employer owns the car; false = leases it'),
      cost: optMoney('Owned: cost including GST/HST and PST, options, before trade-in'), lease: optMoney('Leased: lease payments for the days available, incl. taxes'),
      lease_insurance: optMoney('Leased: part of the lease payments that is insurance'), days: z.number().int().min(0).max(366).default(365).describe('Days the car was available to the employee'),
      personal_km: optMoney('Personal kilometres', 1e6), total_km: optMoney('Total kilometres (personal + business)', 1e6),
      required_for_work: z.boolean().default(true).describe('The employer requires the employee to use the car for work'),
      salesperson: z.boolean().default(false).describe('Employed principally selling or leasing automobiles'),
      standby_reimbursement: optMoney('Amounts the employee paid for the use of the car (not operating costs)'),
      employer_pays_operating: z.boolean().default(true).describe('The employer pays operating costs (gas, insurance, repairs)'),
      half_standby_election: z.enum(['no', 'yes', 'auto']).default('no').describe('Operating benefit as 1/2 of the standby charge: "yes" (employee notified the employer in writing), "auto" (use it when lower and allowed), "no"'),
      operating_repaid: optMoney('Operating costs repaid in the year or within 45 days after'),
      operating_repaid_all: z.boolean().default(false).describe('The employee repaid all personal operating costs within 45 days after the year'),
      employee_paid_operating: optMoney('Operating costs the employee paid to others (e.g. gas)'),
    },
    run: a => {
      if (a.owned && !(a.cost > 0)) bad('An owned car needs cost (including GST/HST and PST)');
      if (!a.owned && !(a.lease > 0)) bad('A leased car needs lease (the lease payments for the days available)');
      if (a.personal_km > a.total_km && a.total_km > 0) bad('personal_km is more than total_km');
      const o = C.autoBenefit({ year: a.year, owned: a.owned, cost: a.cost, lease: a.lease, leaseInsurance: a.lease_insurance, days: a.days, personalKm: a.personal_km,
        totalKm: a.total_km, required: a.required_for_work, salesperson: a.salesperson, standbyReimb: a.standby_reimbursement, employerPaysOperating: a.employer_pays_operating,
        halfOption: a.half_standby_election === 'yes' ? true : a.half_standby_election === 'auto' ? 'auto' : false, opReimb: a.operating_repaid,
        opRepaidAll: a.operating_repaid_all, employeePaidOp: a.employee_paid_operating });
      return { text: C.autoBenefitText(o), data: { ...lean(o), sources: C.AUTO.SOURCES } };
    },
  },
  {
    name: 'gifi_map', title: 'Trial balance to GIFI',
    description: `Maps a trial balance (CSV text exported from QuickBooks Online or Desktop, Xero, Sage 50, Wave, CaseWare or a
spreadsheet with account, debit and credit or balance columns) to GIFI codes for the T2: a suggested code for each account with
its confidence and reason (rules on the account name, the export's own account types and headings, and number ranges; no AI),
the Schedule 100 balance sheet and Schedule 125 income statement, balance checks, and the GIFI import file (.gfi) that TaxCycle,
ProFile, Taxprep, DT Max and others import. GST/HST accounts and shareholder accounts are netted by default. Codes and names
are from CRA guide RC4088. overrides sets a code by account number or name ("-" leaves an account out). Leaves out: Excel files
(send CSV text), Schedule 141 notes, farming detail beyond the codes. Check each suggestion before filing. Limits: ${MAX_CSV / 1048576} MB of
CSV, ${MAX_ROWS.toLocaleString('en-CA')} rows. For a bigger trial balance, send it in two calls (balance sheet accounts, then income statement accounts), or use the free web page
https://acquill.com/free-tools/gifi-mapper, which runs in the person's browser with no row limit.`,
    input: {
      csv: z.string().min(1).max(MAX_CSV).describe('The trial balance as CSV (or tab-separated) text, with its header row'),
      overrides: z.record(z.string().max(200), z.string().regex(/^(\d{4}|-)$/)).default({}).describe('GIFI code by account number or account name, e.g. {"1060": "1002"}; "-" to leave out'),
      opening_retained_earnings: z.number().min(-1e12).max(1e12).optional().describe('Retained earnings at the start of the year, from last year\'s return'),
      net_income: z.number().min(-1e12).max(1e12).optional().describe('Net income per the income statement, for the tie-out'),
      company: z.string().max(120).default('').describe('Company name for the .gfi header'), year_end: optDate('Year-end for the .gfi header'),
      net_sales_tax: z.boolean().default(true).describe('Net GST/HST/PST accounts to one receivable or payable'),
      net_shareholder: z.boolean().default(true).describe('Net shareholder accounts to one receivable or payable'),
      include_files: z.boolean().default(true).describe('Return the .gfi import file and the mapping CSV in the result'),
    },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end, { optional: true });
      if (Object.keys(a.overrides).length > 5000) bad('overrides: at most 5,000 accounts');
      let rows = 1; for (let i = 0; i < a.csv.length; i++) if (a.csv.charCodeAt(i) === 10 && ++rows > MAX_ROWS) bad(`The trial balance has more than ${MAX_ROWS.toLocaleString('en-CA')} rows. Send it in two calls (balance sheet accounts, then income statement accounts), or use the free web page https://acquill.com/free-tools/gifi-mapper, which has no row limit.`);
      const o = C.gifiMap({ csv: a.csv, overrides: a.overrides, openingRE: a.opening_retained_earnings, netIncome: a.net_income, company: a.company, yearEnd,
        netSalesTax: a.net_sales_tax, netShareholder: a.net_shareholder });
      if (!o.accounts.length) bad('No accounts found: the CSV needs account names and debit and credit (or balance) columns.');
      const data = {
        format: o.parsed.format, format_name: C.GIFI_FORMATS[o.parsed.format] || o.parsed.format, parse_notes: o.parsed.notes,
        accounts: o.accounts.map(x => ({ number: x.number, name: x.name, balance: x.balance, code: x.code === '-' ? null : x.code, left_out: x.code === '-',
          confidence: x.changed ? 'set by you' : x.suggestion?.conf, why: x.changed ? '' : x.suggestion?.why, warn: x.suggestion?.warn })),
        lines: o.result.lines, totals: o.result.totals, checks: o.result.checks, errors: o.result.errors, warnings: o.result.warnings, notes: o.result.notes,
        source: C.GIFI_SOURCE,
      };
      if (a.include_files) data.files = { gfi: o.files.gfi, mapping_csv: o.files.mappingCsv };
      const text = o.accounts.length <= TEXT_ACCOUNTS ? o.text : C.gifiMapText(o.result, [], o.parsed).replace(/: 0 accounts\./, `: ${o.accounts.length} accounts.`)
        + `\nThe account-by-account codes (${o.accounts.length} accounts) are in the structured result (accounts, and files.mapping_csv).`;
      return { text, data: lean(data, new Set()) };
    },
  },
  {
    name: 'corporate_rate_prorated', title: 'Prorated corporate tax rate',
    description: `The blended (day-weighted) federal and provincial or territorial small business and general corporate rates for a
taxation year that spans a rate change, with each period between changes, the business limits and the source of each rate
(the same dated table as tax_rates topic corporate, laid out by period). Quebec's 2.2% small business rate applies to years
that begin after April 29, 2026 (not prorated). Leaves out: special rates (M&P, investment income, credits). ${ESTIMATE}`,
    input: { province: prov, year_end: date('Last day of the taxation year'), year_start: optDate('First day (default: 12 months before year_end)') },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end), yearStart = checkDate('year_start', a.year_start, { optional: true });
      checkYear(yearStart, yearEnd);
      const o = C.proratedRate({ province: a.province, yearStart, yearEnd });
      return { text: C.proratedRateText(o), data: { ...lean(o), rates_checked: o.rates.checked } };
    },
  },
  {
    name: 'corporate_instalments', title: 'Corporate tax instalments',
    description: `Corporate income tax instalments for a taxation year (ITA 157, Reg. 5301): monthly, or quarterly for a small CCPC
that meets every condition (taxable income and taxable capital limits with associated corporations, small business deduction,
perfect compliance history); none in the first year after incorporation or when this year's or last year's tax is $3,000 or
less; amounts under the three methods (current-year estimate, prior year, second-prior and prior year) with a short prior year
grossed up to 365 days; the lowest method; and due dates moved to the next business day after a weekend or CRA holiday. Leaves
out: instalment interest and penalty, the rules for a corporation that stops qualifying mid-year beyond a note, amalgamations
and windings-up, Quebec and Alberta provincial instalments. ${ESTIMATE}`,
    input: {
      year_start: date('First day of the taxation year'), year_end: optDate('Last day (default: 12 months after year_start)'), province: prov,
      estimate: optMoney('Estimated tax for this year (federal + provincial)'), prior: optMoney('Tax for the prior year'), second_prior: optMoney('Tax for the second-prior year'),
      prior_days: z.number().int().min(1).max(378).default(365).describe('Days in the prior year'), second_prior_days: z.number().int().min(1).max(378).default(365).describe('Days in the second-prior year'),
      ccpc: z.boolean().default(true), small_income: z.boolean().default(true).describe('Taxable income with associated corporations $500,000 or less, this year or last'),
      small_capital: z.boolean().default(true).describe('Taxable capital with associated corporations $10 million or less, this year or last'),
      small_business_deduction: z.boolean().default(true).describe('Small business deduction claimed this year or last'),
      compliant: z.boolean().default(true).describe('Every remittance and return on time for the last 12 months'),
      first_year: z.boolean().default(false).describe('First taxation year after incorporation'),
    },
    run: a => {
      const yearStart = checkDate('year_start', a.year_start), yearEnd = checkDate('year_end', a.year_end, { optional: true });
      if (yearEnd) checkYear(yearStart, yearEnd);
      const o = C.instalments({ yearStart, yearEnd: yearEnd || undefined, province: a.province, estimate: a.estimate, prior: a.prior, second: a.second_prior,
        priorDays: a.prior_days, secondDays: a.second_prior_days, ccpc: a.ccpc, smallIncome: a.small_income, smallCapital: a.small_capital,
        sbd: a.small_business_deduction, compliant: a.compliant, firstYear: a.first_year });
      return { text: C.instalmentsText(o), data: lean(o) };
    },
  },
  {
    name: 't2_deadlines', title: 'T2 filing and payment deadlines',
    description: `Deadlines for a corporation's taxation year: the T2 filing due date (6 months after year-end, CRA's month-end
rule), the balance-due day (2 months, or 3 for a CCPC with the small business deduction and taxable income within its business
limit), monthly or quarterly instalment dates, and optionally T4 and T5 slips and GST/HST annual filer return and instalments,
each moved to the next business day when it falls on a weekend or a CRA public holiday (holidays worked out for any year,
Quebec's list for QC). Leaves out: provincial returns filed separately (Alberta AT1, Quebec CO-17 deadlines may differ), payroll
remittance dates, elections and other forms. ${ESTIMATE}`,
    input: {
      year_end: date('Last day of the taxation year'), year_start: optDate('First day (default: 12 months before year_end)'), province: prov,
      three_month_balance_due: z.boolean().default(false).describe('CCPC with the small business deduction and taxable income within its business limit'),
      quarterly_instalments: z.boolean().default(false), instalments: z.boolean().default(true).describe('List instalment dates'),
      t4: z.boolean().default(false), t5: z.boolean().default(false), gst_annual: z.boolean().default(false).describe('Annual GST/HST filer'),
      gst_instalments: z.boolean().default(false).describe('Annual GST/HST filer paying quarterly instalments'),
    },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end), yearStart = checkDate('year_start', a.year_start, { optional: true });
      checkYear(yearStart, yearEnd);
      const o = C.t2Deadlines({ yearEnd, yearStart, province: a.province, threeMonth: a.three_month_balance_due, quarterly: a.quarterly_instalments, instalments: a.instalments,
        t4: a.t4, t5: a.t5, gst: a.gst_annual, gstInstalments: a.gst_instalments });
      return { text: C.t2DeadlinesText(o), data: { ...lean(o), holidays_source: 'https://www.canada.ca/en/revenue-agency/services/tax/public-holidays.html' } };
    },
  },
  {
    name: 'cra_penalty_interest', title: 'CRA late-filing penalty and interest',
    description: `The late-filing penalty and arrears interest on a late T2 or T1: penalty 5% of the tax unpaid at the filing due
date plus 1% per complete month late up to 12 (repeat failure under ITA 162(2): 10% plus 2% per month up to 20); arrears interest
from the balance-due day, compounded daily at the CRA's prescribed rate for overdue taxes for each quarter (stored quarters:
2024 Q1 to 2027 Q1; outside them the nearest quarter is used and flagged); interest on the penalty; due dates moved to the
next business day. Leaves out: instalment interest and penalty, failure-to-report and other penalties, relief or cancellation,
payments on account other than one part paid by the filing date. ${ESTIMATE}`,
    input: {
      kind: z.enum(['T2', 'T1']).default('T2'), year_end: date('T2: last day of the tax year; T1: any day in the tax year (Dec 31 is used)'), province: prov,
      three_month_balance_due: z.boolean().default(false).describe('T2: CCPC with a 3-month balance-due day'),
      self_employed: z.boolean().default(false).describe('T1: June 15 filing deadline'),
      owing: money('Tax unpaid on the balance-due day'), paid_by_filing_date: optMoney('Part of it paid after the balance-due day but by the filing due date'),
      filed: optDate('Date the return was (or will be) filed'), paid: optDate('Date the balance was (or will be) paid'),
      repeat_failure: z.boolean().default(false).describe('Repeat failure (ITA 162(2)): a late return with a demand, within 3 years of another late-filing penalty'),
    },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end, { from: '2015-01-01' });
      const filed = checkDate('filed', a.filed, { optional: true }), paid = checkDate('paid', a.paid, { optional: true });
      if ((filed && filed < yearEnd) || (paid && paid < yearEnd)) bad('filed and paid must be after the year-end');
      const o = C.penaltyInterest({ kind: a.kind, yearEnd, province: a.province, threeMonth: a.three_month_balance_due, selfEmployed: a.self_employed, owing: a.owing,
        paidByFiling: a.paid_by_filing_date, filed, paid, repeat: a.repeat_failure });
      return { text: C.penaltyInterestText(o), data: { ...lean(o), rates_source: 'https://www.canada.ca/en/revenue-agency/services/tax/prescribed-interest-rates.html' } };
    },
  },
  {
    name: 'shareholder_loan_check', title: 'Shareholder loan s.15(2) check',
    description: `Checks loans from a corporation to an individual shareholder (ITA 15(2)): for each loan, the repayment deadline
(the end of the corporation's tax year after the one in which the loan was made, 15(2.6)), whether it stays out of income,
is at risk or is included in the shareholder's income for the year of the loan, repayments applied oldest loan first, the
20(1)(j) deduction when an included loan is repaid later, and the 80.4(2) deemed interest benefit at the prescribed rate
(less interest paid at the loan's own rate) while a loan stays out of income. series_of_loans = true when the repayment was
part of a series of loans and repayments (no exception). Leaves out: the 15(2.3) and 15(2.4) exceptions (ordinary lending
business, employee loans for a home, car or shares), corporate shareholders, back-to-back loans, and deciding whether there
is a series. ${ESTIMATE}`,
    input: {
      year_end: date('Any year-end of the corporation (its year-end month and day are used)'),
      events: z.array(z.object({ date: date('Date'), type: z.enum(['loan', 'repay']), amount: money('Amount') })).min(1).max(200).describe('Loans and repayments'),
      series_of_loans: z.boolean().default(false), interest_rate_pct: z.number().min(0).max(50).default(0).describe('Interest rate charged on the loan (%), paid within 30 days after each year'),
      as_of: optDate('Today, or the day to check at (default today)'),
    },
    run: a => {
      const yearEnd = checkDate('year_end', a.year_end), asOf = checkDate('as_of', a.as_of, { optional: true });
      a.events.forEach((e, i) => checkDate(`events[${i}].date`, e.date, { from: '2000-01-01' }));
      if (!a.events.some(e => e.type === 'loan')) bad('Add at least one loan');
      const o = C.shareholderLoan({ yearEnd, events: a.events, series: a.series_of_loans, rate: a.interest_rate_pct, asOf: asOf || undefined });
      return { text: C.shareholderLoanText(o), data: { ...lean(o), rates_source: 'https://www.canada.ca/en/revenue-agency/services/tax/prescribed-interest-rates.html' } };
    },
  },
  {
    name: 'engagement_letter', title: 'Engagement letter template',
    description: `Drafts a plain-language engagement letter from an accounting firm to a client for any of: bookkeeping, a
compilation engagement (CSRS 4200: purpose and users, basis of accounting, the practitioner's and management's
responsibilities, no assurance), a T2 return, T1 returns and advisory work, with fees, confidentiality, an optional clause on
the firm's use of AI tools (human review, client data, opting out), limits on responsibility, ending the engagement and the
governing province. Returns the letter as text. A template, not legal advice: a CPA must review and adapt it to the firm, the
client and its professional body's rules before use. Missing details are left as [placeholders].`,
    input: {
      firm: z.string().max(200).default(''), firm_address: z.string().max(500).default(''), signer: z.string().max(200).default('').describe('Who signs for the firm, e.g. "Jane Doe, CPA"'),
      client: z.string().max(200).default(''), contact: z.string().max(200).default(''), contact_title: z.string().max(200).default(''), client_address: z.string().max(500).default(''),
      date: optDate('Date of the letter'), year_end: optDate('Year-end the work covers'), province: z.enum(PROVINCES).optional().describe('Governing province'),
      services: z.array(z.enum(['bookkeeping', 'compilation', 't2', 't1', 'advisory'])).min(1).max(5).describe('The services the letter covers'),
      bookkeeping_frequency: z.enum(['monthly', 'quarterly', 'annually']).default('monthly'),
      people: z.string().max(500).default('').describe('T1: the people whose returns are prepared'), statements: z.string().max(500).default('').describe('Compilation: what is compiled'),
      basis: z.enum(['cashAccruals', 'cash', 'historical', 'aspe', 'contract']).default('cashAccruals').describe('Compilation: basis of accounting'),
      intended_use: z.string().max(500).default('').describe('Compilation: what the financial information is for'), third_party: z.string().max(200).default('').describe('Compilation: a lender or other user named in the letter'),
      fee: optMoney('Fee (fixed), hourly rate or monthly fee', 1e7), fee_basis: z.enum(['fixed', 'hourly', 'monthly']).default('fixed'),
      payment_terms_days: z.number().int().min(0).max(365).default(30), ai_clause: z.boolean().default(true).describe('Include the use-of-AI-tools clause'),
      ai_tools: z.string().max(300).default(''), ai_tasks: z.string().max(500).default(''), ai_where: z.string().max(500).default(''),
      ai_no_training: z.boolean().default(true).describe('Say the firm uses services that do not train on client data'),
      liability_cap: optMoney('Liability cap in dollars (0 = the fees paid)', 1e9),
    },
    run: a => {
      const date = checkDate('date', a.date, { optional: true }), yearEnd = checkDate('year_end', a.year_end, { optional: true });
      const o = C.engagementLetter({ firm: a.firm, firmAddress: a.firm_address, signer: a.signer, client: a.client, contact: a.contact, contactTitle: a.contact_title,
        clientAddress: a.client_address, date, yearEnd, province: a.province, services: Object.fromEntries(a.services.map(s => [s, true])), bookkeepingFreq: a.bookkeeping_frequency,
        people: a.people, statements: a.statements, basis: a.basis, use: a.intended_use, thirdParty: a.third_party, fee: a.fee, feeBasis: a.fee_basis, terms: a.payment_terms_days,
        ai: a.ai_clause, aiTools: a.ai_tools, aiTasks: a.ai_tasks, aiWhere: a.ai_where, aiTraining: a.ai_no_training, liabilityCap: a.liability_cap });
      const text = C.engagementLetterText(o);
      return { text, data: { title: o.title, services: o.services, letter: text } };
    },
  },
];
export const CALCULATOR_NAMES = TOOLS.map(t => t.name);

const ok = ({ text, data }) => ({ content: [{ type: 'text', text }], structuredContent: data });
const fail = text => ({ content: [{ type: 'text', text }], isError: true });

export function registerCalculators(server) {
  for (const t of TOOLS) {
    server.registerTool(t.name, { title: t.title, description: t.description, inputSchema: t.input, annotations: { title: t.title, ...CALC },
      _meta: { securitySchemes: [{ type: 'noauth' }] } }, async args => {
      try { return ok(t.run(args)); } catch (e) {
        if (e instanceof CalcInput) return fail(e.message);
        console.error(t.name, e?.stack || e);
        return fail(`${t.name} could not calculate this: ${e?.message || e}. Check the inputs (dates as YYYY-MM-DD, amounts as numbers).`);
      }
    });
  }
}
// For tests: run a tool's handler without the MCP server (validates nothing beyond what run() checks).
export const runCalculator = (name, args) => TOOLS.find(t => t.name === name).run(args);
export const calculatorTools = TOOLS;
