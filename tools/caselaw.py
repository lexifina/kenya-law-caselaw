"""Build/append kenya-law-caselaw (private): Supreme Court of Kenya decisions from the Court's own site
(supremecourt.judiciary.go.ke), one commit per decision on the day it was delivered (noon Africa/Nairobi).
Protected cases (children, sexual offences, family) are left out. Text: the PDF's own text layer; scans are held.
python -X utf8 -I caselaw.py
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pymupdf  # noqa: E402
from build import NOWIN, noon, slugify, trailers  # noqa: E402

W = Path(r'C:\Users\alany\Documents\kenya-law-work')
C = W / 'caselaw'
D = W / 'cache' / 'sck'
MON = {m: i for i, m in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august',
                                    'september', 'october', 'november', 'december'], 1)}
PROTECTED = re.compile(r'\b(?:child|children|minor|minors|sexual|defilement|defiled|rape|incest|custody|adoption|'
                       r'divorce|matrimonial|juvenile|gender[- ]based)\b', re.I)
_I = r'(?:[A-Z]{2,4}|(?:[A-Z]\.? ?){2,4})'
INITIALS = re.compile(r'^' + _I + r'\s*(?:&[^v]*?)?\s*(?:Vs?\.?|vs?\.?|versus)\s+' + _I + r'\b(?![a-z])')


def git(*a, check=True):
    r = subprocess.run(['git', '-C', str(C), *a], capture_output=True, text=True, encoding='utf-8', creationflags=NOWIN)
    if check and r.returncode:
        raise RuntimeError(f'git {a}: {r.stderr}')
    return r.stdout


def log(m):
    with open(W / 'progress.log', 'a', encoding='utf-8') as f:
        f.write(time.strftime('%H:%M:%S ') + 'caselaw: ' + m + '\n')


def ddate(t):
    import datetime as dt
    out = None
    for m in re.finditer(r'(\d{1,2})(?:st|nd|rd|th|ST|ND|RD|TH)?(?:\s+day\s+of)?\s+([A-Za-z]{3,9})\.?,?\s*((?:19|20)\d\d)', t):
        mon = next((v for k, v in MON.items() if k.startswith(m.group(2).lower()[:3])), None)
        try:
            out = dt.date(int(m.group(3)), mon, int(m.group(1))).isoformat() if mon else out
        except (TypeError, ValueError):
            pass
    return out


def pdf_text(b):
    doc = pymupdf.open(stream=b, filetype='pdf')
    out = []
    for pg in doc:
        H = pg.rect.height
        for bl in pg.get_text('blocks'):
            x0, y0, x1, y1, t = bl[:5]
            t = re.sub(r'[ \t\xa0]+', ' ', t).strip()
            if not t:
                continue
            if (y0 > H * 0.92 or y1 < H * 0.06) and (re.fullmatch(r'(?:Page\s*)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?', t, re.I)
                                                    or len(t) < 90 and re.search(r'SC\s+(?:Petition|Application|Reference)', t)):
                continue
            out.append(re.sub(r'\s*\n\s*', ' ', t))
    text = '\n\n'.join(out)
    return text, len(re.sub(r'\s+', '', text)), doc.page_count


def main():
    docs = json.loads((D / 'docs.json').read_text('utf-8'))
    links = json.loads((D / 'links.json').read_text('utf-8')) if (D / 'links.json').exists() else {}
    for m in json.loads((D / 'media.json').read_text('utf-8')):
        if m.get('mime_type') == 'application/pdf' and m.get('post'):
            links.setdefault(str(m['post']), [])
            if m['source_url'] not in links[str(m['post'])]:
                links[str(m['post'])].append(m['source_url'])
    tax = json.loads((D / 'tax.json').read_text('utf-8'))
    bp, hp = W / 'caselaw-built.json', W / 'caselaw-held.json'
    built = json.loads(bp.read_text('utf-8')) if bp.exists() else {}
    held = {}
    items = []
    for d in docs:
        sid = str(d['id'])
        if sid in built:
            continue
        title = html.unescape(re.sub(r'<[^>]+>', '', d['title']['rendered'])).strip()
        kinds = [tax.get(f'document_type:{x}', '') for x in d.get('document_type') or []]
        if re.search(r'media summary|summary', title, re.I) and not re.search(r'judg|ruling|opinion', title, re.I):
            continue
        if PROTECTED.search(title) or INITIALS.match(title):
            held[sid] = f'{title}: protected (child, sexual offence or family case, or parties anonymised)'
            continue
        when = ddate(title)
        if not when:
            held[sid] = f'{title}: no delivery date in the title'
            continue
        urls = [u for u in links.get(sid, []) if not re.search(r'media[-_ ]?summary', u, re.I)]
        if not urls:
            held[sid] = f'{title}: no decision PDF linked'
            continue
        u = urls[0]
        p = D / 'pdf' / u.rsplit('/', 1)[1]
        if not p.exists():
            held[sid] = f'{title}: PDF not fetched'
            continue
        b = p.read_bytes()
        try:
            text, n, pages = pdf_text(b)
        except Exception as e:  # noqa: BLE001
            held[sid] = f'{title}: unreadable PDF ({type(e).__name__})'
            continue
        if n < 400 * min(pages, 3):
            held[sid] = f'{title}: no text layer (scan): no OCR'
            continue
        if PROTECTED.search(text[:3000]) and re.search(r'Children Act|Sexual Offences Act', text[:6000]):
            held[sid] = f'{title}: protected (Children Act / Sexual Offences Act matter)'
            continue
        kind = (kinds[0] if kinds else '') or ('Judgment' if 'Judgment' in title else 'Ruling' if 'Ruling' in title else 'Decision')
        kind = 'Judgment' if kind.lower().startswith('judge') else kind
        if re.search(r'Advisory Opinion', title, re.I):
            kind = 'Advisory Opinion'
        bench = [tax.get(f'document_bench:{x}', '') for x in d.get('document_bench') or []]
        outcome = [tax.get(f'document_outcome:{x}', '') for x in d.get('document_outcome') or []]
        case = re.sub(r'\s*\((?:Judgment|Ruling|Advisory Opinion|Directions|Judgement)\).*$', '', title).strip()
        year = when[:4]
        stem = slugify(re.sub(r'\(.*?\)', '', case), 70) + '-' + when
        path = f'supreme-court/{year}/{stem}.md'
        head = [f'# {title}', '', f'Supreme Court of Kenya · {kind} · delivered {when}', '',
                f'Source: <{u}> (from <{d["link"]}>)', '']
        if bench:
            head += ['Bench: ' + '; '.join(x for x in bench if x), '']
        body = '\n'.join(head) + '---\n\n' + text.strip() + '\n'
        tr = {'Court': 'Supreme Court of Kenya', 'Kind': kind.lower(), 'Decided': when, 'Case': case,
              'Outcome': '; '.join(x for x in outcome if x) or None, 'Source': u, 'Source-sha256': hashlib.sha256(b).hexdigest(),
              'Source-record': d['link'], 'Source-status': "official (the Supreme Court of Kenya's own site)",
              'Text-source': 'typeset'}
        msg = f'{case}: {kind.lower()} of {when}\n\n{title}.\n\n{trailers(tr)}'
        items.append(dict(id=sid, date=when, path=path, body=body, msg=msg))
    hp.write_text(json.dumps(held, ensure_ascii=False, indent=1), 'utf-8')
    if not items:
        log(f'nothing new; held {len(held)}')
        return
    items.sort(key=lambda i: (i['date'], i['id']))
    parent = git('rev-parse', '--verify', '-q', 'refs/heads/main', check=False).strip()
    p = subprocess.Popen(['git', '-C', str(C), 'fast-import', '--quiet', '--done'], stdin=subprocess.PIPE,
                         creationflags=NOWIN)
    w = lambda s: p.stdin.write(s if isinstance(s, bytes) else s.encode('utf-8'))  # noqa: E731
    used = set()
    for n, it in enumerate(items, 1):
        path = it['path']
        k = 2
        while path in used:
            path = it['path'][:-3] + f'-{k}.md'
            k += 1
        used.add(path)
        w(f'commit refs/heads/main\nmark :{n}\n')
        dd = noon(it['date'])
        w(f'author Supreme Court of Kenya <supreme-court@kenya-law-caselaw.invalid> {dd}\n')
        w(f'committer Lexifina <kenya-law@lexifina.com> {dd}\n')
        m = it['msg'].encode('utf-8')
        w(f'data {len(m)}\n')
        w(m + b'\n')
        if n > 1:
            w(f'from :{n - 1}\n')
        elif parent:
            w(f'from {parent}\n')
        bb = it['body'].encode('utf-8')
        w(f'M 100644 inline {path}\ndata {len(bb)}\n')
        w(bb + b'\n\n')
        built[it['id']] = path
    w(b'done\n')
    p.stdin.close()
    if p.wait():
        raise RuntimeError('fast-import failed')
    bp.write_text(json.dumps(built, ensure_ascii=False, indent=1), 'utf-8')
    log(f'appended {len(items)} decisions; held {len(held)}')
    print(len(items), 'decisions;', len(held), 'held')


if __name__ == '__main__':
    main()
