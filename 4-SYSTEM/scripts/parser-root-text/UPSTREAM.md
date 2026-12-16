# Upstream

| | |
|---|---|
| Source repository | https://github.com/WeBuddhist/Nalanda-texts-rails |
| Path | `4-SYSTEM/scripts/parser-root-text/` |
| Pinned commit | `3ec0e1bc` (2026-11-03, "Parsers: note text is a plain string") |
| Copied | 2026-11-03 |
| Origin | https://github.com/WeBuddhist/21-taras-rails, commit `2d14cddf9bdd207e34da4eff58b1d0fa98141a5f` (2026-10-01, "Add support for yigchungs in linter and parser"), vendored into Nalanda-texts-rails on 2026-10-12 |

Copied byte-identical, without the `output/` folder. Every later commit here is a template delta.

**Why vendored:** every vault turns its linted root texts into the API payloads (text, edition, TOC, durchens, footnotes).

The parser writes to `output/<stem>/` beside itself, not to `0-INBOX/`. That is how upstream works, and it is kept so a re-sync stays a plain diff.

## Changes made in Nalanda-texts-rails (before the copy)

- 2026-10-12: **durchens** (variant readings written as footnotes). Added `durchen.py`, shared by all four tools. The parser strips markers from `content` and TOC titles and writes `<stem>.durchens.json`. Offer it back to 21-taras-rails.
- 2026-10-26: **footnote types.** Labels say what a footnote is: [^dN] durchen, [^nN] generic note; a bare [^N] is still read as a durchen until the sources are relabelled. durchen.py gained kind(), is_durchen() and layout_problems().
- 2026-10-29: **footnotes by position.** Generic notes are now footnotes, `[^fN]` (was `[^nN]`). A footnote has a position, not a span: the gap before `content[position]`, 0…len(content), where the marker stood. The parser writes `<stem>.footnotes.json` (`{"footnotes": [{"position", "text"}]}`) when a text has footnotes; nothing uploads it yet. durchen.py: `NOTE` → `FOOTNOTE`, new `footnote_payload()`.
- 2026-10-26: **odd spaces.** Edition content, TOC titles and durchen texts go through `durchen.normalize_spaces()`: space-like characters (U+00A0, U+2000–U+200A, U+202F, U+205F, U+3000, U+1680) become plain spaces and invisible ones (U+200B–U+200D, U+2060, U+FEFF, U+00AD) are dropped, piece by piece so marker offsets stay right. Before, only U+00A0 in the content was handled.
- 2026-11-03: **note text is a plain string.** Alignment and the root-text heading lookup take the footnote definitions out first, as the edition already did, so a transclusion or block ID inside a note never becomes an alignment or a segment reference. Same change in parser-commentary.

## Template changes

- 2026-12-09: **annotations the library has no type for yet** (Kagyu Monlam ebooks). Besides `<small>` (yigchung) a line may carry `<span class="ann-TYPE" data-…>…</span>`: mantra, repeat, xref, emphasis, script, hidden, page. They nest with `<small>` and with each other and close on the line they open on; an empty span is a point annotation. `_strip_yigchung()` drops them with the other inline marks (so yigchung, footnote and annotation offsets are into the same cleaned text) and records them; `INLINE_TAG_RE` strips them from heading titles. `write_annotations()` writes `<stem>.annotations.json` (`{"annotations": [{"type", "span": {"start", "end"}, "attributes": {data-…}, "reference"}]}`). Nothing uploads it until the library has these types; the decision table is `4-SYSTEM/scripts/kagyu-monlam-epub/ANNOTATIONS.md` in Kagyu-monlam-rails. A text without such spans is parsed exactly as before. Offer it back to Nalanda-texts-rails once the library types exist.
- 2026-12-11: **transliterations** (Kagyu Monlam phonetics). New `file_type: transliteration`: `script` (ISO 15924) in place of `language`, `transliteration_of` (vault path of the root text), optional `phonetics_for`. Parser: writes `<stem>.transliteration.json` instead of `text.json`, adds `script` to the edition metadata, builds no TOC. Root-text output unchanged (checked byte for byte on two texts). Written in Kagyu-monlam-rails; in rails-template since 2026-12-14.
