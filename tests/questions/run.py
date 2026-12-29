"""Ask a connector real tax questions and score what comes back.

  python tests/questions/run.py ca https://tax.acquill.com/mcp [--save out.json] [--show]

Each question names the official source an accountant would want (`source`, a pattern matched against the result's ID, citation, title
and address) and a fact that source must hold (`fact`). The question goes to the search tool as written, the way an AI often sends it.
  found   the right source is among the results
  first   it is the first result of its kind
  fact    the fact is in the text the connector returns for that source (search excerpt, or the document or section behind it)
`tool` questions call that tool directly and only score `fact`.
"""
import argparse, concurrent.futures as cf, json, re, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).parent


class Client:
    def __init__(self, url):
        self.url = url

    def call(self, name, args):
        body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}).encode()
        for attempt in range(3):
            try:
                r = urllib.request.Request(self.url, body, {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
                                                            'User-Agent': 'acquill-test', 'MCP-Protocol-Version': '2025-06-18'})
                out = json.load(urllib.request.urlopen(r, timeout=60))
                break
            except Exception as e:
                if attempt == 2:
                    return {'error': str(e)}
                time.sleep(2)
        if 'error' in out:
            return {'error': json.dumps(out['error'])}
        res = out['result']
        if res.get('isError'):
            return {'error': res['content'][0]['text'][:300]}
        return res.get('structuredContent') or json.loads(res['content'][0]['text'])


def label(r):
    return ' | '.join(str(r.get(k) or '') for k in ('id', 'citation', 'title', 'source_url'))


def ask(c, q):
    t = time.time()
    if q.get('tool'):
        text = json.dumps(c.call(q['tool'], q['args']), ensure_ascii=False)
        ok = all(re.search(f, text, re.I | re.S) for f in ([q['fact']] if isinstance(q['fact'], str) else q['fact']))
        return {'id': q['id'], 'found': ok, 'first': ok, 'fact': ok, 'ms': int((time.time() - t) * 1000), 'top': text[:160]}
    res = c.call('search_tax', {'query': q['q'], 'limit': 5})
    ms, hits, first, texts = int((time.time() - t) * 1000), [], False, []
    for part in res.get('sources', []):
        for i, r in enumerate(part.get('results', [])):
            if re.search(q['source'], label(r), re.I):
                hits.append(r)
                first = first or i == 0
    pat = re.compile(q['fact'], re.I | re.S)
    fact = any(pat.search(re.sub(r'\s+', ' ', r.get('excerpt') or '')) for r in hits)
    for r in ([] if fact else hits[:2]):
        start = 0
        for _ in range(12):  # read on, as an AI would, up to 12 windows
            d = c.call('get_document', {'document_id': r['id'], 'start': start, 'max_chars': 16000})
            texts.append(d.get('text') or '')
            if pat.search(re.sub(r'\s+', ' ', texts[-1])):
                fact = True
                break
            start = d.get('next_start_char')
            if not start:
                break
        if fact:
            break
    top = [f"{p.get('source')}:{(r.get('citation') or r.get('title') or '')[:60]}" for p in res.get('sources', []) for r in p.get('results', [])[:2]]
    return {'id': q['id'], 'found': bool(hits), 'first': first, 'fact': fact, 'ms': ms, 'top': res.get('error') or top}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('country'); p.add_argument('url'); p.add_argument('--save'); p.add_argument('--show', action='store_true'); p.add_argument('--jobs', type=int, default=3)
    a = p.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    qs = json.loads((HERE / f'{a.country}.json').read_text(encoding='utf-8'))
    c = Client(a.url)
    with cf.ThreadPoolExecutor(a.jobs) as pool:
        out = list(pool.map(lambda q: ask(c, q), qs))
    for q, r in zip(qs, out):
        if a.show or not r['fact']:
            print(f"{'ok  ' if r['fact'] else 'MISS'} found={int(r['found'])} first={int(r['first'])} fact={int(r['fact'])} {r['ms']:5} ms  {r['id']}: {q.get('q') or q['tool']}\n       {r['top']}")
    n, s = len(out), {k: sum(r[k] for r in out) for k in ('found', 'first', 'fact')}
    print(f"{a.country}: {n} questions. Right source found {s['found']}/{n}, first {s['first']}/{n}, answer in the text {s['fact']}/{n}. Median {sorted(r['ms'] for r in out)[n // 2]} ms")
    if a.save:
        Path(a.save).write_text(json.dumps({'when': time.strftime('%Y-%m-%d %H:%M'), 'url': a.url, 'scores': s, 'questions': n, 'results': out}, ensure_ascii=False, indent=1), encoding='utf-8')


main()
