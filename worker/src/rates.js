// tax_rates for the hosted copy: the same stored, dated table and the same answers as rates.py (topic corporate,
// cca, dividends). The hosted copy does not download CRA's T4127 payroll files: topic payroll names the page to read.
// The table's age is the freshness guard here: past CHECK_AFTER_DAYS every answer says look_up.
import { RATES } from './rates-data.js';
import { InputError } from './research.js';

const DAY = 86400000;
const d = s => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s) || Number.isNaN(Date.parse(s + 'T00:00:00Z'))) throw new InputError(`Not a date (YYYY-MM-DD): ${s}`);
  return Date.parse(s + 'T00:00:00Z');
};
const iso = t => new Date(t).toISOString().slice(0, 10);
const days = (a, b) => Math.round((b - a) / DAY) + 1;

function prorate(periods, start, end) {
  const parts = [];
  for (const [rate, from, to, source] of periods) {
    const a = Math.max(start, d(from)), b = Math.min(end, to ? d(to) : end);
    if (a > b) continue;
    parts.push({ rate_pct: rate, from: iso(a), to: iso(b), days: days(a, b), source });
  }
  const covered = parts.reduce((n, p) => n + p.days, 0);
  let rate = null;
  if (covered) {
    // sum(rate * days) / covered to 3 decimals, rounded half up as rates.py does (Decimal ROUND_HALF_UP). Rates are
    // exact in hundredths, so integers: hundredths * days * 10 = thousandths * covered.
    const num = parts.reduce((n, p) => n + BigInt(Math.round(Number(p.rate_pct) * 100)) * BigInt(p.days), 0n) * 10n;
    const den = BigInt(covered);
    const q = (num * 2n + den) / (2n * den); // half up
    const s = q.toString().padStart(4, '0');
    rate = `${s.slice(0, -3)}.${s.slice(-3)}`;
  }
  return [parts, rate, covered === days(start, end)];
}

export function taxRates(topic = 'corporate', province = 'ON', yearStart = '', yearEnd = '', today = new Date().toISOString().slice(0, 10)) {
  const out = { checked: RATES.CHECKED, look_up: false, why_look_up: [], always_look_up: RATES.LOOK_UP };
  if (topic === 'payroll') {
    out.look_up = true;
    out.why_look_up.push('the hosted service does not keep the T4127 payroll files: read ' + RATES.T4127);
    out.payroll = null;
    return out;
  }
  if ((d(today) - d(RATES.CHECKED)) / DAY > RATES.CHECK_AFTER_DAYS) {
    out.look_up = true;
    out.why_look_up.push(`this table was last checked ${RATES.CHECKED}: confirm with the source before relying on it`);
  }
  if (topic === 'cca') {
    out.classes = Object.fromEntries(Object.entries(RATES.CCA_CLASSES).map(([k, [r, w]]) => [k, { rate_pct: r, what: w }]));
    out.notes = ['Declining balance; the half-year rule applies to net additions unless an incentive replaces ' +
                 'it (look up). Class per asset, not per account.'];
    out.source = RATES.CRA_CCA;
    return out;
  }
  if (topic === 'dividends') { out.dividends = RATES.DIVIDENDS; out.source = RATES.CRA_CORP; return out; }
  if (topic !== 'corporate') throw new InputError('topic is corporate, cca, dividends or payroll');
  if (!yearEnd) throw new InputError('year_end (YYYY-MM-DD) is needed for corporate rates');
  const end = d(yearEnd);
  let start;
  if (yearStart) start = d(yearStart);
  else { const e = new Date(end); e.setUTCFullYear(e.getUTCFullYear() - 1); start = e.getTime() + DAY; }
  if (start > end) throw new InputError('year_start is after year_end');
  if (end > d(RATES.COVERS_UNTIL)) {
    out.look_up = true;
    out.why_look_up.push(`year-end after ${RATES.COVERS_UNTIL}: rates may have changed; read ${RATES.CRA_CORP} and ${RATES.CRA_PROV}`);
  }
  const prov = (province || '').toUpperCase();
  out.taxation_year = { start: iso(start), end: iso(end), days: days(start, end) };
  for (const juris of ['federal', prov]) {
    const data = RATES.CORPORATE[juris];
    if (!data) {
      out.look_up = true;
      out.why_look_up.push(`${prov || 'the province'} is not stored: read ${RATES.CRA_PROV}`);
      continue;
    }
    const entry = { business_limit: data.business_limit, notes: data.notes };
    for (const kind of ['small_business', 'general']) {
      const [parts, rate, full] = prorate(data[kind], start, end);
      entry[kind] = { rate_pct_for_the_year: rate, periods: parts };
      if (parts.length > 1) entry[kind].note = 'The rate changed during this taxation year: prorated by days.';
      if (!full) { out.look_up = true; out.why_look_up.push(`${juris} ${kind}: no stored rate for part of the year`); }
    }
    out[juris] = entry;
  }
  return out;
}
