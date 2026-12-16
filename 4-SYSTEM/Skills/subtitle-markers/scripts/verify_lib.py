"""Shared unit parser (frontmatter, headings, ![[…#^id]] cover lines, ^id-tagged paragraphs) for verify.py and side_by_side.py."""
import re, sys, json
MARK = ' ↩️'; MK = '↩️'
SID = re.compile(r'\s*\^([A-Za-z0-9-]+)\s*$')
EMB = re.compile(r'^!\[\[([^#\]]+)#\^([A-Za-z0-9-]+)\]\]\s*$')

def units(lines):
    """yield (id, [line idx], [embedded ids]) for content blocks"""
    infm = False; cur = []; emb = []
    for i, l in enumerate(lines):
        if i == 0 and l == '---': infm = True; continue
        if infm:
            if l == '---': infm = False
            continue
        m = EMB.match(l)
        if m: emb.append(m.group(2)); continue
        if l.startswith('[^') or l.startswith('![[') or not l.strip(): continue
        if l.startswith('#'): cur = []; emb = []; continue
        cur.append(i)
        m = SID.search(l)
        if m: yield m.group(1), cur, emb; cur = []; emb = []

