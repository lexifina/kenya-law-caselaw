"""Supreme Court of Kenya (supremecourt.judiciary.go.ke, WordPress): decisions list (sck_document) + their PDFs."""
import json, re, time, html
from pathlib import Path
import requests
W = Path(r'C:\Users\alany\Documents\kenya-law-work')
D = W / 'cache' / 'sck'; (D / 'pdf').mkdir(parents=True, exist_ok=True)
B = 'https://supremecourt.judiciary.go.ke'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'}
def log(m):
    with open(W / 'progress.log', 'a', encoding='utf-8') as f: f.write(time.strftime('%H:%M:%S ') + 'sck: ' + m + '\n')
def get(u, **kw):
    if (W / 'STOP').exists(): raise SystemExit
    for a in range(5):
        time.sleep(1.0)
        try:
            r = requests.get(u, headers=UA, timeout=180, **kw)
        except requests.RequestException as e:
            log(f'retry {a} {type(e).__name__}'); time.sleep(20 * (a + 1)); continue
        if r.status_code in (403, 429): log(f'{r.status_code} {u}: stopping'); raise SystemExit
        return r
    raise SystemExit
def all_of(path, fields):
    out, p = [], 1
    while True:
        r = get(B + '/wp-json/wp/v2/' + path, params={'per_page': 100, 'page': p, '_fields': fields})
        if r.status_code != 200: break
        j = r.json()
        if not j: break
        out += j
        if p >= int(r.headers.get('X-WP-TotalPages', 1)): break
        p += 1
    return out
def main():
    docs = all_of('sck_document', 'id,date,slug,link,title,document_type,document_year,document_outcome,document_bench,class_list')
    media = all_of('media', 'id,date,source_url,post,title,mime_type')
    tax = {}
    for t in ['document_type', 'document_year', 'document_outcome', 'document_bench']:
        for x in all_of(t, 'id,name,slug'): tax[f'{t}:{x["id"]}'] = x['name']
    (D / 'docs.json').write_text(json.dumps(docs, ensure_ascii=False), 'utf-8')
    (D / 'media.json').write_text(json.dumps(media, ensure_ascii=False), 'utf-8')
    (D / 'tax.json').write_text(json.dumps(tax, ensure_ascii=False), 'utf-8')
    log(f'{len(docs)} documents, {len(media)} media')
    bypost = {}
    for m in media:
        if m.get('mime_type') == 'application/pdf' and m.get('post'): bypost.setdefault(m['post'], []).append(m['source_url'])
    links = {}
    for d in docs:
        urls = bypost.get(d['id'])
        if not urls:
            r = get(d['link'])
            urls = list(dict.fromkeys(u for u in re.findall(r'href="([^"]+\.pdf)"', r.text) if '/wp-content/uploads/' in u))
            urls = [html.unescape(u) for u in urls]
        links[d['id']] = urls
        for u in urls:
            p = D / 'pdf' / u.rsplit('/', 1)[1]
            if p.exists(): continue
            r = get(u)
            if r.status_code == 200 and r.content[:4] == b'%PDF': p.write_bytes(r.content)
            else: log(f'pdf {r.status_code} {u}')
    (D / 'links.json').write_text(json.dumps(links, ensure_ascii=False, indent=0), 'utf-8')
    log('DONE')
main()
