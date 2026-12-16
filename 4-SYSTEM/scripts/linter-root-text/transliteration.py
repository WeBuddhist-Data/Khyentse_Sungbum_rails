"""Transliteration files (file_type: transliteration).

A transliteration is the root text written in another script (phonetics, romanisation,
a Tibetan-script rendering of Sanskrit …). The library stores it as an edition of the
root text, matched to it segment by segment through the block id (`reference`), so it
carries no text-level fields of its own (title, category, license, tags: those are the
root text's). Its frontmatter names the script, not a language:

    file_type: transliteration
    script: Latn                      # ISO 15924 code
    transliteration_of: "1-SOURCES/Text/<root>.md"   # path of the root text
    phonetics_for: french             # optional: for the frontend, sent as written (not the text's language)
    source: https://…                 # edition source URL
"""
from __future__ import annotations

import re
from pathlib import Path

# ISO 15924 codes the library is likely to see. A well-formed code that is not
# listed is a WARN, not an ERROR: the standard has ~200 codes.
SCRIPT_CODES = {
    "Latn": "Latin", "Cyrl": "Cyrillic", "Grek": "Greek", "Arab": "Arabic",
    "Hani": "Han", "Hans": "Han (Simplified)", "Hant": "Han (Traditional)",
    "Hira": "Hiragana", "Kana": "Katakana", "Jpan": "Japanese", "Hang": "Hangul", "Kore": "Korean",
    "Tibt": "Tibetan", "Deva": "Devanagari", "Beng": "Bengali", "Guru": "Gurmukhi",
    "Gujr": "Gujarati", "Orya": "Oriya", "Taml": "Tamil", "Telu": "Telugu", "Knda": "Kannada",
    "Mlym": "Malayalam", "Sinh": "Sinhala", "Thai": "Thai", "Laoo": "Lao", "Mymr": "Myanmar",
    "Khmr": "Khmer", "Mong": "Mongolian", "Brah": "Brahmi", "Sidd": "Siddham", "Newa": "Newa",
    "Lepc": "Lepcha", "Limb": "Limbu", "Tglg": "Tagalog", "Hebr": "Hebrew", "Geor": "Georgian",
    "Armn": "Armenian", "Ethi": "Ethiopic",
}
SCRIPT_RE = re.compile(r"^[A-Z][a-z]{3}$")
ROOT_FILE_TYPES = ("root-text", "edition")
BLOCK_ID_RE = re.compile(r"\s\^([0-9A-Za-z][\w-]*)\s*$", re.M)
TRANSCLUSION_RE = re.compile(r"^!\[\[([^\]#|]+)#\^([^\]|]+)\]\]\s*$", re.M)


def resolve_path(val, source_path):
    """Find the file a frontmatter path points at: vault-relative, relative to the
    source file or one of its parents, or (last resort) by file name."""
    val_path = Path(str(val).strip())
    for base in [Path.cwd(), source_path.parent, *source_path.parents]:
        cand = base / val_path
        if cand.is_file():
            return cand
    for base in source_path.parents:
        hits = list(base.rglob(val_path.name))
        if hits:
            return hits[0]
    return None


def _ids(body):
    return BLOCK_ID_RE.findall(body or "")


def validate(data, body, source_path, read_doc):
    """-> (items, info) where info = {"script", "transliteration_of", "root_text_id", ...}.

    read_doc(path) -> (frontmatter dict, body) for the root text.
    """
    items, info = [], {}

    # script (replaces language)
    script = data.get("script")
    if script is None or not str(script).strip():
        items.append(("ERROR", "script: required for file_type 'transliteration' — an ISO 15924 "
                               "code such as Latn, Cyrl, Hant, Tibt, Deva"))
    else:
        script = str(script).strip()
        if not SCRIPT_RE.match(script):
            hint = next((c for c, n in SCRIPT_CODES.items() if n.lower() in script.lower()
                         or c.lower() == script.lower()), None)
            items.append(("ERROR", f"script: {script!r} is not an ISO 15924 code (four letters, "
                                   f"first capital, e.g. Latn)" + (f" — did you mean {hint}?" if hint else "")))
        elif script not in SCRIPT_CODES:
            items.append(("WARN", f"script: {script!r} is well-formed but not in the known list — "
                                  f"check it against ISO 15924"))
            info["script"] = script
        else:
            items.append(("INFO", f"script: {script} ({SCRIPT_CODES[script]})"))
            info["script"] = script

    if data.get("language"):
        items.append(("WARN", f"language: {data['language']!r} is not used for a transliteration "
                              f"(the script says what it is written in); remove it"))

    # phonetics_for: who the phonetics are for (e.g. "french"), a reference for the
    # frontend. Not the text's language: not checked, not converted, sent as written.
    if data.get("phonetics_for") is not None and str(data["phonetics_for"]).strip():
        info["phonetics_for"] = str(data["phonetics_for"]).strip()
        items.append(("INFO", f"phonetics_for: {info['phonetics_for']} (for the frontend, sent as written)"))

    # transliteration_of -> root text
    root_val = data.get("transliteration_of")
    root_body = None
    if root_val is None or not str(root_val).strip():
        items.append(("ERROR", "transliteration_of: required — the vault path of the root text "
                               "this file transliterates"))
    else:
        root_path = resolve_path(root_val, source_path)
        if root_path is None:
            items.append(("ERROR", f"transliteration_of: {root_val!r} — file not found"))
        else:
            info["transliteration_of"] = str(root_val).strip()
            try:
                root_fm, root_body = read_doc(root_path)
            except (ValueError, OSError) as exc:
                root_fm = None
                items.append(("ERROR", f"transliteration_of: could not read {root_path}: {exc}"))
            if root_fm is not None:
                rft = root_fm.get("file_type", "")
                if rft not in ROOT_FILE_TYPES:
                    items.append(("ERROR", f"transliteration_of: {root_path.name} has file_type "
                                           f"{rft!r}, expected one of {list(ROOT_FILE_TYPES)}"))
                else:
                    items.append(("INFO", f"transliteration_of: {root_path.name} ({rft})"))
                if root_fm.get("text_id"):
                    info["root_text_id"] = str(root_fm["text_id"])
                if root_fm.get("edition_id"):
                    info["root_edition_id"] = str(root_fm["edition_id"])

    # The transliteration is matched to the root by block id: every id must exist there.
    if root_body is not None and body:
        root_ids = set(_ids(root_body))
        own = [i for i in _ids(body) if i != "0"]
        missing = [i for i in own if i not in root_ids]
        if missing:
            items.append(("ERROR", f"block ids not in the root text ({len(missing)}): "
                                   f"{', '.join('^' + m for m in missing[:12])}"
                                   + (" …" if len(missing) > 12 else "")))
        else:
            items.append(("INFO", f"block ids: all {len(own)} found in the root text"))
        root_order = {r: k for k, r in enumerate(_ids(root_body))}
        pos = [root_order[i] for i in own if i in root_order]
        if pos != sorted(pos):
            items.append(("ERROR", "block ids: not in the root text's order"))
        # Transclusions, when present, should point at the root text and at the block below.
        stem = Path(str(root_val)).stem
        others = sorted({t for t, _ in TRANSCLUSION_RE.findall(body) if Path(t).stem != stem})
        if others:
            items.append(("WARN", f"transclusions point at another file than transliteration_of: "
                                  f"{', '.join(others[:3])}"))
    return items, info
