// The "how do you use it?" question and the optional email signup on the public pages (form text: scripts/build_worker_pages.py).
// Kept: a daily count per answer (feedback_daily) and, only when someone types an email and ticks the consent box, a row in
// `signups`. No IP address or browser details. `npm run feedback` and `npm run signups` print them.
export const USES = ['own_personal_tax', 'own_business_tax', 'client_work', 'company_finance_team', 'building_software', 'other'];
export const CONSENT = '2026-12-23'; // the wording shown beside the checkbox; change it here and in the page builder together
const MAX_BODY = 4096, MAX_ANSWERS_A_DAY = 500, MAX_SIGNUPS_A_DAY = 100;
const EMAIL = /^[^\s@<>"',;:()[\]\\]{1,64}@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$/;

// Our pages send no referrer, so browsers post the form with "Origin: null"; Sec-Fetch-Site says where it really came from.
function fromOurPage(request, url) {
  const site = request.headers.get('sec-fetch-site');
  if (site) return site === 'same-origin';
  const origin = request.headers.get('origin');
  return !origin || origin === url.origin;
}

// Returns [status, message] to show on the page.
export async function saveFeedback(request, db, now = new Date()) {
  const url = new URL(request.url), retry = 'Something went wrong and nothing was saved. Please try again later.';
  if (!fromOurPage(request, url)) return [403, 'Please send this from the form on this page.'];
  if (!(request.headers.get('content-type') || '').startsWith('application/x-www-form-urlencoded')) return [415, 'Please use the form on this page.'];
  if (+(request.headers.get('content-length') || 0) > MAX_BODY) return [413, 'That was too long.'];
  const body = await request.text();
  if (body.length > MAX_BODY) return [413, 'That was too long.'];
  const form = new URLSearchParams(body), use = form.get('use') || '', email = (form.get('email') || '').trim().toLowerCase();
  if (form.get('website')) return [200, 'Thank you.']; // a field people can't see: only bots fill it in
  if (use && !USES.includes(use)) return [400, 'Please pick one of the answers.'];
  if (!use && !email) return [400, 'Please pick an answer or enter an email address.'];
  if (email && (email.length > 254 || !EMAIL.test(email))) return [400, 'That email address does not look right. Nothing was saved.'];
  if (email && form.get('consent') !== 'yes') return [400, 'To get emails, please also tick the box that says you agree. Nothing was saved.'];
  const day = now.toISOString().slice(0, 10);
  try {
    const { n } = await db.prepare('SELECT coalesce(sum(answers), 0) AS n FROM feedback_daily WHERE day = ?').bind(day).first();
    const signups = email ? (await db.prepare('SELECT count(*) AS n FROM signups WHERE day = ?').bind(day).first()).n : 0;
    if (n >= MAX_ANSWERS_A_DAY || signups >= MAX_SIGNUPS_A_DAY) return [429, 'The form is busy today and nothing was saved. Please try again tomorrow.'];
    const writes = [];
    if (use) writes.push(db.prepare('INSERT INTO feedback_daily (day, use, answers) VALUES (?, ?, 1) ON CONFLICT (day, use) DO UPDATE SET answers = answers + 1').bind(day, use));
    // Signing up twice changes nothing and says the same, so the form can't be used to find out who is on the list.
    if (email) writes.push(db.prepare('INSERT INTO signups (email, use, day, consented_at, consent) VALUES (?, ?, ?, ?, ?) ON CONFLICT (email) DO NOTHING').bind(email, use, day, now.toISOString(), CONSENT));
    await db.batch(writes);
  } catch (e) { console.warn('feedback not saved', String(e?.message || e)); return [503, retry]; }
  return [200, email ? 'Thank you. You are on the list.' : 'Thank you. Your answer was counted.'];
}
