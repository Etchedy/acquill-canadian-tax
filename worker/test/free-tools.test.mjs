// The calculator tools give the same answers as Acquill's free tools pages: the generated bundle (free-tools-bundle.js,
// on the Worker's rates-data.js and rates.py's personal table) against the free tools' own scripts (their copy of the
// rates and calc/personal-2026.js), run side by side.   node --test test/
// Without the free tools folder next to this repo (e.g. on GitHub's servers) only the fixed worked examples run.
// Folder: ACQUILL_FREE_TOOLS, else ../../Documents/Acquill/Free tools from this repo.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { AcqCalc as B, AcqPersonal2026 } from '../src/free-tools-bundle.js';
import { runCalculator, calculatorTools, MAX_CSV } from '../src/free-tools.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FREE = path.resolve(process.env.ACQUILL_FREE_TOOLS || path.join(HERE, '..', '..', '..', 'Documents', 'Acquill', 'Free tools'));
const have = fs.existsSync(path.join(FREE, 'calc', 'corporate-tax.js'));

// the free tools exactly as their pages load them
function freeTools() {
  const ctx = { console, Intl, URLSearchParams, Date, Math, Number, String, Object, Array, Set, Map, JSON, RegExp, parseFloat, parseInt, isFinite, BigInt, TextDecoder, TextEncoder };
  ctx.globalThis = ctx; vm.createContext(ctx);
  for (const f of ['shared/rates-data.js', 'shared/common.js', 'calc/cra-dates.js', 'calc/prescribed-rates.js', 'calc/corporate-tax.js', 'calc/prorated-rate.js',
    'calc/personal-2026.js', 'calc/salary-vs-dividend.js', 'calc/cca.js', 'calc/auto-benefit.js', 'calc/t2-deadlines.js', 'calc/instalments.js',
    'calc/penalty-interest.js', 'calc/shareholder-loan.js', 'calc/engagement-letter.js', 'calc/gifi-codes.js', 'calc/gifi-mapper.js'])
    vm.runInContext(fs.readFileSync(path.join(FREE, f), 'utf8'), ctx, { filename: f });
  return ctx;
}
// compare as JSON (the vm's objects have another realm's prototypes)
const same = (a, b, msg) => assert.deepEqual(JSON.parse(JSON.stringify(a)), JSON.parse(JSON.stringify(b)), msg);

test('worked examples: Ontario 2026 corporate tax on $250,000 is $29,240; salary vs dividend on $200,000', () => {
  assert.equal(B.corporateTax({ province: 'ON', yearEnd: '2026-12-31', income: 250000 }).tax, 29240);
  const s = B.salaryVsDividend({ province: 'ON', income: 200000, yearEnd: '2026-12-31' });
  assert.equal(s.best.salary, 3500); assert.equal(Math.round(s.best.cash), 134864);
  const t = runCalculator('salary_vs_dividend', { province: 'ON', income: 200000, year_end: '2026-12-31', goal: 'all', need_in_pocket: 0, eligible_dividends: false, other_income: 0, share_of_business_limit: 100 });
  assert.match(t.text, /Best mix: salary \$3,500/); assert.match(t.text, /cash in pocket \$134,864/);
});

test('personal tax data from rates.py equals calc/personal-2026.js', { skip: !have && 'free tools folder not found' }, () => {
  const F = freeTools().AcqPersonal2026;
  for (const k of ['YEAR', 'FEDERAL', 'CPP', 'RRSP', 'DIVIDENDS', 'ON_HEALTH_PREMIUM', 'PROVINCES', 'UNSUPPORTED', 'PAYROLL_TAX_NOTE']) {
    const strip = o => JSON.parse(JSON.stringify(o, (key, v) => (key === 'source' ? undefined : v === Infinity ? 'Infinity' : v)));
    assert.deepEqual(strip(AcqPersonal2026[k]), strip(F[k]), k);
  }
});

test('every calculator gives the same result as the free tools page', { skip: !have && 'free tools folder not found' }, () => {
  const F = freeTools().AcqCalc;
  const cases = [
    ['corporateTax', 'corporateTaxText', { province: 'ON', yearEnd: '2026-12-31', income: 250000 }],
    ['corporateTax', 'corporateTaxText', { province: 'BC', yearStart: '2025-07-01', yearEnd: '2026-06-30', income: 640000, share: 80, taxableCapital: 12e6, aaii: 70000 }],
    ['corporateTax', 'corporateTaxText', { province: 'QC', yearStart: '2026-05-01', yearEnd: '2027-04-30', income: 300000 }],
    ['proratedRate', 'proratedRateText', { province: 'NL', yearEnd: '2027-06-30' }],
    ['salaryVsDividend', 'salaryVsDividendText', { province: 'ON', income: 200000, yearEnd: '2026-12-31' }],
    ['salaryVsDividend', 'salaryVsDividendText', { province: 'BC', income: 350000, yearEnd: '2026-12-31', eligible: true, otherIncome: 20000 }],
    ['salaryVsDividend', 'salaryVsDividendText', { province: 'AB', income: 150000, yearEnd: '2026-12-31', goal: 'need', need: 80000 }],
    ['salaryVsDividend', 'salaryVsDividendText', { province: 'MB', income: 90000, yearEnd: '2026-09-30' }],
    ['salaryVsDividend', 'salaryVsDividendText', { province: 'NL', income: 120000, yearEnd: '2026-12-31' }],
    ['autoBenefit', 'autoBenefitText', { cost: 40000, days: 365, personalKm: 10000, totalKm: 30000 }],
    ['autoBenefit', 'autoBenefitText', { owned: false, lease: 9000, leaseInsurance: 900, days: 300, personalKm: 15000, totalKm: 20000, halfOption: 'auto' }],
    ['t2Deadlines', 't2DeadlinesText', { yearEnd: '2026-12-31', threeMonth: true, t4: true, gst: true, gstInstalments: true }],
    ['instalments', 'instalmentsText', { yearStart: '2027-01-01', estimate: 40000, prior: 36000, second: 30000 }],
    ['instalments', 'instalmentsText', { yearStart: '2026-04-01', estimate: 90000, prior: 50000, priorDays: 200, ccpc: false }],
    ['penaltyInterest', 'penaltyInterestText', { kind: 'T2', yearEnd: '2025-12-31', owing: 10000, filed: '2026-09-15', paid: '2026-09-15' }],
    ['penaltyInterest', 'penaltyInterestText', { kind: 'T1', yearEnd: '2025-12-31', owing: 4000, paidByFiling: 1000, filed: '2026-08-01', paid: '2026-10-01', repeat: true }],
    ['shareholderLoan', 'shareholderLoanText', { yearEnd: '2025-12-31', events: [{ date: '2025-03-01', type: 'loan', amount: 50000 }, { date: '2026-06-30', type: 'repay', amount: 20000 }], asOf: '2027-01-15', rate: 1 }],
  ];
  for (const [fn, text, input] of cases) {
    const a = B[fn](structuredClone(input)), b = F[fn](structuredClone(input));
    same(a, b, `${fn} ${JSON.stringify(input)}`);
    assert.equal(B[text](a), F[text](b), `${text} ${JSON.stringify(input)}`);
  }
  // CCA
  for (const input of [{ key: '50', cost: 3000, afu: '2026-03-01', yearEnd: '2026-12-31' }, { key: 'car', price: 50000, taxRate: 13, afu: '2026-05-01', yearEnd: '2026-12-31', sellYear: 3, sellPrice: 30000 },
    { key: '8', cost: 20000, afu: '2024-06-01', acquired: '2024-06-01', yearStart: '2024-01-01', yearEnd: '2024-12-31', opening: 5000 }]) {
    const a = B.cca.asset(structuredClone(input)), b = F.cca.asset(structuredClone(input));
    same(a, b, JSON.stringify(input)); assert.equal(B.cca.assetText(a), F.cca.assetText(b));
  }
  const s8 = { yearEnd: '2026-12-31', rows: [{ key: '8', opening: 10000, additions: 5000, riip: 5000 }, { key: '10', opening: 20000, proceeds: 25000, empty: true }, { key: '10.1', additions: 39000, riip: 39000 }] };
  const a8 = B.cca.schedule8(structuredClone(s8)), b8 = F.cca.schedule8(structuredClone(s8));
  same(a8, b8, 'schedule 8'); assert.equal(B.cca.schedule8Text(a8), F.cca.schedule8Text(b8));
  // engagement letter
  const letter = { firm: 'A & B CPA', client: 'Test Ltd', services: { compilation: true, t2: true, bookkeeping: true }, yearEnd: '2026-12-31', province: 'ON', fee: 4500, ai: true };
  assert.equal(B.engagementLetterText(B.engagementLetter(structuredClone(letter))), F.engagementLetterText(F.engagementLetter(structuredClone(letter))));
  // GIFI on the free tools' own trial balance exports
  for (const f of fs.readdirSync(path.join(FREE, 'tests', 'fixtures')).filter(f => f.endsWith('.csv'))) {
    const csv = fs.readFileSync(path.join(FREE, 'tests', 'fixtures', f), 'utf8'), created = new Date(2027, 0, 15, 9, 30);
    const a = B.gifiMap({ csv, yearEnd: '2026-12-31', created }), b = F.gifiMap({ csv, yearEnd: '2026-12-31', created });
    assert.equal(a.text, b.text, f); assert.equal(a.files.gfi, b.files.gfi, f); same(a.result, b.result, f);
  }
});

test('calculator tools: declared, read-only, and bad input is a readable error', () => {
  assert.equal(calculatorTools.length, 12);
  for (const t of calculatorTools) { assert.ok(t.title && t.description.length > 200, t.name); }
  assert.throws(() => runCalculator('corporate_tax', { province: 'ON', year_end: '2026-02-30', year_start: '', income: 1 }), /not a date/);
  assert.throws(() => runCalculator('gifi_map', { csv: 'x\n'.repeat(6000), overrides: {} }), /more than 5,000 rows/);
  assert.equal(MAX_CSV, 2 * 1024 * 1024);
});
