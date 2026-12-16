"""Content check (subtitle-markers skill, step 5): do a translation's ↩️ pieces line up in CONTENT with the root's
pieces, not only in number?

Anchors both texts carry, in order:
  label  an item label: «(Ka) (Kha) …» in the Pāḷi, one letter in brackets in a translation «(क) (a) (а) (က) (ক) (ක)»,
         Thai «๑. ๒. …» at a line start
  num    an item number in brackets, in any script's digits «(1) (১) (๑)»
  pe     the elision mark: «…pe…» «…पे०…» «…পে…» «…පෙ…» «ฯลฯ» «។ បេ ។», or a bare «…» (see below)
  nl     a line break inside the unit;  q  a question mark
For each unit (a translation paragraph and the root segments its ![[…]] lines cover, their pieces taken together) whose
piece count equals the root's, every anchor kind with the same count on both sides is compared anchor by anchor: the
piece it falls in on the root side against the piece on the translation side. A unit is flagged when an anchor sits in
a different piece ("off" = how many pieces apart, at most). An anchor that touches a cut may sit on either side of it.
Thai: «(1)» numbers and line breaks are not compared (Thai numbers its items and breaks its lines on its own).
The root's «…pe…» is compared with the translation's written-out elision if the file has one, else with a bare «…».
A flag is a place to look, not proof of an error: word order can differ. Fix real ones with refit.py.

usage: python -I -X utf8 align_check.py <marked translation.md> [--root <marked root.md>] [--list N]
       (the root defaults to the translation's root_text: frontmatter, relative to the repo root)"""
import sys, re
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(__file__).resolve().parents[4]
M = " ↩️"
ID = re.compile(r" (\^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)$")
EMB = re.compile(r"!\[\[[^\]#]*#\^([A-Za-z0-9-]+)\]\]")
PALI_LABEL = r"\((?:Ka|Kha|Ga|Gha|Ṅa|Ca|Cha|Ja|Jha|Ña|Ṭa|Ṭha|Ḍa|Ḍha|Ṇa|Ta|Tha|Da|Dha|Na|Pa|Pha|Ba|Bha|Ma)\)"
LETTER_LABEL = r"\([^\W\d_]\)"
THAI_ITEM = r"(?:^|\n)\[?[๐-๙]+\.\s"
NUM = r"\(\d+\)"                                   # \d: digits of every script
PE_WORD = r"(?:…|\.\.\.)\s?(?:pe|पे०|পে|පෙ)\.?\s?(?:…|\.\.\.)|ฯลฯ|។\s?បេ\s?។"   # an elision written out
PE_BARE = r"…|\.\.\."                               # a translation that writes «…pe…» as a bare «…»
NEVER = r"(?!x)x"


def is_thai(text):
    return len(re.findall(r"[฀-๿]", text)) > len(text) / 10


def style(text):
    """How a file marks its anchors: Thai or not, and whether it writes the elision out (else as a bare «…»)."""
    return {"thai": is_thai(text), "pe_word": bool(re.search(PE_WORD, text))}


def patterns(st=None):
    st = st or {"thai": False, "pe_word": True}
    pats = {"label": f"{PALI_LABEL}|{LETTER_LABEL}|{THAI_ITEM}", "num": NUM,
            "pe": PE_WORD if st["pe_word"] else PE_BARE, "nl": r"\n", "q": r"\?"}
    if st["thai"]:
        pats["num"] = NEVER
        pats["nl"] = NEVER
    return pats


def anchors(text, st=None):
    """{kind: [(piece index, touches a cut)]} for a marked text."""
    out = {}
    for kind, p in patterns(st).items():
        pos = []
        for m in re.finditer(p, text):
            k = text[:m.start()].count(M)
            near = text[max(0, m.start() - 4):m.start()].endswith((M, M + " ", M + "\n")) or \
                text[m.end():m.end() + 4].startswith((M, " " + M))
            pos.append((k, near))
        out[kind] = pos
    return out


def anchors_at(text, st=None):
    """{kind: [start offsets]} for a text without markers."""
    return {k: [m.start() for m in re.finditer(p, text)] for k, p in patterns(st).items()}


def body_of(text):
    return text.split("\n---\n", 1)[1] if text.startswith("---\n") else text


def units(text):
    """[(covered root ids, paragraph)] in file order. A paragraph ending in ' ^id' is a unit; the ![[…]] paragraphs
    right before it give the root ids it covers (else its own id)."""
    res, pending = [], []
    for p in body_of(text).split("\n\n"):
        embs = EMB.findall(p)
        if embs and all(l.startswith("![[") for l in p.split("\n") if l.strip()):
            pending += embs; continue
        m = ID.search(p)
        if m and not p.startswith("#"):
            res.append((pending or [m.group(1)[1:]], p)); pending = []
    return res


def root_path(tr_text, given=None):
    if given:
        return Path(given)
    m = re.search(r"^root_text:\s*(\S+)", tr_text, re.M)
    if not m:
        sys.exit("no root_text: in the translation's frontmatter; pass --root")
    return REPO / m.group(1)


def root_pieces(root_text):
    """{root id: its marked paragraph (without the id)}"""
    return {ids[-1]: ID.sub("", p) for ids, p in units(root_text)}


def compare(ptext, p, st):
    """Max piece offset between root and translation anchors, and the kinds that differ."""
    a, b = anchors(ptext), anchors(p, st)
    off, kinds, comparable = 0, [], False
    for kind in a:
        if a[kind] and len(a[kind]) == len(b[kind]):
            comparable = True
            d = max((abs(x - y) if not (abs(x - y) == 1 and (nx or ny)) else 0)
                    for (x, nx), (y, ny) in zip(a[kind], b[kind]))
            if d:
                off = max(off, d); kinds.append(f"{kind}:{len(a[kind])}")
    return off, kinds, comparable


def check(tr, root=None):
    tr = Path(tr)
    t = tr.read_text(encoding="utf-8")
    st = style(body_of(t))
    root = root_pieces(root_path(t, root).read_text(encoding="utf-8"))
    flagged, checked, n_units = [], 0, 0
    for ids, p in units(t):
        if M not in p:
            continue
        ptext = (M + " ").join(root[i] for i in ids if i in root)   # a segment boundary counts as a cut
        if ptext.count(M) != p.count(M):
            continue                                   # count differs (left whole): not comparable
        n_units += 1
        off, kinds, comparable = compare(ptext, p, st)
        checked += comparable
        if off:
            flagged.append((off, ID.search(p).group(1), kinds, p.count(M) + 1))
    flagged.sort(reverse=True)
    return flagged, n_units, checked


def main():
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    arg = lambda n, d=None: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
    tr = Path(sys.argv[1])
    flagged, n_units, checked = check(tr, arg("--root"))
    print(f"{tr.name}: units with the root's piece count {n_units}; of them with comparable anchors {checked}; "
          f"flagged {len(flagged)}; off by 1: {sum(f[0] == 1 for f in flagged)}, by 2+: {sum(f[0] >= 2 for f in flagged)}")
    for off, i, kinds, pieces in flagged[:int(arg("--list", 15))]:
        print(f"   {i:10} off by {off} (of {pieces} pieces)  {', '.join(kinds)}")


if __name__ == "__main__":
    main()
