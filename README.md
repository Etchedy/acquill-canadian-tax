# Acquill Canadian Tax

A free Canadian tax research connector (MCP server) by [Acquill](https://acquill.com/canadian-tax-connector), an AI agent that prepares work for Canadian accounting firms in their own programs. Hosted at https://tax.acquill.com/mcp (no sign-in).

A read-only remote MCP server for Canadian tax research. One HTTPS `/mcp` endpoint serves ChatGPT and Claude. No companion skill, model API key, CanLII key, or taxpayer account is required.

It is deployed at https://tax.acquill.com/mcp (Streamable HTTP, read-only, no sign-in). Releases are tagged `vX.Y.Z`; see GitHub Releases for what changed.

## Use it as a plugin (Cursor / Grok Build and other Agent Plugins clients)

This repository is an [Agent Plugin](https://agent-plugins.org): `plugin.json` is the manifest and `mcp.json` points to the hosted server (`streamable-http`, https://tax.acquill.com/mcp). Nothing to configure: no API key, no variables, no sign-in.

- Install from the marketplace once listed, or copy this folder to `~/.cursor/plugins/local/acquill-canadian-tax` to try it locally.
- Any other MCP client: add `https://tax.acquill.com/mcp` as a remote (Streamable HTTP) server.
- Try: "What is Ontario's small business rate for a December 31, 2026 year-end?", "Find Tax Court cases on the s. 84.1 surplus stripping rule", "Show s. 18(1)(h) of the Income Tax Act as it read on 2022-01-01".

## What is implemented

| Tool | Behaviour |
| --- | --- |
| `search_tax` | Searches selected CRA publications and A2AJ cases/federal laws; returns bounded excerpts, source IDs, dates and citations. |
| `get_document` | Retrieves a selected result with character continuation; judgments support numbered paragraphs plus adjacent context when numbering is available. |
| `get_cra_passages` | Retrieves CRA passage blocks with surrounding context. |
| `get_cra_publication` | Reads a known CRA HTML URL directly, including publications outside the search index. |
| `get_legislation_section` | Reads a section or schedule of the Income Tax Act, Excise Tax Act or Income Tax Regulations from Justice Canada's consolidated XML on GitHub, current or as worded on a past date (`as_of`, since early 2021). |
| `check_coverage` | Reports the actual CRA index and live A2AJ dataset date ranges. |
| `tax_rates` | Acquill's stored, dated rates: federal and every province's and territory's corporate rates and business limits prorated by day over a taxation year, CCA classes, dividend gross-ups, and CRA's T4127 payroll tables (personal brackets for every province, CPP, EI); source pages are checked weekly and `look_up` says when to read the source instead. |

Default court search covers TCC, FCA, FC and SCC. Specify other dataset codes from `check_coverage` when needed. A2AJ is accessed through its documented REST API; there is no dependency on a second MCP installation.

The server enforces query/window limits, deduplication, source distinctions, supported filters, source failure reporting, restricted outbound hosts, no redirects, capped retrieval sizes, bounded HTTP concurrency, retry/backoff and a bounded in-memory cache. CRA search prioritizes passages containing all terms before broadening; known tax abbreviations expand when needed. `thorough` mode adds expanded A2AJ queries. Embedded MCP instructions guide reading, citations and checking contrary interpretations. Those instructions guide the client model; they cannot force the model to obey or independently prove that all relevant authorities were considered.

## Local setup (Python 3.11+)

```sh
python -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/canadian-tax-index --max-pages 150
.venv/bin/canadian-tax-mcp
```

On Windows use `.venv\Scripts\python.exe` and the corresponding Scripts executables. The server listens on `http://127.0.0.1:8000/mcp`. `GET /health` reports index state. An empty CRA index is reported explicitly, not silently represented as no relevant guidance.

In a second terminal:

```sh
.venv/bin/pytest -q
.venv/bin/python scripts/smoke.py
```

Alternatively `python scripts/smoke.py --start-server` starts and stops the server itself. Live checks require network access and a populated CRA index. `verification/` contains results from this build; it does not prove deployment or host-client review.

## HTTPS deployment

Requires Docker Compose, a public host, and a domain whose DNS points to that host. Review the public policy pages and upstream data permissions before public release.

1. Copy `.env.example` to `.env` and set the real domain, support email, and certificate email.
2. `docker compose build`
3. `docker compose run --rm app canadian-tax-index --db /app/data/cra.sqlite3 --max-pages 150`
4. `docker compose up -d`
5. Verify `https://YOUR_DOMAIN/health`, `/privacy`, `/terms`, `/support`, and the MCP endpoint `/mcp`.
6. Run `python scripts/smoke.py --url https://YOUR_DOMAIN/mcp` from a machine outside the host.

Caddy provisions TLS. The app is unprivileged and only the reverse proxy exposes public ports. The database persists in `tax-data`. Add platform/WAF per-client rate limits and monitoring before directory launch. No OAuth is needed for this public-data-only implementation; private taxpayer integrations would need a separate authenticated design.

Refresh the index by rerunning step 3. Configure a host scheduler for weekly refreshes if desired; none is activated by this source package. The crawler respects robots.txt, limits pages/depth and spaces requests. It records an ingestion report alongside the database; monitor failures. Existing documents are retained on failed refreshes with their original retrieval dates. They are not silently described as fresh. Removed pages are not automatically deleted from the index.

## Coverage and limitations

- CRA: selected **English HTML** income-tax folios, the GST/HST memoranda series and the main guides (T2 T4012, payroll T4001, benefits T4130, RC4110, slips RC4120/RC4157, T4044, T4037, T4002, T4036, T4068, T4013, RC4022, RC4027, RC4058, T4032, RC4082; list in `ingest.py`). Not all CRA content, rulings, technical interpretations, forms or PDFs. See ingestion seeds and actual coverage. French CRA search explicitly reports outside coverage.
- Legislation search: A2AJ federal legislation/regulations. Official section lookup: current English ITA/ETA only. **No historical/as-of version resolver.** Document date filters are not tax-year filters.
- Courts: A2AJ's actual current dataset coverage, without a hardcoded 2003 cutoff. Results are unofficial copies with source/licence metadata. No citator, certified completeness, or automatic determination that a decision remains good law. A2AJ search exposes no documented pagination; narrow queries/dates instead.
- Query language can be English or French for A2AJ; coverage varies. CRA passages use synthetic block indices, not official paragraph numbers.
- Source text remains untrusted evidence. The server never executes retrieved instructions, but a client model still needs its normal prompt-injection defences.
- Public clients and upstream services receive the search text necessary for their work. Do not send SINs, tax returns, or confidential client facts.

## Publishing

Run `scripts/package_marketplaces.py` with real publisher URLs to generate the ChatGPT upload ZIP and Claude submission worksheet. There is no skills directory. Read `MARKETPLACES.md` before submitting. Public directory acceptance is a separate review process and is not guaranteed.

The code is open source under the MIT licence (`LICENSE`). Third-party judgments, legislation and CRA content are not covered by it and keep their own terms. The release archive intentionally contains no bulk source-text database. Review `DATA_SOURCES.md` before operating a public or commercial service.

## Weekly check (hosted copy)

`.github/workflows/weekly-tax-check.yml` runs every day on GitHub's servers and updates the D1 database behind
tax.acquill.com: changed sections of the three tax laws (`scripts/laws_d1.py`, from Justice Canada's XML on GitHub), the
dates of the CRA pages the stored rates came from, and CRA's T4127 payroll tables (`scripts/weekly_check.py`). A changed
rate page makes `tax_rates` answer `look_up` and opens an issue here; update `rates.py` (and `freshness.WATCHED`), then run
`python scripts/build_worker_rates.py` and deploy. `refresh-cra-index.yml` still rebuilds the CRA search index every Sunday.
