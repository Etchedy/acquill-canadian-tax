// End-to-end check of a running Worker (local `npm run dev`, or the deployed URL):
//   node test/smoke.mjs [base-url]            default http://127.0.0.1:8787
// Calls every tool once over MCP (live CRA, Justice Canada and A2AJ), checks the error paths, the public
// pages, /health and the Origin rule. Exits non-zero on the first failure. Its calls count as "acquill-test" in `npm run usage`.
import assert from 'node:assert/strict';

const BASE = (process.argv[2] || 'http://127.0.0.1:8787').replace(/\/$/, '');
let id = 0;
async function rpc(method, params = {}, headers = {}) {
  const r = await fetch(BASE + '/mcp', { method: 'POST', headers: { 'content-type': 'application/json', accept: 'application/json, text/event-stream', 'user-agent': 'acquill-test/1.0', ...headers },
    body: JSON.stringify({ jsonrpc: '2.0', id: ++id, method, params }) });
  return { status: r.status, body: await r.json() };
}
async function call(name, args = {}) {
  const { status, body } = await rpc('tools/call', { name, arguments: args });
  assert.equal(status, 200, JSON.stringify(body));
  assert.ok(body.result, JSON.stringify(body));
  return body.result;
}
const ok = (label, extra = '') => console.log('ok  ', label, extra);

const init = await rpc('initialize', { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'smoke', version: '1' } });
assert.equal(init.status, 200); assert.equal(init.body.result.serverInfo.name, 'Acquill Canadian Tax'); assert.match(init.body.result.instructions, /Canadian public tax research/);
ok('initialize', init.body.result.protocolVersion);
{ const r = await fetch(BASE + '/mcp', { headers: { accept: 'text/html,application/xhtml+xml,*/*;q=0.8' } });
  assert.equal(r.status, 200); assert.match(r.headers.get('content-type'), /text\/html/); assert.match(await r.text(), /tax\.acquill\.com\/mcp|\/mcp/);
  const s = await fetch(BASE + '/mcp', { headers: { accept: 'text/event-stream' } }); assert.notEqual((s.headers.get('content-type') || ''), 'text/html; charset=utf-8');
  ok('browser on /mcp gets the how-to page; MCP GET does not'); }

const RESEARCH = ['check_coverage', 'get_cra_passages', 'get_cra_publication', 'get_document', 'get_legislation_section', 'search_tax', 'tax_rates'];
const CALCULATORS = ['auto_benefit', 'cca_schedule', 'corporate_instalments', 'corporate_rate_prorated', 'corporate_tax', 'cra_penalty_interest', 'engagement_letter',
  'gifi_map', 'salary_vs_dividend', 'schedule_8', 'shareholder_loan_check', 't2_deadlines'];
const { body: { result: { tools } } } = await rpc('tools/list');
assert.deepEqual(tools.map(t => t.name).sort(), [...RESEARCH, ...CALCULATORS].sort());
for (const t of tools) {
  assert.ok(t.title, t.name + ' has a title'); assert.ok(t.description.length > 100, t.name + ' has a description');
  assert.equal(t.annotations.readOnlyHint, true); assert.equal(t.annotations.destructiveHint, false); assert.equal(t.annotations.idempotentHint, true);
  assert.equal(t.annotations.openWorldHint, RESEARCH.includes(t.name), t.name + ' openWorldHint');
}
ok('tools/list', tools.length + ' tools, titles and read-only hints');

const search = (await call('search_tax', { query: 'capital cost allowance class 8', source: 'all', limit: 3 })).structuredContent;
const cra = search.sources.find(s => s.source === 'cra'), cases = search.sources.find(s => s.source === 'cases'), laws = search.sources.find(s => s.source === 'legislation');
assert.equal(cra.status, 'ok'); assert.ok(cra.results.length > 0); assert.match(cra.results[0].id, /^cra:/);
assert.ok(['ok', 'no_matches'].includes(cases.status), JSON.stringify(cases)); assert.ok(['ok', 'no_matches'].includes(laws.status), JSON.stringify(laws));
ok('search_tax (all)', `cra ${cra.results.length}, cases ${cases.results.length}, legislation ${laws.results.length}`);

const hit = cra.results[0];
const doc = (await call('get_document', { document_id: hit.id, max_chars: 1000 })).structuredContent;
assert.equal(doc.status, 'ok'); assert.match(doc.text, /^\[passage 0\]/); assert.equal(doc.text.length, 1000);
ok('get_document (cra)', doc.title);

const passages = (await call('get_cra_passages', { document_id: hit.id, passage_index: hit.passage_index, count: 2 })).structuredContent;
assert.equal(passages.status, 'ok'); assert.ok(passages.passage_indices.includes(hit.passage_index));
ok('get_cra_passages', JSON.stringify(passages.passage_indices));

if (cases.results[0]) {
  const c = (await call('get_document', { document_id: cases.results[0].id, max_chars: 800 })).structuredContent;
  assert.ok(['ok', 'language_unavailable', 'not_found'].includes(c.status), JSON.stringify(c).slice(0, 300));
  ok('get_document (case)', `${c.status} ${c.citation || ''}`);
}

const section = (await call('get_legislation_section', { act: 'income_tax_act', section: '20', max_chars: 2000 })).structuredContent;
assert.equal(section.status, 'ok', JSON.stringify(section).slice(0, 300));
assert.match(section.text, /Notwithstanding paragraphs 18\(1\)\(a\)/);
ok('get_legislation_section ITA 20', `${section.total_chars} chars, "${section.title}", consolidation ${section.consolidation}`);
const old125 = (await call('get_legislation_section', { act: 'income_tax_act', section: '125', as_of: '2022-01-01', max_chars: 500 })).structuredContent;
assert.equal(old125.status, 'ok'); assert.ok(old125.in_force_to && old125.in_force_from <= '2022-01-01', JSON.stringify(old125).slice(0, 300));
ok('get_legislation_section ITA 125 as of 2022-01-01', `wording in force ${old125.in_force_from} to ${old125.in_force_to}`);
const cca = (await call('get_legislation_section', { act: 'income_tax_regulations', section: 'Schedule II', max_chars: 1000 })).structuredContent;
assert.equal(cca.status, 'ok'); assert.match(cca.text, /CLASS 1/);
ok('get_legislation_section Regulations Schedule II', `${cca.total_chars} chars`);
const lawHits = (await call('search_tax', { query: 'small business deduction business limit', source: 'legislation', limit: 3 })).structuredContent.sources[0];
assert.ok(lawHits.results.some(r => r.id === 'law:income_tax_act/125'), JSON.stringify(lawHits).slice(0, 400));
const lawDoc = (await call('get_document', { document_id: 'law:income_tax_act/125', max_chars: 600 })).structuredContent;
assert.equal(lawDoc.status, 'ok');
ok('search_tax legislation -> get_document', lawHits.results.map(r => r.id).join(', '));
const pub = (await call('get_cra_publication', { url: 'https://www.canada.ca/en/revenue-agency/services/forms-publications/publications/rc4022/general-information-gst-hst-registrants.html', max_chars: 1500 })).structuredContent;
assert.equal(pub.status, 'ok'); assert.match(pub.title, /GST\/HST/);
ok('get_cra_publication RC4022', pub.title);

const rates = (await call('tax_rates', { topic: 'corporate', province: 'ON', year_end: '2026-10-31' })).structuredContent;
assert.equal(rates.ON.small_business.rate_pct_for_the_year, '2.863'); assert.equal(rates.federal.general.rate_pct_for_the_year, '15.000');
ok('tax_rates ON CCPC Oct 2026', `ON small business ${rates.ON.small_business.rate_pct_for_the_year}% prorated`);

const qc = (await call('tax_rates', { topic: 'corporate', province: 'QC', year_start: '2026-05-01', year_end: '2027-04-30' })).structuredContent;
assert.equal(qc.QC.small_business.rate_pct_for_the_year, '2.200');
const pe = (await call('tax_rates', { topic: 'corporate', province: 'PE', year_end: '2025-12-31' })).structuredContent;
assert.equal(pe.PE.general.rate_pct_for_the_year, '15.496'); assert.equal(pe.PE.business_limit_periods.length, 2);
ok('tax_rates other provinces', `QC 2026-27 ${qc.QC.small_business.rate_pct_for_the_year}%, PE 2025 general ${pe.PE.general.rate_pct_for_the_year}%`);
const pay = (await call('tax_rates', { topic: 'payroll', province: 'BC', year_end: '2027-03-31' })).structuredContent;
assert.equal(pay.payroll.edition_effective, '2027-01-01'); assert.ok(pay.payroll.brackets.some(r => r[0] === 'BC'));
assert.ok(pay.pages_last_checked, 'the weekly page check has run');
ok('tax_rates payroll BC 2027', `edition ${pay.payroll.edition_effective}, pages checked ${pay.pages_last_checked}`);

const per = (await call('tax_rates', { topic: 'personal', province: 'BC', year_end: '2026-12-31' })).structuredContent;
assert.equal(per.tax_year, 2026); assert.deepEqual(per.personal.BC.brackets[0], ['0', '5.6']); assert.equal(per.personal.federal.brackets[1][0], '58523');
assert.equal(per.personal.BC.tax_reduction.max, '690'); assert.ok(per.personal.BC.sources.length);
const per27 = (await call('tax_rates', { topic: 'personal', province: 'ON', year_end: '2027-12-31' })).structuredContent;
assert.equal(per27.personal.federal.brackets[1][0], '60044'); assert.equal(per27.look_up, true); assert.ok(!per27.personal.ON);
const perMB = (await call('tax_rates', { topic: 'personal', province: 'MB', year_end: '2026-12-31' })).structuredContent;
assert.deepEqual(perMB.personal.MB.brackets.map(b => b[0]), ['0', '47000', '100000']);
assert.match(pay.payroll.withholding_only, /WITHHOLDING/);
ok('tax_rates personal', `BC 2026 first rate ${per.personal.BC.brackets[0][1]}%, federal 2027 from $${per27.personal.federal.brackets[1][0]}, payroll says withholding only`);

// ---------------------------------------------------------------- calculators (the free tools' math)
const calc = async (name, args) => { const r = await call(name, args); assert.ok(!r.isError, name + ': ' + JSON.stringify(r.content)); assert.ok(r.content[0].text.length > 50); return r; };
let r = await calc('corporate_tax', { province: 'ON', year_end: '2026-12-31', income: 250000 });
assert.equal(r.structuredContent.tax, 29240); assert.match(r.content[0].text, /Total tax: \$29,240\.00/);
ok('corporate_tax', 'ON 2026 on $250,000 = $29,240');
r = await calc('salary_vs_dividend', { province: 'ON', income: 200000, year_end: '2026-12-31' });
assert.equal(r.structuredContent.best.salary, 3500); assert.equal(Math.round(r.structuredContent.best.cash), 134864);
const svdNeed = await calc('salary_vs_dividend', { province: 'AB', income: 150000, goal: 'need', need_in_pocket: 80000 });
assert.ok(Math.abs(svdNeed.structuredContent.best.cash - 80000) < 1, JSON.stringify(svdNeed.structuredContent.best).slice(0, 200));
ok('salary_vs_dividend', `ON $200,000: salary ${r.structuredContent.best.salary}, cash ${Math.round(r.structuredContent.best.cash)}; AB need $80,000 kept ${Math.round(svdNeed.structuredContent.best.kept)}`);
r = await calc('cca_schedule', { asset_class: '50', cost: 3000, available_for_use: '2026-03-01', year_end: '2026-12-31' });
assert.equal(r.structuredContent.incentive.kind, 'RIIP'); assert.equal(r.structuredContent.cca, 3000);
const car = await calc('cca_schedule', { asset_class: 'car', price: 50000, tax_rate_pct: 13, available_for_use: '2026-05-01', year_end: '2026-12-31' });
assert.equal(car.structuredContent.cls.cls, '10.1'); assert.equal(car.structuredContent.capital, 44070);
ok('cca_schedule', `laptop $3,000 RIIP -> CCA ${r.structuredContent.cca}; $50,000 car -> class 10.1 on ${car.structuredContent.capital}`);
r = await calc('schedule_8', { year_end: '2026-12-31', rows: [{ asset_class: '8', opening_ucc: 10000, additions: 5000, riip: 5000 }, { asset_class: '10', opening_ucc: 20000, proceeds: 25000, class_empty_at_year_end: true }] });
assert.equal(r.structuredContent.lines.length, 2); assert.equal(r.structuredContent.recapture, 5000); assert.ok(r.structuredContent.cca > 2000);
ok('schedule_8', `CCA ${r.structuredContent.cca}, recapture ${r.structuredContent.recapture}`);
r = await calc('auto_benefit', { cost: 40000, days: 365, personal_km: 10000, total_km: 30000 });
assert.equal(r.structuredContent.standby, Math.round(9600 * 10000 / 20004 * 100) / 100); assert.equal(r.structuredContent.operating, 3400);
ok('auto_benefit', `standby ${r.structuredContent.standby}, operating ${r.structuredContent.operating}, total ${r.structuredContent.total}`);
const TB = 'Account,Debit,Credit\nChequing,25000,\nAccounts receivable,12000,\nComputer equipment,8000,\nAccumulated amortization - computer equipment,,3000\nAccounts payable,,4000\nHST payable,,2500\nHST receivable (ITCs),900,\nDue to shareholder,,10000\nCommon shares,,100\nRetained earnings,,15000\nSales,,120000\nRent,24000,\nWages,60000,\nOffice supplies,3700,\nBank charges,500,\nAmortization expense,1600,\nIncome tax expense,18900,\n';
r = await calc('gifi_map', { csv: TB, year_end: '2026-12-31', company: 'Smoke Test Ltd' });
const codes = Object.fromEntries(r.structuredContent.accounts.map(x => [x.name, x.code]));
assert.equal(codes['Sales'], '8000'); assert.equal(codes['Rent'], '8911'); assert.match(r.structuredContent.files.gfi, /^"GIFI01"/);
ok('gifi_map', `${r.structuredContent.accounts.length} accounts, Sales ${codes.Sales}, Rent ${codes.Rent}, ${r.structuredContent.checks.filter(c => c.ok).length}/${r.structuredContent.checks.length} checks OK`);
r = await calc('corporate_rate_prorated', { province: 'ON', year_end: '2026-10-31' });
assert.equal(r.structuredContent.prov.small, 2.863); assert.equal(r.structuredContent.periods.length, 2);
ok('corporate_rate_prorated', `ON year to 2026-10-31: small ${r.structuredContent.combinedSmall}%`);
r = await calc('corporate_instalments', { year_start: '2027-01-01', estimate: 40000, prior: 36000, second_prior: 30000 });
assert.equal(r.structuredContent.quarterly, true); assert.equal(r.structuredContent.schedule.length, 4);
ok('corporate_instalments', `quarterly, ${r.structuredContent.best.short}, ${r.structuredContent.totalInstalments}`);
r = await calc('t2_deadlines', { year_end: '2026-12-31', three_month_balance_due: true, t4: true });
assert.equal(r.structuredContent.filing.due, '2027-06-30'); assert.equal(r.structuredContent.balance.due, '2027-03-31');
ok('t2_deadlines', `file ${r.structuredContent.filing.due}, pay ${r.structuredContent.balance.due}, ${r.structuredContent.items.length} dates`);
r = await calc('cra_penalty_interest', { kind: 'T2', year_end: '2025-12-31', owing: 10000, filed: '2026-09-15', paid: '2026-09-15' });
assert.equal(r.structuredContent.penalty.amount, 700); assert.ok(r.structuredContent.interest.amount > 300 && r.structuredContent.interest.amount < 600);
ok('cra_penalty_interest', `penalty ${r.structuredContent.penalty.amount}, interest ${r.structuredContent.interest.amount}`);
r = await calc('shareholder_loan_check', { year_end: '2025-12-31', events: [{ date: '2025-03-01', type: 'loan', amount: 50000 }, { date: '2026-06-30', type: 'repay', amount: 20000 }], as_of: '2027-01-15' });
assert.equal(r.structuredContent.totalIncluded, 30000);
ok('shareholder_loan_check', `included ${r.structuredContent.totalIncluded}, benefit ${r.structuredContent.totalBenefit}`);
r = await calc('engagement_letter', { firm: 'Smoke & Co CPA', client: 'Test Ltd', services: ['compilation', 't2'], year_end: '2026-12-31', province: 'ON', fee: 4500 });
assert.match(r.content[0].text, /CSRS 4200/); assert.match(r.content[0].text, /artificial intelligence/); assert.match(r.content[0].text, /\$4,500\.00/);
ok('engagement_letter', r.structuredContent.title);
// the Worker runtime formats the same text as Node does for the same calculation
{ const { runCalculator } = await import('../src/free-tools.js');
  const args = { province: 'BC', year_end: '2026-06-30', year_start: '', income: 640000, share_of_business_limit: 80, taxable_capital: 12e6, passive_income: 70000 };
  assert.equal((await calc('corporate_tax', args)).content[0].text, runCalculator('corporate_tax', args).text);
  ok('calculator text', 'same as the bundle run in Node'); }

const coverage = (await call('check_coverage')).structuredContent;
assert.ok(coverage.cra.documents >= 100); assert.ok(coverage.cases.status);
assert.equal(coverage.tax_law.status, 'ok');
ok('check_coverage', `cra ${coverage.cra.documents} docs, cases ${coverage.cases.status}, laws ${coverage.laws.status}, tax law ${Object.values(coverage.tax_law.acts).map(a => a.consolidation).join('/')}`);

// Wrong input is a tool error the AI can read, not a server failure.
for (const [name, args, message] of [
  ['search_tax', { query: 'x' }, /2–500 characters/],
  ['search_tax', { query: 'interest', source: 'cases', offset: 5 }, /Only CRA search supports offset/],
  ['get_document', { document_id: 'http://evil' }, /Use an exact ID/],
  ['get_cra_publication', { url: 'https://example.com/a.html' }, /Canada.ca CRA HTML/],
  ['get_cra_publication', { url: 'https://www.canada.ca/en/services/benefits.html' }, /Only CRA publications/],
  ['get_legislation_section', { act: 'income_tax_act', section: '20; drop' }, /section number/],
  ['corporate_tax', { province: 'ON', year_end: '2026-13-45', income: 1 }, /not a date/],
  ['corporate_tax', { province: 'XX', year_end: '2026-12-31', income: 1 }, /province/],
  ['salary_vs_dividend', { province: 'QC', income: 100000 }, /Quebec/],
  ['salary_vs_dividend', { province: 'ON', income: 100000, goal: 'need' }, /need_in_pocket/],
  ['cca_schedule', { asset_class: '8', year_end: '2026-12-31' }, /cost is needed/],
  ['schedule_8', { year_end: '2026-12-31', rows: [] }, /rows/],
  ['gifi_map', { csv: 'hello\nworld' }, /No accounts found/],
  ['shareholder_loan_check', { year_end: '2026-12-31', events: [{ date: '2026-02-30', type: 'loan', amount: 5 }] }, /not a date/],
  ['tax_rates', { topic: 'personal', province: 'ON', year_end: '2026-02-30' }, /Not a date/],
]) {
  const r = await call(name, args);
  assert.equal(r.isError, true, name + ' ' + JSON.stringify(r)); assert.match(r.content[0].text, message);
}
ok('error paths', '15 invalid requests rejected with readable messages');

{ const r = await fetch(BASE + '/mcp/team', { method: 'POST', headers: { 'content-type': 'application/json', accept: 'application/json, text/event-stream', 'user-agent': 'acquill-test/1.0' },
    body: JSON.stringify({ jsonrpc: '2.0', id: ++id, method: 'tools/call', params: { name: 'tax_rates', arguments: { topic: 'dividends' } } }) });
  assert.equal(r.status, 200); assert.ok(!(await r.json()).result.isError); ok('/mcp/team', 'answers like /mcp'); }

const blocked = await rpc('tools/list', {}, { origin: 'https://evil.example' });
assert.equal(blocked.status, 403);
const claude = await rpc('tools/list', {}, { origin: 'https://claude.ai' });
assert.equal(claude.status, 200);
ok('origin rule', 'other sites refused, claude.ai accepted');

for (const [path, text] of [['/', 'Canadian tax sources'], ['/docs', 'Example prompts'], ['/privacy', 'Cloudflare'], ['/terms', 'Terms of use'], ['/support', 'hello@acquill.com'], ['/feedback', 'What do you use it for']]) {
  const r = await fetch(BASE + path); assert.equal(r.status, 200, path); assert.match(await r.text(), new RegExp(text));
}
assert.equal((await fetch(BASE + '/nope')).status, 404);
{ // The form refuses bad input; nothing here is saved.
  const send = (body, site = 'same-origin') => fetch(BASE + '/feedback', { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded', 'sec-fetch-site': site }, body });
  const noConsent = await send('use=other&email=a%40example.com'); assert.equal(noConsent.status, 400); assert.match(await noConsent.text(), /tick the box/);
  assert.equal((await send('use=other', 'cross-site')).status, 403); ok('/feedback', 'needs consent for an email, refuses other sites'); }
const health = await (await fetch(BASE + '/health')).json(); assert.equal(health.status, 'ok'); assert.equal(health.cra_index.documents, coverage.cra.documents);
assert.ok([200, 404].includes((await fetch(BASE + '/.well-known/openai-apps-challenge')).status)); // 200 once ChatGPT's token is set (since Dec 30 2026)
const registryAuth = await fetch(BASE + '/.well-known/mcp-registry-auth', { headers: { accept: 'text/plain', 'user-agent': 'mcp-registry/1.0' }, redirect: 'manual' });
assert.equal(registryAuth.status, 200); assert.match(await registryAuth.text(), /^v=MCPv1; k=ed25519; p=[A-Za-z0-9+/]{43}=\n$/);
ok('public pages, /health, domain checks (OpenAI; MCP Registry key served)');
console.log('\nPASS', BASE);
