import test from 'node:test';
import assert from 'node:assert/strict';
import { callerName, clientName, countCall, topicOf } from '../src/usage.js';

const name = (agent, ip = '203.0.113.9') => clientName(new Headers({ 'user-agent': agent, 'cf-connecting-ip': ip }));

test('clientName keeps only the kind of app', () => {
  assert.equal(name('Claude-User/1.0'), 'claude');
  assert.equal(name('claude-code/2.1.0 (cli)'), 'claude-code');
  assert.equal(name('python-httpx/0.27', '160.79.106.12'), 'claude');
  assert.equal(name('python-httpx/0.27', '160.79.112.12'), 'python-httpx');
  assert.equal(name('openai-mcp/1.0.0'), 'chatgpt');
  assert.equal(name('node'), 'node');
  assert.equal(name('acquill-test/1.0'), 'acquill-test');
  assert.equal(name('someone@example.com'), 'unknown');
  assert.equal(clientName(new Headers()), 'unknown');
});

test('calls through /mcp/team are counted apart from everyone else', () => {
  const from = agent => new Headers({ 'user-agent': agent });
  assert.equal(callerName(from('Claude-User/1.0'), true), 'team-claude'); assert.equal(callerName(from('Claude-User/1.0'), false), 'claude');
  assert.equal(callerName(from('team-claude/1.0'), false).startsWith('team-'), false); // nobody else can count as us by name
  assert.equal(callerName(from('acquill-test/1.0'), true), 'acquill-test');
});

test('topicOf gives one area of tax and never the input', () => {
  for (const [tool, args, topic] of [
    ['search_tax', { query: 'small business deduction CCPC associated' }, 'corporate'], ['search_tax', { query: 'RRSP over-contribution' }, 'personal'],
    ['search_tax', { query: 'HST input tax credits on a car' }, 'gst_hst'], ['search_tax', { query: 'T4 taxable benefits' }, 'payroll'],
    ['search_tax', { query: 'Jane Doe v The Queen' }, 'other'], ['tax_rates', { topic: 'personal' }, 'personal'], ['tax_rates', { topic: 'cca' }, 'other'],
    ['get_legislation_section', { act: 'income_tax_act', section: '125(1)' }, 'corporate'], ['get_legislation_section', { act: 'excise_tax_act', section: '169' }, 'gst_hst'],
    ['get_document', { document_id: 'law:income_tax_act/118.2' }, 'personal'], ['get_document', { document_id: 'case:2020tcc1' }, 'other'],
    ['get_cra_publication', { url: 'https://www.canada.ca/en/revenue-agency/services/forms-publications/publications/t4012/t2-corporation.html' }, 'corporate'],
    ['gifi_map', { csv: 'x' }, 'corporate'], ['engagement_letter', {}, 'accounting_practice'], ['search_tax', undefined, 'other'], ['check_coverage', {}, 'other'],
  ]) assert.equal(topicOf(tool, args), topic, tool + ' ' + JSON.stringify(args));
});

test('a failed count never throws', async () => {
  await countCall({ prepare: () => { throw new Error('D1_ERROR'); } }, 'claude', 'search_tax');
});
