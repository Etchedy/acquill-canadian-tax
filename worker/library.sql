-- Official sources beside the main index: treaties, budgets, explanatory notes, rulings, guidance. `kind` is searchable, so one kind
-- can be picked inside the full-text index, before the limit. porter: "treaties" finds "treaty".
CREATE TABLE IF NOT EXISTS lib_docs (id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, citation TEXT, url TEXT NOT NULL, modified TEXT, retrieved TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS lib_parts (id INTEGER PRIMARY KEY, doc_id TEXT NOT NULL, position INTEGER NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS lib_parts_doc ON lib_parts (doc_id, position);
CREATE VIRTUAL TABLE IF NOT EXISTS lib_search USING fts5(kind, title, text, content='lib_parts', content_rowid='id', tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS lib_parts_ai AFTER INSERT ON lib_parts BEGIN INSERT INTO lib_search(rowid, kind, title, text) VALUES (new.id, new.kind, new.title, new.text); END;
CREATE TRIGGER IF NOT EXISTS lib_parts_ad AFTER DELETE ON lib_parts BEGIN INSERT INTO lib_search(lib_search, rowid, kind, title, text) VALUES ('delete', old.id, old.kind, old.title, old.text); END;
