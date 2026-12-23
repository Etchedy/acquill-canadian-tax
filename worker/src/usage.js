// Daily counts of tool calls: which tool, and which kind of app asked (usage_daily in schema.sql). Nothing else is
// kept: no questions, answers, IP addresses or times of day. `npm run usage` prints the last 14 days.
// Our own tests send the user agent "acquill-test/1.0" (curl: -A acquill-test/1.0), so they stay apart from real use.

// Claude's connector traffic comes from this Anthropic range (see DEPLOY-CLOUDFLARE.md). Looked at, never stored.
const fromAnthropic = ip => { const m = /^160\.79\.(\d+)\.\d+$/.exec(ip); return !!m && +m[1] >= 104 && +m[1] <= 111; };

export function clientName(headers) {
  const agent = (headers.get('user-agent') || '').toLowerCase();
  if (agent.includes('claude-code')) return 'claude-code';
  if (agent.includes('claude') || fromAnthropic(headers.get('cf-connecting-ip') || '')) return 'claude';
  if (agent.includes('openai') || agent.includes('chatgpt')) return 'chatgpt';
  // Any other app: only the program's name from its user agent ("node", "python-httpx"), without version or details.
  return /^[a-z][a-z0-9._-]{0,29}(?=[/ ]|$)/.exec(agent)?.[0] || 'unknown';
}

// Never lets a failed count fail the tool call.
export async function countCall(db, client, tool, day = new Date().toISOString().slice(0, 10)) {
  try {
    await db.prepare('INSERT INTO usage_daily (day, client, tool, calls) VALUES (?, ?, ?, 1) ON CONFLICT (day, client, tool) DO UPDATE SET calls = calls + 1')
      .bind(day, client, tool).run();
  } catch (e) { console.warn('usage count skipped', String(e?.message || e)); }
}
