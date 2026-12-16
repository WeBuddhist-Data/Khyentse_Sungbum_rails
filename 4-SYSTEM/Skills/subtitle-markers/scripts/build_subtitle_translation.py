#!/usr/bin/env python3
"""Build the subtitle copy of a translation, to go with a root's subtitle copy (made by build_subtitle.py)
(subtitle-markers skill, step 8). Used for every translation: AI tracks and human source translations alike.

The translation is block-aligned to its root: each text block is preceded by one or more
transclusions `![[<root>#^id]]` of the root blocks it translates. In the root's subtitle copy a
root block with k ↩️ markers became k+1 blocks (^id -> ^ida, ^idb, …; unsplit blocks keep ^id).

For every translation unit (its transclusions + its block):
  - the root pieces P are the subtitle IDs of its transcluded root blocks, in order;
  - if the block has exactly len(P) pieces (its own ↩️ markers + 1), it is split: piece k gets
    the ID P[k] and is preceded by a transclusion of the root's piece P[k];
  - otherwise it is kept whole (markers removed, its own ID kept) and preceded by
    transclusions of all of P, so it is aligned to every root piece it covers.
Headings, footnote definitions and anything else without transclusions are copied as they are.
The frontmatter points root_text at the subtitle copy, drops the library ids (text_id,
edition_id, toc_id, aligned_to_edition_id, translation_of) and adds a suffix to the title; when the root's subtitle copy
has a text_id (it is in the library), translation_of is set to it.

Checks (the build stops on any failure): each split unit rejoins to its block without markers;
the whole copy, without transclusions and block IDs, equals the source likewise (whitespace
normalised); every transclusion target is a block ID of the subtitle root; block IDs are unique.

Usage:
  python -I -X utf8 build_subtitle_translation.py <translation.md> <out.md> --root-source <pi-N.md>
      --root-subtitle <pi-N-subtitle.md> [--title-suffix " (subtitles)"]
"""
import argparse
import re
import string
import sys
sys.stdout.reconfigure(encoding="utf-8")

MARK = " ↩️"
REF_RE = re.compile(r"\s*(\^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)\s*$")
TR_RE = re.compile(r"^\s*!\[\[([^#\]]+)#\^([A-Za-z0-9-]+)\]\]\s*$")
ID_LINE_RE = re.compile(r"(\^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)\s*$", re.M)
DROP_KEYS = ("text_id", "edition_id", "toc_id", "aligned_to_edition_id", "translation_of")


def letters(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = string.ascii_lowercase[r] + s
    return s


def keep_ids(fm_text, existing_path, keys):
    """Put the library ids (keys) of an existing copy into the new frontmatter: an uploaded copy keeps its ids."""
    old = open(existing_path, encoding="utf-8").read()
    if not old.startswith("---\n"):
        sys.exit(f"no frontmatter in {existing_path}")
    old_fm = old[4:old.index("\n---\n", 4)]
    lines = [l for l in fm_text.split("\n") if l.split(":", 1)[0].strip() not in keys or l.startswith((" ", "\t", "-"))]
    for l in old_fm.split("\n"):                    # in the order the existing copy has them
        if l.split(":", 1)[0].strip() in keys and not l.startswith((" ", "\t", "-")):
            lines.append(l)
    return "\n".join(lines)


def split_frontmatter(text):
    if not text.startswith("---\n"):
        sys.exit("no frontmatter")
    end = text.index("\n---\n", 4)
    return text[4:end], text[end + 5:]


def root_subtitle_ids(root_source):
    """{root block id (no caret): [its subtitle ids]} from the root's source note."""
    _, body = split_frontmatter(open(root_source, encoding="utf-8").read())
    out, buf = {}, []
    for line in body.split("\n"):
        if not line.strip():
            buf = []
            continue
        buf.append(line)
        m = REF_RE.search(line)
        if m:
            rid = m.group(1)[1:]
            n = "\n".join(buf).count(MARK) + 1
            out[rid] = [rid] if n == 1 or rid.endswith("-0") else [rid + letters(k) for k in range(1, n + 1)]
            buf = []
    return out


def new_frontmatter(fm, root_subtitle, suffix, translation_of=None):
    out, seen = [], set()
    for line in fm.split("\n"):
        key = line.split(":", 1)[0].strip()
        top = not line.startswith((" ", "\t", "-"))
        if top and key in DROP_KEYS:
            continue
        if top and key == "title":
            v = line.split(":", 1)[1].strip()
            if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'":
                v = v[0] + v[1:-1] + suffix + v[0]
            else:
                v = v + suffix
            line = f"title: {v}"
            seen.add("title")
        if top and key == "root_text":
            line = f"root_text: {root_subtitle}"
            seen.add("root_text")
        out.append(line)
    if seen != {"title", "root_text"}:
        sys.exit(f"frontmatter lacks {({'title', 'root_text'} - seen)}")
    if translation_of:
        out.append(f"translation_of: {translation_of}")
    return "\n".join(out)


def split_pieces(block):
    pieces, seps, rest = [], [], block
    while True:
        i = rest.find(MARK)
        if i < 0:
            pieces.append(rest)
            return pieces, seps
        after = rest[i + len(MARK):i + len(MARK) + 1]
        if after not in (" ", "\n"):
            raise ValueError(f"marker followed by {after!r}")
        pieces.append(rest[:i])
        seps.append(after)
        rest = rest[i + len(MARK) + 1:]


def build(body, sub_ids, root_subtitle):
    out = []
    pending = []          # transcluded root ids waiting for their block
    buf = []
    st = {"units": 0, "split": 0, "kept_whole": 0, "kept_whole_refs": [], "covered": set()}

    def tr(rid):
        return f"![[{root_subtitle}#^{rid}]]"

    lines = body.split("\n") + [""]
    for line in lines:
        m_tr = TR_RE.match(line)
        if m_tr and not buf:
            rid = m_tr.group(2)
            if rid not in sub_ids:
                raise ValueError(f"transclusion of unknown root block ^{rid}")
            pending.append(rid)
            continue
        if not line.strip():
            if buf:  # lines without a block ID (footnote definitions, …): copy as they are
                out.extend(buf)
                buf = []
            if not pending:
                out.append(line)
            continue
        buf.append(line)
        m = REF_RE.search(line)
        if not m:
            continue
        own = m.group(1)
        block = "\n".join(buf[:-1] + [line[:m.start()]])
        buf = []
        if not pending:
            if MARK in block:
                raise ValueError(f"markers in a block without transclusions: {own}")
            out.append(block + " " + own)
            continue
        st["units"] += 1
        P = [s for rid in pending for s in sub_ids[rid]]
        st["covered"].update(P)
        pieces, seps = split_pieces(block)
        if len(pieces) == len(P) and len(P) > 1:
            rebuilt = pieces[0] + "".join(s + p for s, p in zip(seps, pieces[1:]))
            if rebuilt != block.replace(MARK, ""):
                raise ValueError(f"round trip failed in {own}")
            for k, (pid, piece) in enumerate(zip(P, pieces)):
                if not piece.strip():
                    raise ValueError(f"empty piece in {own}")
                out.extend([tr(pid), "", f"{piece} ^{pid}", ""])
            st["split"] += 1
        else:
            for pid in P:
                out.extend([tr(pid), ""])
            out.extend([block.replace(MARK, "") + " " + own, ""])
            if len(pieces) != len(P):
                st["kept_whole"] += 1
                st["kept_whole_refs"].append(own)
        pending = []
    if pending:
        raise ValueError(f"transclusions at the end without a block: {pending}")
    text = "\n".join(out[:-1])
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text, st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("out")
    ap.add_argument("--root-source", required=True)
    ap.add_argument("--root-subtitle", required=True)
    ap.add_argument("--title-suffix", default=" (subtitles)")
    ap.add_argument("--keep-ids-from", help="existing copy whose library ids (text_id, edition_id, toc_id, …) the new copy keeps")
    a = ap.parse_args()

    src = open(a.source, encoding="utf-8").read()
    fm, body = split_frontmatter(src)
    if body.count("↩️") != body.count(MARK):
        sys.exit("a marker without the space before it")
    sub_ids = root_subtitle_ids(a.root_source)
    sub_fm, sub_body = split_frontmatter(open(a.root_subtitle, encoding="utf-8").read())
    m_tid = re.search(r"^text_id:\s*(\S+)", sub_fm, re.M)
    sub_set = {i[1:] for i in ID_LINE_RE.findall(sub_body)}
    for rid, ids in sub_ids.items():
        if not set(ids) <= sub_set:
            sys.exit(f"subtitle root lacks the pieces of ^{rid}: rebuild it first")

    new_body, st = build(body, sub_ids, a.root_subtitle)

    # whole-file check, independent of build(): without transclusions and block IDs the
    # copy's text equals the source's text without markers
    def norm(s):
        s = "\n".join(l for l in s.split("\n") if not TR_RE.match(l))
        return re.sub(r"\s+", " ", ID_LINE_RE.sub("", s)).strip()
    if norm(new_body) != norm(body.replace(MARK, "")):
        sys.exit("whole-file check failed: text differs from the source")
    targets = [m.group(2) for m in map(TR_RE.match, new_body.split("\n")) if m]
    if not set(targets) <= sub_set:
        sys.exit(f"transclusions to missing root pieces: {sorted(set(targets) - sub_set)[:5]}")
    ids = ID_LINE_RE.findall(new_body)
    if len(ids) != len(set(ids)):
        dup = sorted({i for i in ids if ids.count(i) > 1})[:5]
        sys.exit(f"duplicate block IDs: {dup}")
    if "↩️" in new_body:
        sys.exit("a marker is left in the copy")

    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        new_fm = new_frontmatter(fm, a.root_subtitle, a.title_suffix, m_tid and m_tid.group(1))
        if a.keep_ids_from:
            new_fm = keep_ids(new_fm, a.keep_ids_from, DROP_KEYS)
        f.write("---\n" + new_fm + "\n---\n" + new_body)
    content_pieces = {i for ids_ in sub_ids.values() for i in ids_ if not i.endswith("-0")}
    print(f"units {st['units']}  split {st['split']}  kept whole (piece count differs) "
          f"{st['kept_whole']} {st['kept_whole_refs'][:6]}  root pieces aligned "
          f"{len(st['covered'] & content_pieces)}/{len(content_pieces)}")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
