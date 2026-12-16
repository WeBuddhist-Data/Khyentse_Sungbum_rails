"""Move misplaced ↩️ markers so a translation's pieces follow the root's, moving as little as possible (subtitle-markers
skill, step 5). Only units that align_check.py flags are touched, and the marker count of every unit stays the same.

The anchors both texts carry (item labels, item numbers, «…pe…», see align_check.py) divide a unit into matching
stretches. A stretch that already holds as many cuts as its root stretch, each within TOL characters of its matching
point, is left exactly as it is. In the others the cuts are placed again: as many as the root has, in order, each as
near as possible to the matching point of the root stretch (the same clause when both have equally many clauses, else
by length), at a clause end unless that is far off. A refit that would add mid-phrase cuts is not applied.

usage: python -I -X utf8 refit.py <marked translation.md> --out <file> [--root <marked root.md>]
Prints what changed; review the changed units side by side (side_by_side.py), then run verify.py on the output."""
import sys, re
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import align_check as A
M = A.M
TOL = 25                                              # characters a cut may be from its matching point
CLAUSE = ",;.?।–”’\"'…"


def words(s):
    return [(m.start(), m.end()) for m in re.finditer(r"[^ \n/]+", s)]


def clause_ends(s, a, b):
    return [e for (x, e) in words(s) if a < e <= b and s[e - 1] in CLAUSE and not re.fullmatch(r"\(\d+\)", s[x:e])]


def nonspace(s, a, b):
    return len(re.sub(r"\s", "", s[a:b]))


def anchor_pairs(P, T, st):
    """Matching anchor offsets (root, translation), kinds with equal counts only, kept monotone, from (0, 0) to the ends."""
    pa, ta = A.anchors_at(P), A.anchors_at(T, st)
    pairs = []
    for kind in pa:
        if pa[kind] and len(pa[kind]) == len(ta[kind]):
            pairs += list(zip(pa[kind], ta[kind]))
    pairs.sort()
    mono, last = [(0, 0)], 0
    for p, t in pairs:
        if t > last and p > mono[-1][0]:
            mono.append((p, t)); last = t
    mono.append((len(P), len(T)))
    return mono


def cut_positions(marked):
    out, acc = [], 0
    for part in marked.split(M)[:-1]:
        acc += len(part); out.append(acc)
    return out


def mid_phrase(marked):
    """Cuts that fall neither at a clause end, a line end nor before a numbered item."""
    T = marked.replace(M, ""); n = 0
    for c in cut_positions(marked):
        before = re.sub(r"\[\^[^\]]+\]$", "", T[:c])
        if before[-1:] not in ",;.?!।–”’\"'…:" and T[c] != "\n" and not re.match(r"\s*\(\d+\)", T[c:]):
            n += 1
    return n


def refit(Pm, Tm, st):
    P, T = Pm.replace(M, ""), Tm.replace(M, "")
    pc, tc = cut_positions(Pm), cut_positions(Tm)
    pairs = anchor_pairs(P, T, st)
    limit = A.ID.search(T).start()                        # no cut at or after the last word's end
    new = []
    for (p0, t0), (p1, t1) in zip(pairs, pairs[1:]):
        last = p1 == len(P)
        want = [c for c in pc if p0 < c <= p1] if not last else [c for c in pc if p0 < c]
        have = [c for c in tc if t0 < c <= t1] if t1 != len(T) else [c for c in tc if t0 < c]
        end = min(t1, limit - 1)
        ends = [e for _, e in words(T) if t0 < e <= end and e < limit and T[e] in " \n"]
        clause = set(clause_ends(T, t0, end)) | {e for e in ends if T[e] == "\n"}
        pce, tce = clause_ends(P, p0, p1), clause_ends(T, t0, t1)
        total_p, total_t = nonspace(P, p0, p1), nonspace(T, t0, t1)
        targets = []
        for c in want:
            if c in pce and len(pce) == len(tce):
                targets.append(nonspace(T, t0, tce[pce.index(c)]))
            else:
                targets.append(total_t * nonspace(P, p0, c) / max(1, total_p))
        pos = [nonspace(T, t0, e) for e in ends]
        if len(have) == len(want) and all(abs(nonspace(T, t0, h) - g) <= TOL for h, g in zip(have, targets)):
            new += have; continue                     # right number of cuts, each close to its root cut: leave them
        k, n = len(want), len(ends)
        assert n >= k, ("no room", T[t0:t0 + 40], k, n)
        INF = float("inf")                            # choose k increasing cut points, least total distance
        best = [[INF] * n for _ in range(k)]; back = [[-1] * n for _ in range(k)]
        for i in range(k):
            run, arg = INF, -1
            for j in range(n):
                cost = abs(pos[j] - targets[i]) + (0 if ends[j] in clause else 45)
                if i == 0:
                    best[0][j] = cost
                elif run < INF:
                    best[i][j] = run + cost; back[i][j] = arg
                if i and best[i - 1][j] < run:
                    run, arg = best[i - 1][j], j
        if k:
            j = min(range(n), key=lambda x: best[k - 1][x]); chosen = []
            for i in range(k - 1, -1, -1):
                chosen.append(ends[j]); j = back[i][j]
            new += chosen[::-1]
    assert len(new) == len(pc) and new == sorted(set(new)), (len(new), len(pc))
    s = T
    for e in reversed(new):
        assert s[e] in " \n"
        s = s[:e] + M + s[e:]
    assert s.replace(M, "") == T and s.count(M) == Pm.count(M)
    return s


def main():
    if len(sys.argv) < 2 or sys.argv[1].startswith("-") or "--out" not in sys.argv:
        sys.exit(__doc__)
    arg = lambda n, d=None: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
    f, out = Path(sys.argv[1]), Path(arg("--out"))
    t = f.read_text(encoding="utf-8")
    st = A.style(A.body_of(t))
    root = A.root_pieces(A.root_path(t, arg("--root")).read_text(encoding="utf-8"))
    flagged = {u for _, u, _, _ in A.check(f, arg("--root"))[0]}
    head, sep, body = t.partition("\n---\n")
    paras = body.split("\n\n"); changed, failed, kept, pending = [], [], [], []
    for i, p in enumerate(paras):
        embs = A.EMB.findall(p)
        if embs and all(l.startswith("![[") for l in p.split("\n") if l.strip()):
            pending += embs; continue
        m = A.ID.search(p)
        if not m or p.startswith("#"):
            continue
        ids, pending = pending or [m.group(1)[1:]], []
        uid = m.group(1)
        if uid not in flagged:
            continue
        try:
            q = refit((M + " ").join(root[c] for c in ids if c in root), p, st)
        except AssertionError as e:
            failed.append((uid, str(e)[:80])); continue
        if q != p and mid_phrase(q) > mid_phrase(p):
            kept.append(uid); continue
        if q != p:
            paras[i] = q; changed.append(uid)
    res = head + sep + "\n\n".join(paras)
    assert res.replace(M, "") == t.replace(M, "") and res.count(M) == t.count(M)
    out.write_text(res, encoding="utf-8", newline="\n")
    print(f"{f.name}: flagged {len(flagged)}, changed {len(changed)} {changed[:20]}; "
          f"left as they were (a refit would add mid-phrase cuts) {kept}; failed {failed}")


if __name__ == "__main__":
    main()
