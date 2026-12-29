import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { Library, excerpt } from '../src/library.js';
import { Research, namedSections, searchWords } from '../src/research.js';

const sqlite = new DatabaseSync(':memory:');
sqlite.exec(readFileSync(new URL('../library.sql', import.meta.url), 'utf8'));
const add = (id, kind, title, parts) => { sqlite.prepare('INSERT INTO lib_docs (id,kind,title,url,retrieved) VALUES (?,?,?,?,?)').run(id, kind, title, 'https://example.org/' + id, '2026-12-29');
  parts.forEach(([h, t], i) => sqlite.prepare('INSERT INTO lib_parts (doc_id,position,kind,title,text) VALUES (?,?,?,?,?)').run(id, i, kind, h ? `${title} > ${h}` : title, t)); };
add('treaty:de', 'treaty', 'Canada-Germany Tax Agreement', [['Article 10 Dividends', 'Dividends may be taxed; the tax shall not exceed 5 per cent.'], ['Article 18 Pensions', 'Pensions paid to a resident of the other State: 15 per cent of the gross amount.']]);
add('treaty:fr', 'treaty', 'Canada-France Tax Convention', [['Article 18 Pensions', 'Pensions and annuities may be taxed.']]);
add('letter:1', 'letter', '2020 External T.I. 2020-0000001E5 - Shareholder loan', [['', 'CRA letter 2020-0000001E5. Sections: 15(2).']]);
const make = (sql, a = []) => ({ bind: (...b) => make(sql, b), all: async () => ({ results: sqlite.prepare(sql).all(...a) }), first: async () => sqlite.prepare(sql).get(...a) ?? null });
const lib = new Library({ prepare: sql => make(sql) });

test('the treaty with the country and the article asked about comes first', async () => {
  const [top] = await lib.search(searchWords('What rate applies to a pension paid to a resident of Germany?'), ['treaty']);
  assert.equal(top.id, 'treaty:de');
  assert.equal(top.section, 'Article 18 Pensions');
  assert.match(top.excerpt, /15 per cent/);
});
test('kinds stay apart, and a document reads back with its headings', async () => {
  assert.deepEqual((await lib.search(['pension'], ['letter'])).length, 0);
  const d = await new Research(null, null, null, lib).document('treaty:de');
  assert.match(d.text, /## Article 18 Pensions\n\[passage 1\] Pensions/);
  assert.match(d.note, /MLI/);
});
test('a letter says it is only an address', async () => {
  const r = await new Research(null, null, null, lib).search('shareholder loan 15(2)', 'letters');
  assert.equal(r.sources[0].results[0].source_type, 'link to a CRA letter');
});
test('questions become key words; named sections are found', () => {
  assert.deepEqual(searchWords('When does section 84.1 deem a dividend?'), ['section', '84', '1', 'deem', 'dividend']);
  assert.deepEqual(namedSections('section 84.1 and s. 15(2)').map(x => x.section), ['84.1', '15']);
  assert.equal(namedSections('GST: section 169 of the Excise Tax Act')[0].act, 'excise_tax_act');
});
test('an excerpt is cut around the words asked for', () => {
  assert.match(excerpt('x '.repeat(900) + 'the pension rate is 15 per cent ' + 'y '.repeat(500), ['pension', 'rate']), /pension rate is 15/);
});
