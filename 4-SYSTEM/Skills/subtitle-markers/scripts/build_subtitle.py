#!/usr/bin/env python3
"""(subtitle-markers skill, step 7) Build a subtitle copy of a root-text note: every block that carries ↩️ markers is split
into one block per piece, with letter-suffixed block IDs (^1-1 -> ^1-1a, ^1-1b, ...; after z
come aa, ab, ...). Blocks without markers keep their ID. Headings are never split.

The frontmatter is copied without the library ids (text_id, edition_id, toc_id) and with the
title replaced by --title. The source note is not changed.

Checks (the build stops on any failure):
  - every marker is " ↩️" followed by a space or a newline;
  - joining each block's pieces back with that space/newline gives the block exactly as it
    is with " ↩️" removed;
  - the number of new blocks equals old blocks + markers;
  - independently, over the whole file: the copy's IDs without their suffixes are the
    source's IDs in order (suffixes a, b, c, ... without gaps), and the copy's text without
    IDs equals the source's text without markers (whitespace normalised).

Usage:
  python -I -X utf8 build_subtitle.py <source.md> <out.md> --title "<placeholder title>"
"""
import argparse
import re
import string
import sys
sys.stdout.reconfigure(encoding="utf-8")

MARK = " ↩️"
REF_RE = re.compile(r"\s*(\^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)\s*$")
DROP_KEYS = ("text_id", "edition_id", "toc_id")


def letters(n):
    """1 -> a, 26 -> z, 27 -> aa, 28 -> ab, ..."""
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


def new_frontmatter(fm, title):
    out, seen_title = [], False
    for line in fm.split("\n"):
        key = line.split(":", 1)[0].strip()
        if key in DROP_KEYS and not line.startswith(" "):
            continue
        if key == "title" and not line.startswith(" "):
            line, seen_title = f"title: {title}", True
        out.append(line)
    if not seen_title:
        sys.exit("no title in frontmatter")
    return "\n".join(out)


def split_block(body):
    """body = the block's text without its ID. Returns (pieces, separators)."""
    pieces, seps, rest = [], [], body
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


def build(src_body):
    """Split the body (after the frontmatter). Blocks are runs of non-blank lines; a run
    whose last line ends in a block ID is a block. Returns (new body, stats)."""
    lines = src_body.split("\n")
    out, buf = [], []
    stats = {"blocks": 0, "split": 0, "pieces": 0, "markers": 0, "max": (1, None),
             "split_refs": set()}

    for line in lines + [""]:
        if line.strip():
            buf.append(line)
            m = REF_RE.search(line)
            if not m:
                continue
            ref = m.group(1)
            block = "\n".join(buf[:-1] + [line[:m.start()]])
            stats["blocks"] += 1
            n = block.count(MARK)
            if n == 0 or ref.endswith("-0"):
                if n and ref.endswith("-0"):
                    raise ValueError(f"marker in heading {ref}")
                out.extend(buf)
                stats["pieces"] += 1
            else:
                pieces, seps = split_block(block)
                rebuilt = pieces[0] + "".join(s + p for s, p in zip(seps, pieces[1:]))
                if rebuilt != block.replace(MARK, ""):
                    raise ValueError(f"round trip failed in {ref}")
                for k, p in enumerate(pieces, 1):
                    if not p.strip():
                        raise ValueError(f"empty piece {k} in {ref}")
                    if k > 1:
                        out.append("")
                    out.append(f"{p} {ref}{letters(k)}")
                stats["split"] += 1
                stats["split_refs"].add(ref)
                stats["pieces"] += len(pieces)
                stats["markers"] += n
                if len(pieces) > stats["max"][0]:
                    stats["max"] = (len(pieces), ref)
            buf = []
        else:
            if buf:  # a run of lines without a block ID (e.g. footnote definitions)
                out.extend(buf)
                buf = []
            out.append(line)
    return "\n".join(out[:-1]), stats


ID_LINE_RE = re.compile(r"(\^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)\s*$", re.M)


def whole_file_check(src_body, new_body, split_refs):
    """Independent of build(): (1) the copy's IDs, with the letter suffix taken off the split
    blocks, give the source's IDs in the same order, each split block's suffixes running
    a, b, c, ... without a gap; (2) with every block ID removed and whitespace normalised,
    the copy's text equals the source's text with the markers removed."""
    old_ids = ID_LINE_RE.findall(src_body)
    new_ids = ID_LINE_RE.findall(new_body)
    bases, k = [], 0
    for nid in new_ids:
        if nid in old_ids and nid not in split_refs:
            bases.append(nid)
            continue
        m = re.match(r"^(.*?)([a-z]+)$", nid)
        if not m or m.group(1) not in split_refs:
            raise ValueError(f"unexpected ID {nid}")
        k = k + 1 if bases and bases[-1] == m.group(1) else 1
        if m.group(2) != letters(k):
            raise ValueError(f"suffix gap at {nid}")
        if k == 1:
            bases.append(m.group(1))
    if bases != old_ids:
        raise ValueError("ID order differs from the source")
    norm = lambda s: re.sub(r"\s+", " ", ID_LINE_RE.sub("", s)).strip()
    if norm(new_body) != norm(src_body.replace(MARK, "")):
        raise ValueError("text differs from the source")
    return len(old_ids), len(new_ids)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("out")
    ap.add_argument("--title", required=True)
    ap.add_argument("--keep-ids-from", help="existing copy whose library ids (text_id, edition_id, toc_id, …) the new copy keeps")
    a = ap.parse_args()

    src = open(a.source, encoding="utf-8").read()
    fm, body = split_frontmatter(src)
    if body.count("↩️") != body.count(MARK):
        sys.exit("a marker without the space before it")
    new_body, st = build(body)

    n_old, n_new = whole_file_check(body, new_body, st["split_refs"])
    if st["pieces"] != st["blocks"] + st["markers"]:
        sys.exit("piece count does not add up")
    if st["markers"] != body.count(MARK):
        sys.exit(f"markers used {st['markers']} != in source {body.count(MARK)}")

    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        new_fm = new_frontmatter(fm, a.title)
        if a.keep_ids_from:
            new_fm = keep_ids(new_fm, a.keep_ids_from, DROP_KEYS)
        f.write("---\n" + new_fm + "\n---\n" + new_body)
    print(f"whole-file check ok: {n_old} IDs -> {n_new}")
    print(f"blocks {st['blocks']}  split {st['split']}  markers {st['markers']}  "
          f"segments after {st['pieces']}  longest {st['max'][0]} pieces ({st['max'][1]})")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
