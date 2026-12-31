// tax_rates on the Worker: the cases tests/test_rates.py has for the Python server (acquill-cowork #154, #198).   node --test test/rates.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { taxRates } from '../src/rates.js';
import { RATES } from '../src/rates-data.js';
import { AcqCalc } from '../src/free-tools-bundle.js';

const TODAY = '2026-12-17', corporate = (start, end) => taxRates('corporate', 'ON', start, end, TODAY);

test('a year-end on the last day of February starts on March 1', () => {
  for (const [end, start, days] of [['2028-02-29', '2027-03-01', 366], ['2025-02-28', '2024-03-01', 365], ['2024-02-28', '2023-03-01', 365],
    ['2025-12-31', '2025-01-01', 365], ['2026-09-15', '2025-09-16', 365]]) assert.deepEqual(corporate('', end).taxation_year, { start, end, days });
});

test('a tax year under 51 weeks prorates the federal business limit (ITA 125(5)(b))', () => {
  assert.equal(corporate('2026-10-01', '2026-12-31').federal.business_limit_short_year.amount, '126027'); // 500,000 x 92 / 365
  assert.equal(corporate('2026-01-10', '2026-12-31').federal.business_limit_short_year.amount, '487671'); // 356 days
  const whole = corporate('2026-01-09', '2026-12-31'); // 357 days = 51 weeks
  assert.ok(!('business_limit_short_year' in whole.federal));
  assert.ok(!('business_limit_short_year' in corporate('2026-10-01', '2026-12-31').ON));
});

const edition = (tables = { rtsncmtrshldcnstnt: [['h'], ['h'], ['Federal', '1'], ['ON', '2']] }) =>
  ({ edition_effective: '2027-01-01', source: 'cra', tables });
const payroll = (on, watch) => taxRates('payroll', 'ON', '', on, TODAY, watch);

test('payroll for a year without its own tables says look it up', () => {
  const t4127 = { '2027-01-01': edition() };
  assert.equal(payroll('2027-06-30', { t4127 }).look_up, false);
  const r = payroll('2028-06-30', { t4127 });
  assert.equal(r.look_up, true);
  assert.match(r.why_look_up[0], /2027 tables, not 2028's/);
  assert.equal(payroll('2027-06-30', { t4127: { '2027-01-01': edition({}) } }).look_up, true);
});

test('a changed page flags only the topics that use it, and never payroll', () => {
  const page = url => ({ t4127: { '2027-01-01': edition() }, pages_checked: 'x', pages: { pages: [{ url, changed: true, modified: '2026-12-23', baseline: '2026-08-31' }] } });
  assert.equal(payroll('2027-06-30', page(RATES.CRA_CCA)).look_up, false);
  assert.equal(taxRates('cca', 'ON', '', '', TODAY, page(RATES.CRA_CCA)).look_up, true);
  assert.equal(taxRates('cca', 'ON', '', '', TODAY, page(RATES.PERSONAL_PAGES[0])).look_up, false);
});

test('the corporate tax calculator follows the same 51 weeks and the same year start (acquill-cowork #200)', () => {
  const year = (yearStart, yearEnd) => { const o = AcqCalc.corporateTax({ province: 'ON', yearStart, yearEnd, income: 600000 }); return [o.input.yearStart, o.days, Math.round(o.federal.limit)]; };
  assert.deepEqual(year('2026-01-01', '2026-12-30'), ['2026-01-01', 364, 500000]);
  assert.deepEqual(year('2026-01-01', '2026-12-22'), ['2026-01-01', 356, 487671]);
  assert.deepEqual(year('2026-10-01', '2026-12-31'), ['2026-10-01', 92, 126027]);
  assert.deepEqual(year('', '2029-02-28'), ['2028-03-01', 365, 500000]);
});
