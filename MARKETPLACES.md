# Claude and ChatGPT directory submission: status

Name: **Acquill Canadian Tax**. The original name ("Canadian Tax MCP by Acquill") broke OpenAI's rules: display
names are at most 30 characters and must not add "MCP", "MCP Server" or "Plugin". Claude accepts up to 100
characters; the same name is used on both. Requirements were re-checked against the official pages on
2026-11-08 (links below).

## Done in the code

| Requirement | Platform | Where |
|---|---|---|
| Every tool has a title | Claude | `server.py` |
| `readOnlyHint`, `destructiveHint`, `openWorldHint` explicit on every tool | both | `READ` in `server.py` |
| Streamable HTTP endpoint at `/mcp`, no authentication | both | `server.py` |
| Tool names short, plain verbs, narrow accurate descriptions | both | `server.py` |
| Actionable errors (`source_unavailable` with detail, never a bare 500) | Claude | `server.py`, `service.py` |
| Documentation page with tools, limits and five example prompts (the Claude form no longer asks for prompts; OpenAI's review cases still do) | both | `/docs` |
| Privacy, terms and support pages | both (terms: OpenAI) | `/privacy`, `/terms`, `/support` |
| Domain verification file | OpenAI | `/.well-known/openai-apps-challenge` (from `OPENAI_APPS_CHALLENGE`) |
| AI clients' origins accepted (an over-strict Origin check rejects Claude) | Claude | `allowed_origins` in `server.py` |
| Logo: Acquill icon, square 512 px PNG and SVG | both | `assets/icon.png`, `assets/icon.svg` |
| Five positive and three negative review cases | OpenAI | `marketplace/review-cases.json` |
| Package: `plugin.json` + `mcp.json` ZIP and a Claude worksheet | OpenAI / Claude | `scripts/package_marketplaces.py` |
| Hosting: Cloudflare Worker (free plan) with the CRA index in D1, refreshed monthly by GitHub Actions; same output as the Python server on 9 live pages | both | `worker/`, `DEPLOY-CLOUDFLARE.md`, `.github/workflows/refresh-cra-index.yml` |
| Tests: 53 unit/contract tests; live check of all seven tools against CRA, Justice Canada and A2AJ, on both the Python server and the Worker | both | `tests/`, `scripts/smoke.py`, `worker/test/smoke.mjs` (both PASS 2026-12-04, local) |
| MCP Inspector `tools/list`: 7 tools, every one titled, `readOnlyHint: true`, `destructiveHint: false` | Claude | run 2026-12-04 against the local server |
| Acquill's own data, not only pass-through: `tax_rates` (dated, prorated rates table) and the curated CRA passage index | both (review risk below) | `rates.py`, `worker/src/rates.js` |

## Still needed, in order

1. **Deploy** to `https://tax.acquill.com` on Cloudflare's free plan (see `DEPLOY-CLOUDFLARE.md`). Needs a sign-in to the
   Cloudflare account that holds acquill.com (`npx wrangler login`).
2. **Public contact and operator: set.** Operator "Acquill", contact support@acquill.com (in `worker/wrangler.jsonc` and the
   packaging script). Check that Cloudflare Email Routing delivers `support@` to a monitored inbox.
3. **Test in Claude**: Settings, Connectors, Add custom connector, `https://tax.acquill.com/mcp`; call every tool.
   Also `npx @modelcontextprotocol/inspector --cli https://tax.acquill.com/mcp --transport http --method tools/list`.
4. **Test in ChatGPT**: developer mode, add the custom MCP server, run all five positive and three negative cases.
5. **Record a demo video** of the deployed connector working in ChatGPT (OpenAI requires `demo_recording_url`;
   Claude does not accept video).
6. **Build the packages**:
   `python scripts/package_marketplaces.py --base-url https://tax.acquill.com --demo-url <video>`.
7. **OpenAI**: verify the individual or business in platform.openai.com organization settings; upload the ZIP
   at platform.openai.com/plugins (With MCP); put the domain token in `OPENAI_APPS_CHALLENGE`; fix scan findings;
   submit for review.
8. **Claude**: needs a paid claude.ai plan (Pro or higher; on Team/Enterprise an Owner). claude.ai/directory/manage,
   Submit new, MCP connector; paste the worksheet's fields; answer the Data handling step (see the risk below).

## Claude's submission form (re-read 2026-12-04)
claude.ai/directory/manage, Submit new, MCP connector. It asks for: the `https://` URL; tools are synced from the server
(fix any flagged missing title or annotation first); server name (<= 100 characters), one-liner (<= 200), description
(<= 2,000), 1-5 categories, documentation URL, privacy policy URL, support contact, icon, URL slug (permanent once
published); reads/writes and what users need before connecting; company name, website, contact; authentication
(`none` is supported by default); data handling (your own API / a partner's proxied with permission / a third party's
you don't control; personal health data; sponsored content); confirmation that every tool was run (Inspector or a custom
connector); seven compliance acknowledgements. No example-prompt count for connectors (that is for MCP Apps). Listings
go up as Community after an automated scan; some get human review. Escalation: mcp-review@anthropic.com.

## Biggest review risk: third-party data

Both directories prefer services over the publisher's own APIs. OpenAI rejects "pass-through intermediary"
connectors; Claude asks whether the API is yours, proxied with permission, or a third party's. CRA, Justice
Canada and A2AJ aren't Acquill's. The listing should lead with what Acquill adds (its own CRA index and passage
search, combined search across three sources, coverage reporting, citation-safe paragraph extraction), and
`RIGHTS.md` should be settled first: Crown copyright reuse terms for CRA and Justice Laws, and A2AJ's terms for
commercial reuse. Neither directory requires a tax-advice disclaimer, but the terms and docs already say the
service is research material, not individualized advice.

## Sources

- Claude: https://claude.com/docs/connectors/building/submission, …/review-criteria, …/testing,
  …/authentication, https://claude.com/docs/directory/publish,
  https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy
- OpenAI: https://developers.openai.com/plugins/deploy/submission,
  https://developers.openai.com/plugins/plugin-guidelines, https://developers.openai.com/plugins/build/plugins
