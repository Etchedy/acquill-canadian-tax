-- The CRA index in Cloudflare D1. Each publication's text blocks are rows of `blocks`; `passages` is a
-- full-text index over them (external content, kept in step by the triggers), searched with bm25.
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,
  url TEXT UNIQUE NOT NULL,
  title TEXT,
  modified TEXT,
  retrieved TEXT,
  hash TEXT
);
CREATE TABLE IF NOT EXISTS blocks (
  id INTEGER PRIMARY KEY,
  doc_id TEXT NOT NULL,
  position INTEGER NOT NULL,
  title TEXT,
  text TEXT NOT NULL,
  UNIQUE (doc_id, position)
);
CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(title, text, content='blocks', content_rowid='id', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS blocks_ai AFTER INSERT ON blocks BEGIN
  INSERT INTO passages(rowid, title, text) VALUES (new.id, new.title, new.text);
END;
CREATE TRIGGER IF NOT EXISTS blocks_ad AFTER DELETE ON blocks BEGIN
  INSERT INTO passages(passages, rowid, title, text) VALUES ('delete', old.id, old.title, old.text);
END;

-- Federal tax law (Income Tax Act, Excise Tax Act, Income Tax Regulations) from Justice Canada's XML on GitHub, loaded
-- by scripts/laws_d1.py. One row per section wording: in_force_from is when it came into force, in_force_to when a
-- newer wording replaced it (NULL = current). The text is in law_parts (split under D1's statement limit).
CREATE TABLE IF NOT EXISTS law_files (
  act TEXT PRIMARY KEY,
  sha TEXT,
  consolidated TEXT,
  last_amended TEXT,
  checked TEXT,
  earliest_consolidation TEXT,
  sections INTEGER
);
CREATE TABLE IF NOT EXISTS law_sections (
  act TEXT NOT NULL,
  section TEXT NOT NULL,
  in_force_from TEXT NOT NULL,
  in_force_to TEXT,
  consolidated TEXT,
  heading TEXT,
  marginal_note TEXT,
  history TEXT,
  repealed INTEGER,
  hash TEXT,
  parts INTEGER,
  PRIMARY KEY (act, section, in_force_from)
);
CREATE TABLE IF NOT EXISTS law_parts (
  act TEXT NOT NULL,
  section TEXT NOT NULL,
  in_force_from TEXT NOT NULL,
  part INTEGER NOT NULL,
  text TEXT NOT NULL,
  UNIQUE (act, section, in_force_from, part)
);
CREATE VIRTUAL TABLE IF NOT EXISTS law_search USING fts5(text, content='law_parts', content_rowid='rowid', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS law_parts_ai AFTER INSERT ON law_parts BEGIN
  INSERT INTO law_search(rowid, text) VALUES (new.rowid, new.text);
END;
CREATE TRIGGER IF NOT EXISTS law_parts_ad AFTER DELETE ON law_parts BEGIN
  INSERT INTO law_search(law_search, rowid, text) VALUES ('delete', old.rowid, old.text);
END;

-- What the weekly check found: CRA pages the stored rates came from (date modified), and the T4127 payroll tables.
CREATE TABLE IF NOT EXISTS watch (
  key TEXT PRIMARY KEY,
  value TEXT,
  checked TEXT
);

-- Tool calls per day by tool and kind of app (src/usage.js). Counts only: no questions, answers or IP addresses.
CREATE TABLE IF NOT EXISTS usage_daily (
  day TEXT NOT NULL,
  client TEXT NOT NULL,
  tool TEXT NOT NULL,
  calls INTEGER NOT NULL,
  PRIMARY KEY (day, client, tool)
) WITHOUT ROWID;
-- The same calls by area of tax (corporate, personal, payroll, gst_hst, accounting_practice, other). Only the area is kept.
CREATE TABLE IF NOT EXISTS topics_daily (
  day TEXT NOT NULL,
  client TEXT NOT NULL,
  topic TEXT NOT NULL,
  calls INTEGER NOT NULL,
  PRIMARY KEY (day, client, topic)
) WITHOUT ROWID;

-- The form on the public pages (src/feedback.js): answers counted per day, and the emails of people who agreed to get mail.
CREATE TABLE IF NOT EXISTS feedback_daily (
  day TEXT NOT NULL,
  use TEXT NOT NULL,
  answers INTEGER NOT NULL,
  PRIMARY KEY (day, use)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS signups (
  email TEXT PRIMARY KEY,
  use TEXT NOT NULL,
  day TEXT NOT NULL,
  consented_at TEXT NOT NULL,
  consent TEXT NOT NULL
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS signups_day ON signups (day);
