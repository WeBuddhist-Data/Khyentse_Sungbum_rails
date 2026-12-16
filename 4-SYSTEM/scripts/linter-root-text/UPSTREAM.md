# Upstream

| | |
|---|---|
| Source repository | https://github.com/WeBuddhist/Nalanda-texts-rails |
| Path | `4-SYSTEM/scripts/linter-root-text/` |
| Pinned commit | `3ec0e1bc` (2026-11-03, "Parsers: note text is a plain string") |
| Copied | 2026-11-03 |
| Origin | https://github.com/WeBuddhist/21-taras-rails, commit `2d14cddf9bdd207e34da4eff58b1d0fa98141a5f` (2026-10-01, "Add support for yigchungs in linter and parser"), vendored into Nalanda-texts-rails on 2026-10-12 |

Copied byte-identical, without the `output/` folder. Every later commit here is a template delta.

**Why vendored:** every vault lints its root texts against the API rules before parsing and uploading them.

The linter writes to `output/` beside itself, not to `0-INBOX/`. That is how upstream works, and it is kept so a re-sync stays a plain diff.

Two warnings name helper scripts that are not in the template, because they rewrite source files in place: `clean-whitespace/clean_whitespace.py` (odd spaces) and `footnote-labels/space_before_witness.py` (no space before `༼`). They are in Nalanda-texts-rails; fix the source by hand or with a reviewed copy of them.

## Changes made in Nalanda-texts-rails (before the copy)

- 2026-10-12: **durchens** (variant readings written as footnotes). Added `durchen.py`, shared by all four tools. The linter takes footnote definitions out before the block-ID check, which used to fail on them, and checks each marker against its definition and lemma. Offer it back to 21-taras-rails.
- 2026-10-26: **footnote types.** Labels say what a footnote is: [^dN] durchen, [^nN] generic note; a bare [^N] is still read as a durchen (INFO asks to relabel). A generic note is only checked for a definition (no lemma or span), an unknown label is an ERROR, and durchen.layout_problems() warns when the numbering or the d…/n… grouping of the definitions is off.
- 2026-10-29: **footnotes by position** (shared `durchen.py`): the generic-note label is now `[^fN]` (was `[^nN]`), grouped d…/f…. A footnote is still only checked for a definition (it has a position, so no lemma); the INFO line counts footnotes placed.
- 2026-10-30: **tag_ids** checked more closely: a bare `tag_ids: id` (not a list), an id YAML read as a number/boolean/null (quote it), an id with spaces, and a repeated id are errors with a fix in the message; an empty `tag_ids:` is the same as not set. Same change in linter-commentary.
- 2026-10-26: **odd spaces.** WARN for every space-like or invisible character and every line break other than \n / \r\n in the body (`durchen.odd_characters()`), with the lines.
- 2026-11-03: **note text is a plain string** (shared `durchen.py`, documentation only for the linter): links, markers and block IDs inside a note are never read.

## Template changes

- 2026-11-17: **a heading is a block of its own** (`validate.py`, `_glued_heading()`). A heading with text, a transclusion or another heading on the next or previous line, with no blank line between, is now an ERROR. Before, it passed and the parser silently dropped something: text under a heading left the edition, and a heading under text, or a heading above a transclusion or another heading, left the TOC (a heading above a transclusion only got a misleading "missing reference"). No new error on the 563 source files of Nalanda-texts-rails. Same change in linter-commentary. Offer it back to Nalanda-texts-rails.
- 2026-12-09: **annotation spans** (`validate.py`, `_validate_annotation_tags()`). `<span class="ann-TYPE" data-…>…</span>` (see the parser's UPSTREAM.md, same date) is checked: a `<span>` that is not an annotation, a tag that does not close the innermost open one, or a span not closed on its line is an ERROR; an unknown type is a WARN. `INLINE_MARK_RE` skips the tags so durchen lemmas are read from the clean text. No new message on a text without spans.
- 2026-12-11: **transliterations** (Kagyu Monlam phonetics). New `file_type: transliteration`: `script` (ISO 15924) in place of `language`, `transliteration_of` (vault path of the root text), and an optional `phonetics_for`, a reference for the frontend sent as written (not the text's language, not checked). Linter: new `transliteration.py`; the edition body checks run, block IDs must exist in the root in its order, no TOC check, no frontmatter patching; output carries a `transliteration` block instead of `text_input`. Root-text output unchanged (checked byte for byte on two texts). Written in Kagyu-monlam-rails; in rails-template since 2026-12-14.
