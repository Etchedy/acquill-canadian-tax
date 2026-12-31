// tax_rates for the hosted copy: the same stored, dated table and the same answers as rates.py (topic corporate,
// cca, dividends, personal). `watch` is what the weekly GitHub job (scripts/weekly_check.py) wrote to D1: the CRA pages the
// table came from (a page changed since the table was checked means look_up) and CRA's T4127 payroll tables per edition
// (topic payroll: federal and provincial brackets and constants, other rates and amounts, CPP/QPP, EI).
import { RATES } from './rates-data.js';
import { InputError } from './research.js';

const DAY = 86400000;
const d = s => {
  const t = /^\d{4}-\d{2}-\d{2}$/.test(s) ? Date.parse(s + 'T00:00:00Z') : NaN;
  // a day that doesn't exist (2026-02-30) is refused, not rolled over to the next month
  if (Number.isNaN(t) || new Date(t).toISOString().slice(0, 10) !== s) throw new InputError(`Not a date (YYYY-MM-DD): ${s}`);
  return t;
};
const iso = t => new Date(t).toISOString().slice(0, 10);
const days = (a, b) => Math.round((b - a) / DAY) + 1;

// A period marked 'year_start' applies only to taxation years that begin on or after its first day (Quebec's 2.2%): for
// a year that began before, the previous rate runs on to the end instead of being prorated (same as rates.py).
function byYearStart(periods, start) {
  const out = [];
  for (const p of periods) {
    if (p[4] === 'year_start' && start < d(p[1]) && out.length) { const prev = out.pop(); out.push([prev[0], prev[1], p[2], prev[3]]); continue; }
    out.push(p.slice(0, 4));
  }
  return out;
}

function prorate(periods, start, end) {
  const parts = [];
  for (const [rate, from, to, source] of byYearStart(periods, start)) {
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

export function taxRates(topic = 'corporate', province = 'ON', yearStart = '', yearEnd = '', today = new Date().toISOString().slice(0, 10), watch = {}) {
  const out = { checked: RATES.CHECKED, look_up: false, why_look_up: [], always_look_up: RATES.LOOK_UP };
  if (watch.pages) {
    out.pages_last_checked = watch.pages_checked;
    for (const p of watch.pages.pages || []) if (p.changed) {
      // a personal-tax page flags only topic personal, the other pages the other topics; none of them is payroll's source
      if (topic === 'payroll' || RATES.PERSONAL_PAGES.includes(p.url) !== (topic === 'personal')) continue;
      out.look_up = true;
      out.why_look_up.push(`${p.url} changed on ${p.modified} (the stored rates were checked against ${p.baseline}): confirm on the page`);
    }
  }
  if (topic === 'payroll') {
    const day = yearEnd || today, editions = Object.keys(watch.t4127 || {}).sort(), usable = editions.filter(k => k <= day);
    if (yearEnd) d(yearEnd);
    if (!usable.length) {
      out.look_up = true;
      out.why_look_up.push('no T4127 payroll edition stored for that date: read ' + RATES.T4127);
      out.payroll = null;
      out.note = RATES.PAYROLL_NOTE;
      return out;
    }
    const e = watch.t4127[usable[usable.length - 1]], prov = (province || '').toUpperCase(), t = e.tables || {};
    const rowsFor = (rows = [], keepHead = 2) => {
      const keep = rows.slice(0, keepHead); let current = '';
      for (const r of rows.slice(keepHead)) { current = r[0] || current; if (current === 'Federal' || current.toUpperCase() === prov) keep.push(r); }
      return keep;
    };
    out.payroll = { edition_effective: e.edition_effective, source: e.source, newer_edition_kept: editions.filter(k => k > day),
      brackets: rowsFor(t.rtsncmtrshldcnstnt), other_rates_and_amounts: rowsFor(t.thrrtsmnts), cpp_qpp: t['cpp-qpp-ttl'], ei: t.ei,
      how_to_read: 'Table 8.1: A = income thresholds, R/V = federal/provincial rates, K/KP = constants (tax = rate x income - constant). Table 8.2: basic personal amounts and other credits.' };
    // A new edition takes effect every January 1 (T4127-JAN, 124th edition: "Effective January 1, 2027").
    const have = e.edition_effective.slice(0, 4), want = day.slice(0, 4);
    if (have !== want) {
      out.look_up = true;
      out.why_look_up.push(`these are the ${have} tables, not ${want}'s (not loaded here): read ${RATES.T4127}`);
    } else if (!t.rtsncmtrshldcnstnt) {
      out.look_up = true;
      out.why_look_up.push('the file with the tax brackets is missing: read ' + e.source);
    }
    if (prov === 'QC') out.payroll.note = e.note;
    out.payroll.withholding_only = RATES.PAYROLL_NOTE;
    return out;
  }
  if (topic === 'personal') return personal(out, province, yearEnd, today);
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
  if (topic !== 'corporate') throw new InputError('topic is corporate, cca, dividends, payroll or personal');
  if (!yearEnd) throw new InputError('year_end (YYYY-MM-DD) is needed for corporate rates');
  const end = d(yearEnd);
  let start;
  if (yearStart) start = d(yearStart);
  else {
    // the day after year-end, a year earlier: a year ending on February 28 or 29 starts on March 1
    const after = new Date(end + DAY);
    if (after.getUTCDate() === 1) { after.setUTCFullYear(after.getUTCFullYear() - 1); start = after.getTime(); }
    else { const e = new Date(end); e.setUTCFullYear(e.getUTCFullYear() - 1); start = e.getTime() + DAY; }
  }
  if (start > end) throw new InputError('year_start is after year_end');
  if (end > d(RATES.COVERS_UNTIL)) {
    out.look_up = true;
    out.why_look_up.push(`year-end after ${RATES.COVERS_UNTIL}: rates may have changed; read ${RATES.CRA_CORP} and ${RATES.CRA_PROV}`);
  }
  const prov = (province || '').toUpperCase();
  const n = days(start, end);
  out.taxation_year = { start: iso(start), end: iso(end), days: n };
  for (const juris of ['federal', prov]) {
    const data = RATES.CORPORATE[juris];
    if (!data) {
      out.look_up = true;
      out.why_look_up.push(`${prov || 'the province'} is not stored: read ${RATES.CRA_PROV}`);
      continue;
    }
    const entry = { business_limit: data.business_limit, notes: data.notes };
    const limits = (data.business_limit_periods || []).filter(([, f, t]) => d(f) <= end && (!t || d(t) >= start));
    if (limits.length) {
      entry.business_limit = limits[limits.length - 1][0];
      if (limits.length > 1) {
        entry.business_limit_periods = limits.map(([amount, from, to, source]) => ({ amount, from, to, source }));
        entry.business_limit_note = 'The business limit changed during this taxation year: prorate it by days unless the province says otherwise.';
      }
    } else if (data.business_limit_periods?.length && d(data.business_limit_periods[0][1]) > start) entry.business_limit = null;
    if (juris === 'federal' && n < RATES.SHORT_YEAR_DAYS && entry.business_limit) {
      entry.business_limit_short_year = {
        amount: String(Math.floor((2 * Number(entry.business_limit) * n + 365) / 730)), source: RATES.ITA_125, // rounded half up
        note: `Tax year of ${n} days, under 51 weeks: the business limit (or the share of it allocated to this corporation) ` +
              `is multiplied by ${n}/365 (ITA 125(5)(b), T2 line 410). Use this, not business_limit. For the province, check its schedule: not stored here.` };
    }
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

// Annual personal tax figures (rates.py PERSONAL, same answer as rates.personal): the tax year of year_end (default this
// year), federal and the province; CPP and RRSP figures for that year.
function personal(out, province, yearEnd, today) {
  const year = Number((yearEnd ? iso(d(yearEnd)) : today).slice(0, 4)), prov = (province || '').toUpperCase();
  out.checked = RATES.PERSONAL_CHECKED;
  out.tax_year = year;
  out.notes = RATES.PERSONAL_NOTES;
  const data = RATES.PERSONAL[String(year)];
  if ((d(today) - d(RATES.PERSONAL_CHECKED)) / DAY > RATES.CHECK_AFTER_DAYS) {
    out.look_up = true;
    out.why_look_up.push(`this table was last checked ${RATES.PERSONAL_CHECKED}: confirm with the source before relying on it`);
  }
  if (!data) {
    out.look_up = true;
    out.why_look_up.push(`${year} personal figures are not stored (stored: ${Object.keys(RATES.PERSONAL).sort().join(', ')}): read ${RATES.PERSONAL_INDEX}`);
    out.personal = null;
    return out;
  }
  const entry = { federal: data.federal };
  if (prov && prov !== 'FEDERAL') {
    if (data.provinces[prov]) {
      entry[prov] = data.provinces[prov];
      if (prov === 'QC') { out.look_up = true; out.why_look_up.push(`Quebec: only the brackets are stored; read ${RATES.RQ_RATES} for credits`); }
    } else {
      out.look_up = true;
      out.why_look_up.push(data.not_yet || `${prov} is not stored for ${year}: read ${RATES.PERSONAL_INDEX}`);
    }
    if (prov !== 'QC' && data.cpp) { entry.cpp = data.cpp; entry.rrsp = data.rrsp; }
  }
  entry.how_to_read = 'brackets: (taxable income over, rate %), applied band by band. Non-refundable credits = credit rate x ' +
    'amount. Dividend tax credits: % of the grossed-up dividend (gross-up: topic dividends).';
  out.personal = entry;
  return out;
}
