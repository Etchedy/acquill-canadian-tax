// Official sources kept beside the main index (library.sql): treaties, budgets, explanatory notes, letters' addresses. Also the whole
// store of the other countries' connectors. `db` is D1, or anything with prepare(sql).bind(...).all()/first().
const word = /[\p{L}\p{M}\p{N}]+/gu;
const low = s => (s || '').toLowerCase();
// Close enough to the index's porter stemming for counting which of the question's words a text holds.
const stem = w => low(w).replace(/(ies)$/, 'y').replace(/(ing|ed|es|s)$/, '');
const holds = (words, text) => { const have = new Set((low(text).match(word) || []).map(stem)); return words.filter(w => have.has(stem(w))).length; };

export class Library {
  constructor(db) { this.db = db; }

  // Best documents of the given kinds. Ranked and limited inside the full-text index, then grouped by document: one that holds more
  // of the question's words, above all in its title or heading, comes first.
  async search(words, kinds, limit = 5, { need = 1 } = {}) {
    const uniq = [...new Set(words.map(low))].slice(0, 16);
    if (!uniq.length) return [];
    const match = `kind : (${kinds.join(' OR ')}) AND {title text} : (${uniq.map(w => `"${w}"`).join(' OR ')})`;
    const { results } = await this.db.prepare(`SELECT p.doc_id, p.position, p.title AS heading, p.text, d.kind, d.title, d.citation, d.url, d.modified, d.retrieved, r.score
      FROM (SELECT rowid AS i, rank AS score FROM lib_search WHERE lib_search MATCH ? AND rank MATCH 'bm25(0.0, 4.0, 1.0)' ORDER BY rank LIMIT 250) r
      JOIN lib_parts p ON p.id = r.i JOIN lib_docs d ON d.id = p.doc_id ORDER BY r.score`).bind(match).all();
    const docs = new Map();
    for (const r of results) {
      const n = holds(uniq, r.heading + ' ' + r.text), score = r.score - 2.5 * n - 2 * holds(uniq, r.heading), d = docs.get(r.doc_id);
      if (!d) docs.set(r.doc_id, { ...r, best: score, n });
      else if (score < d.best) Object.assign(d, r, { best: score, n });
    }
    return [...docs.values()].filter(d => d.n >= need).sort((a, b) => a.best - b.best).slice(0, limit)
      .map(d => ({ id: d.doc_id, title: d.title, citation: d.citation || undefined, section: d.heading.includes(' > ') ? d.heading.slice(d.heading.indexOf(' > ') + 3) : undefined,
        source_url: d.url, publication_modified: d.modified, retrieved_at: d.retrieved, passage_index: d.position, matched_words: `${d.n}/${uniq.length}`,
        excerpt: excerpt(d.text, uniq) }));
  }

  async get(id) {
    const d = await this.db.prepare('SELECT * FROM lib_docs WHERE id=?').bind(id).first();
    if (!d) return null;
    const { results } = await this.db.prepare('SELECT position, title, text FROM lib_parts WHERE doc_id=? ORDER BY position').bind(id).all();
    let last = '';
    const text = results.map(p => {
      const h = p.title.includes(' > ') ? p.title.slice(p.title.indexOf(' > ') + 3) : '', head = h && h !== last ? `## ${h}\n` : '';
      last = h;
      return `${head}[passage ${p.position}] ${p.text}`;
    });
    return { ...d, passages: text };
  }

  async coverage() {
    const { results } = await this.db.prepare('SELECT kind, count(*) AS documents, max(retrieved) AS latest_retrieval FROM lib_docs GROUP BY kind').all();
    return Object.fromEntries(results.map(({ kind, ...r }) => [kind, r]));
  }
}

// About 700 characters around the part of the passage that holds most of the question's words.
export function excerpt(text, words, size = 700) {
  if (text.length <= size) return text;
  let best = 0, most = -1;
  for (let i = 0; i < text.length - size / 2; i += 150) {
    const n = holds(words, text.slice(i, i + size));
    if (n > most) { most = n; best = i; }
  }
  const from = best ? text.indexOf(' ', best) + 1 : 0;
  return (from ? '… ' : '') + text.slice(from, from + size).trim() + (from + size < text.length ? ' …' : '');
}
