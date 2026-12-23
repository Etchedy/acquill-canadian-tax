import test from 'node:test';
import assert from 'node:assert/strict';
import { Index, Laws, Research } from '../src/research.js';

const failing = { prepare: () => { throw new Error("D1_ERROR: Your account has exceeded D1's free tier daily row read limit."); } };

test('search_tax still answers from the other sources when the CRA database is unavailable', async () => {
  const web = { get: async () => [JSON.stringify({ results: [{ citation_en: '2020 TCC 1', name_en: 'A v. The King', dataset: 'TCC' }] }), '2026-12-23'] };
  const out = await new Research(new Index(failing), web).search('shareholder loan', 'all');
  const by = Object.fromEntries(out.sources.map(s => [s.source, s]));
  assert.equal(by.cra.status, 'source_unavailable');
  assert.doesNotMatch(by.cra.detail, /D1/);
  assert.equal(by.cases.status, 'ok');
  assert.equal(by.legislation.status, 'ok');
});

test('CRA search ranks and limits inside the full-text index before reading passages', async () => {
  const seen = [];
  const db = { prepare: sql => { seen.push(sql); return { bind: () => ({ all: async () => ({ results: [] }) }) }; } };
  await new Index(db).search('small business deduction');
  assert.ok(seen.length);
  for (const sql of seen) assert.match(sql, /FROM \(SELECT[^)]*FROM passages WHERE passages MATCH \?[\s\S]*LIMIT 500\) p\s+JOIN blocks/);
});

test('get_legislation_section falls back to A2AJ when the law tables stop answering', async () => {
  const db = { prepare: sql => { if (!/FROM law_files/.test(sql)) return failing.prepare(); return { all: async () => ({ results: [{ act: 'income_tax_act', consolidated: '2026-11-12' }] }) }; } };
  const web = { get: async () => [JSON.stringify({ results: [{ unofficial_text_en: '125 (1) There may be deducted' }] }), '2026-12-23'] };
  const out = await new Research(new Index(db), web, new Laws(db)).legislation('income_tax_act', '125');
  assert.equal(out.status, 'ok');
  assert.match(out.text, /^125/);
});
