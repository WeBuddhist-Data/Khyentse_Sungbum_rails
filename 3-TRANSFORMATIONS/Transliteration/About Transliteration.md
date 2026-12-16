# Transliteration

AI-made transliterations of the root text: the same words written in another script, so that people who do not read the original can chant it or follow it. Typical tracks are phonetics for one language's readers, a romanisation, or Sanskrit in Tibetan script.

**Human-made transliterations do not go here.** One received from a person, a book or a publisher is a source: it goes in [`../../1-SOURCES/Transliteration/`](../../1-SOURCES/Transliteration/). The split is the same as for translations.

| Made by | Goes in |
|---|---|
| A person, a book, a publisher | `1-SOURCES/Transliteration/` |
| AI, or an automatic converter | `3-TRANSFORMATIONS/Transliteration/<track>/` |

If AI only re-cuts or re-aligns a human transliteration without changing its spelling, it is still human-made and stays in `1-SOURCES/`.

Each subfolder is one **track**, one script for one group of readers, named `<lang>-<descriptor>/` like a translation track:

```
Transliteration/
└── <lang>-<track-name>/    # e.g. en-phonetics
    ├── requirements.md     # readers, script, spelling scheme
    ├── termbase.md         # fixed spellings of recurring names, terms and mantras
    ├── audience.md         # the audience profile
    └── <output>.md         # the transliteration files, one per root text
```

For the category-wide convention (governing files, status lifecycle, checklists), see [`../About Transformations.md`](../About%20Transformations.md).

---

## Current tracks

No tracks exist yet. Add them as they are commissioned.

---

## Starting a new track

1. Check that no human-made transliteration for these readers is already in `1-SOURCES/Transliteration/`.
2. Create `Transliteration/<lang>-<descriptor>/`.
3. Write `requirements.md`: the readers, the target script, how each sound is spelled, where words and syllables are separated, and how mantras are treated.
4. Scaffold `audience.md` from [`../../4-SYSTEM/Templates/audience.md`](../../4-SYSTEM/Templates/audience.md).
5. Start `termbase.md` with one fixed spelling for each recurring name, term and mantra.
6. Generate the first text as `status: draft`.
7. Run the root-text linter, then have someone who reads the source language check it. Only a domain specialist sets `status: complete`.

---

## File-level rules

- **One block per root block**, with the root's block ID, in the root's order. The linter refuses an ID the root does not have.
- **Spell out, never interpret.** A transliteration needs no rail. Where a reading depends on meaning, take it from a rail and list that rail in `context_packages:`.
- **No table of contents of its own.** The root's is used.

```yaml
---
title: [Title]
file_type: transliteration
transformation_type: transliteration
script: Latn
phonetics_for: english
transliteration_of: 1-SOURCES/Text/[lang]-root-text.md
source: [URL]
generated_by: [model or converter]
generation_date: [YYYY-MM-DD]
status: draft
---
```

Field rules: [`../../4-SYSTEM/scripts/linter-root-text/README.md`](../../4-SYSTEM/scripts/linter-root-text/README.md) §Transliterations. Upload: the `library-upload` skill, kind `transliteration`, naming the track's files.
