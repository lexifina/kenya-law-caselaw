"""Parallel (3 in flight) download of the Supreme Court decision PDFs listed in cache/sck/media.json."""
import json, re, time, threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
W = Path(r'C:\Users\alany\Documents\kenya-law-work'); D = W / 'cache' / 'sck'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'}
tl = threading.local(); bad = [0]
def log(m):
    with open(W / 'progress.log', 'a', encoding='utf-8') as f: f.write(time.strftime('%H:%M:%S ') + 'sck2: ' + m + '\n')
def one(u):
    p = D / 'pdf' / u.rsplit('/', 1)[1]
    if p.exists() or (W / 'STOP').exists() or bad[0] > 5: return
    for a in range(4):
        time.sleep(1.0)
        try:
            s = getattr(tl, 's', None) or requests.Session(); tl.s = s
            r = s.get(u, headers=UA, timeout=(20, 300))
        except requests.RequestException as e:
            tl.s = None; time.sleep(10 * (a + 1)); continue
        if r.status_code in (403, 429): bad[0] += 1; log(f'{r.status_code}: backing off'); time.sleep(120); continue
        if r.status_code == 200 and r.content[:4] == b'%PDF':
            t = p.with_suffix('.part'); t.write_bytes(r.content); t.replace(p)
        return
media = json.loads((D / 'media.json').read_text('utf-8'))
urls = [m['source_url'] for m in media if m.get('mime_type') == 'application/pdf' and m.get('post')
        and not re.search(r'media[-_ ]?summary', m['source_url'], re.I)]
log(f'{len(urls)} pdfs')
with ThreadPoolExecutor(3) as ex: list(ex.map(one, urls))
log('DONE')
