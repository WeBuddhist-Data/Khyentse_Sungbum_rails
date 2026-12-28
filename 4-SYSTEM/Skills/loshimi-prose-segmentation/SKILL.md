---
name: loshimi-prose-segmentation
description: >
  Segment a Tibetan prose text into translation units for the Loshimi translation studio,
  following the Annotator Specification "Segmenting Tibetan Prose" v1.0: one step,
  statement or sentence per segment (median about 15 syllables), split only after a
  shad / ༔ / closing ཿ, verse split by stanza, titles, homages, outline statements,
  headings, mantras, colophons and closing words as their own segments. A script drafts
  the segments, the model reviews the flagged ones through merge / split / note operations
  the script applies, and the deliverables are a JSON list of exact source substrings with
  optional notes and a segmented markdown file (one segment per paragraph, segments
  separated by two line breaks). The source is first normalised with `normalize_corpus` from botok-rs.
  Use for "segment this text for Loshimi", "split this prose into
  translation segments", "prepare segments for the translators", "Loshimi segmentation".
profile: any
---

# loshimi-prose-segmentation

Produces the segment file a Loshimi translator works from: the whole Tibetan text cut into the stretches a translator renders as one unit of English. The rules are the Annotator Specification v1.0, bundled at [`references/annotator-spec-v1.md`](references/annotator-spec-v1.md). Where this file and the spec disagree, the spec wins, with one exception: the closing of a citation (rule 16), changed after annotator feedback and awaiting confirmation by the Loshimi translators.

The first step is always normalisation: `normalize_corpus` from [botok-rs](https://github.com/WeBuddhist/botok-rs) cleans the raw corpus text (Unicode, line breaks, folio openings) before anything is segmented. The normalised text is saved and becomes the source of record. Every later step and the deliverable are measured against it, not against the raw file.

The skill prevents three failures: segments that no longer add up to the source (a character dropped, a space normalised, a page marker moved); cuts in the wrong place (inside a syllable, inside a stanza, a heading glued to its passage); and silent guesses (an ambiguous cut made without a note). A deterministic script guarantees the first two. The model handles the cuts that depend on sense, and records every uncertain one in a note.

It reuses the mechanics of `commentary-segment` (syllable counting, the stanza detector, quotation and objection markers, the strict whitespace-exact no-loss check, a draft–review–approve flow). It does not use that skill's layout: Loshimi segments are much shorter (median 15 syllables, against 32–108 for the vault's functional units) and are delivered as JSON, not as markdown paragraphs. See [Relation to `commentary-segment`](#relation-to-commentary-segment).

---

## Inputs

| Input | Description |
|---|---|
| `source` | The raw Tibetan text, UTF-8: a plain `.txt` (e.g. `0-INBOX/raw-data/<id>/<id>_<edition>_OCR.txt`) or a vault `.md` (pass `--body-only` to drop its YAML frontmatter). `draft` normalises it and saves the result as `source.normalized.txt`. The segments rebuild **that normalised text exactly**. |
| `botok-rs` | The Python package `botok_rs` (provides `normalize_corpus`). It is not on PyPI. Install it from GitHub, which compiles Rust (needs `cargo`): `pip install git+https://github.com/WeBuddhist/botok-rs.git`. On Python newer than 3.13, prefix `PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1` (its PyO3 0.22 refuses newer versions otherwise). On a Homebrew Python, add `--user --break-system-packages` or install into a virtual environment. If it is missing, `draft` stops and says so. It never falls back silently. |
| `text-id` | Short ID for the output folder, e.g. `B653_1977`. |
| `genre` | One of `instruction` (ritual manuals, sadhanas, practice guides, §4), `commentary` (commentary and scholastic prose, §5), `narrative` (history and biography, §6), `letter` (§6.3), `catalogue` (catalogues and lists, §7). For a mixed text, pick the genre of most of it and handle the other parts in review. If the genre is unclear, ask the human. |
| Reference texts *(when supplied)* | Texts already segmented by Loshimi translators (spec §9: not yet supplied). Use them as worked examples. They overrule the *provisional* rules in §5–§7. |

If `source`, `text-id` or `genre` is missing, stop and ask.

## Output

All in `0-INBOX/loshimi/<text-id>/`:

| File | What |
|---|---|
| `source.normalized.txt` | The raw source after botok-rs `normalize_corpus`: **the source of record** for every later step, and delivered with `segments.json` |
| `meta.json` | Raw file path and SHA-256, normaliser and botok-rs version, `strip_control`, normalised SHA-256, genre |
| `draft.json` | The script's first pass: segments with `id`, `syllables`, `rule`, `labels`, `flags`, `note` |
| `report.md` | Statistics against the spec's §1 table, errors, warnings, flagged segments |
| `ops.json` | The review: merge / split / note operations (written by the model) |
| `edited.json` | The draft with the operations applied (same shape as `draft.json`) |
| `segments.json` | **The deliverable** (spec §8): a JSON list of `{"text", "note"?}` in order |
| `segments.md` | **The final segmented file:** the same segments as plain text, untrimmed, one per paragraph, separated by two line breaks. Written by `finalize` alongside `segments.json` |
| `final-report.md` | The check report on `segments.json` |

Nothing is written to `1-SOURCES/` or `2-RAILS/`, and no block IDs are added.

---

## Output file format

`segments.json`, the deliverable. Joined in order, the `text` values reproduce the source exactly. `note` is present only where something needs the translator's attention.

```json
[
  {
    "text": "ལྟ་བ་ཉམས་སུ་ལེན་ཚུལ་ལོ། །",
    "note": "the file begins in the middle of the work"
  },
  {
    "text": "དང་པོ་ལ། སྔོན་འགྲོ་དང་། དངོས་གཞི་གཉིས། "
  },
  {
    "text": "དང་པོ་ནི། "
  },
  {
    "text": "དེས་ན་རྐང་པ་རྡོ་རྗེའི་སྐྱིལ་ཀྲུང་བཅའ། "
  }
]
```

`segments.md`, the final segmented file. Each segment is one paragraph: its text exactly as in `segments.json`, **leading and trailing spaces kept, never trimmed**, and segments separated by exactly two line breaks (`\n\n`, one blank line). The file ends with a single newline. No frontmatter, headings, block IDs or notes. Dropping that last newline and splitting the file on `\n\n` gives back the `text` values of `segments.json` in order.

```markdown
ལྟ་བ་ཉམས་སུ་ལེན་ཚུལ་ལོ། །

དང་པོ་ལ། སྔོན་འགྲོ་དང་། དངོས་གཞི་གཉིས། 

དང་པོ་ནི། 

དེས་ན་རྐང་པ་རྡོ་རྗེའི་སྐྱིལ་ཀྲུང་བཅའ། 
```

The space after a segment's closing shad therefore stays at the end of its line. Do not strip it, by hand or with an editor that removes trailing whitespace on save. The one exception is a line break at the edge of a segment, which can occur only with `--no-normalize`: it is dropped from `segments.md` because it would blur the separator. `segments.json` remains the exact record (rule 1) and the only place the notes are kept. `finalize` refuses to write either file if a segment contains a blank line of its own, since the markdown would read it as two segments.

`draft.json` / `edited.json` (working files), one object per segment:

```json
{
  "id": "s0004",
  "text": "…",
  "syllables": 45,
  "rule": "statement",
  "labels": ["leadin", "plain", "final"],
  "flags": ["…"],
  "note": ""
}
```

`ops.json`, the review operations, applied in this order: notes, then splits, then merges. IDs are the draft's.

```json
[
  {"op": "note",  "id": "s0001", "note": "the file begins in the middle of the work"},
  {"op": "split", "id": "s0004", "after": "ཤིན་ཏུ་གནད་ཆེ་སྟེ།"},
  {"op": "merge", "ids": ["s0048", "s0049"]}
]
```

- `split`: `after` is text that occurs **exactly once** in the segment and ends at a legal boundary (a shad, ༔ or closing ཿ). Whitespace after the cut stays with the first half. The halves become `s0004a` and `s0004b`.
- `merge`: consecutive IDs only. Never merge and split the same segment in one ops file. To do both, run `edit` twice.

---

## Rules

### Normalisation first

0. **Run botok-rs `normalize_corpus` before segmenting.** `draft` does this itself, with `strip_control=True` by default (`--keep-control` turns that off). The function applies NFC, removes folio openings (`༄༅། །` at the very start of the text or right after a blank line; a yig mgo elsewhere is kept), joins line breaks while keeping syllable boundaries (it adds a space only where a line ended on a bare letter), strips Unicode control and format characters, applies botok's Tibetan Unicode normalisation, and maps `༌` → `་` and `༎` → `།།`. These are the only changes to the text, and they are mechanical and deterministic. Rule 2 below applies to the **normalised** text. Use `--no-normalize` only if the human asks for segments of the raw file byte for byte. Record that choice in the report.

### Ground rules (spec §2), enforced by the script

1. **Cover the whole text, in order.** Every character belongs to exactly one segment. `"".join(texts) == source`, whitespace and line breaks included. Whitespace after a punctuation mark belongs to the segment before it, so no segment after the first starts with whitespace.
2. **Don't change the (normalised) text.** No spelling, punctuation or spacing fixes (`། །` stays `། །`, `ག །` stays `ག །`; any line break normalisation left stays). Nothing is added or removed. Page markers (`-- page 353 --`), a yig mgo kept by normalisation and section marks (`༈ །།`) stay where they are, inside the segment they fall in. A mark that opens what follows (`༈ །།`, `༄༅། །`) goes with the following segment.
3. **Split only at a punctuation boundary:** after a shad cluster (`།`, `། །`, `།།`, `༎`), a terma mark (`༔`), or a visarga (`ཿ`) that closes a mantra. Never inside a syllable, never between two syllables joined only by a tsheg, never between the two shads of `། །`.
4. **Verse inside prose is split by stanza:** one stanza per segment, usually four lines. Never split a stanza across segments, and never join two stanzas.
5. **When in doubt, follow the sense, not the length.** Don't split a sentence just because it is long, or join two sentences just because they are short. The §1 figures (median 15; middle half 9–27; 80% within 4–46; about 2% over 70) are a guide, not a target.

### Units that are always their own segment (spec §3)

6. **Title** (ends `…བཞུགས་སོ།`, or the opening name of the work), **homage** (`ན་མོ་…`, `…ཕྱག་འཚལ་ལོ།`), **outline statement** (announces the parts: `…ལ་གསུམ།`, `དང་པོ་ལ། A དང་། B གཉིས།`, `…སྔོན་འགྲོ་དངོས་གཞི་རྗེས་སོ།`, together with the list of parts it announces), **section heading** (ordinal + topic + `ནི།` / `ལ།`), **recited mantra standing alone**, **colophon** (`ཅེས་པའང་…`, `ཞེས་པ་འདི་ཡང་…` + author, request, place), **closing auspicious words** (`སརྦ་མངྒ་ལཾ།`, `དགེའོ།`, `བཀྲ་ཤིས།`).
7. A heading stays on its own however short (`དང་པོ་ནི།`, 3 syllables). Never attach it to the passage it introduces.

### Instructions: ritual manuals, sadhanas, practice guides (spec §4)

8. **One step per segment.** A step usually ends in a verb of doing, thinking or reciting: `…བྱའོ།`, `…བསམ།`, `…བཟླ།`, `…འབུལ།`, `…བསྐྱེད།`.
9. **An instruction that introduces a recitation ends where the recitation begins.** Its typical endings are `…ནི།`, `…སྟེ།`, `…ལ།`, `…ནས།`. The recitation (stanza or mantra) starts a new segment.
10. **A rubric after a recitation starts a new segment.** Rubrics begin `ཞེས་…`, `ཅེས་…`, `ཤེས་…` (e.g. `ཞེས་གསོལ་བ་བཏབ་ཅིང་སྐྱབས་ཡུལ་རང་ལ་ཐིམ་པར་བསམ།`). They go with what follows, not with the verse before them. A bare closing (`ཞེས་སོ།`, `ཞེས་གསུངས་སོ།`) is not a rubric: rule 16 applies to it, in every genre.
11. **Keep an abbreviated recitation inside its instruction.** When only the opening words are given (`…སོགས་`, `…ནས་…`, `…ཞེས་པས་`), don't split it out: `ཨོཾ་…ཨརྒྷཾ་ནས། ཤབྟ་…སྭཱ་ཧཱ།` stays with its instruction.
12. **Group a run of very short commands that make up one step** (each 2–6 syllables) into one segment.
13. **Split a long passage at sentence ends** (`…བྱའོ།`, `…སོ།`, `…ནོ།`) when it runs past about 70 syllables **and** covers more than one step.

### Commentary and scholastic prose (spec §5, *provisional*)

14. Sa bcad headings are their own segments (rule 6).
15. **One statement per segment:** a definition, a claim with its reason, or an objection and its reply. Most statements end in `…ཏེ།`, `…སོ།`, `…ནོ།`, `…ཕྱིར་རོ།`, `…ཕྱིར།`. An objection (`…ཅེ་ན།`, `…ཞེ་ན།`, `…སྙམ་ན།`) stays with its reply (`འོ་ན་…`, or the answer that follows).
16. **Citations:** a short citation stays with its introduction and its closing in one segment (`སྡོམ་འབྱུང་ལས། …ཞེས་གསུངས་པས་སོ།`). A citation of more than one stanza is split by stanza: the introduction (`…ལས།`) goes with the first stanza, and **the closing stays with the last stanza**.
    - *Bare closing:* it only closes the quotation (`ཞེས་སོ།`, `ཞེས་གསུངས་སོ།`, `ཅེས་གསུངས།`, `ཞེས་གསུངས་པའི་ཕྱིར།`). It always stays in the segment of the words it closes, whatever the length of the citation, and is never a segment of its own.
    - *`ཞེས་…` that carries on:* when it brings a new step, statement or argument, it starts the next segment (rule 10): `ཞེས་པས། དངོས་སྣང་སྣ་ཚོགས་འདི་ཆོས་ཅན།…`.
    - *No shad before the closing:* it cannot be cut off (rule 3), so it stays with the citation.
    - *Departure from the spec:* §5.3 of the spec starts a new segment at the closing of a long citation. Annotators found this inconsistent with short citations. Provisional until the Loshimi translators confirm it.
17. **A text that is only an outline:** one heading per segment, or one group of sibling headings when each is only a few syllables.

### History, biography and letters (spec §6, *provisional*)

18. **One event or statement per segment**, usually one sentence ending in `…སོ།`, `…ནོ།`, `…པའོ།`.
19. **Dates, names and lists of teachings received** stay with the sentence that introduces them, unless the list runs past about 70 syllables. Then split between items, in logical groups.
20. **Letters:** the salutation, each point of the body, and the closing (date, place, sender) are separate segments.

### Catalogues and lists (spec §7, *provisional*)

21. One entry per segment, or one group of short entries of the same kind (usually 15–60 syllables). Each category heading is its own segment.

### Notes and working discipline (spec §8, plus the practice of `commentary-segment`)

22. **Use the note field rather than guessing silently.** Note every place where you are unsure whether to split, and every place where the source looks corrupt (OCR damage, a truncated start or end, a misplaced marker). Notes are short, in English, factual.
23. **No OCR repair, no translation, no interpretation.** A corrupt passage is segmented as it stands and noted.
24. **Syllables are counted as runs of Tibetan letters.** A tsheg before the shad, `ག །`, the non-breaking tsheg, footnote markers and page markers do not change the count. Use the script's count. Never count characters or tsheg marks.
25. **Stanza detection is by metre** (2 or more lines of 6–11 syllables, uniform within ±1, ending on a double shad). Runs of complete prose sentences of similar length are not verse. The homage formula and a `ཞེས / ཅེས` line are never pādas. Metre can mislead, so review every verse flagged *by metre*.
26. **The script decides nothing that needs the sense.** Every cut it makes on weak evidence carries a flag. The model resolves each flag with an op or a note.
27. **Never hand-edit the JSON text values.** All changes go through `ops.json` and the `edit` command, which refuses any change that breaks rules 1–3.
28. **The raw source file is never modified.** Normalisation writes a new file, `source.normalized.txt`.

---

## Procedure

Paths below are from the vault root. `S=4-SYSTEM/Skills/loshimi-prose-segmentation/scripts/loshimi_segment.py`.

1. **Read the spec.** Read [`references/annotator-spec-v1.md`](references/annotator-spec-v1.md) in full. If Loshimi reference texts have been supplied (§9), read at least one alongside its source before starting.
2. **Check botok-rs is installed:** `python3 -c "import botok_rs; print(botok_rs.__version__)"`. If it is not, stop and ask the human to install it (`pip install git+https://github.com/WeBuddhist/botok-rs.git`). Do not install it yourself without their go-ahead, and do not skip normalisation on your own.
3. **Look at the source.** Read the opening, a middle stretch and the end of the file. Decide:
   a. the **genre** (`instruction` / `commentary` / `narrative` / `letter` / `catalogue`). Ask the human if it is not clear;
   b. whether the file is the whole work or a fragment (a fragment's first and last segments get a note);
   c. whether it is an OCR file with damage you will need to note.
4. **Normalise and draft.**
   ```
   python3 $S draft <source> 0-INBOX/loshimi/<text-id> --genre <genre> [--body-only] [--keep-control]
   ```
   This runs `normalize_corpus`, writes `source.normalized.txt` and `meta.json`, then drafts from the normalised text. **From here on, `<norm>` = `0-INBOX/loshimi/<text-id>/source.normalized.txt` is the SOURCE for every command.** Passing the raw file instead makes the exact-rebuild check fail. Read the start and end of `<norm>` once to see what normalisation changed. The draft passes the exact-rebuild and legal-boundary checks before anything is written. If it fails, nothing is written. Report the error and stop.
5. **Read `report.md`.** Compare the statistics with the spec's §1 table. A median far above 15 usually means long sentences were left whole. A median far below usually means short headings or verse lines dominate, which is fine. The figures only point to where to look.
6. **Review every flagged segment** (listed in `report.md`), then read the whole draft once in order. For each segment, apply the genre's rules (8–21) and decide one of: keep it, split it, merge it with a neighbour, or keep it and add a note. Watch especially for:
   a. **long sentences divided by the script** (`long sentence divided after …`): keep the cut only if each half is a step or statement a translator can render on its own. Otherwise merge back and note "long sentence, no sensible split";
   b. **verse detected by metre**: confirm it is verse and that each segment is exactly one stanza (rule 4). A stanza mis-cut by line count gets merge and split ops;
   c. **headings and outline statements**: each stands alone (rules 6–7). A heading without `ནི / ལ` was flagged for confirmation;
   d. **rubrics and citations**: the rubric `ཞེས་…` goes with what follows (rule 10), but a bare closing (`ཞེས་སོ།`) stays with the quotation it closes, in every genre (rule 16);
   e. **short commands** grouped by the script (rule 12): confirm they form one step;
   f. **anything ambiguous or corrupt** gets a note (rule 22).
7. **Write `0-INBOX/loshimi/<text-id>/ops.json`** with every merge, split and note from step 6.
8. **Apply and verify.**
   ```
   python3 $S edit <norm> 0-INBOX/loshimi/<text-id>/draft.json 0-INBOX/loshimi/<text-id>/ops.json 0-INBOX/loshimi/<text-id>/edited.json
   ```
   The command refuses a split at an illegal boundary, an `after` text that does not occur exactly once, non-consecutive merges, and any result that does not rebuild the source exactly. Fix `ops.json` and re-run until it succeeds. For a second round of edits, write a new ops file against `edited.json` (its IDs).
9. **Check.**
   ```
   python3 $S check <norm> 0-INBOX/loshimi/<text-id>/edited.json --report 0-INBOX/loshimi/<text-id>/final-report.md
   ```
   Zero errors are required. Resolve each warning (heading glued to text, possible split stanza, stanza joined, rubric after verse, bare closing cut off from its quotation, over 70 syllables) with an op or a note, or confirm it as correct.
10. **Finalize.** This writes `segments.json` and `segments.md` (the segmented markdown, two line breaks between segments, spaces at segment edges kept) in the same folder. `--md <path>` writes the markdown elsewhere.
   ```
   python3 $S finalize <norm> 0-INBOX/loshimi/<text-id>/edited.json 0-INBOX/loshimi/<text-id>/segments.json
   python3 $S check <norm> 0-INBOX/loshimi/<text-id>/segments.json --report 0-INBOX/loshimi/<text-id>/final-report.md
   ```
11. **Report to the human:** the botok-rs version and how much normalisation changed (from `meta.json`), segment count, the §1 statistics against the spec, the number of notes, and a short list of judgment calls (rules where the *provisional* §5–§7 guidance was applied, or where you departed from a flag). The Loshimi translator who reviews the file confirms or corrects the provisional rules. Record their corrections for the next version of the spec. Do not change this skill on your own.

---

## Relation to `commentary-segment`

| | `commentary-segment` | `loshimi-prose-segmentation` |
|---|---|---|
| Purpose | Citable blocks in a `1-SOURCES/` commentary, before TOC and block IDs | Translation units for Loshimi translators |
| Granularity | Functional units, median 32–108 syllables (or a 40-syllable cap) | Step / statement / sentence, median about 15 |
| Output | Markdown paragraphs in `0-INBOX/`, later the source file | JSON list of exact substrings + notes, and a segmented `.md` (two line breaks between segments) |
| Pre-processing | `commentary-preclean` (optional) | botok-rs `normalize_corpus` (always) |
| No-loss check | Whitespace-blind (spacing checked separately) | **Exact** against the normalised text, whitespace included |
| Headings | Inserted later by `commentary-toc-ingest` | The text's own headings and outline statements become segments |
| Instructions, mantras, rubrics | Not covered | §4 rules: step verbs, recitation boundaries, rubric forward, abbreviated recitation kept |

**Carried over:** syllable counting by letter runs; the stanza detector (6–11 syllables, uniform within ±1, double shad, `ག །`, prose look-alike rejection, homage and `ཞེས` lines excluded); quotation frames (`…ལས།`, `ཞེས་སོ།` …); objection markers (`…ཅེ་ན།` / `འོ་ན་`); enumeration heads and ordinals; colophon detection in the last part of the text; "spacing is source text"; weak signals flagged rather than cut blindly; the draft → review → approve flow; no OCR repair, no block IDs.

**Not carried over:** the `--units` merging into long explanation blocks; the 40/50-syllable cap that cuts at any shad (the spec forbids cutting by length alone); `--root` matching of quoted root pādas (a later version may add it for commentaries on a root text in the vault); writing the markdown back as the source file (here `segments.md` is a delivered view, never a source); `commentary-preclean`.

---

## Completion check

- [ ] botok-rs `normalize_corpus` ran first: `meta.json` shows `"normalized": true` and a botok-rs version (or the human explicitly asked for `--no-normalize`)
- [ ] `edit`, `check` and `finalize` were all given `source.normalized.txt` as SOURCE, and it is delivered with `segments.json`
- [ ] Genre decided (or confirmed by the human) and recorded in `report.md`
- [ ] `draft.json` and `report.md` written by the script, not by hand
- [ ] Every flagged segment resolved by an op or a note, and the whole draft read once in order
- [ ] `edit` and `check` ran with **0 errors**; every remaining warning is either resolved or confirmed in the report to the human
- [ ] `segments.json` written by `finalize`; `check` on it shows 0 errors; joined, it equals `source.normalized.txt` exactly
- [ ] `segments.md` written by `finalize` (never by hand): one segment per paragraph, separated by two line breaks, leading and trailing spaces not trimmed, same count and order as `segments.json`
- [ ] Every title, homage, outline statement, heading, standalone mantra, colophon and closing is its own segment
- [ ] No stanza is split across segments and no two stanzas share one
- [ ] No segment starts with a bare closing (`ཞེས་སོ།`, `ཞེས་གསུངས་སོ།`) cut off from its quotation (rule 16)
- [ ] Every ambiguous cut and every corrupt passage carries a note
- [ ] The raw source file is unchanged (nothing written outside `0-INBOX/loshimi/<text-id>/`)
- [ ] Summary reported to the human: counts, §1 statistics, notes, judgment calls on provisional rules
