Read `4-SYSTEM/Skills/loshimi-prose-segmentation/SKILL.md` in full, then execute it on the file(s) or input the user specifies.

Skill purpose: Normalises a Tibetan prose text with botok-rs `normalize_corpus`, then segments it into translation units for the Loshimi translation studio, following the Annotator Specification v1.0 (one step, statement or sentence per segment; verse by stanza; titles, headings, outlines, mantras, colophons on their own). Delivers `segments.json` and a final segmented `segments.md` with two line breaks between segments.
