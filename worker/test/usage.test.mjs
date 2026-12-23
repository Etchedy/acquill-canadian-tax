import test from 'node:test';
import assert from 'node:assert/strict';
import { clientName, countCall } from '../src/usage.js';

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

test('a failed count never throws', async () => {
  await countCall({ prepare: () => { throw new Error('D1_ERROR'); } }, 'claude', 'search_tax');
});
