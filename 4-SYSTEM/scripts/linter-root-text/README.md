# Linter — Root Text

Checks a vault source file (`.md`) against the API schemas and writes a JSON payload ready to submit to the API.

Use it for root texts, editions and translations. Commentaries have their own linter (`linter-commentary`).

## What it does

1. Reads the YAML frontmatter and body of the file
2. For `file_type: translation`, follows `root_text` to the file being translated and, in the output payload:
   - sets `translation_of` from that file's `text_id` (warning if it has none)
   - copies its `category_id` when the translation has none
3. Validates the text metadata (see [Rules](#rules))
4. For `file_type` `root-text`, `edition` or `translation`, also validates the edition body and the table of contents. For `file_type: transliteration` see [Transliterations](#transliterations). Other file types get the metadata check only
5. Adds each author/translator that has a `[bdrc:ID]` or `[op:ID]` tag to `contributions`. Names are never looked up: anyone without an id is left out with a warning
6. Writes `output/<stem>.lint.json` on success, or `output/<stem>.lint.errors.json` on failure
7. Patches the source file's frontmatter in place: `language` (code → name) and `lang_tag` (set from `language`)

> The linter edits the source file (step 7). Run it on a copy, or commit first, if the file must not change.

## Rules

### Text metadata

| Field | Rule |
|-------|------|
| `title` | Required. A string, or an object of `{lang: title}` |
| `alt_titles` | Optional (warning if missing). Preferred: a list of `{lang: title}` items, one per title, any language (`- bo: "…"`, `- en: "…"`). A bare string or list of strings is still accepted and keyed with the file's own language |
| `language` | Required: a language code or name known to the API. If missing, it is inferred from a valid `lang_tag` |
| `lang_tag` | If set, must be a known language code |
| `category_id` | Required |
| `license` | Required. One of `cc0`, `public`, `cc-by`, `cc-by-sa`, `cc-by-nd`, `cc-by-nc`, `cc-by-nc-sa`, `cc-by-nc-nd`, `copyrighted`, `unknown` |
| `root_text` | Required when `file_type: translation` |
| `author` / `translator` | Optional (warning if both missing). See [Contributors](#contributors) |
| `bdrc_work_id` (or `bdrc`) | Optional. Passed through as `bdrc`; never looked up by title |
| `wiki`, `date`, `commentary_of`, `translation_of` | Optional strings |
| `tag_ids` | Optional. A list of tag ids, even for one tag: `tag_ids: [296WZOr8MXWteSqBBI7pl]` or `tag_ids: [id1, id2]`. Each id is a string with no spaces, listed once. Quote an id YAML would read as something else (`"123456"`, `"yes"`). A bare `tag_ids: id` is an error. Passed through to `text_input` as written |

Pali (`pi`) titles must be in Roman script; see [Titles](#titles).

### Edition

- `source` or `source_url` is required and must be an `http://` or `https://` URL
- `lang_tag` or `language` is required
- `edition_type`, if set, must be `diplomatic`, `critical` or `collated`; anything other than `critical` gives a warning
- The body must not be empty
- Blocks are separated by blank lines. Every block must end with a block ID (`^ref`), except blocks that contain only transclusions (`![[...#^ref]]`), which are skipped
- A heading is a block of its own: a blank line before and after it. A heading with text, a transclusion or another heading on the line next to it is an error, because the parser would drop the text from the edition or the heading from the TOC
- Heading IDs may have any number of parts (`^n-n-n-…`); content IDs may have at most 3 (`^n-n-n`)
- Block IDs must be unique (headings and content are checked separately)
- `<small>…</small>` (yigchung) tags must pair up: a `</small>` with no open `<small>`, a `<small>` inside an open run, or a `<small>` not closed by the end of its block (or of its heading line) is an error. A run may continue onto the next line of the same block. The parser turns each run into a yigchung annotation, so a stray tag would put marks on the wrong text
- Footnotes (durchens): every marker `[^n]` needs a definition `[^n]: note`, a label may be defined only once, a note may not be empty, and a marker must have text before it (errors). Definitions are taken out before the block checks, so they need no block ID. Warnings: a definition never marked, a label marked twice, a marker in a heading, and a note whose lemma (the text before `༼`) does not end at the marker, or that has no `༼` at all. In those cases the parser spans the syllable before the marker instead. See `parser-root-text`'s README, *Durchens*

### Table of contents

- The file must have at least one heading
- The first heading must be level 1 (`#`)
- Every heading must end with a block ID
- Heading levels must not skip (e.g. `###` directly after `#`)

### Contributors

`author` and `translator` may list several names separated by `,` or `;`. Each name needs an id tag to be included:

| Value | Result |
|-------|--------|
| `Name [bdrc:P1234]` | person with that BDRC id |
| `Name [op:ID]` | person with that API id |
| `[op:ID]` (no name) or `rails` | AI contributor |
| `[FILL ...]` | ignored |
| `Name` (no id) | skipped, with the warning `no BDRC or OP id provided` |

The `… in English` / `…_in_english` variants of these fields take priority when set.

### Titles

A plain `title` is keyed by the text's own language code (`lang_tag`, or `language` if `lang_tag` is not set), with no script suffix, and kept in the script it is written in. Write each alternative title with its own language key; those keys are kept as written:

```yaml
lang_tag: sa
title: बोधिचर्यावतार
alt_titles:
  - sa: "bodhicaryāvatāra"
  - bo: "བྱང་ཆུབ་སེམས་དཔའི་སྤྱོད་པ་ལ་འཇུག་པ།"
  - en: "Entering the Way of the Bodhisattva"
```

→ `title: {"sa": "बोधिचर्यावतार"}`, `alt_titles: [{"sa": "bodhicaryāvatāra"}, {"bo": "…"}, {"en": "…"}]`, `language: "sa"`. A bare alt title (`- bodhicaryāvatāra`) still works and gets the text's own key (`sa`).

- **Exception — Pali:** titles are still keyed `pi`, but must be written in Roman script (e.g. IAST: `Dhammasaṅgaṇī`). Any non-Latin letter (Sinhala, Thai, Burmese, Devanagari, …) is an error
- `title_in_english` (or `title in English`) is added under `en`
- Titles given as a `{lang: title}` object are kept, but script-suffixed keys are reduced to the language code (`sa-x-iast` → `sa`, `pi-x-iast` → `pi`)
- **Every language key is checked against the language list from the API** (`/v2/languages`, the same list used for `language` and `lang_tag`). A key that is not a known code — `bod` instead of `bo`, `english` instead of `en` — is an error naming the field, the bad key and the valid codes. A script-suffixed key is checked on its base (`sa-x-iast` → `sa`). If the API cannot be reached, the run says so and falls back to the cached list in `languages.py`, which may not know a recently added code
- Tibetan titles written in Wylie (e.g. `kun dpal spyod 'jug`) are converted to Unicode (needs `pyewts`)

## Transliterations

`file_type: transliteration` is the root text written in another script (phonetics, romanisation, Sanskrit in Tibetan script …). It is an edition of the root text, matched to it segment by segment through the block IDs, so it has no text-level fields of its own (title, category, license and tags are the root text's). Checked in `transliteration.py`:

| Field | Rule |
|---|---|
| `script` | Required, in place of `language`. An ISO 15924 code: `Latn`, `Cyrl`, `Hant`, `Hans`, `Tibt`, `Deva` … A label such as "English phonetics" is an ERROR; a well-formed code not in the built-in list is a WARN |
| `transliteration_of` | Required. The vault path of the root text, e.g. `"1-SOURCES/Text/<folder>/<file>.md"`. It must exist and have `file_type` `root-text` or `edition` |
| `phonetics_for` | Optional (e.g. `french`): who the phonetics are written for, a reference for the frontend. It is not the text's language: not checked, not converted, sent as written |
| `language` | Not used: a WARN asks to remove it |
| `source` | Required URL, as for an edition |

The body gets the edition checks (block IDs, `<small>`, annotation spans, footnotes, characters), and every block ID must exist in the root text, in the root's order. No table-of-contents check: the transliteration uses the root's. The frontmatter is never patched. The output has a `transliteration` block (`script`, `transliteration_of`, `phonetics_for`, and the root's `text_id` / `edition_id` when its frontmatter has them) instead of `text_input`.

```yaml
file_type: transliteration
script: Latn
phonetics_for: english
transliteration_of: "1-SOURCES/Text/<folder>/<root-text>-bo.md"
source: https://example.org
```

## Output

```
output/
  <stem>.lint.json          # success: text_input payload, notes, warnings
  <stem>.lint.errors.json   # failure: errors, notes, warnings, resolved payload
```

The `text_input` block is what gets submitted to the API to create the text.

## Files

| File | Role |
|------|------|
| `lint_text_input.py` | Entry point — reads the file, runs validation, writes output, patches the source |
| `build.py` | Builds the `text_input` payload |
| `validate.py` | Validation rules |
| `transliteration.py` | Rules for `file_type: transliteration` (script, transliteration_of, block IDs against the root) |
| `lookup.py` | Person lookups via the persons API / BDRC — no longer used |
| `constants.py` | API endpoints, allowed values, field lists |
| `languages.py` | Language codes/names, refreshed from the API on each run |
| `requirements.txt` | Python dependencies |

## Requirements

```
pip install -r requirements.txt
```

Python 3.8+. Network access is only used to refresh the language list; without it the linter uses the saved `languages.py`.

## How to run

Run from the vault root (the folder that contains `1-SOURCES/` and `4-SYSTEM/`). Several files can be passed at once:

```bash
python3 4-SYSTEM\scripts\linter-root-text\lint_text_input.py "1-SOURCES\Text\<lang>-<title>.md"
```

Then run `parser-root-text` on the file and its `.lint.json`.

## Source file format

See `4-SYSTEM/Templates/FILE_YAML_PROPERTIES.md` for the YAML properties of each file type.

## Notes

- The source file's `title` is never overwritten
- Set `text_id` on the root text before linting its translations, otherwise `translation_of` stays empty
- After the text, edition and TOC are created in the API, save the returned ids back to the source file as `text_id`, `edition_id` and `toc_id`
