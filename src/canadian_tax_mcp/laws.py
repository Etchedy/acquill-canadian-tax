"""Federal tax law from Justice Canada's own XML (2026-12-17).

laws-lois.justice.gc.ca now sits behind a browser check, so pages can't be read from a server. Justice Canada publishes
the same consolidated Acts and regulations as XML on GitHub (github.com/justicecanada/laws-lois-xml, Open Government
Licence - Canada), updated about monthly, with every past consolidation in the file's history (back to February 2021).
This module turns one of those files into one plain-text entry per section, with the dates the XML gives:
  - in_force_from: the section's lastAmendedDate (the day its current wording came into force);
  - consolidated: the file's current-date (the consolidation the text was taken from).
"""
from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET

REPO = 'justicecanada/laws-lois-xml'
RAW = 'https://raw.githubusercontent.com/' + REPO + '/{ref}/{path}'
LIMS = '{http://justice.gc.ca/lims}'

# act key -> (file in the repo, short code, title, page on the Justice Laws site, A2AJ citation)
ACTS = {
    'income_tax_act': ('eng/acts/I-3.3.xml', 'I-3.3', 'Income Tax Act',
                       'https://laws-lois.justice.gc.ca/eng/acts/I-3.3/', 'RSC 1985, c 1 (5th Supp)'),
    'excise_tax_act': ('eng/acts/E-15.xml', 'E-15', 'Excise Tax Act',
                       'https://laws-lois.justice.gc.ca/eng/acts/E-15/', 'RSC 1985, c E-15'),
    'income_tax_regulations': ('eng/regulations/C.R.C.,_c._945.xml', 'C.R.C., c. 945', 'Income Tax Regulations',
                               'https://laws-lois.justice.gc.ca/eng/regulations/C.R.C.,_c._945/', 'CRC, c 945'),
}

# Elements that start a new line of their own (a numbered provision or a block inside one).
BLOCK = {'Subsection', 'Paragraph', 'Subparagraph', 'Clause', 'Subclause', 'Subsubclause', 'Definition', 'Provision',
         'FormulaGroup', 'Formula', 'FormulaDefinition', 'FormulaParagraph', 'ContinuedSectionSubsection',
         'ContinuedParagraph', 'ContinuedSubparagraph', 'ContinuedClause', 'ContinuedSubclause', 'ContinuedDefinition',
         'ContinuedFormulaParagraph', 'List', 'Item', 'TableGroup', 'row', 'Oath', 'ReadAsText'}
INLINE = {'Text', 'FormulaText', 'FormulaTerm', 'DefinedTermEn', 'DefinedTermFr', 'Emphasis', 'XRefExternal', 'XRefInternal'}
SKIP = {'Label', 'HistoricalNote', 'Footnote', 'FootnoteRef', 'ImageGroup', 'Repealed-hidden'}


def _text(el) -> str:
    """Inline text of an element (references, defined terms and emphasis kept as plain words)."""
    out = []
    if el.text:
        out.append(el.text)
    for child in el:
        tag = child.tag
        if tag in ('FootnoteRef', 'Footnote', 'HistoricalNote'):
            pass
        elif tag in BLOCK:
            pass  # rendered as its own line by the caller
        elif tag in ('Label', 'TitleText'):
            out.append(' ' + _text(child) + ' ')
        else:
            out.append(_text(child))
        if child.tail:
            out.append(child.tail)
    return re.sub(r'\s+', ' ', ''.join(out))


def _has_block(el) -> bool:
    return any(c.tag in BLOCK or _has_block(c) for c in el if c.tag not in SKIP)


def _lines(el, depth: int, lines: list) -> None:
    """One line per provision, indented by depth: [marginal note], then label and its own text; nested provisions follow."""
    pad = '  ' * depth
    if el.tag == 'row':
        cells = [_text(c).strip() for c in el.iter() if c.tag == 'entry']
        if any(cells):
            lines.append(pad + ' | '.join(cells))
        return
    note = el.find('MarginalNote')
    if note is not None and _text(note).strip():
        lines.append(pad + '[' + _text(note).strip() + ']')
    label = el.find('Label')
    head = (label.text.strip() + ' ') if label is not None and label.text else ''
    own = []
    if el.text and el.text.strip():
        own.append(el.text.strip())

    def flush():
        nonlocal own, head
        if own or head.strip():
            lines.append(pad + (head + ' '.join(own)).strip())
        own, head = [], ''

    for child in el:
        if child.tag in SKIP or child.tag == 'MarginalNote':
            continue
        if child.tag in BLOCK:
            flush()
            _lines(child, depth + 1, lines)
        elif child.tag not in INLINE and _has_block(child):
            flush()
            for c in child:
                if c.tag in SKIP:
                    continue
                if c.tag in BLOCK or _has_block(c):
                    _lines(c, depth + 1, lines)
                elif _text(c).strip():
                    lines.append('  ' * (depth + 1) + _text(c).strip())
        else:
            t = _text(child).strip()
            if t:
                own.append(t)
    flush()


def _history(sec) -> str:
    items = [re.sub(r'\s+', ' ', ''.join(i.itertext())).strip() for i in sec.iter('HistoricalNoteSubItem')]
    items = [i for i in items if i and not i.startswith('[NOTE: Application provisions')]
    # Only the section's own history notes (not every nested one) would be ideal; nested ones are short and useful.
    return '; '.join(dict.fromkeys(items))


def parse(xml: bytes) -> dict:
    """{'consolidated': YYYY-MM-DD, 'last_amended': ..., 'sections': [{section, heading, marginal_note, text, ...}]}"""
    root = ET.fromstring(xml)
    meta = {'consolidated': root.get(LIMS + 'current-date') or '', 'last_amended': root.get(LIMS + 'lastAmendedDate') or '',
            'title': '', 'sections': []}
    short = root.find('.//Identification/ShortTitle')
    if short is None:
        short = root.find('.//Identification/LongTitle')
    if short is not None:
        meta['title'] = _text(short).strip()
    body = root.find('Body')
    if body is None:
        return meta
    seen = set()
    levels: dict = {}

    def walk(parent):
        for el in parent:
            if el.tag == 'Heading':
                lvl = int(el.get('level') or 9)
                if lvl <= 3:  # Part, Division, Subdivision; lower headings are topic titles
                    lab, title = (el.findtext('Label') or '').strip(), _text(el.find('TitleText')).strip() if el.find('TitleText') is not None else ''
                    levels[lvl] = ' - '.join(x for x in (lab, title) if x)
                    for k in [k for k in levels if k > lvl]:
                        del levels[k]
            elif el.tag == 'Section':
                label = (el.findtext('Label') or '').strip()
                if not label or label in seen:
                    continue
                seen.add(label)
                lines: list = []
                note = el.find('MarginalNote')
                _lines(el, 0, lines)
                text = '\n'.join(l for l in lines if l.strip())
                meta['sections'].append({
                    'section': label, 'heading': ' > '.join(levels[k] for k in sorted(levels)), 'marginal_note': _text(note).strip() if note is not None else '',
                    'text': text, 'history': _history(el),
                    'in_force_from': el.get(LIMS + 'lastAmendedDate') or el.get(LIMS + 'inforce-start-date') or '',
                    'repealed': bool(re.match(r'^\S+\s+\[Repealed', text)),
                })
            elif el.tag in ('Part', 'Division', 'Subdivision', 'Group', 'Body'):
                walk(el)

    walk(body)
    # Schedules (the CCA classes in the Regulations, the GST/HST exempt and zero-rated supplies in the ETA), one entry
    # each, keyed like "schedule-ii". Amendments not yet in force and related provisions are left out.
    for sch in root.findall('Schedule'):
        if sch.get('id') in ('NifProvs', 'RelatedProvs'):
            continue
        lab = (sch.findtext('.//ScheduleFormHeading/Label') or '').strip()
        m = re.match(r'(?i)^SCHEDULES?\s*([IVXLC0-9.]*)', lab)
        if not m:
            continue
        key = 'schedule' + ('-' + m.group(1).lower() if m.group(1) else '')
        if key in seen:
            continue
        seen.add(key)
        title = _text(sch.find('.//ScheduleFormHeading/TitleText')).strip() if sch.find('.//ScheduleFormHeading/TitleText') is not None else ''
        lines: list = [lab + (' - ' + title if title else '')]
        for child in sch:
            if child.tag in ('ScheduleFormHeading',) or child.tag in SKIP:
                continue
            if child.tag in BLOCK or _has_block(child):
                _lines(child, 0, lines)
            elif _text(child).strip():
                lines.append(_text(child).strip())
        text = '\n'.join(l for l in lines if l.strip())
        meta['sections'].append({'section': key, 'heading': 'Schedules', 'marginal_note': title, 'text': text,
                                 'history': _history(sch), 'in_force_from': sch.get(LIMS + 'lastAmendedDate') or sch.get(LIMS + 'inforce-start-date') or '',
                                 'repealed': False})
    return meta


def digest(sec: dict) -> str:
    return hashlib.sha256('\x1f'.join([sec['heading'], sec['marginal_note'], sec['text'], sec['history']]).encode()).hexdigest()[:32]


# --- Local copy for the Python server (the Acquill app's bundled connector) ------------------------------------------
# The XML is downloaded from GitHub into a cache folder and refreshed when a week has passed and the file changed.
# A dated lookup (as_of) uses the last consolidation on or before that day from the file's history.

import json as _json
import os as _os
import threading as _threading
import time as _time
from functools import lru_cache as _lru_cache
from pathlib import Path as _Path

API = 'https://api.github.com/repos/' + REPO
WEEK_S = 7 * 86400
_lock = _threading.Lock()


def cache_dir() -> _Path:
    d = _os.environ.get('ACQUILL_TAX_LAWS_DIR')
    if not d:
        from . import freshness
        d = str(freshness.home().parent / 'laws')
    p = _Path(d)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _client():
    import httpx
    return httpx.Client(headers={'User-Agent': 'AcquillCanadianTaxMCP/0.4 (+tax law from github.com/justicecanada/laws-lois-xml)'},
                        follow_redirects=True, timeout=60)


def _commits(client, act: str) -> list:
    """[(sha, commit date)] newest first, cached for a week."""
    f = cache_dir() / f'{act}.commits.json'
    if f.exists() and _time.time() - f.stat().st_mtime < WEEK_S:
        return _json.loads(f.read_text(encoding='utf-8'))
    out, page = [], 1
    while page <= 5:
        r = client.get(f'{API}/commits', params={'path': ACTS[act][0], 'per_page': 100, 'page': page})
        r.raise_for_status()
        batch = r.json()
        out += [(c['sha'], c['commit']['committer']['date'][:10]) for c in batch]
        if len(batch) < 100:
            break
        page += 1
    f.write_text(_json.dumps(out), encoding='utf-8')
    return out


def _file(client, act: str, sha: str) -> _Path:
    f = cache_dir() / f'{act}@{sha[:12]}.xml'
    if not f.exists():
        r = client.get(RAW.format(ref=sha, path=ACTS[act][0]))
        r.raise_for_status()
        tmp = f.with_suffix('.part')
        tmp.write_bytes(r.content)
        tmp.replace(f)
    return f


@_lru_cache(maxsize=4)
def _parsed(path: str) -> dict:
    meta = parse(_Path(path).read_bytes())
    meta['by_section'] = {s['section']: s for s in meta['sections']}
    return meta


def load(act: str, as_of: str = '') -> tuple:
    """(parsed file, sha, note). Current: the newest file (checked weekly; the last download is used when offline)."""
    with _lock, _client() as client:
        state_f = cache_dir() / f'{act}.current.json'
        state = _json.loads(state_f.read_text(encoding='utf-8')) if state_f.exists() else {}
        note = ''
        if not as_of:
            if not state or _time.time() - state.get('checked', 0) >= WEEK_S:
                try:
                    sha = _commits(client, act)[0][0]
                    _file(client, act, sha)
                    old = state.get('sha')
                    state = {'sha': sha, 'checked': _time.time()}
                    state_f.write_text(_json.dumps(state), encoding='utf-8')
                    for stale in cache_dir().glob(f'{act}@*.xml'):  # keep the current file and dated ones asked for
                        if old and stale.name.startswith(f'{act}@{old[:12]}') and old != sha:
                            stale.unlink(missing_ok=True)
                except Exception as e:
                    if not state:
                        raise
                    note = f'could not check for a newer consolidation ({type(e).__name__}); using the copy from {_time.strftime("%Y-%m-%d", _time.localtime(state["checked"]))}'
            sha = state['sha']
            return _parsed(str(_file(client, act, sha))), sha, note
        # Dated: the newest commit whose consolidation date is on or before as_of (commits land a few weeks after it).
        history = _commits(client, act)
        for sha, when in history:
            if when > _add_days(as_of, 60):
                continue
            meta = _parsed(str(_file(client, act, sha)))
            if meta['consolidated'] and meta['consolidated'] <= as_of:
                return meta, sha, ''
        return None, '', f'no stored consolidation on or before {as_of} (history starts {history[-1][1] if history else "?"})'


def _add_days(day: str, n: int) -> str:
    import datetime as _dt
    return (_dt.date.fromisoformat(day) + _dt.timedelta(days=n)).isoformat()
