#!/usr/bin/env python3
"""Segment Tibetan prose for Loshimi, following the Annotator Specification v1.

Subcommands
-----------
  draft     normalise the source with botok-rs `normalize_corpus`, then make the
            deterministic first pass: source.normalized.txt + draft.json + report.md
  edit      apply a reviewer's ops file (merge / split / note) to a draft
  check     validate a draft or final segment file against its source
  finalize  check, then write the deliverables: a JSON list of {text, note?}
            and a markdown file with one segment per paragraph (segments
            separated by a blank line, i.e. two line breaks; the spaces at the
            edges of a segment are kept)

Normalisation comes first. `draft` runs `normalize_corpus` from botok-rs
(https://github.com/WeBuddhist/botok-rs) on the source and writes the result to
OUTDIR/source.normalized.txt. From then on THAT file is the source: the
segments rebuild it exactly, and `edit`, `check` and `finalize` must be given
it, not the raw file. `--no-normalize` skips the step (the raw file is then
the source).

Every subcommand that writes enforces the spec's first ground rule: the
segments, joined back together, reproduce the source exactly (character for
character, whitespace included). A write that would break this aborts and
writes nothing.

Boundaries are legal only after a punctuation boundary (spec §2.3): a shad
cluster (། ། / །། / ༎ ...), a terma mark (༔), or a visarga (ཿ) that closes a
mantra. Whitespace after the punctuation belongs to the segment it follows, so
no segment starts with whitespace.

Usage
-----
  python3 loshimi_segment.py draft SOURCE OUTDIR --genre instruction|commentary|narrative|letter|catalogue
  (then pass OUTDIR/source.normalized.txt as SOURCE below)
  python3 loshimi_segment.py edit  SOURCE DRAFT OPS OUT
  python3 loshimi_segment.py check SOURCE SEGMENTS [--report REPORT.md]
  python3 loshimi_segment.py finalize SOURCE DRAFT OUT [--md OUT.md]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# Characters and syllables
# --------------------------------------------------------------------------
TSHEG = "་"
TSHEG_NB = "༌"
SHAD = "།"
NYIS_SHAD = "༎"
TERMA = "༔"
VISARGA = "ཿ"
SHAD_CHARS = "།༎༏༐༑"
PUNCT_CHARS = SHAD_CHARS + TERMA

# A punctuation cluster: shads / terma marks, possibly separated by spaces or a
# tsheg ("། །", "།།", "༔ ༔"), then any trailing whitespace.
CLUSTER_RE = re.compile(rf"[{PUNCT_CHARS}](?:[ \t {TSHEG}]*[{PUNCT_CHARS}])*\s*")
# A visarga closing a mantra, when whitespace follows (a following shad is
# caught by CLUSTER_RE instead).
VISARGA_RE = re.compile(rf"{VISARGA}\s+")

PAGE_MARK_RE = re.compile(r"-{2,}\s*page\s*\d+\s*-{2,}", re.I)
FOOTNOTE_RE = re.compile(r"\[\^[^\]]*\]")
SYLLABLE_RE = re.compile(r"[ཀ-ྼ]+")
FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---\n", re.S)


def count_syllables(text: str) -> int:
    """Syllables = runs of Tibetan letters. Not thrown off by a tsheg before the
    shad, "ག །", the non-breaking tsheg, footnote markers or page markers."""
    return len(SYLLABLE_RE.findall(FOOTNOTE_RE.sub("", PAGE_MARK_RE.sub("", text))))


def core_of(text: str) -> str:
    """The unit's words: page/footnote markers removed, edge punctuation and
    whitespace stripped, internal line breaks removed (OCR line wraps)."""
    t = FOOTNOTE_RE.sub("", PAGE_MARK_RE.sub("", text))
    t = re.sub(r"[\r\n]+", "", t)
    t = t.strip(f" \t {PUNCT_CHARS}{TSHEG}{TSHEG_NB}༄༅༆༇༈༉༊")
    return t


def syllables_of(core: str) -> list[str]:
    return [s for s in re.split(rf"[{TSHEG}{TSHEG_NB}\s{PUNCT_CHARS}]+", core) if s]


# --------------------------------------------------------------------------
# Units: the stretches between legal boundaries
# --------------------------------------------------------------------------
def split_units(text: str) -> list[str]:
    ends = set()
    for m in CLUSTER_RE.finditer(text):
        ends.add(m.end())
    for m in VISARGA_RE.finditer(text):
        ends.add(m.end())
    ends = sorted(e for e in ends if 0 < e < len(text))
    units, last = [], 0
    for e in ends:
        units.append(text[last:e])
        last = e
    units.append(text[last:])
    return [u for u in units if u]


def legal_boundaries(text: str) -> set[int]:
    """Every offset where a segment may end (besides len(text))."""
    out, pos = set(), 0
    for u in split_units(text):
        pos += len(u)
        out.add(pos)
    return out


def ends_double_shad(unit: str) -> bool:
    s = unit.rstrip()
    m = re.search(rf"[{PUNCT_CHARS}](?:[ \t {TSHEG}]*[{PUNCT_CHARS}])*$", s)
    if not m:
        return False
    cluster = m.group(0)
    if sum(cluster.count(c) for c in SHAD_CHARS) >= 2 or NYIS_SHAD in cluster:
        return True
    # After ཀ / ག the pāda end is written "ག །" (space + single shad).
    before = s[: m.start()]
    return before.endswith(("ཀ ", "ག ", "ཀ ", "ག "))


# --------------------------------------------------------------------------
# Labels (spec §3–§7, plus the signals commentary-segment uses)
# --------------------------------------------------------------------------
NUM = "(?:གཉིས|གསུམ|བཞི|ལྔ|དྲུག|བདུན|བརྒྱད|དགུ|བཅུ)"
ORDINAL_RE = re.compile(r"^(?:དང་པོ|གཉིས་པ|གསུམ་པ|བཞི་པ|ལྔ་པ|དྲུག་པ|བདུན་པ|བརྒྱད་པ|དགུ་པ|བཅུ་པ)(?:[་༌]|$)")
OUTLINE_RE = re.compile(rf"(?:ལ(?:་|འང་|་ཡང་)){NUM}(?:་(?:སྟེ|ཏེ|ལས|ཡོད|སོ|ཡོད་དེ|ཡོད་པ་ལས|ཡོད་པའི་))?$"
                        rf"|{NUM}་(?:སྟེ|ཏེ|ལས|སོ)$|{NUM}་(?:ཡོད་པ|ཡོད་དེ)$"
                        r"|སྔོན་འགྲོ.*དངོས་གཞི.*རྗེས")
HOMAGE_START_RE = re.compile(r"^(?:ན་མོ|ནཱ་མོ|ན་མཿ|ན་མོཿ|ནམོ)")
HOMAGE_END_RE = re.compile(r"ཕྱག་འཚལ་(?:ལོ|འོ)$")
TITLE_END_RE = re.compile(r"བཞུགས(?:་སོ|་ས་ལགས་སོ)?$")
CLOSING_RE = re.compile(r"སརྦ|མངྒ|མང་ག་ལཾ|ཤུ་བྷ|ཤྲེ་ཡོ|^དགེའོ$|^དགེ་འོ$|^དགེ་ལེགས|^བཀྲ་ཤིས")
COLOPHON_START_RE = re.compile(r"^(?:ཅེས|ཞེས)[་༌](?:པའང|པ་འདི|བྱ་བ་འདི|པ་འདིའང|པ་ཡང|བགྱི་བ་འདི)")
COLOPHON_MARK_RE = re.compile(r"(?:གྱིས|ཀྱིས|གིས|ཡིས)་སྦྱར་བ|མིང་པས་སོ$|བཀོད་པའོ$|བྲིས་པའོ$|སྦྱར་བའོ$")
RUBRIC_START_RE = re.compile(r"^(?:ཞེས|ཅེས)[་༌]|^ཤེས[་༌](?!བཞིན|རབ|པ|བྱ|ཀྱི|ནས)")
# A bare closing formula ("ཞེས་སོ།", "ཞེས་གསུངས་སོ།"): it only closes the quotation, so
# it stays in the segment of the words it closes (SKILL.md rule 16). A ཞེས་… unit that
# says anything more is a rubric or a new statement (§4.3).
QUOTE_CLOSE_RE = re.compile(r"^(?:ཞེས|ཅེས)་(?:སོ|པའོ|བྱ་བའོ|གསུངས་སོ|བཤད་དོ|གསུངས་པས་སོ|"
                            r"གསུངས|གསུངས་པའོ|གསུངས་པའི་ཕྱིར|གསུངས་པའི་ཕྱིར་རོ|བཤད་པའོ|"
                            r"པ་ལ་སོགས་པ་གསུངས་སོ|སོགས་གསུངས་སོ|འབྱུང་ངོ|བྱུང་ངོ)[་༌]?$")
OBJECTION_END_RE = re.compile(r"(?:ཅེ་ན|ཞེ་ན|སྙམ་ན|ཞེ་ན་ཡང|ཅེ་ན་ཡང)$")
QUOTE_OPEN_END_RE = re.compile(r"(?:ལས|ལས་ཀྱང|གསུངས|ན་རེ|ལས་གསུངས་པ)$")
ABBREV_RE = re.compile(r"…|\.\.\.|(?:སོགས|ནས|ཞེས་པས|བར)$")

FINAL_PARTICLES = {"གོ", "ངོ", "དོ", "ནོ", "བོ", "མོ", "རོ", "ལོ", "སོ", "ཏོ", "ཅིག", "ཤིག", "ཞིག", "ཤོག"}
COPULAS = {"ཡིན", "ཡོད", "མིན", "མེད", "རེད", "འདུག", "ལགས", "སོང", "གདའ", "ཡོང"}
STEP_VERBS = {"བསམ", "བཟླ", "བཟླས", "འབུལ", "ཕུལ", "བསྐྱེད", "བསྒོམ", "བརྗོད", "བྱ", "བྱས", "བགྱི",
              "གདབ", "བཏབ", "བཞག", "བཅིང", "བསྡུ", "བསྟིམ", "ཐིམ", "བཤགས", "དབྱུང", "བསྔོ",
              "གཏོར", "བསྐོར", "བཀྲམ", "བཅའ", "སྦྱང", "བརྟག", "བལྟ", "བཟུང", "གཞུག", "བསྲེག"}
LEADIN_ENDS = {"ནི", "སྟེ", "ཏེ", "དེ", "ལ", "ནས", "ལས", "ན"}

SKT_MARK_RE = re.compile(r"[ཱཾྃཿ྄ྀཊཋཌཎཥ]|བཛྲ|ཧཱུྃ|ཨོཾ|ཕཊ|སྭཱ|ཧཱ|ཧྲཱི|བྷ")


def is_final(core: str, genre: str) -> str | None:
    syl = syllables_of(core)
    if not syl:
        return None
    last = syl[-1]
    if last in FINAL_PARTICLES or (last.endswith("འོ") and len(last) > 2):
        return "final"
    if last in COPULAS:
        return "final-copula"
    if last in STEP_VERBS:
        return "final-step"
    if genre == "commentary":
        if last == "ཕྱིར":
            return "final-phyir"
        if last in ("ཏེ", "སྟེ"):
            return "final-te"
    return None


def skt_ratio(core: str) -> float:
    syl = syllables_of(core)
    if not syl:
        return 0.0
    return sum(1 for s in syl if SKT_MARK_RE.search(s)) / len(syl)


def label_unit(unit: str, offset: int, total: int, first_content: bool, genre: str) -> str:
    core = core_of(unit)
    n = count_syllables(unit)
    if n == 0:
        return "empty"
    syl = syllables_of(core)
    last = syl[-1] if syl else ""
    if CLOSING_RE.search(core) and n <= 12:
        return "closing"
    if TITLE_END_RE.search(core):
        return "title"
    if HOMAGE_START_RE.search(core) or (HOMAGE_END_RE.search(core) and n <= 30):
        return "homage"
    late = offset >= 0.6 * total
    if COLOPHON_START_RE.search(core):
        return "colophon" if late else "rubric"
    if OUTLINE_RE.search(core) and n <= 40:
        return "outline"
    if ORDINAL_RE.search(core) and last in ("ནི", "ལ") and n <= 30:
        return "heading"
    if ORDINAL_RE.search(core) and n <= 3:
        return "heading"
    if ORDINAL_RE.search(core) and n <= 15 and not is_final(core, genre) and last not in LEADIN_ENDS \
            and not RUBRIC_START_RE.search(core):
        return "heading-bare"
    ratio = skt_ratio(core)
    if ratio >= 0.5 and n >= 1:
        return "abbrev" if ABBREV_RE.search(core) else "mantra"
    if RUBRIC_START_RE.search(core):
        return "rubric"
    if OBJECTION_END_RE.search(core):
        return "objection"
    if genre == "commentary" and QUOTE_OPEN_END_RE.search(core):
        return "quote-open"
    if is_final(core, genre):
        return is_final(core, genre)
    if last in LEADIN_ENDS:
        return "leadin"
    if first_content and n <= 40:
        return "title?"
    return "plain"


# --------------------------------------------------------------------------
# Verse inside prose: stanza detection (adapted from commentary-segment)
# --------------------------------------------------------------------------
PADA_MIN, PADA_MAX, TOL = 6, 11, 1
NOT_PADA = {"homage", "rubric", "mantra", "abbrev", "heading", "outline", "title",
            "colophon", "closing", "empty", "objection"}


def _ends_sentence(core: str) -> bool:
    syl = syllables_of(core)
    return bool(syl) and (syl[-1] in FINAL_PARTICLES or syl[-1] in COPULAS or syl[-1].endswith("འོ"))


def pada_like(unit: str, label: str) -> bool:
    if label == "leadin" and not ends_double_shad(unit):
        return False  # "…ནི།" introducing a verse is prose, not its first line
    return label not in NOT_PADA and PADA_MIN <= count_syllables(unit) <= PADA_MAX


def find_stanzas(units: list[str], labels: list[str]) -> dict[int, tuple[int, str]]:
    """Map start index -> (end index exclusive, note) for each stanza found."""
    out: dict[int, tuple[int, str]] = {}
    i, n = 0, len(units)
    while i < n:
        if not pada_like(units[i], labels[i]):
            i += 1
            continue
        j, counts = i, []
        while j < n and pada_like(units[j], labels[j]):
            c = count_syllables(units[j])
            if counts and max(counts + [c]) - min(counts + [c]) > TOL:
                break
            counts.append(c)
            j += 1
        run = list(range(i, j))
        cores = [core_of(units[k]) for k in run]
        frac_double = sum(1 for k in run if ends_double_shad(units[k])) / len(run)
        all_final = all(_ends_sentence(c) for c in cores)
        if len(run) < 4:
            ok = len(run) >= 2 and frac_double == 1
        else:
            ok = frac_double >= 0.5 or max(counts) == min(counts)
        ok = ok and not all_final
        if not ok:
            i += 1
            continue
        note = "" if frac_double == 1 else (
            "verse detected by metre (some lines end on a single shad): confirm it is verse")
        # Divide the run into stanzas: one stanza per segment (spec §2.4).
        if len(run) <= 4:
            chunks = [run]
        else:
            cuts, cur = [], []
            for k in run:
                cur.append(k)
                if _ends_sentence(core_of(units[k])) and len(cur) >= 2:
                    cuts.append(cur)
                    cur = []
            if cur:
                cuts.append(cur)
            if all(2 <= len(c) <= 6 for c in cuts):
                chunks = cuts
            else:
                chunks = [run[x:x + 4] for x in range(0, len(run), 4)]
                note = (note + "; " if note else "") + "stanza division uncertain: split into 4-line stanzas by count"
        for c in chunks:
            out[c[0]] = (c[-1] + 1, note)
        i = j
    return out


# --------------------------------------------------------------------------
# Draft: group units into segments
# --------------------------------------------------------------------------
STANDALONE = {"title", "homage", "outline", "heading", "heading-bare", "mantra", "closing"}
# A list that closes an outline announced by a heading ending in ལ།:
# "དང་པོ་ལ། སྔོན་འགྲོ་དང་། དངོས་གཞི་གཉིས།", "… དང་གསུམ་མོ།"
LIST_CLOSE_RE = re.compile(rf"{NUM}$|{NUM}་(?:མོ|འོ|སོ|ཡོད|སྟེ|ཏེ|ལས)$|{NUM}(?:འོ|ོ)$")


class Seg:
    def __init__(self):
        self.units: list[str] = []
        self.labels: list[str] = []
        self.rule = ""
        self.notes: list[str] = []

    @property
    def text(self):
        return "".join(self.units)

    def add(self, u, lab):
        self.units.append(u)
        self.labels.append(lab)


def draft_segments(text: str, genre: str) -> list[dict]:
    raw = split_units(text)
    # A unit with no syllable (yig mgo ༄༅། །, ༈ །།, a page marker) opens what
    # follows: attach it forward; a trailing one goes back.
    units: list[str] = []
    carry = ""
    for u in raw:
        if count_syllables(u) == 0:
            carry += u
            continue
        units.append(carry + u)
        carry = ""
    if carry:
        if units:
            units[-1] += carry
        else:
            units.append(carry)
    total = len(text)
    labels, offset, seen_content = [], 0, False
    for u in units:
        lab = label_unit(u, offset, total, not seen_content, genre)
        if lab != "empty":
            seen_content = True
        labels.append(lab)
        offset += len(u)

    stanzas = find_stanzas(units, labels)
    segs: list[Seg] = []
    cur = Seg()
    pending_prefix: list[tuple[str, str]] = []  # empty units (yig mgo, ༈ །།) carried forward

    def flush():
        nonlocal cur
        if cur.units:
            segs.append(cur)
        cur = Seg()

    def start(rule):
        nonlocal pending_prefix
        flush()
        cur.rule = rule
        for u, lab in pending_prefix:
            cur.add(u, lab)
        pending_prefix = []

    i, n = 0, len(units)
    while i < n:
        u, lab = units[i], labels[i]

        if lab == "empty":
            if cur.units and not cur.rule.startswith("standalone") and cur.labels[-1] not in ("empty",) \
                    and not is_closed(cur, genre):
                cur.add(u, lab)  # stray mark inside an open sentence
            else:
                pending_prefix.append((u, lab))
            i += 1
            continue

        if i in stanzas:
            end, note = stanzas[i]
            join_intro = (genre == "commentary" and cur.units and cur.labels[-1] == "quote-open"
                          and not is_closed(cur, genre))
            if join_intro:
                cur.rule = "citation-intro+stanza"
            else:
                start("stanza")
            for k in range(i, end):
                cur.add(units[k], "pada")
            if note:
                cur.notes.append(note)
            flush()
            i = end
            # Rule 16: a bare closing stays with the stanza it closes, whatever the
            # genre and however many stanzas come before.
            if i < n and i not in stanzas and is_bare_closing(units[i]):
                segs[-1].add(units[i], "quote-close")
                i += 1
                continue
            # §5.3: a single-stanza citation keeps its closing ཞེས་གསུངས་སོ། when short.
            if (genre == "commentary" and segs[-1].rule == "citation-intro+stanza"
                    and i not in stanzas and i < n and labels[i] == "rubric"
                    and is_final(core_of(units[i]), genre)
                    and count_syllables(segs[-1].text + units[i]) <= 46):
                segs[-1].add(units[i], "quote-close")
                segs[-1].rule = "short-citation"
                i += 1
            continue

        if lab in STANDALONE:
            if lab == "mantra" and segs and not cur.units and segs[-1].rule == "standalone:mantra" \
                    and not pending_prefix:
                segs[-1].add(u, lab)  # consecutive mantra units are one recitation
                i += 1
                continue
            start(f"standalone:{lab}")
            cur.add(u, lab)
            if lab == "heading-bare":
                cur.notes.append("heading without ནི / ལ: confirm it is a section heading (§3)")
            if lab == "heading" and syllables_of(core_of(u))[-1:] == ["ལ"]:
                # "དང་པོ་ལ།" + its list ending in a number is one outline statement
                k, items = i + 1, []
                while k < n and len(items) < 8 and labels[k] not in STANDALONE | {"colophon", "rubric"} \
                        and count_syllables(units[k]) <= 15:
                    items.append(k)
                    if LIST_CLOSE_RE.search(core_of(units[k])):
                        break
                    k += 1
                if items and LIST_CLOSE_RE.search(core_of(units[items[-1]])):
                    for k in items:
                        cur.add(units[k], "outline-item")
                    cur.rule = "standalone:outline"
                    i = items[-1]
            if lab == "outline":
                # absorb the announced list: short non-final items up to a closing item
                k, items = i + 1, []
                while k < n and len(items) < 10 and labels[k] not in STANDALONE | {"colophon", "rubric"} \
                        and count_syllables(units[k]) <= 12:
                    items.append(k)
                    if is_final(core_of(units[k]), genre):
                        break
                    k += 1
                if items and is_final(core_of(units[items[-1]]), genre):
                    for k in items:
                        cur.add(units[k], "outline-item")
                    i = items[-1]
            flush()
            i += 1
            continue

        if lab == "colophon":
            start("colophon")
            cur.add(u, lab)
            k = i + 1
            while k < n and labels[k] != "closing":
                cur.add(units[k], labels[k])
                k += 1
            flush()
            i = k
            continue

        if not cur.units and not pending_prefix and segs and is_bare_closing(u) \
                and not segs[-1].rule.startswith("standalone") and segs[-1].rule != "colophon":
            # Rule 16: the quoted words ended on a final particle and were already
            # flushed; their bare closing goes back to them.
            segs[-1].add(u, "quote-close")
            i += 1
            continue

        if lab == "rubric":
            # After a recitation (stanza, mantra) or a closed step the rubric
            # opens a new segment (§4.3); inside an open step it continues it
            # ("ཨོཾ་…ཨརྒྷཾ་ནས། ཤབྟ་…སྭཱ་ཧཱ། ཞེས་པས་མཆོད།", §4.4).
            if cur.units and not cur.rule.startswith("standalone"):
                cur.add(u, lab)
            else:
                start("rubric")
                cur.add(u, lab)
        else:
            if not cur.units:
                start("statement")
            elif cur.rule.startswith("standalone") or cur.rule in ("stanza",):
                start("statement")
            cur.add(u, lab)

        if is_closed(cur, genre):
            flush()
        i += 1

    if pending_prefix:
        if cur.units:
            for u, lab in pending_prefix:
                cur.add(u, lab)
        elif segs:
            for u, lab in pending_prefix:
                segs[-1].add(u, lab)
        else:
            cur.rule = "empty"
            for u, lab in pending_prefix:
                cur.add(u, lab)
    flush()

    if genre == "instruction":
        segs = group_short_commands(segs)
    segs = [p for s in segs for p in split_long(s)]

    out = []
    for idx, s in enumerate(segs, 1):
        syl = count_syllables(s.text)
        flags = list(s.notes)
        if syl > 70:
            flags.append("over 70 syllables: split at a sentence end only if it covers more than one step/statement (§1, §2.5, §4.6)")
        if "title?" in s.labels:
            flags.append("title by position only: confirm this is the name of the work (§3)")
        if s.labels and s.labels[-1] == "final-te":
            flags.append("ended on …ཏེ། / …སྟེ།: confirm the statement is complete here (§5.2)")
        if s.rule == "rubric" and s.labels[0] == "colophon":
            flags.append("colophon-like opener before the last 40% of the text: treated as a rubric")
        if any(l == "abbrev" for l in s.labels):
            flags.append("abbreviated recitation kept inside its instruction (§4.4)")
        if s.rule == "statement" and s.labels and s.labels[-1] in ("leadin", "plain", "quote-open", "objection") \
                and idx < len(segs) and segs[idx].rule not in ("stanza", "standalone:mantra", "citation-intro+stanza"):
            flags.append("segment ends without a sentence-final ending")
        out.append({
            "id": f"s{idx:04d}",
            "text": s.text,
            "syllables": syl,
            "rule": s.rule,
            "labels": s.labels,
            "flags": flags,
            "note": "",
        })
    return out


def is_bare_closing(unit: str) -> bool:
    return bool(QUOTE_CLOSE_RE.search(core_of(unit)))


def is_closed(seg: Seg, genre: str) -> bool:
    if not seg.units:
        return False
    lab = seg.labels[-1]
    if lab in ("rubric", "abbrev"):
        # "ཞེས་…བསམ།" closes its step (§4.3). A bare closing formula ("ཞེས་སོ།")
        # ends the segment of the quotation it closes (rule 16); with nothing
        # before it (after a mantra or heading) it cannot stand alone.
        u = seg.units[-1]
        if is_bare_closing(u):
            return len(seg.units) > 1
        return bool(is_final(core_of(u), genre))
    if lab.startswith("final"):
        if lab == "final-te" and count_syllables(seg.text) < 10:
            return False
        return True
    return False


# Clause endings a long sentence may be divided at, strongest first (§1, §4.6,
# §6.2). Used only when a segment runs past 70 syllables; every cut is flagged.
CLAUSE_TIERS = [
    {"ཏེ", "སྟེ", "དེ"},
    {"ནས", "པས", "བས", "ཕྱིར"},
    {"ཅིང", "ཞིང", "ཤིང", "ཀྱང", "ཡང"},
    {"དང", "ལ", "ན"},
]
LONG_LIMIT, MIN_PIECE = 70, 15


def split_long(seg: Seg) -> list[Seg]:
    total = count_syllables(seg.text)
    if total <= LONG_LIMIT or not seg.rule in ("statement", "rubric", "command-run", "colophon") \
            or len(seg.units) < 2:
        return [seg]
    counts = [count_syllables(u) for u in seg.units]
    best = None
    left = 0
    for k in range(len(seg.units) - 1):
        left += counts[k]
        if left < MIN_PIECE or total - left < MIN_PIECE:
            continue
        syl = syllables_of(core_of(seg.units[k]))
        last = syl[-1] if syl else ""
        tier = next((t for t, words in enumerate(CLAUSE_TIERS) if last in words), None)
        if seg.labels[k].startswith("final"):
            tier = -1
        if tier is None:
            continue
        key = (tier, abs(total / 2 - left))
        if best is None or key < best[0]:
            best = (key, k, last)
    if best is None:
        return [seg]
    _, k, last = best
    a, b = Seg(), Seg()
    a.rule, b.rule = seg.rule, "statement" if seg.rule != "colophon" else "colophon"
    for u, l in zip(seg.units[: k + 1], seg.labels[: k + 1]):
        a.add(u, l)
    for u, l in zip(seg.units[k + 1:], seg.labels[k + 1:]):
        b.add(u, l)
    a.notes = list(seg.notes) + [f"long sentence divided after …{last}། (over 70 syllables): confirm the cut, or merge back if it cannot be split sensibly (§2.5)"]
    return split_long(a) + split_long(b)


def group_short_commands(segs: list[Seg]) -> list[Seg]:
    """§4.5: a run of very short commands (2–6 syllables each) is one step."""
    out: list[Seg] = []
    run: list[Seg] = []

    def short(s: Seg):
        return s.rule == "statement" and count_syllables(s.text) <= 6 and s.labels[-1].startswith("final")

    def close_run():
        if len(run) >= 2 and sum(count_syllables(s.text) for s in run) <= 30:
            m = Seg()
            m.rule = "command-run"
            for s in run:
                for u, l in zip(s.units, s.labels):
                    m.add(u, l)
            m.notes.append("grouped short commands (§4.5): confirm they make up one step")
            out.append(m)
        else:
            out.extend(run)
        run.clear()

    for s in segs:
        if short(s):
            run.append(s)
        else:
            close_run()
            out.append(s)
    close_run()
    return out


# --------------------------------------------------------------------------
# I/O helpers
# --------------------------------------------------------------------------
def read_source(path: Path, body_only: bool) -> str:
    text = path.read_text(encoding="utf-8")
    if text.startswith("﻿"):
        text = text[1:]
    if body_only:
        text = FRONTMATTER_RE.sub("", text, count=1)
    return text


BOTOK_INSTALL = "pip install git+https://github.com/WeBuddhist/botok-rs.git"


def normalize_source(text: str, strip_control: bool = True) -> tuple[str, str]:
    """Run botok-rs `normalize_corpus`: NFC, drop folio openings (༄༅། ། at the
    start of the text or after a blank line), merge line breaks keeping
    syllable boundaries, strip control characters, botok Unicode normalisation,
    ༌ -> ་ and ༎ -> །།. Returns (normalised text, botok-rs version)."""
    try:
        import botok_rs
    except ImportError:
        raise SystemExit(
            "botok-rs is not installed, so normalize_corpus cannot run.\n"
            f"Install it (needs a Rust toolchain):  {BOTOK_INSTALL}\n"
            "On Python > 3.13 prefix PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1; on a Homebrew Python add "
            "--user --break-system-packages (or use a virtual environment).\n"
            "or re-run with --no-normalize to segment the raw file as it is.")
    out = botok_rs.normalize_corpus(text, strip_control=strip_control)
    return out, getattr(botok_rs, "__version__", "unknown")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_segments(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit(f"{path}: expected a JSON list of segments")
    for i, s in enumerate(data):
        if not isinstance(s, dict) or not isinstance(s.get("text"), str):
            raise SystemExit(f"{path}: segment {i} has no string 'text'")
    return data


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


BLANK_LINE_RE = re.compile(r"\n[ \t\u00a0]*\n")
# Whitespace at a segment's edge that includes a line break (only possible with
# --no-normalize: normalize_corpus joins the line breaks).
EDGE_BREAK_RE = re.compile(r"\A\s*[\r\n]|[\r\n]\s*\Z")


def segments_md(segs: list[dict]) -> str:
    """The segmented markdown deliverable: each segment's text as it stands,
    leading and trailing spaces kept (NOT trimmed), segments separated by
    exactly two line breaks (one blank line), ending in one newline. Dropping
    that last newline and splitting on "\\n\\n" gives the segments back in
    order. The one exception is a line break at a segment's edge (possible only
    with --no-normalize): it would blur the separator, so it is dropped. Notes
    are not included (they stay in the JSON). A segment holding a blank line of
    its own would be read as two segments, so it is refused."""
    paras = []
    for i, s in enumerate(segs):
        t = EDGE_BREAK_RE.sub("", s["text"])
        if BLANK_LINE_RE.search(t):
            raise SystemExit(f"segment {i} contains a blank line, which the markdown file would read as a "
                             f"segment break: …{t[:40]!r}…; split it with an op or remove the blank line "
                             "in normalisation")
        paras.append(t)
    md = "\n\n".join(paras) + "\n"
    if md[:-1].split("\n\n") != paras:
        raise SystemExit("markdown round-trip failed: splitting on blank lines does not give the segments back")
    return md


# --------------------------------------------------------------------------
# Check
# --------------------------------------------------------------------------
def check(source: str, segs: list[dict]) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    joined = "".join(s["text"] for s in segs)
    if joined != source:
        k = next((i for i, (a, b) in enumerate(zip(joined, source)) if a != b), min(len(joined), len(source)))
        errors.append(f"segments do not reproduce the source exactly (first difference at character {k}; "
                      f"source …{source[max(0, k-20):k+20]!r}… vs segments …{joined[max(0, k-20):k+20]!r}…). "
                      "If the draft was made from a normalised source, pass <outdir>/source.normalized.txt "
                      "as SOURCE, not the raw file")
        return errors, warnings
    legal = legal_boundaries(source)
    pos = 0
    for i, s in enumerate(segs):
        t = s["text"]
        if not t:
            errors.append(f"segment {i}: empty")
            continue
        pos += len(t)
        if i < len(segs) - 1 and pos not in legal:
            errors.append(f"segment {i}: ends at {pos}, not after a shad / ༔ / closing ཿ (§2.3): …{t[-15:]!r}")
        if count_syllables(t) == 0:
            errors.append(f"segment {i}: holds no Tibetan syllable ({t!r}); attach it to a neighbour")
        if i > 0 and t[:1].isspace():
            warnings.append(f"segment {i}: starts with whitespace; whitespace after punctuation belongs to the segment before")
    # content warnings
    for i, s in enumerate(segs):
        units = split_units(s["text"])
        cores = [core_of(u) for u in units]
        n = count_syllables(s["text"])
        if n > 70:
            warnings.append(f"segment {i}: {n} syllables (over 70)")
        hd = [k for k, c in enumerate(cores) if c and (ORDINAL_RE.search(c) and syllables_of(c)[-1:] == ["ནི"] and count_syllables(c) <= 30)]
        if hd and len([c for c in cores if c]) > 1 and s.get("rule", "") not in ("standalone:outline",):
            warnings.append(f"segment {i}: contains a section heading together with other text (§3: headings stand alone)")
        padas = [k for k, u in enumerate(units) if PADA_MIN <= count_syllables(u) <= PADA_MAX and ends_double_shad(u)]
        if len(padas) > 6 and len(padas) >= 0.8 * len([c for c in cores if c]):
            warnings.append(f"segment {i}: {len(padas)} verse-like lines: two stanzas joined? (§2.4)")
        for k in range(1, len(cores)):
            if RUBRIC_START_RE.search(cores[k]) and not is_bare_closing(units[k]) and k - 1 in padas and len(padas) >= 2 \
                    and s.get("rule") != "short-citation":
                warnings.append(f"segment {i}: a ཞེས / ཅེས rubric follows verse inside one segment (§4.3)")
                break
    for i in range(len(segs) - 1):
        a, b = split_units(segs[i]["text"]), split_units(segs[i + 1]["text"])
        if not a or not b:
            continue
        la, lb = a[-1], b[0]
        if is_bare_closing(lb):
            warnings.append(f"segment {i+1}: starts with a bare closing ({core_of(lb)}): "
                            f"it belongs to the quotation in segment {i} (rule 16)")
        ca, cb = count_syllables(la), count_syllables(lb)
        if (PADA_MIN <= ca <= PADA_MAX and PADA_MIN <= cb <= PADA_MAX and abs(ca - cb) <= TOL
                and ends_double_shad(la) and ends_double_shad(lb)
                and not _ends_sentence(core_of(la))
                and 1 <= sum(1 for u in a if PADA_MIN <= count_syllables(u) <= PADA_MAX) < 4):
            warnings.append(f"segments {i}/{i+1}: a stanza may be split across them (§2.4)")
    return errors, warnings


def stats(segs: list[dict]) -> dict:
    counts = sorted(count_syllables(s["text"]) for s in segs) or [0]

    def pct(p):
        k = max(0, min(len(counts) - 1, round(p * (len(counts) - 1))))
        return counts[k]

    return {
        "segments": len(segs),
        "median": statistics.median(counts),
        "middle_half": f"{pct(0.25)}–{pct(0.75)}",
        "p10_p90": f"{pct(0.10)}–{pct(0.90)}",
        "over_70_pct": round(100 * sum(1 for c in counts if c > 70) / len(counts), 1),
        "max": counts[-1],
    }


def report_md(source_name: str, segs: list[dict], errors, warnings, genre: str | None) -> str:
    st = stats(segs)
    lines = [f"# Segmentation report — {source_name}", ""]
    if genre:
        lines += [f"Genre: **{genre}**", ""]
    lines += [
        "| Syllables per segment | This text | Translators (spec §1) |",
        "| :-- | --: | --: |",
        f"| segments | {st['segments']} | — |",
        f"| median | {st['median']} | 15 |",
        f"| middle half | {st['middle_half']} | 9–27 |",
        f"| 80% fall within | {st['p10_p90']} | 4–46 |",
        f"| over 70 | {st['over_70_pct']}% | about 2% |",
        f"| longest | {st['max']} | — |",
        "",
        "The spec's figures are a guide, not a target (§1, §2.5).",
        "",
        f"## Errors ({len(errors)})", "",
    ]
    lines += [f"- {e}" for e in errors] or ["None."]
    lines += ["", f"## Warnings ({len(warnings)})", ""]
    lines += [f"- {w}" for w in warnings] or ["None."]
    flagged = [s for s in segs if s.get("flags")]
    if flagged:
        lines += ["", f"## Flagged segments for review ({len(flagged)})", ""]
        for s in flagged:
            snippet = re.sub(r"\s+", " ", s["text"]).strip()
            if len(snippet) > 120:
                snippet = snippet[:60] + " … " + snippet[-50:]
            lines.append(f"- **{s.get('id', '?')}** ({count_syllables(s['text'])} syl, {s.get('rule', '')}): "
                         + "; ".join(s["flags"]) + f"  \n  `{snippet}`")
    rules = {}
    for s in segs:
        r = s.get("rule")
        if r:
            rules[r] = rules.get(r, 0) + 1
    if rules:
        lines += ["", "## Segments by rule", "", "| rule | count |", "| :-- | --: |"]
        lines += [f"| {r} | {c} |" for r, c in sorted(rules.items(), key=lambda x: -x[1])]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Edit
# --------------------------------------------------------------------------
def apply_ops(source: str, segs: list[dict], ops: list[dict]) -> list[dict]:
    by_id = {s["id"]: s for s in segs}
    order = [s["id"] for s in segs]
    legal = legal_boundaries(source)
    starts, pos = {}, 0
    for s in segs:
        starts[s["id"]] = pos
        pos += len(s["text"])

    for op in ops:
        if op.get("op") == "note":
            sid = op["id"]
            if sid not in by_id:
                raise SystemExit(f"note: unknown id {sid}")
            by_id[sid]["note"] = op["note"]

    for op in ops:
        if op.get("op") != "split":
            continue
        sid, after = op["id"], op["after"]
        if sid not in by_id:
            raise SystemExit(f"split: unknown id {sid}")
        s = by_id[sid]
        k = s["text"].find(after)
        if k < 0 or s["text"].find(after, k + 1) >= 0:
            raise SystemExit(f"split {sid}: 'after' text must occur exactly once in the segment: {after!r}")
        cut = k + len(after)
        # whitespace after the punctuation stays with the first half
        while cut < len(s["text"]) and s["text"][cut].isspace():
            cut += 1
        if cut >= len(s["text"]) or starts[sid] + cut not in legal:
            raise SystemExit(f"split {sid}: the cut after {after!r} is not at a legal boundary (§2.3)")
        a, b = dict(s), dict(s)
        a.update(id=sid + "a", text=s["text"][:cut], flags=[], note=s.get("note", ""))
        b.update(id=sid + "b", text=s["text"][cut:], flags=[], note="")
        a["rule"] = b["rule"] = "edit:split"
        idx = order.index(sid)
        order[idx:idx + 1] = [a["id"], b["id"]]
        by_id.pop(sid)
        by_id[a["id"]], by_id[b["id"]] = a, b
        starts[a["id"]], starts[b["id"]] = starts[sid], starts[sid] + cut

    for op in ops:
        if op.get("op") != "merge":
            continue
        ids = op["ids"]
        if len(ids) < 2 or any(i not in by_id for i in ids):
            raise SystemExit(f"merge: unknown or split id in {ids} (do not merge and split the same segment)")
        idxs = [order.index(i) for i in ids]
        if idxs != list(range(idxs[0], idxs[0] + len(ids))):
            raise SystemExit(f"merge: ids {ids} are not consecutive")
        parts = [by_id[i] for i in ids]
        m = dict(parts[0])
        m["text"] = "".join(p["text"] for p in parts)
        m["rule"] = "edit:merge"
        m["flags"] = []
        m["note"] = "; ".join(p.get("note", "") for p in parts if p.get("note"))
        order[idxs[0]:idxs[-1] + 1] = [m["id"]]
        for i in ids:
            by_id.pop(i)
        by_id[m["id"]] = m

    out = [by_id[i] for i in order]
    for s in out:
        s["syllables"] = count_syllables(s["text"])
    return out


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("draft")
    d.add_argument("source", type=Path)
    d.add_argument("outdir", type=Path)
    d.add_argument("--genre", required=True,
                   choices=["instruction", "commentary", "narrative", "letter", "catalogue"])
    d.add_argument("--body-only", action="store_true", help="drop YAML frontmatter from a .md source")
    d.add_argument("--no-normalize", action="store_true",
                   help="skip botok-rs normalize_corpus and segment the raw file as it is")
    d.add_argument("--keep-control", action="store_true",
                   help="normalize_corpus with strip_control=False (keep Unicode C* characters)")

    e = sub.add_parser("edit")
    e.add_argument("source", type=Path)
    e.add_argument("draft", type=Path)
    e.add_argument("ops", type=Path)
    e.add_argument("out", type=Path)
    e.add_argument("--body-only", action="store_true")

    c = sub.add_parser("check")
    c.add_argument("source", type=Path)
    c.add_argument("segments", type=Path)
    c.add_argument("--report", type=Path)
    c.add_argument("--body-only", action="store_true")

    f = sub.add_parser("finalize")
    f.add_argument("source", type=Path)
    f.add_argument("draft", type=Path)
    f.add_argument("out", type=Path)
    f.add_argument("--md", type=Path,
                   help="segmented markdown output (default: OUT with the suffix .md)")
    f.add_argument("--body-only", action="store_true")

    a = ap.parse_args(argv)
    source = read_source(a.source, a.body_only)

    if a.cmd == "draft":
        raw = source
        meta = {"source": str(a.source), "raw_sha256": sha256(raw), "raw_chars": len(raw),
                "genre": a.genre, "normalized": not a.no_normalize}
        if not a.no_normalize:
            source, version = normalize_source(raw, strip_control=not a.keep_control)
            norm_path = a.outdir / "source.normalized.txt"
            norm_path.parent.mkdir(parents=True, exist_ok=True)
            norm_path.write_text(source, encoding="utf-8")
            meta.update({"normalizer": "botok_rs.normalize_corpus", "botok_rs_version": version,
                         "strip_control": not a.keep_control, "segmented_source": str(norm_path),
                         "normalized_sha256": sha256(source), "normalized_chars": len(source)})
            print(f"normalize: botok-rs {version} normalize_corpus, {len(raw)} -> {len(source)} chars "
                  f"-> {norm_path}")
        else:
            meta["segmented_source"] = str(a.source)
        segs = draft_segments(source, a.genre)
        errors, warnings = check(source, segs)
        if errors:
            for x in errors:
                print("ERROR:", x, file=sys.stderr)
            raise SystemExit("draft failed its own check; nothing written")
        write_json(a.outdir / "draft.json", segs)
        write_json(a.outdir / "meta.json", meta)
        (a.outdir / "report.md").write_text(report_md(a.source.name, segs, errors, warnings, a.genre),
                                            encoding="utf-8")
        st = stats(segs)
        print(f"draft: {st['segments']} segments, median {st['median']} syl, middle half {st['middle_half']}, "
              f"over 70: {st['over_70_pct']}%; {sum(1 for s in segs if s['flags'])} flagged, "
              f"{len(warnings)} warnings -> {a.outdir}/draft.json, report.md")
        if not a.no_normalize:
            print(f"next: pass {a.outdir / 'source.normalized.txt'} as SOURCE to edit / check / finalize")
        return

    if a.cmd == "edit":
        segs = apply_ops(source, load_segments(a.draft), json.loads(a.ops.read_text(encoding="utf-8")))
        errors, warnings = check(source, segs)
        if errors:
            for x in errors:
                print("ERROR:", x, file=sys.stderr)
            raise SystemExit("edited draft fails the check; nothing written")
        write_json(a.out, segs)
        print(f"edit: {len(segs)} segments, {len(warnings)} warnings -> {a.out}")
        return

    if a.cmd == "check":
        segs = load_segments(a.segments)
        errors, warnings = check(source, segs)
        if a.report:
            a.report.write_text(report_md(a.source.name, segs, errors, warnings, None), encoding="utf-8")
        for x in errors:
            print("ERROR:", x)
        for x in warnings:
            print("warning:", x)
        st = stats(segs)
        print(f"check: {st['segments']} segments, median {st['median']}, middle half {st['middle_half']}, "
              f"80% {st['p10_p90']}, over 70 {st['over_70_pct']}% — {len(errors)} errors, {len(warnings)} warnings")
        raise SystemExit(1 if errors else 0)

    if a.cmd == "finalize":
        segs = load_segments(a.draft)
        errors, _ = check(source, segs)
        if errors:
            for x in errors:
                print("ERROR:", x, file=sys.stderr)
            raise SystemExit("not finalized: fix the errors first")
        final = []
        for s in segs:
            item = {"text": s["text"]}
            if s.get("note"):
                item["note"] = s["note"]
            final.append(item)
        md = segments_md(final)
        md_path = a.md or a.out.with_suffix(".md")
        write_json(a.out, final)
        md_path.write_text(md, encoding="utf-8")
        print(f"finalize: {len(final)} segments, {sum(1 for s in final if 'note' in s)} with notes -> {a.out}, "
              f"{md_path}")


if __name__ == "__main__":
    main()
