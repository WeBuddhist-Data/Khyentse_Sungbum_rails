---
name: subtitle-markers
description: Mark subtitle cut points (` ↩️`) in a root text, give every translation exactly the same number of pieces per segment, check them, and build the subtitle copies (one block per piece) that go to the library, so the root and a translation can be shown together, piece by piece, under a chanting video.
---

# subtitle-markers

Chanting videos show the root text and a translation together as subtitles, one piece at a time. Many segments are far too long for one subtitle, so this skill inserts ` ↩️` (a space followed by U+21A9 U+FE0F) after the last word of each piece.

**The root is the base.** The root is cut on its own length, at natural boundaries. Every translation then gets **exactly as many pieces as the root it covers**, with cuts that follow the root's as closely as the translation allows. Translations often arrive later, and a later translation never changes the cuts. To leave room for translations that run wider than the root, the root's window is set smaller than the screen (step 1).

The markers are the only change: removing every ` ↩️` gives back each file byte for byte. Segment IDs, headings, embeds, footnotes and frontmatter are untouched. The marked files are then split into **subtitle copies**, one block per piece (`^1-1` → `^1-1a`, `^1-1b`, …), which are uploaded to the library.

This skill prevents three failures:
- piece counts that don't match, so the player pairs the wrong lines;
- pieces that match in number but not in content;
- silent edits to the text.

All scripts are in `scripts/`. Run them from the vault root with `python -I -X utf8 <script>` (on Linux or macOS `python3` if `python` is not Python 3). This skill is the same in every vault; a vault's own settings and findings (its window, width ratio, known source defects) go in its annex (`4-SYSTEM/Guidelines/vault-annex.md` or the vault's named annex), never in this file.

---

## Inputs

1. **Root text:** `1-SOURCES/Text/<root>.md`. If it already has markers, keep them. Re-split the root only when a person asks: re-splitting changes every translation's piece counts and re-segments every subtitle copy already in the library.
2. **Translations to mark.** Every translation is block-aligned to the root through `![[<root>#^id]]` lines. One unit may cover several root segments (a merge), and the `^id` it carries may be the first, last or a middle covered ID; the covered range always comes from the `![[…]]` lines.
   - **AI translation tracks:** `3-TRANSFORMATIONS/Translations/<track>/<file>.md` (usually one `![[…]]` per unit, same IDs as the root). Skip termbase and glossary files; they have no segment tags.
   - **Human source translations:** `1-SOURCES/Translations/…/<file>.md`.
3. **Window:** the root's piece length in columns (step 1). Default **90–120**, unless step 1 or the vault annex sets another. Ask before using a different one.
4. **Screen capacity** (optional, for step 1): how many columns of the widest language fit on screen and can be read while the piece is chanted. Font factors per language when a script is shown larger (default 1).
5. **Explicit instruction to write.** This skill rewrites files in `1-SOURCES/`, which `4-SYSTEM/CLAUDE.md` §2 otherwise keeps read-only. Run it only on a person's explicit request that names the texts and translations. The only change it makes there is inserting markers, and the subtitle copies are new files.

If a translation's root file does not exist, or its IDs do not match its root (e.g. it is keyed to an older version of the root's IDs), stop and report.

## Output

- The marked files, overwritten in place after review (Rules 7–8).
- The subtitle copies, next to each file, with `-subtitle` before `.md` (`1-SOURCES/Text/<root>-subtitle.md`, `<translation>-subtitle.md`).
- Scratch outputs, logs and spot-check notes go in `0-INBOX/temp/pipeline/<root>-subtitle-markers/`. They are never cited.

---

## Output file format

A marker follows the last word of a piece, before the space that starts the next piece, or at the end of a line when the cut falls on an existing line break. Nothing else changes. Example root (Pāḷi):

```markdown
Katamā tasmiṃ samaye cittamudutā hoti? ↩️ Yā tasmiṃ samaye viññāṇakkhandhassa mudutā maddavatā akakkhaḷatā akathinatā – ↩️ ayaṃ tasmiṃ samaye cittamudutā hoti. ^1-325
```

Translation of the same segment (3 pieces, 2 markers):

```markdown
What on that occasion is the malleability of consciousness? ↩️ That which on that occasion is the softness, pliancy, non-rigidity, non-hardness of the consciousness aggregate – ↩️ this on that occasion is the malleability of consciousness. ^1-325
```

A merged unit covers `^4-8` and `^4-9`. Its target is all their root pieces, and the boundary between the two segments counts as a cut:

```markdown
![[1-SOURCES/Text/<root>.md#^4-8]]
![[1-SOURCES/Text/<root>.md#^4-9]]

… first piece … ↩️ … second piece … ↩️ … third piece … ^4-9
```

The subtitle copy of a translation unit has one block per piece, each with the matching root piece's ID and transclusion:

```markdown
![[1-SOURCES/Text/<root>-subtitle.md#^1-325a]]

What on that occasion is the malleability of consciousness? ^1-325a
```

To split in code, split on `" ↩️ "` (or match `↩️?`). The arrow is two code points.

---

## Rules

1. **Insert only ` ↩️`.** No other character is added, removed or moved. For every marked file, `output.replace(" ↩️", "") == input` must hold byte for byte. The scripts assert this, and `verify.py` checks it independently.
2. **Never cut inside a word.** Cut only at an existing space or line end. In a script written without spaces between words (Thai, Khmer, Chinese), cuts are limited to the spaces and line breaks the text already has.
3. **Counts must match.** Every translation unit gets (sum of the root pieces of the segments it covers) − 1 markers, or 0 if it can't be split (Rule 4). A root segment of ≤ `--max` non-space characters gets no marker. Footnote references `[^…]` and `^id` tags don't count toward length.
4. **Short units stay whole.** If a unit has fewer legal cut points than it needs, leave it unmarked and report its ID; never force cuts. This is usually a heavily condensed translation, a heading-only block or a wrong block grouping. Its subtitle copy keeps it whole, aligned to all the root pieces it covers. `verify.py` also reports pieces of 1–4 columns (`tiny_pieces`); list them in the report.
5. **Never touch structure.** Frontmatter, headings (`#`), `![[…]]` lines, footnote definitions (`[^…]:`), blank lines and `^id` tags are never marked or edited. Segment boundaries are the `^id` tags and headings; a line break inside a segment is not a cut by itself.
6. **Language profiles.** Use `scripts/lang/align_<lang>.py` where one exists, otherwise `scripts/align_translation.py`. The profiles hold rules learned from review; don't drop them. Those shipped here were tuned on Pāḷi with translations into Bengali (`bn`), Khmer (`km`), Thai (`th`) and Vietnamese (`vi`): speaker labels, `ฯลฯ` / `។ បេ ។` / `…pe…`, noun + numeral pairs, Vietnamese compounds (counts from the vault's Vietnamese corpus when it has one), Kathāvatthu answer anchors. For another root language, check a sample before trusting a profile.
7. **Root first.** Translations are always aligned against the marked root as it is on disk. If the root's markers change, every translation of that text must be re-aligned and re-verified.
8. **Review before writing to the repo.** Run `verify.py` and `align_check.py` on every output and spot-check pieces side by side before copying outputs over the originals.
9. **Report source defects; don't fix them here.** When the spot-check shows a block whose text belongs to a neighbouring `^id`, or text cut off at its ID, list it in the report and in the vault annex. Fixing alignment in `1-SOURCES/` is a separate, human-approved task.
10. **Texts already marked or uploaded.** Don't re-split or re-align a marked text unless asked. The scripts' output changes whenever the root's text changes (e.g. editor's notes moved into footnotes), so re-running moves cuts. A subtitle copy already in the library is patched, never replaced: rebuild it with `--keep-ids-from`, then let `library-upload` decide. A re-segmentation needs a person's OK.
11. **A fix to this skill goes upstream.** It is shared through `rails-template` (`template-sync` brings it into each vault). Change it in a vault only in text-neutral wording, then copy the change into the template; keep vault-specific settings in the annex.

---

## Procedure

Set `S=4-SYSTEM/Skills/subtitle-markers/scripts` and work in `W=0-INBOX/temp/pipeline/<root>-subtitle-markers/`.

1. **Set the root window and check widths** (`measure_width.py`).
   a. **Window, before marking a new text.**
      - **Screen capacity:** the widest piece, in the widest language, that fits on screen and can be read while its root is chanted. Check it once in the player.
      - **Width ratio:** if translations exist, run `python -I -X utf8 $S/measure_width.py <root> <translation> … --screen <capacity> [--factor Hindi=1.3 …]`. It prints each language's width against the root (whole text, 9 units in 10, widest in how many units) and proposes **root maximum = screen ÷ the widest language's 9-in-10 ratio**, minimum ≈ ¾ of it. With no translation yet, use the vault annex's ratio, or **1.7** (Pāḷi root, English and Russian translations measured 1.66–1.77).
      - A person confirms the window; record it in the vault annex.
   b. **Width check, after step 4, and again whenever a translation is added:** add `--overflow`. It lists every piece, per language, wider than the screen, with its block ID. Report them; they are not re-cut, because a translation can't get a cut the root doesn't have.
2. **Mark the root.** Check the starting state with `grep -c '↩' <file>`; if the root already has markers, keep them (Inputs 1) and go to step 3.
   `python -I -X utf8 $S/split_root.py <unmarked root.md> $W/<root>.md --min 90 --max 120`
   It prints the segments split, the markers, and the maximum, average and short piece counts. Check that `>120` is 0. The only exceptions are pieces that are one unbreakable token (e.g. a long hyphenated compound, or a line without spaces).
   `split_root.py` counts non-space characters. That's the same as columns for a Latin-script root, but not for a root whose script has vowel signs or stacked letters (Devanāgarī, Tibetan): there, convert the window with `measure_width.py`'s column count before splitting.
3. **Mark each translation** with the profile from Rule 6, the marked root as first argument, and the printed JSON saved as the log:
   `python -I -X utf8 $S/align_translation.py <marked root.md> <unmarked translation> $W/<name> > $W/<name>.log`
   If a translation already has markers and is being redone, align from an unmarked copy (`sed 's/ ↩️//g' <file> > $W/<name>.plain`).
4. **Verify every output.**
   `python -I -X utf8 $S/verify.py <marked root.md> <unmarked translation> $W/<name> --short-log $W/<name>.log`
   It exits 1 unless the round trip holds and `wrong_count`, `unexpected_unsplit`, `bad_positions`, `stray_lines` and `marker_before_id` are all 0. For the root, run `verify.py $W/<root>.md <unmarked root.md> $W/<root>.md` (round trip and positions). Then run the width check (step 1b).
5. **Content check.**
   - `python -I -X utf8 $S/align_check.py $W/<name> --root $W/<root>.md` flags units where an anchor lands in a different piece than in the root. Anchors are item labels (`(Ka)`/`(क)`/`(a)`/`๑.`), item numbers `(1)`, elision marks (`…pe…`/`…पे०…`/`ฯลฯ`), line breaks and question marks. A text without such anchors gets few or no flags. A flag is a place to look, not proof: word order can differ.
   - Read flagged units, **every merged unit** (one translation unit covering several root segments: the script places those cuts by length, and merges are where translations reorder), and at least 10 random split units per text, side by side: `python -I -X utf8 $S/side_by_side.py $W/<root>.md $W/<name> <id> …`. Watch for:
     - pieces drifting a whole question or answer out of step in long repetitive units;
     - a question, label or heading cut off from what it belongs to (often a short line at the end of a piece);
     - pieces starting or ending on a speaker label, a numeral or a particle;
     - list items split from their numbers.
   - Fix real drift with `python -I -X utf8 $S/refit.py $W/<name> --root $W/<root>.md --out $W/<name>.refit`. It moves only the misplaced markers of flagged units, keeps every count, and skips a refit that would add mid-phrase cuts. Re-run steps 4–5 on its output.
   - If a problem is systematic for a language, fix it in that language's profile (or create `lang/align_<lang>.py` from `align_translation.py`), re-run steps 3–5 for every file of that language, and say what changed (Rule 11).
6. **Write and commit.** Copy the reviewed outputs over the originals. Re-run the round-trip check against `git show HEAD:<path>` for every changed file. Commit one text or one batch per commit. In the message, give the counts (segments, markers) and state that removing ` ↩️` restores the text. Push only when asked.
7. **Root subtitle copy.**
   `python -I -X utf8 $S/build_subtitle.py 1-SOURCES/Text/<root>.md 1-SOURCES/Text/<root>-subtitle.md --title "<title> (subtitles)"`
   It splits every marked block into one block per piece (`^id` → `^ida`, `^idb`, …; never headings). It drops the library ids, and checks that the copy rejoins to the source and that the IDs run without gaps. For a copy already in the library, add `--keep-ids-from 1-SOURCES/Text/<root>-subtitle.md`.
8. **Translation subtitle copies**, for AI tracks and source translations alike:
   `python -I -X utf8 $S/build_subtitle_translation.py <translation.md> <translation-subtitle.md> --root-source 1-SOURCES/Text/<root>.md --root-subtitle 1-SOURCES/Text/<root>-subtitle.md`
   - A unit whose piece count matches the root's is split; each piece gets the root piece's ID and a transclusion of it.
   - A unit whose count differs stays whole, aligned to all its root pieces. The script lists these.
   - Frontmatter: the title gets " (subtitles)", `root_text` points to the root's subtitle copy, and `translation_of` is set to that copy's `text_id`. The library ids are dropped, or kept with `--keep-ids-from <existing copy>`.
9. **Durchens and footnotes.** When a marked file later gains durchens or footnotes, rebuild its subtitle copy from it (steps 7–8, with `--keep-ids-from` if uploaded). Footnote and durchen definitions are copied as they are.
10. **Lint and parse.** `library-upload` runs `4-SYSTEM/scripts/linter-root-text` and `parser-root-text` on each copy (edition, table of contents, durchens, footnotes).
11. **Upload with the `library-upload` skill.**
    - **First time:** `push` the root copy, then each translation copy with its alignment to the root copy.
    - **A copy already in the library:** `status` first. For content changes, whole-line patches (`line_patch.py`) and `update --only toc,durchens,footnotes`. Anything that needs `replace` (re-segmentation) waits for a person's OK.
    - Testing first, then prod.

**Report** per file: units, units split, markers, short IDs, tiny pieces, content-check flags (and what refit changed), merged units read, overflow pieces per language, and any source defects (Rule 9). Name the next step.

---

## Known limits

- **A root without spaces** (Chinese, Thai): `split_root.py` cuts only at spaces and line ends, so a long line without spaces stays one piece over `--max`. Its own punctuation (`，。；：` and the like) is not yet a cut point.
- **The root's font factor:** `measure_width.py` applies `--factor` to translations, not to the root. A root shown wider than Latin letters (Chinese, Tibetan) is under-counted, so its ratios come out too high.
- **Meaning:** the aligners place cuts by length, punctuation and line breaks, not meaning. A translation cut can be one line or one clause off where the translation is much longer in one place (a list spelled out where the root says …pe…) or reorders. Step 5's reading is the only check for that.

---

## Completion check

- [ ] Window confirmed by a person and recorded in the vault annex; width ratio printed if translations exist.
- [ ] Root: every segment over `--max` is split; no piece over `--max` except unbreakable single tokens (listed in the report); removing ` ↩️` gives back the input byte for byte.
- [ ] Each translation used the right profile (`lang/align_<lang>.py` if one exists, else `align_translation.py`), and its log is saved.
- [ ] `verify.py --short-log` exits 0 for every output.
- [ ] `align_check.py` run on every output; flagged units, every merged unit and at least 10 random split units per text read side by side; real drift fixed with `refit.py` and re-verified.
- [ ] Width check (`--overflow`) run; overflow pieces listed per language.
- [ ] Short units left unmarked and reported; no cut inside a word; source defects reported (and added to the vault annex), not fixed.
- [ ] After copying into the repo, every changed file round-trips against `git show HEAD:<path>`.
- [ ] Subtitle copies built with the checks passing; uploaded copies kept their ids (`--keep-ids-from`).
- [ ] Report delivered, with the next step (`library-upload`).
