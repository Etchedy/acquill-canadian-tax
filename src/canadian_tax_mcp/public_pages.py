"""Public information pages. Operator must review against the actual hosting configuration."""
import html
import os
from .core import NAME

def render(page):
    contact=html.escape(os.getenv('SUPPORT_EMAIL',''))
    support=f'<a href="mailto:{contact}">{contact}</a>' if contact else 'Support contact not yet configured.'
    draft='' if contact and os.getenv('PUBLIC_URL') else '<p><strong>Development preview. This service is not publicly launched.</strong></p>'
    pages={
      'home':('Canadian tax sources, together', '''<p>Search selected CRA guidance, federal legislation, and Canadian court decisions supplied by A2AJ. Read source passages with citations and coverage information.</p>
      <p>This is a free public research connector by <a href="https://acquill.com">Acquill</a>, an AI agent that prepares work for Canadian accounting firms in their own programs. It is not affiliated with the Canada Revenue Agency, Justice Canada, the courts, OpenAI, Anthropic, or A2AJ.</p>
      <p>The remote MCP endpoint is <code>/mcp</code>. No sign-in or API key is required. Seven research tools search sources, retrieve documents and CRA passages, read known CRA publication URLs and statutory sections, check coverage, and give dated tax rates; twelve calculators (the same math as Acquill's free tax tools) work out corporate tax, salary vs dividend, CCA, instalments, deadlines, penalties and more.</p>
      <p>CRA coverage is selected English HTML publications. Sections of the Income Tax Act, Excise Tax Act and Income Tax Regulations come from Justice Canada's consolidated English text, current or as they read on a past date back to early 2021. A2AJ supplies unofficial court decisions; coverage varies. The connector does not verify subsequent judicial treatment or guarantee complete research.</p>
      <p>Listed in Claude's connectors directory, the <a href="https://registry.modelcontextprotocol.io/v0/servers?search=com.acquill.tax">official MCP Registry</a> (com.acquill.tax/canadian-tax) and <a href="https://glama.ai/mcp/connectors/com.acquill.tax/canadian-tax">Glama</a>.</p>
      <p>Example: “Find CRA guidance, legislation and tax cases about interest deductibility. Read the relevant passages, cite sources, and identify coverage and tax-year limitations.”</p>'''),
      'docs':('Documentation', '''<p>Connect any MCP client to <code>/mcp</code> on this host (Streamable HTTP, no sign-in or API key). In Claude: find Acquill Canadian Tax in the connectors directory, or Settings, Connectors, Add custom connector. In ChatGPT: a custom MCP server in developer mode.</p>
      <h2>Tools</h2><p>All nineteen tools are read-only. The seven research tools only reach public sources; the twelve calculators work on the figures you give them inside the service and reach nothing else.</p><h3>Research</h3><ul>
      <li><strong>search_tax</strong> (Search Canadian tax sources): CRA guidance, A2AJ court decisions and federal legislation (the Income Tax Act, Excise Tax Act and Income Tax Regulations by section); returns excerpts, IDs and citations.</li>
      <li><strong>get_document</strong> (Read a source document): bounded text of a case, law or CRA result, with continuation offsets and optional paragraph ranges.</li>
      <li><strong>get_cra_passages</strong> (Read CRA passages with context): a CRA search hit with the passages around it.</li>
      <li><strong>get_legislation_section</strong> (Read an official statutory section): a section or schedule of the Income Tax Act, Excise Tax Act or Income Tax Regulations from Justice Canada's consolidated XML, current or as worded on a past date (since early 2021).</li>
      <li><strong>get_cra_publication</strong> (Read a CRA publication by URL): a known Canada.ca CRA HTML page in English or French.</li>
      <li><strong>check_coverage</strong> (Check source coverage and freshness): CRA index size and dates, the tax-law consolidations loaded, and A2AJ court and legislation coverage.</li>
      <li><strong>tax_rates</strong> (Tax rates in force, by date): Acquill's own dated table of federal, provincial and territorial corporate rates and business limits prorated by day over a taxation year, CCA class rates, dividend gross-ups, annual personal tax (federal and provincial brackets, basic personal amounts, surtaxes, dividend tax credits, CPP and RRSP figures for the tax year) and CRA's T4127 payroll withholding tables, each with its source; source pages are checked daily and it says when to read the source instead.</li></ul>
      <h3>Calculators</h3><p>Estimates from published rules and the stored rates, not advice: each answer says what it leaves out.</p><ul>
      <li><strong>corporate_tax</strong> (Corporate tax for a small business (CCPC)): federal and provincial tax on active business income for a taxation year, small business deduction and its grind, rates prorated by day.</li>
      <li><strong>salary_vs_dividend</strong> (Salary vs dividend for an owner-manager): the mix of salary and dividends that leaves the owner the most cash (or costs the least for a set amount), with personal tax, CPP and corporate tax.</li>
      <li><strong>cca_schedule</strong> (CCA schedule for one asset): capital cost allowance year by year for one asset, with the half-year rule, the Accelerated Investment Incentive, immediate expensing, vehicle caps and a sale.</li>
      <li><strong>schedule_8</strong> (Schedule 8 CCA for every class): the T2 Schedule 8 for a year, class by class, with recapture and terminal losses.</li>
      <li><strong>auto_benefit</strong> (Automobile standby charge and operating benefit): the taxable benefit for an employer-provided car.</li>
      <li><strong>gifi_map</strong> (Trial balance to GIFI): maps a trial balance (CSV text) to GIFI codes, checks it balances, and builds the GIFI import file.</li>
      <li><strong>corporate_rate_prorated</strong> (Prorated corporate tax rate): combined federal and provincial rates for a taxation year that spans a rate change.</li>
      <li><strong>corporate_instalments</strong> (Corporate tax instalments): monthly or quarterly instalments under the three CRA methods and their due dates.</li>
      <li><strong>t2_deadlines</strong> (T2 filing and payment deadlines): the T2, balance-due, instalment, slip and GST/HST dates for a year-end.</li>
      <li><strong>cra_penalty_interest</strong> (CRA late-filing penalty and interest): the late-filing penalty and arrears interest at the prescribed rates, T2 or T1.</li>
      <li><strong>shareholder_loan_check</strong> (Shareholder loan s.15(2) check): whether a shareholder loan is income under subsection 15(2), the repayment deadline, and the s.80.4 benefit.</li>
      <li><strong>engagement_letter</strong> (Engagement letter template): a draft engagement letter for bookkeeping, compilation (CSRS 4200), T2, T1 and advisory work, with an AI-use clause.</li></ul>
      <h2>Example prompts</h2><ol>
      <li>Find CRA guidance and tax court decisions about the deductibility of interest on money borrowed to invest. Quote the key passages with links.</li>
      <li>Read Income Tax Act section 18(1)(h) and explain what it covers, citing the current consolidated text.</li>
      <li>What does the CRA say about claiming home office expenses for employees? Read the relevant guidance and list the conditions.</li>
      <li>Which courts and date ranges does this connector cover, and how current is its CRA index?</li>
      <li>An Ontario CCPC has an October 31, 2026 year-end. What small business rate applies for the year, prorated for any change?</li>
      <li>What did Income Tax Act section 125 say on January 1, 2022?</li>
      <li>My Ontario corporation will earn $200,000 in 2026. What mix of salary and dividends leaves me the most cash?</li>
      <li>Here is my trial balance as CSV. Map it to GIFI codes and give me the file to import into my T2 software.</li></ol>
      <h2>Limits</h2><p>CRA search covers selected English HTML publications (income tax folios, GST/HST memoranda and the main CRA guides); stored rates cover federal and provincial corporate rates, CCA classes, dividends, annual personal tax for 2026 (Quebec: brackets only; 2027: federal only until the provinces publish) and payroll tables (other credits and special rates are read from the source); calculators give estimates for common cases and say what they leave out; PDFs and taxpayer accounts are not supported. Statutory wordings before early 2021 are not stored, and consolidated text leaves out application provisions. A2AJ copies are unofficial. Results are research material, not individualized tax, accounting or legal advice.</p>'''),
      'privacy':('Privacy', f'''<p>Acquill operates this public-source research connector. Contact: {support}</p>
      <p>The connector receives tool arguments sent by your AI client, including searches, citations, filters, selected passages and the figures or text given to the calculators (worked out inside the service and not sent anywhere else). It does not require an account and does not access CRA taxpayer accounts, returns or payment information. Do not send social insurance numbers, confidential taxpayer details or other sensitive personal information.</p>
      <p>Search terms and requested citations are sent to A2AJ when using its search and document tools. Requests to CRA and GitHub (Justice Canada's published law files) retrieve public materials. Those services and your AI client process data under their own policies.</p>
      <p>The application stores a local index of public CRA content. It does not intentionally persist users' tool arguments or conversations. An in-memory cache holds upstream request parameters and responses; entries stop being reused after their TTL, normally one hour (30 minutes for official statutory sections), and are removed on later eviction or process restart. This is not a promise of immediate deletion at expiry.</p>
      <p>Network and hosting providers can process IP addresses and operational/security metadata. For the service at tax.acquill.com, Cloudflare keeps technical logs of requests for up to 7 days, and the daily counts, which hold nothing about you, are kept for as long as the connector runs. We use what is sent only to answer the request, keep the service running and see how much it is used, and we don't sell it. Your ChatGPT or Claude conversation is managed by that provider, independently of this connector.</p>
      <p>You can stop at any time by removing the connector from your AI app. To ask what we hold or have something deleted, email {support}.</p>'''),
      'terms':('Terms of use', f'''<p>Acquill Canadian Tax provides public-source research tools, not individualized tax, accounting or legal advice. Users remain responsible for checking facts, authoritative texts, applicable dates, amendments and subsequent case treatment.</p>
      <p>Coverage may be incomplete and services may be unavailable. CRA statements are administrative guidance. A2AJ copies are unofficial; original sources and source-specific licence restrictions remain applicable. Access through this service does not grant rights to republish or commercially exploit third-party materials.</p>
      <p>Use the service lawfully. Do not submit confidential taxpayer information, attempt unauthorized access, or overload the service. Acquill may limit access to preserve availability. No guarantee of accuracy, availability, completeness or fitness for a particular purpose is made, to the extent permitted by applicable law.</p>
      <p>Questions: {support}</p>'''),
      'support':('Support', f'<p>Contact Acquill: {support}</p><p>For a problem, include the tool name, approximate time, and public citation or source URL. Omit confidential taxpayer details. Report incorrect extraction, outdated coverage, licensing concerns and security issues through this contact.</p>'),
    }
    title,body=pages[page]
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)} — {NAME}</title>
    <style>body{{font:17px/1.65 system-ui,sans-serif;max-width:780px;margin:4rem auto;padding:0 24px;color:#16352d}}nav{{display:flex;flex-wrap:wrap}}nav a{{margin-right:20px;color:#136650}}h1{{line-height:1.2}}small{{color:#596760}}</style>
    <header><strong>{NAME}</strong><nav><a href="/">About</a><a href="/docs">Documentation</a><a href="/privacy">Privacy</a><a href="/terms">Terms</a><a href="/support">Support</a><a href="https://acquill.com">Acquill</a></nav></header><main>{draft}<h1>{html.escape(title)}</h1>{body}</main></html>'''
