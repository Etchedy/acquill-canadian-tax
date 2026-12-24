// Daily counts of tool calls: which tool, and which kind of app asked (usage_daily in schema.sql), and which
// area of tax it was about (topics_daily). Nothing else is kept: no questions, answers, IP addresses or times of day. `npm run usage` prints the last 14 days.
// /mcp/team (Richard's and Milo's own use) works the same and is counted apart, as "team-claude", "team-cursor"....
// Our own tests send the user agent "acquill-test/1.0" (curl: -A acquill-test/1.0), so they stay apart from real use.

// Claude's connector traffic comes from this Anthropic range (see DEPLOY-CLOUDFLARE.md). Looked at, never stored.
const fromAnthropic = ip => { const m = /^160\.79\.(\d+)\.\d+$/.exec(ip); return !!m && +m[1] >= 104 && +m[1] <= 111; };

export function clientName(headers) {
  const agent = (headers.get('user-agent') || '').toLowerCase();
  if (agent.includes('claude-code')) return 'claude-code';
  if (agent.includes('claude') || fromAnthropic(headers.get('cf-connecting-ip') || '')) return 'claude';
  if (agent.includes('openai') || agent.includes('chatgpt')) return 'chatgpt';
  if (agent.startsWith('team-')) return 'unknown'; // that prefix is ours (callerName)
  // Any other app: only the program's name from its user agent ("node", "python-httpx"), without version or details.
  return /^[a-z][a-z0-9._-]{0,29}(?=[/ ]|$)/.exec(agent)?.[0] || 'unknown';
}

// Which area of tax a call was about, worked out from what the tool was given. Only this word is kept, never the input.
const WORDS = [
  ['gst_hst', /\b(gst|hst|qst|excise|input tax credits?|itcs?|zero.rated|rc4022)\b/],
  ['payroll', /\b(payroll|t4a?|withholdings?|source deductions?|employers?|ei premiums?|standby charges?|taxable benefits?|t4001|t4130)\b/],
  ['corporate', /\b(corporat\w+|t2|ccpcs?|small business deduction|business limit|shareholders?|rdtoh|grip|sr&ed|sred|gifi|amalgamations?|holdco|section 85|t4012)\b/],
  ['personal', /\b(personal|individuals?|t1|t2125|rrsps?|rrifs?|tfsas?|fhsas?|principal residence|medical expenses?|tuition|child ?care|spous\w+|home office|employment expenses?|moving expenses?|self.employed|5000 g)\b/],
];
const byWords = text => WORDS.find(([, words]) => words.test(String(text).toLowerCase().replace(/[-_/.]+/g, ' ')))?.[0] || 'other';
function bySection(act, section) {
  if (act === 'excise_tax_act') return 'gst_hst';
  const n = parseInt(section, 10), within = (...ranges) => ranges.some(([a, b]) => n >= a && n <= b);
  if (act === 'income_tax_regulations') return within([100, 110]) ? 'payroll' : 'other';
  if (act !== 'income_tax_act') return 'other';
  if (within([15, 15], [84, 89], [123, 125], [129, 129], [157, 157])) return 'corporate';
  if (within([5, 8], [60, 64], [117, 122], [146, 146])) return 'personal';
  return within([153, 153]) ? 'payroll' : 'other';
}
const FIXED = { corporate_tax: 'corporate', corporate_rate_prorated: 'corporate', corporate_instalments: 'corporate', t2_deadlines: 'corporate', gifi_map: 'corporate',
  schedule_8: 'corporate', salary_vs_dividend: 'corporate', shareholder_loan_check: 'corporate', auto_benefit: 'payroll', engagement_letter: 'accounting_practice' };
const RATE_TOPICS = { corporate: 'corporate', payroll: 'payroll', personal: 'personal', dividends: 'personal' };

export function topicOf(tool, args = {}) {
  try {
    if (FIXED[tool]) return FIXED[tool];
    if (tool === 'tax_rates') return RATE_TOPICS[args.topic] || 'other';
    if (tool === 'cra_penalty_interest') return args.kind === 'T1' ? 'personal' : 'corporate';
    if (tool === 'get_legislation_section') return bySection(args.act, args.section);
    if (tool === 'search_tax') return byWords(args.query);
    if (tool === 'get_cra_publication') return byWords(args.url);
    const law = tool === 'get_document' && /^law:(\w+)\/(.+)$/.exec(args.document_id);
    return law ? bySection(law[1], law[2]) : 'other';
  } catch { return 'other'; }
}

// The name a call is counted under. Our own tests keep their name on either address.
export function callerName(headers, team) {
  const name = clientName(headers);
  return team && name !== 'acquill-test' ? 'team-' + name : name;
}

// Never lets a failed count fail the tool call.
export async function countCall(db, client, tool, topic = 'other', day = new Date().toISOString().slice(0, 10)) {
  try {
    await db.batch([
      db.prepare('INSERT INTO usage_daily (day, client, tool, calls) VALUES (?, ?, ?, 1) ON CONFLICT (day, client, tool) DO UPDATE SET calls = calls + 1').bind(day, client, tool),
      db.prepare('INSERT INTO topics_daily (day, client, topic, calls) VALUES (?, ?, ?, 1) ON CONFLICT (day, client, topic) DO UPDATE SET calls = calls + 1').bind(day, client, topic),
    ]);
  } catch (e) { console.warn('usage count skipped', String(e?.message || e)); }
}
