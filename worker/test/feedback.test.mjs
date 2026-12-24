import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import { saveFeedback, USES } from '../src/feedback.js';
import { render } from '../src/pages.js';

const schema = readFileSync(new URL('../schema.sql', import.meta.url), 'utf8');
function d1() { // the few D1 calls feedback.js makes, over SQLite with the real schema
  const db = new DatabaseSync(':memory:'); db.exec(schema.slice(schema.indexOf('-- The form on the public pages')));
  const wrap = (sql, args = []) => ({ bind: (...a) => wrap(sql, a), first: async () => db.prepare(sql).get(...args), run: () => db.prepare(sql).run(...args) });
  return { db, prepare: sql => wrap(sql), batch: async list => list.map(s => s.run()) };
}
const post = (fields, headers = {}) => new Request('https://tax.acquill.com/feedback', { method: 'POST', body: new URLSearchParams(fields).toString(),
  headers: { 'content-type': 'application/x-www-form-urlencoded', 'sec-fetch-site': 'same-origin', origin: 'null', ...headers } });
const rows = (d, t) => d.db.prepare(`SELECT * FROM ${t}`).all();

test('an answer alone is only counted', async () => {
  const d = d1();
  for (let i = 0; i < 2; i++) assert.equal((await saveFeedback(post({ use: 'client_work', email: '' }), d))[0], 200);
  assert.equal(rows(d, 'feedback_daily')[0].answers, 2); assert.equal(rows(d, 'signups').length, 0);
});
test('an email needs the ticked box, and is kept once', async () => {
  const d = d1();
  assert.equal((await saveFeedback(post({ use: 'client_work', email: 'a@example.com' }), d))[0], 400);
  assert.equal(rows(d, 'signups').length + rows(d, 'feedback_daily').length, 0);
  const first = await saveFeedback(post({ use: 'client_work', email: ' A@Example.com ', consent: 'yes' }), d);
  assert.deepEqual(await saveFeedback(post({ email: 'a@example.com', consent: 'yes' }), d), first);
  assert.equal(rows(d, 'signups').length, 1); assert.equal(rows(d, 'signups')[0].email, 'a@example.com'); assert.equal(rows(d, 'signups')[0].use, 'client_work');
});
test('bad input, bots and other sites save nothing', async () => {
  const d = d1();
  for (const [fields, status, headers] of [[{}, 400], [{ use: 'nope' }, 400], [{ email: 'not an email', consent: 'yes' }, 400], [{ use: 'other', website: 'spam' }, 200],
    [{ use: 'other' }, 403, { 'sec-fetch-site': 'cross-site' }], [{ use: 'other', email: 'x'.repeat(5000) }, 413], [{ use: 'other' }, 415, { 'content-type': 'text/plain' }]])
    assert.equal((await saveFeedback(post(fields, headers), d))[0], status, JSON.stringify(fields).slice(0, 80));
  assert.equal(rows(d, 'signups').length + rows(d, 'feedback_daily').length, 0);
});
test('daily limit, and a database error is shown, not thrown', async () => {
  const d = d1(); d.db.exec("INSERT INTO feedback_daily VALUES ('2026-12-23', 'other', 500)");
  assert.equal((await saveFeedback(post({ use: 'other' }), d, new Date('2026-12-23T12:00:00Z')))[0], 429);
  assert.equal((await saveFeedback(post({ use: 'other' }), { prepare: () => { throw new Error('D1_ERROR'); } }))[0], 503);
});
test('the form offers exactly the answers the server accepts', () => {
  for (const page of ['home', 'docs', 'feedback']) assert.deepEqual([...render(page).matchAll(/name="use" value="(\w+)"/g)].map(m => m[1]), USES, page);
  assert.match(render('thanks', { message: '<b>' }), /&lt;b&gt;/); assert.ok(!render('privacy').includes('name="use"'));
});
