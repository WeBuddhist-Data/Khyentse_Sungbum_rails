"""On-screen width of a root and its translations (subtitle-markers skill, step 1).

Width is counted in columns: non-space characters without combining marks (vowel signs such as ा ि ो sit on a letter
and take no space of their own), times a font factor per language (how much wider one column of that script is on
screen than one Latin letter, at the size the player uses; default 1). Footnote labels [^…], ^id tags and ' ↩️' don't
count. Only the text reaches the screen, so frontmatter, headings, ![[…]] lines and footnote definitions are skipped.

1a  ratio (any time, marked or not): for every translation unit, its width ÷ the width of the root segments it covers
    (units whose root is wider than the window's maximum only, since only those get cut). Per language: the whole-book
    ratio, the 90th percentile of the unit ratios, and in how many units it is the widest. Proposes
        root maximum = screen ÷ (widest 90th percentile), minimum = ¾ of it
    when --screen is given.
1b  overflow (--overflow, marked files): every piece wider than --screen, per language, with its block id and piece
    number. Reported, not cut: a translation can't get a cut the root doesn't have.

usage: python -I -X utf8 measure_width.py <root.md> <translation.md> … [--screen 180] [--max 120] [--overflow]
                                          [--factor Hindi=1.3 --factor Burmese=1.2 …] [--list 10]
  Languages are named by the file's language: frontmatter (the root is "root"). Takes seconds for a whole book."""
import re, sys, statistics, unicodedata
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lib import units, MARK, MK

FN = re.compile(r'\[\^[^\]]+\]')
SID = re.compile(r'\s*\^([A-Za-z0-9-]+)\s*$')


def columns(s):
    return sum(1 for c in FN.sub('', s).replace(MARK, '') if c != ' ' and not unicodedata.category(c).startswith('M'))


def language(text, path):
    m = re.search(r'^language:\s*(.+)$', text.split('\n---\n', 1)[0], re.M)
    return m.group(1).strip() if m else Path(path).stem


def read_units(path):
    """[(id, covered root ids, unit text without ids)]"""
    L = open(path, encoding='utf-8').read().split('\n')
    return [(s, emb or [s], ' '.join(SID.sub('', L[i]) for i in ix)) for s, ix, emb in units(L)]


def opt(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    args, skip = [], {opt('--screen'), opt('--max'), opt('--list')} | {sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == '--factor'}
    for a in sys.argv[1:]:
        if not a.startswith('--') and a not in skip:
            args.append(a)
    if len(args) < 1:
        sys.exit(__doc__)
    screen = float(opt('--screen', 0)) or None
    wmax = float(opt('--max', 120))
    factors = dict(f.split('=') for i, f in enumerate(sys.argv) if i and sys.argv[i - 1] == '--factor')
    factors = {k: float(v) for k, v in factors.items()}
    root_path, trs = args[0], args[1:]
    root = {s: columns(t) for s, _, t in read_units(root_path)}
    langs = []
    for p in trs:
        lang = language(open(p, encoding='utf-8').read(), p)
        langs.append((lang, p, factors.get(lang, 1.0), read_units(p)))

    # 1a: ratios over the units whose root is wider than the window's maximum
    ratios, totals = {}, {}
    widest = {lang: 0 for lang, *_ in langs}
    per_unit = {}
    for lang, p, f, us in langs:
        rs, tw, rw = [], 0, 0
        for s, cover, t in us:
            w_root = sum(root.get(c, 0) for c in cover)
            if w_root <= wmax:
                continue
            w = columns(t) * f
            rs.append(w / w_root); tw += w; rw += w_root
            per_unit.setdefault(tuple(cover), {})[lang] = w / w_root
        ratios[lang] = sorted(rs); totals[lang] = tw / rw if rw else 0
    for d in per_unit.values():
        if len(d) == len(langs):
            widest[max(d, key=d.get)] += 1
    print(f'{"language":22} {"factor":>6} {"units":>6} {"whole book":>11} {"9 in 10 up to":>14} {"widest in":>10}')
    p90 = {}
    for lang, p, f, us in sorted(langs, key=lambda x: -totals[x[0]]):
        r = ratios[lang]
        p90[lang] = r[min(len(r) - 1, int(len(r) * .9))] if r else 0
        print(f'{lang:22} {f:6.2f} {len(r):6} {totals[lang]:10.2f}× {p90[lang]:13.2f}× {widest[lang]:10}')
    if langs:
        top = max(p90, key=p90.get)
        print(f'widest: {top} (9 in 10 units up to {p90[top]:.2f}× the root)')
        if screen:
            mx = screen / p90[top]
            print(f'proposed root window for a screen of {screen:.0f} columns: {round(mx * .75)}–{round(mx)} '
                  f'(= {screen:.0f} ÷ {p90[top]:.2f}); a person confirms it')
    else:
        print('no translation given: use the default ratio 1.5 (root maximum = screen ÷ 1.5)')

    # 1b: overflow
    if '--overflow' in sys.argv:
        if not screen:
            sys.exit('--overflow needs --screen')
        n = int(opt('--list', 10))
        for lang, p, f, us in [('root', root_path, factors.get('root', 1.0), read_units(root_path))] + langs:
            over = [(s, k, round(columns(piece) * f)) for s, _, t in us
                    for k, piece in enumerate(t.split(MARK)) if columns(piece) * f > screen]
            print(f'overflow {lang}: {len(over)} pieces wider than {screen:.0f}' +
                  (': ' + ', '.join(f'^{s} piece {k + 1} ({w})' for s, k, w in sorted(over, key=lambda x: -x[2])[:n]) if over else ''))


if __name__ == '__main__':
    main()
