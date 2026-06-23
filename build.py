#!/usr/bin/env python3
"""Build PAD 6701 module pages from cached Canvas JSON + downloaded assets."""
import json, re, html, os

J = lambda f: json.load(open(f))
modules   = J('_modules.json')
pages     = {p['url']: p for p in J('_pages.json')}
asn_by_id = {str(a['id']): a for a in J('_assignments.json')}
disc_by_id= {str(d['id']): d for d in J('_discussions.json')}
img_man   = J('_img_manifest.json')      # full url -> local path
file_man  = J('_file_manifest.json')     # fid(str) -> {name,path}

# fileid -> local image path (from img manifest urls)
img_by_fid = {}
for url, path in img_man.items():
    m = re.search(r'/files/(\d+)', url)
    if m: img_by_fid[m.group(1)] = path

# page slug -> module index (1..14), and item-id -> (modidx, kind, ref)
slug2mod, item2mod = {}, {}
asn_id2mod, disc_id2mod = {}, {}
content_mods = [m for m in modules if m['name'].startswith('Module ')]
def modnum(m):
    mm = re.match(r'Module (\d+)', m['name']); return int(mm.group(1))
content_mods.sort(key=modnum)
for m in content_mods:
    n = modnum(m)
    for it in m.get('items', []):
        if it.get('type') == 'Page' and it.get('page_url'):
            slug2mod[it['page_url']] = n
        if it.get('type') == 'Assignment' and it.get('content_id'):
            asn_id2mod[str(it['content_id'])] = n
        if it.get('type') == 'Discussion' and it.get('content_id'):
            disc_id2mod[str(it['content_id'])] = n
        if it.get('id'):
            item2mod[str(it['id'])] = n

# stale Canvas assignment ids -> current assignment id (instructor's outdated links)
ASN_ALIAS = {'8955974': '9166582',  # old "Final Report" -> current Final Report
             '8955971': '8955967'}  # bad "Data Exercise 6" -> current DE6

# Canvas module id -> module number (for whole-module navigation links)
mod_id2num = {str(m['id']): modnum(m) for m in content_mods}

SHORT = {
 1:'Intro to Data & Project',2:'Data Management',3:'Descriptive Statistics',
 4:'Viz – Mapping Data',5:'Viz – Amounts & Proportions',6:'Viz – Uncertainty',
 7:'Simple Regression',8:'Viz – Relationships',9:'Data Science & QA/QC',
 10:'Multiple Regression',11:'Viz – Comparisons',12:'Data-Driven Decisions',
 13:'Buffer Week',14:'Summary'}
TAG = {1:'DE1',2:'DE2',3:'DE3',4:'GP1',5:'DE4',6:'GP2',7:'',8:'GP3',
       9:'DE5',10:'GA1',11:'DE6',12:'',13:'GA2',14:'Final'}

# ---- CSS (shared design system, lifted from index.html + content extras) ----
CSS = open('index.html').read()
CSS = CSS[CSS.find('<style>')+7 : CSS.find('</style>')]
CONTENT_CSS = """
/* Canvas-imported content */
.cbody{font-size:16px}
.cbody img{max-width:100%;height:auto;border-radius:var(--r);margin:var(--sm) 0;box-shadow:var(--shadow-sm)}
.cbody h2{font-size:20px;margin-top:var(--xl);margin-bottom:var(--sm);padding-left:var(--md);border-left:4px solid var(--accent)}
.cbody h3{font-size:17px}
.cbody h4{font-size:15px}
.cbody table{font-size:14px}
.cbody pre{background:var(--surface-alt);border:1px solid var(--border);border-radius:var(--r);padding:var(--md);overflow-x:auto;font-family:var(--mono);font-size:13px;margin-bottom:var(--md)}
.cbody code{font-family:var(--mono);font-size:.9em;background:var(--surface-alt);padding:1px 5px;border-radius:4px}
.cbody pre code{background:none;padding:0}
.cbody blockquote{border-left:3px solid var(--accent);padding-left:var(--md);margin:var(--md) 0;color:var(--muted)}
.cbody iframe{max-width:100%;border:1px solid var(--border);border-radius:var(--r)}
.item{margin-bottom:var(--2xl);scroll-margin-top:var(--lg)}
.item-head{display:flex;align-items:center;gap:var(--sm);flex-wrap:wrap;margin-bottom:var(--md);padding-bottom:var(--sm);border-bottom:2px solid var(--border)}
.item-head h2{margin:0;padding:0;border:none;font-size:24px}
.kind{font-family:var(--mono);font-size:10px;font-weight:500;letter-spacing:.05em;text-transform:uppercase;padding:3px 8px;border-radius:4px}
.kind-page{background:var(--surface-alt);color:var(--muted)}
.kind-asn{background:rgba(255,201,4,.22);color:#7C5E00}
.kind-disc{background:rgba(37,99,235,.12);color:#1D4ED8}
.linklist{list-style:none;padding-left:0}
.linklist li{margin-bottom:var(--sm)}
.linklist a{display:block;background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--accent);border-radius:var(--r);padding:var(--sm) var(--md);text-decoration:none;font-size:15px;box-shadow:var(--shadow-sm);transition:transform .1s,box-shadow .1s}
.linklist a:hover{transform:translateX(2px);box-shadow:var(--shadow)}
.linklist .ext::after{content:' ↗';color:var(--muted);font-size:12px}
.dl-file{display:inline-flex;align-items:center;gap:6px;background:var(--surface);border:1px solid var(--border);border-radius:var(--r);padding:8px 14px;font-size:14px;text-decoration:none;font-family:var(--mono);box-shadow:var(--shadow-sm);margin:2px 0}
.dl-file:hover{background:var(--surface-alt)}
.dl-file::before{content:'↓';color:var(--accent-dk);font-weight:700}
.asn-meta{display:flex;gap:var(--md);flex-wrap:wrap;font-family:var(--mono);font-size:13px;color:var(--muted);margin-bottom:var(--md)}
.asn-meta b{color:var(--text)}
.media-note{background:var(--surface-alt);border:1px dashed var(--border);border-radius:var(--r);padding:var(--md);font-size:14px;color:var(--muted);margin:var(--md) 0}
.modnav{display:flex;justify-content:space-between;gap:var(--md);margin-top:var(--3xl);padding-top:var(--lg);border-top:1px solid var(--border)}
.modnav a{flex:1;text-decoration:none;padding:var(--md);border:1px solid var(--border);border-radius:var(--r);background:var(--surface);box-shadow:var(--shadow-sm);transition:box-shadow .15s}
.modnav a:hover{box-shadow:var(--shadow)}
.modnav .nl{font-family:var(--mono);font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.modnav .nt{font-weight:700;font-size:15px}
.modnav .next{text-align:right}
.toc{background:var(--surface);border:1px solid var(--border);border-radius:var(--r-lg);padding:var(--md) var(--lg);margin:var(--lg) 0;box-shadow:var(--shadow-sm)}
.toc-label{font-family:var(--mono);font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);margin-bottom:var(--sm)}
.toc ul{list-style:none;padding-left:0;margin:0;columns:2;column-gap:var(--xl)}
.toc li{margin-bottom:4px;font-size:14px;break-inside:avoid}
@media(max-width:600px){.toc ul{columns:1}}
"""

def clean_body(body):
    if not body: return ''
    b = body
    # drop decorative canvas-lti svg icons
    b = re.sub(r'<img[^>]*canvas-lti\.cdl\.ucf\.edu[^>]*>', '', b)
    # rewrite images -> local
    def img_sub(m):
        tag = m.group(0)
        src = re.search(r'src="([^"]+)"', tag)
        if not src: return tag
        u = src.group(1)
        local = img_man.get(u)
        if not local:
            fm = re.search(r'/files/(\d+)', u)
            if fm:
                fid = fm.group(1)
                local = img_by_fid.get(fid) or (file_man.get(fid) or {}).get('path')
        if not local: return ''  # drop unresolved canvas image
        tag = re.sub(r'src="[^"]+"', f'src="{local}"', tag)
        tag = re.sub(r'\s(width|height)="[^"]*"', '', tag)
        tag = re.sub(r'\sstyle="[^"]*"', '', tag)
        return tag
    b = re.sub(r'<img[^>]*>', img_sub, b)
    # rewrite file links (downloads / previews) -> local file
    def file_sub(m):
        whole = m.group(0); fid = m.group(1)
        info = file_man.get(fid)
        if info and info.get('path'):
            return f'href="{info["path"]}"'
        return whole
    b = re.sub(r'href="https://webcourses\.ucf\.edu/courses/\d+/files/(\d+)[^"]*"', file_sub, b)
    # rewrite internal wiki page links -> moduleNN.html#slug (de-link if not in any module)
    def page_sub(m):
        slug = m.group(1)
        n = slug2mod.get(slug)
        if n: return f'href="module{n:02d}.html#{slug}"'
        return 'href="__DELINK__"'
    b = re.sub(r'href="https://webcourses\.ucf\.edu/courses/\d+/pages/([^"?#]+)[^"]*"', page_sub, b)
    # rewrite module-item links -> moduleNN.html
    def item_sub(m):
        iid = m.group(1); n = item2mod.get(iid)
        return f'href="module{n:02d}.html"' if n else 'href="__DELINK__"'
    b = re.sub(r'href="https://webcourses\.ucf\.edu/courses/\d+/modules/items/(\d+)[^"]*"', item_sub, b)
    # whole-module navigation links -> moduleNN.html
    def mod_sub(m):
        n = mod_id2num.get(m.group(1))
        return f'href="module{n:02d}.html"' if n else 'href="__DELINK__"'
    b = re.sub(r'href="https://webcourses\.ucf\.edu/courses/\d+/modules/(\d+)[^"]*"', mod_sub, b)
    # syllabus link -> local PDF
    b = re.sub(r'href="https://webcourses\.ucf\.edu/courses/\d+/assignments/syllabus[^"]*"',
               'href="PAD6701_Syllabus_Fall2025.pdf"', b)
    # assignment links -> module page + #asn-id (resolve stale ids via alias)
    def asn_sub(m):
        aid = ASN_ALIAS.get(m.group(1), m.group(1))
        n = asn_id2mod.get(aid)
        return f'href="module{n:02d}.html#asn-{aid}"' if n else 'href="__DELINK__"'
    b = re.sub(r'href="https://webcourses\.ucf\.edu/courses/\d+/assignments/(\d+)[^"]*"', asn_sub, b)
    # discussion links -> module page + #disc-id
    def disc_sub(m):
        did = m.group(1); n = disc_id2mod.get(did)
        return f'href="module{n:02d}.html#disc-{did}"' if n else 'href="__DELINK__"'
    b = re.sub(r'href="https://webcourses\.ucf\.edu/courses/\d+/discussion_topics/(\d+)[^"]*"', disc_sub, b)
    # replace iframes with a note (LTI tools, polls, media not publicly embeddable)
    def iframe_sub(m):
        src = re.search(r'src="([^"]+)"', m.group(0))
        u = src.group(1) if src else ''
        if 'youtube' in u or 'vimeo' in u:
            return m.group(0)  # keep public video embeds
        return '<div class="media-note">▣ Interactive media (video, poll, or tool) is available in the Webcourses version of this page.</div>'
    b = re.sub(r'<iframe[^>]*>.*?</iframe>', iframe_sub, b, flags=re.S)
    b = re.sub(r'<iframe[^>]*/?>', iframe_sub, b)
    # remove vestigial single-link navigation tables that point to non-existent pages
    # (e.g. "<- Return to Module 1 Overview - Nonprofit Financial Management" left over from another course)
    def navtable_sub(m):
        block = m.group(0)
        text = re.sub(r'<[^>]+>', '', block).strip()
        if ('__DELINK__' in block and len(text) < 120
                and re.search(r'(&lt;-|←|->|&gt;|Return to|Back to)', text)):
            return ''
        return block
    b = re.sub(r'<table\b[^>]*>.*?</table>', navtable_sub, b, flags=re.S)
    # de-link references to pages that don't exist on the site: <a ... __DELINK__ ...>text</a> -> text
    b = re.sub(r'<a\b[^>]*href="__DELINK__"[^>]*>(.*?)</a>', r'\1', b, flags=re.S)
    # also de-link any leftover dead "#" anchors that came from the source
    b = re.sub(r'<a\b[^>]*href="#"[^>]*>(.*?)</a>', r'\1', b, flags=re.S)
    # strip empty paragraphs & canvas wrapper junk
    b = re.sub(r'<p>(\s|&nbsp;)*</p>', '', b)
    return b.strip()

def esc(s): return html.escape(s or '')

def sidebar(active_n):
    out = ['<nav class="sidebar">',
           '  <div class="sb-brand">PAD 6701</div>',
           '  <div class="sb-title">Analytical Techniques for Public Administration</div>',
           '  <div class="sb-section">Course</div>',
           '  <a href="index.html">Overview</a>',
           '  <div class="sb-section">Modules</div>']
    for n in range(1, 15):
        cls = ' class="active"' if n == active_n else ''
        tag = f'<span class="pts">{TAG[n]}</span>' if TAG[n] else ''
        out.append(f'  <a href="module{n:02d}.html"{cls}><span class="wk">{n:02d}</span> {esc(SHORT[n])} {tag}</a>')
    out.append('</nav>')
    return '\n'.join(out)

def render_item(it):
    """Return (anchor_id, title, html) for a module item, or None to skip."""
    t = it.get('type')
    title = (it.get('title') or '').strip()
    if t == 'SubHeader':
        return ('sub', title, f'<h2 style="border-left:none;padding-left:0;color:var(--muted);font-size:15px;text-transform:uppercase;letter-spacing:.05em;font-family:var(--mono)">{esc(title)}</h2>')
    if t == 'Page':
        p = pages.get(it.get('page_url'))
        if not p: return None
        slug = it['page_url']
        body = clean_body(p.get('body'))
        head = f'<div class="item-head"><span class="kind kind-page">Page</span><h2>{esc(title)}</h2></div>'
        return (slug, title, f'<section class="item" id="{slug}">{head}<div class="cbody">{body}</div></section>')
    if t == 'Assignment':
        a = asn_by_id.get(str(it.get('content_id')))
        if not a: return None
        aid = f'asn-{a["id"]}'
        body = clean_body(a.get('description'))
        pts = a.get('points_possible')
        meta = []
        if pts is not None: meta.append(f'<span><b>Points:</b> {pts:g}</span>')
        st = a.get('submission_types') or []
        if st: meta.append(f'<span><b>Submit:</b> {esc(", ".join(s.replace("_"," ") for s in st))}</span>')
        metahtml = f'<div class="asn-meta">{"".join(meta)}</div>' if meta else ''
        head = f'<div class="item-head"><span class="kind kind-asn">Assignment</span><h2>{esc(title)}</h2></div>'
        return (aid, title, f'<section class="item" id="{aid}">{head}{metahtml}<div class="cbody">{body or "<p>See Webcourses for details.</p>"}</div></section>')
    if t == 'Discussion':
        d = disc_by_id.get(str(it.get('content_id')))
        if not d: return None
        did = f'disc-{d["id"]}'
        body = clean_body(d.get('message'))
        head = f'<div class="item-head"><span class="kind kind-disc">Discussion</span><h2>{esc(title)}</h2></div>'
        return (did, title, f'<section class="item" id="{did}">{head}<div class="cbody">{body}</div></section>')
    if t == 'ExternalUrl':
        return ('ext', title, ('extlink', title, it.get('external_url', '#')))
    if t == 'File':
        fid = str(it.get('content_id'))
        info = file_man.get(fid)
        if info and info.get('path'):
            return ('file', title, ('filelink', info['name'] or title, info['path']))
        return None
    return None

PAGE_TPL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Module {n}: {short} – PAD 6701</title>
<link href="https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400;0,9..40,500;0,9..40,700;1,9..40,400&family=DM+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{css}{ccss}</style>
</head>
<body>
<div class="brand-bar"></div>
<button class="menu-toggle" onclick="document.querySelector('.sidebar').classList.toggle('open')" aria-label="Toggle menu">☰ Menu</button>
{sidebar}
<main class="main">
<div class="content">
<p><span class="badge badge-gold">Module {n}</span> {tagbadge}</p>
<h1>{fulltitle}</h1>
<p class="subtitle" style="font-size:15px;color:var(--muted);margin-bottom:var(--xl)">PAD 6701 · Module {n} of 14</p>
{toc}
{items}
{modnav}
</div>
</main>
<footer>
  PAD 6701 &middot; School of Public Administration &middot; University of Central Florida &middot; Fall 2025
</footer>
<script>
document.querySelectorAll('.sidebar a').forEach(a=>{{a.addEventListener('click',()=>{{document.querySelector('.sidebar').classList.remove('open')}})}});
</script>
</body>
</html>
"""

for m in content_mods:
    n = modnum(m)
    full = re.sub(r'^Module \d+\s*-\s*', '', m['name'])
    items_html, toc_items = [], []
    pending_links = []  # collect consecutive ExternalUrl / File into a list block

    def flush_links():
        if not pending_links: return ''
        lis = []
        for kind, label, url in pending_links:
            cls = ' class="ext"' if kind == 'extlink' else ''
            if kind == 'filelink':
                lis.append(f'<li><a class="dl-file" href="{url}" download>{esc(label)}</a></li>')
            else:
                lis.append(f'<li><a{cls} href="{esc(url)}" target="_blank" rel="noopener">{esc(label)}</a></li>')
        pending_links.clear()
        return '<ul class="linklist">' + ''.join(lis) + '</ul>'

    for it in m.get('items', []):
        r = render_item(it)
        if not r: continue
        anchor, title, payload = r
        if isinstance(payload, tuple):   # external/file link -> buffer
            pending_links.append(payload)
            continue
        flushed = flush_links()
        if flushed: items_html.append(flushed)
        items_html.append(payload)
        if anchor not in ('sub', 'ext', 'file'):
            toc_items.append(f'<li><a href="#{anchor}">{esc(title)}</a></li>')
        elif anchor == 'sub':
            pass
    fl = flush_links()
    if fl: items_html.append(fl)

    toc = ''
    if len(toc_items) > 1:
        toc = ('<div class="toc"><div class="toc-label">On this page</div><ul>'
               + ''.join(toc_items) + '</ul></div>')

    # module nav
    prev_l = f'<a href="module{n-1:02d}.html"><div class="nl">← Previous</div><div class="nt">Module {n-1}: {esc(SHORT[n-1])}</div></a>' if n > 1 else '<span></span>'
    next_l = f'<a class="next" href="module{n+1:02d}.html"><div class="nl">Next →</div><div class="nt">Module {n+1}: {esc(SHORT[n+1])}</div></a>' if n < 14 else '<a class="next" href="index.html"><div class="nl">Back to</div><div class="nt">Course Overview</div></a>'
    modnav = f'<div class="modnav">{prev_l}{next_l}</div>'
    tagbadge = f'<span class="badge">{TAG[n]}</span>' if TAG[n] else ''

    out = PAGE_TPL.format(n=n, short=esc(SHORT[n]), fulltitle=esc(full),
                          css=CSS, ccss=CONTENT_CSS, sidebar=sidebar(n),
                          tagbadge=tagbadge, toc=toc, items='\n'.join(items_html),
                          modnav=modnav)
    open(f'module{n:02d}.html', 'w').write(out)
    print(f'module{n:02d}.html  ({len(m.get("items",[]))} items, {len(out)//1024}KB)')

print('done')
