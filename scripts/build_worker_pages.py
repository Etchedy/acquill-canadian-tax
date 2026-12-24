"""Generate worker/src/pages.js from the Python server's public pages, so both servers show the same text.

The hosted (Cloudflare) copy differs in one paragraph: where upstream requests are cached. Run after changing
public_pages.py:  python scripts/build_worker_pages.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
CONTACT = 'CONTACT@PLACEHOLDER.INVALID'
os.environ['SUPPORT_EMAIL'] = CONTACT
os.environ['PUBLIC_URL'] = 'https://placeholder.invalid'
from canadian_tax_mcp import public_pages  # noqa: E402

CACHE_LOCAL = ('<p>The application stores a local index of public CRA content. It does not intentionally persist users\' tool arguments '
               'or conversations. An in-memory cache holds upstream request parameters and responses; entries stop being reused after '
               'their TTL, normally one hour (30 minutes for official statutory sections), and are removed on later eviction or process '
               'restart. This is not a promise of immediate deletion at expiry.</p>')
CACHE_HOSTED = ('<p>The service is hosted on Cloudflare Workers and stores an index of public CRA content in Cloudflare D1. It does not '
                'intentionally persist users\' tool arguments or conversations. It keeps daily counts of how often each tool is used and by which '
                'app (for example Claude or ChatGPT), and of the area of tax (such as corporate, personal, payroll or GST/HST), without questions, answers or IP addresses. Upstream requests (including search terms sent to A2AJ) '
                'and their responses can be held in the Worker\'s memory and Cloudflare\'s cache for up to one hour (30 minutes for '
                'official statutory sections) so repeated requests are not re-sent. This is not a promise of immediate deletion at expiry.</p>')

FORM_PRIVACY = ('<p>The form on this site is separate from the connector and optional. Answers to "What do you use it for?" are kept as daily totals. '
                'If you enter an email address and agree, we keep the address, your answer and when you agreed, and use them only to email you about the '
                'connector and Acquill and to understand who uses it. We do not sell them or give them to other companies for their own use. '
                f'To unsubscribe or have them deleted, email <a href="mailto:{CONTACT}">{CONTACT}</a>. We cannot link an email address to use of the connector.</p>')
USES = (('own_personal_tax', 'My own personal taxes'), ('own_business_tax', "My own business's taxes"),
        ('client_work', 'Client work (accounting, bookkeeping, tax or law)'), ('company_finance_team', "My employer's finance or tax work"),
        ('building_software', 'Building software or an AI tool'), ('other', 'Something else'))
# Consent wording: CASL needs who is asking, why, how to reach them and that consent can be withdrawn. Its date is CONSENT in feedback.js.
FORM = ('<section id="feedback"><h2>What do you use it for?</h2><form method="post" action="/feedback">'
        '<fieldset><legend>Pick one. It helps us decide what to add next.</legend>'
        + ''.join(f'<label><input type="radio" name="use" value="{k}"> {v}</label>' for k, v in USES) + '</fieldset>'
        '<label for="email"><strong>Email for updates</strong> (optional)</label><input id="email" type="email" name="email" maxlength="254" autocomplete="email">'
        '<label><input type="checkbox" name="consent" value="yes"> Yes, Meralvox Inc. (Acquill) may email me occasional news about this connector and Acquill. '
        'I can unsubscribe at any time.</label>'
        '<p class="off" aria-hidden="true"><label>Leave this empty <input name="website" tabindex="-1" autocomplete="off"></label></p>'
        '<button type="submit">Send</button>'
        f'<p><small>Meralvox Inc., 193 Ryerson Road, Oakville, Ontario L6H 4P7, <a href="mailto:{CONTACT}">{CONTACT}</a>. See <a href="/privacy">Privacy</a>. '
        'Please do not enter tax details here.</small></p></form></section>')
FORM_STYLE = ('fieldset{border:0;padding:0;margin:0 0 1rem}form label{display:block;margin:.35rem 0}#email{font:inherit;padding:.4rem;width:100%;max-width:24rem;box-sizing:border-box}'
              'button{font:inherit;padding:.5rem 1.4rem;border:0;border-radius:6px;background:#136650;color:#fff;cursor:pointer}'
              '.off{position:absolute;left:-9999px}.message{padding:.6rem 1rem;border-left:4px solid #136650;background:#eef5f2}</style>')

pages = {}
for name in ('home', 'docs', 'privacy', 'terms', 'support'):
    page = public_pages.render(name)
    if name == 'privacy':
        assert CACHE_LOCAL in page, 'privacy text changed: update CACHE_LOCAL'
        page = page.replace(CACHE_LOCAL, CACHE_HOSTED + FORM_PRIVACY)
    if name in ('home', 'docs'):
        page = page.replace('</style>', FORM_STYLE).replace('</main>', FORM + '</main>')
    pages[name] = page
home = pages['home']
start, end = home.index('<h1>'), home.index('</main>')
pages['not_found'] = home[:start] + '<h1>Page not found</h1><p>See <a href="/docs">Documentation</a>. The MCP endpoint is <code>/mcp</code>.</p>' + home[end:]
pages['not_found'] = pages['not_found'].replace('<title>Canadian tax sources, together', '<title>Page not found')

def own_page(title, body):
    return (home[:start] + body + home[end:]).replace('<title>Canadian tax sources, together', f'<title>{title}')
pages['feedback'] = own_page('Feedback', '<h1>Feedback</h1><!--message-->' + FORM)
pages['thanks'] = own_page('Thank you', '<h1>Feedback</h1><!--message--><p><a href="/">Back to Acquill Canadian Tax</a></p>')

out = ROOT / 'worker' / 'src' / 'pages.js'
out.write_text(f'''// Generated by scripts/build_worker_pages.py from src/canadian_tax_mcp/public_pages.py. Do not edit by hand.
const PAGES = {json.dumps(pages, indent=1, ensure_ascii=False)};
const CONTACT = {json.dumps(CONTACT)};
const DRAFT = '<p><strong>Development preview. This service is not publicly launched.</strong></p>';
const escape = s => s.replace(/[&<>"']/g, c => ({{'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;'}})[c]);

export function render(page, {{ contact = '', live = false, message = '' }} = {{}}) {{
  let html = PAGES[page];
  if (contact) html = html.split(CONTACT).join(escape(contact));
  else html = html.split(`<a href="mailto:${{CONTACT}}">${{CONTACT}}</a>`).join('Support contact not yet configured.');
  if (!(contact && live)) html = html.replace('<main>', '<main>' + DRAFT);
  return html.replace('<!--message-->', message ? `<p class="message" role="status">${{escape(message)}}</p>` : '');
}}
''', encoding='utf-8')
print('wrote', out.relative_to(ROOT), {k: len(v) for k, v in pages.items()})
