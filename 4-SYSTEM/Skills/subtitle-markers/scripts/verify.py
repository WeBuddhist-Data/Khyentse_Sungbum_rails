"""Independent check of a marked file (subtitle-markers skill, step 4). Exits 1 unless:
  - roundtrip:        removing every ' ↩️' gives the original byte for byte;
  - wrong_count:      0 units with a marker count other than (covered root pieces − 1) or 0;
  - unexpected_unsplit: 0 units left without markers that the aligner did not report as short (needs --short-log;
                      without it they are listed as "unsplit" and do not fail);
  - bad_positions:    0 markers that do not follow a word at a space or line end;
  - stray_lines:      0 markers outside unit text (frontmatter, headings, ![[…]], footnote definitions);
  - marker_before_id: 0 markers right before a unit's ^id.
Reported, not failed: tiny_pieces (pieces of 1–4 columns, Rule 4).

usage: python -I -X utf8 verify.py <marked root.md> <original.md> <marked.md> [--short-log <aligner log>]
  For a translation: the marked root, the translation before marking, the marked translation.
  For the root itself: the marked root, the root before marking, the marked root (round trip and positions).
  --short-log: the file holding the aligner's printed JSON line (its "short" list)."""
import re, sys, json, unicodedata
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lib import units, MARK, MK

FN = re.compile(r'\[\^[^\]]+\]')
SID = re.compile(r'\s*\^([A-Za-z0-9-]+)\s*$')


def columns(s):
    return sum(1 for c in FN.sub('', s) if c != ' ' and not unicodedata.category(c).startswith('M'))


def short_ids(log):
    """The aligner's "short" ids from a log holding its JSON line (other lines are ignored)."""
    out = set()
    for line in Path(log).read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line.startswith('{'):
            try:
                out |= set(json.loads(line).get('short', []))
            except ValueError:
                pass
    return out


def main():
    argv = sys.argv[1:]
    log = None
    if '--short-log' in argv:
        i = argv.index('--short-log')
        if i + 1 >= len(argv):
            sys.exit(__doc__)
        log = argv[i + 1]
        del argv[i:i + 2]
    if len(argv) != 3 or any(a.startswith('--') for a in argv):
        sys.exit(__doc__)
    pi, orig, out = argv
    P = open(pi, encoding='utf-8').read().split('\n')
    pieces = {s: sum(P[i].count(MK) for i in ix) + 1 for s, ix, _ in units(P)}
    O = open(orig, encoding='utf-8').read()
    R = open(out, encoding='utf-8').read()
    res = {'roundtrip': R.replace(MARK, '') == O}
    bad_pos = []
    for m in re.finditer(re.escape(MARK), R):
        a, b = m.start(), m.end()
        before = R[a - 1] if a else '\n'
        after = R[b] if b < len(R) else '\n'
        if before in ' \n' or after not in ' \n':
            bad_pos.append(R[max(0, a - 20):b + 20])
    RL = R.split('\n')
    unit_lines = set(); badu = []; unsplit = []; tiny = []; split = nunits = 0
    for s, ix, emb in units(RL):
        nunits += 1
        unit_lines.update(ix)
        cover = [c for c in (emb or [s]) if c in pieces] or [s]
        req = max(sum(pieces.get(c, 1) for c in cover) - 1, 0)
        text = ' '.join(SID.sub('', RL[i]) for i in ix)
        have = text.count(MK)
        if have == req:
            if req:
                split += 1
                tiny += [(s, k) for k, p in enumerate(text.split(MARK)) if columns(p) <= 4]
        elif have == 0:
            unsplit.append(s)
        else:
            badu.append((s, req, have))
    expected = short_ids(log) if log else None
    unexpected = [s for s in unsplit if s not in expected] if expected is not None else []
    stray = [i for i, l in enumerate(RL) if MK in l and i not in unit_lines]
    endmark = [s for s, ix, _ in units(RL) if re.search(re.escape(MARK) + r'\s*\^[A-Za-z0-9-]+\s*$', RL[ix[-1]])]
    res.update(units=nunits, split=split, markers=R.count(MK), wrong_count=len(badu),
               unexpected_unsplit=len(unexpected), unsplit=len(unsplit), bad_positions=len(bad_pos),
               stray_lines=len(stray), marker_before_id=len(endmark), tiny_pieces=len(tiny),
               wrong_examples=badu[:5], unexpected_ids=unexpected[:20], unsplit_ids=unsplit[:40],
               tiny_examples=tiny[:10], bad_examples=bad_pos[:3])
    ok = (res['roundtrip'] and not badu and not unexpected and not bad_pos and not stray and not endmark)
    res['ok'] = ok
    print(json.dumps(res, ensure_ascii=False))
    if unsplit and expected is None:
        print(f'note: {len(unsplit)} units have no markers; pass --short-log <aligner log> to check they are the '
              f'aligner\'s short units', file=sys.stderr)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
