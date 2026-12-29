# Putting 0.6.0 live (needs Richard's OK)

What it adds: tax treaties, federal budgets and Finance's explanatory notes, 40 more CRA pages (T4117/T1044, non-residents, charities,
SR&ED, disability, new housing...), links to 2,690 CRA letters from 2016 to December 2026 (number, title, date, sections and address only; the weeks of October 9 and 16, 2019 are missing), and searches that understand a whole question. Law search also reads fewer rows.
Question test (`tests/questions`, 34 questions): right source 23 -> 33, answer in the text 22 -> 33.

The data files are built on Richard's PC in `C:\Users\richg\acquill-canadian-tax-next\worker\build` (not in git): `cra-more.sqlite3`, `ca-library.sqlite3`, `ca-letters.sqlite3`.
D1's free plan writes 100,000 rows a day, so load over two or three days, tables first. Nothing changes for users until step 4.

From `worker/`:
1. `npx wrangler d1 execute acquill-tax-cra --remote --file library.sql`
2. Day 1: `python ../scripts/export_library.py build/ca-library.sqlite3 build/library.sql`, then `npx wrangler d1 execute acquill-tax-cra --remote --file build/library.sql`
3. Day 2: the CRA pages (`scripts/export_d1.py --db build/cra-more.sqlite3 --known known.json`, see its help) and the letters (`export_library.py build/ca-letters.sqlite3 ...`). A load that hits the limit can be run again with `--known`: it picks up what is missing.
4. `npm test`, `npm run deploy`, `npm run smoke`, then `python tests/questions/run.py ca https://tax.acquill.com/mcp` from the repo folder: expect 33 of 34.
5. After that: acquill.com's connector page, the registry (`server.json`), and Claude's directory text if it should mention treaties.

State on December 29, 2026: all three files are complete, 34 questions score 33 / 30 / 33 (right source / first / right answer), and 21 of 21 tests pass. `worker/build/ca3.sqlite3` is everything joined, for testing on the PC only. 18 older treaty texts are missing because treaty-accord.gc.ca did not answer.
