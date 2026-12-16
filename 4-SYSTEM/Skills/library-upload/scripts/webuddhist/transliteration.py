"""Transliterations (phonetics, romanisations …) of root texts on one library environment.

  transliteration   $TRANSLITERATIONS (default 1-SOURCES/Transliteration)
                    file_type: transliteration, script: <ISO 15924>, transliteration_of: <root note>

The library stores a transliteration as an EDITION of its root's text:

  POST /v2/texts/{root text}/editions
       {"metadata": {"type": "transliteration", "script": "Latn", "source": …},
        "content": …, "segmentation": …, "transliteration_of": {"edition_id": <root edition>}}

Each segment's reference must name a segment of the root edition: the note's block ids are the
root's, so every block lines up with the root block of the same id. The transclusions above the
blocks are for the editor only; the parser leaves them out. There is no text, table of contents
or alignment of its own. `GET /v2/editions/{root edition}/transliterations` lists them, and
`transliteration_of.stale` turns true when the root's content changes afterwards; after checking,
`POST /v2/editions/{id}/transliteration/confirm` clears it.

`phonetics_for` (who it is written for: english, french …) is stored and returned as given. Like `script`, it is set only at creation (there is no PATCH of edition metadata).
Fields an environment's API does not have are not sent; the plan says so. The edition id goes to the ledger 4-SYSTEM/ledgers/<env>/transliterations.json
and, on the frontmatter environment only, into the note's empty `edition_id`.

States (a note can have several):
  ok                  everything matches the note
  new                 not on this environment                                -> push
  root-not-on-env     the root text (or its edition) is not on this environment -> push the root first
  refs-not-in-root    a block id names no segment of the root edition          -> fix the note
  duplicate           the root already has a transliteration with this script and this exact
                      content (another note, or one made outside the vault): not created twice
  content-patchable   content differs and can be patched in place, every boundary kept -> update --only content
  resegment-needed    boundaries differ                                         -> ask a developer
  stale               the root's content changed after this was made           -> check, then update --only confirm
  script-differs / phonetics_for-differs / root-differs   set only at creation                         -> ask a developer
  yigchungs|durchens|footnotes-missing / -differs / -extra                    -> push / update --only <kind>
  gone                an edition id is recorded but the environment does not have it
  blocked             the linter or parser refused the note (reason quoted)
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import frontmatter as FM
from . import payloads
from . import text as T
from .api import ApiError, items
from .ledger import Ledger
from .plan import NotePlan, Step
from .vault import FOLDERS, FRONTMATTER_ENV, VAULT, rel

ANNOTATIONS = ("yigchungs", "durchens", "footnotes")
FIX = {
    "new": "push", "root-not-on-env": "push the root text to this environment first",
    "refs-not-in-root": "fix the note: its block ids must be the root's",
    "duplicate": "nothing to send: already on the root (check the edition named)",
    "content-patchable": "update --only content",
    "resegment-needed": "ask a developer (no re-segmentation for transliterations yet)",
    "stale": "check the note against the changed root, then update --only confirm",
    "script-differs": "set only at creation: ask a developer",
    "phonetics_for-differs": "set only at creation (no edition metadata PATCH): ask a developer",
    "root-differs": "set only at creation: ask a developer",
    "gone": "check by hand (verify)", "blocked": "fix the note",
    "types-differ": "harmless as it is",
}
for _a in ANNOTATIONS:
    FIX[f"{_a}-missing"] = f"push --only {_a}"
    FIX[f"{_a}-differs"] = f"update --only {_a}"
    FIX[f"{_a}-extra"] = f"update --only {_a} (ask first)"
NO_WRITE = ("blocked", "gone", "root-not-on-env", "refs-not-in-root", "duplicate", "script-differs", "root-differs")


@dataclass
class Ctx(T.Ctx):
    roots: object = None                         # the texts ledger: where the roots' ids are
    edition_fields: set | None = None            # EditionInput fields this environment's API accepts


def edition_fields(client):
    try:
        spec = client.get("/openapi.json")
        return set(spec["components"]["schemas"]["EditionInput"]["properties"])
    except (ApiError, KeyError, TypeError):
        return None


# ------------------------------------------------------------------ items

def _root_note(fm, path: Path) -> Path | None:
    v = str(fm.get("transliteration_of") or "").strip().strip("'\"")
    m = T.LINK_RE.search(v)
    v = (m.group(1) if m else v).strip()
    if not v:
        return None
    for base in (VAULT, path.parent):
        p = base / v
        p = p if p.suffix == ".md" else p.with_name(p.name + ".md")
        if p.is_file():
            return p
    return None


def build(path, keep_edits=False):
    path = Path(path).resolve()
    it = T.Item(kind="transliteration", path=path, key=rel(path))
    try:
        it.fm = FM.read(path)
    except Exception:  # noqa: BLE001
        return None
    if str(it.fm.get("file_type") or "").strip() != "transliteration":
        return None
    it.root_path = _root_note(it.fm, path)
    if not it.root_path:
        it.flags["blocked"] = f"transliteration_of {it.fm.get('transliteration_of')!r} does not point at a note"
        return it
    it.root_key = rel(it.root_path)
    try:
        it.p = payloads.build(path, "text", keep_edits=keep_edits)
    except payloads.BuildError as exc:
        it.flags["blocked"] = str(exc)
    return it


def _script(it):
    return str((it.p.get("edition") or {}).get("metadata", {}).get("script") or "")


def _root_ids(ctx, it):
    """(root text id, root edition id) on this environment, from the texts ledger, else the root's
    frontmatter; only if the environment has that text and edition."""
    e = ctx.roots.get(it.root_key) or {}
    ids = {k: e.get(k) for k in ("text_id", "edition_id")} if e.get("text_id") else {}
    if not ids:
        try:
            ids = FM.ids(it.root_path)
        except Exception:  # noqa: BLE001
            ids = {}
    tid, eid = ids.get("text_id"), ids.get("edition_id")
    if not tid or not eid:
        return None
    t = ctx.client.get_or_none(f"/v2/texts/{tid}")
    if not t or eid not in (t.get("editions") or []):
        return None
    return tid, eid


def _fetch(it, ctx):
    c = ctx.client
    e = ctx.ledger.get(it.key) or {}
    eid = e.get("edition_id")
    it.id_source = "ledger" if eid else None
    if not eid and ctx.env.name == FRONTMATTER_ENV:
        eid = FM.ids(it.path).get("edition_id")
        it.id_source = "frontmatter" if eid else None
    if eid:
        it.ids["edition_id"] = eid
    it.root_ids = _root_ids(ctx, it) if it.root_path else None
    if it.root_ids:
        it.ids["text_id"] = it.root_ids[0]
        it.root_live_refs = [str(s.get("reference")) for s in T._segments(c, it.root_ids[1])]
    if eid:
        it.live_meta = c.get_or_none(f"/v2/editions/{eid}")
        if it.live_meta is None:
            return
        it.live_content = c.get(f"/v2/editions/{eid}/content")
        it.live_segs = T._segments(c, eid)
        it.live_ann = {"toc": None}
        for a in ANNOTATIONS:
            if a in ctx.unsupported:
                it.live_ann[a] = None
                continue
            try:
                it.live_ann[a] = items(c.get(f"/v2/editions/{eid}/{a}"))
            except ApiError as exc:
                if exc.status not in (404, 405):
                    raise
                ctx.unsupported.add(a)
                it.live_ann[a] = None
    elif it.root_ids and it.p.get("edition"):
        # Not recorded here: is the same transliteration already on the root?
        # Two languages' phonetics can be identical (e.g. en and vi): `phonetics_for` tells them apart.
        content = it.p["edition"]["content"]
        pf = str(it.p["edition"].get("metadata", {}).get("phonetics_for") or "")
        for ed in items(c.get(f"/v2/editions/{it.root_ids[1]}/transliterations?script={_script(it)}")):
            if (ed.get("phonetics_for") or "") != pf:
                continue
            if c.get(f"/v2/editions/{ed['id']}/content") == content:
                it.flags["duplicate"] = (f"the root edition {it.root_ids[1]} already has transliteration "
                                         f"{ed['id']} ({_script(it)}, phonetics_for {pf!r}) with exactly this content")
                break


def _classify(it, ctx):
    f = it.flags
    if "blocked" in f:
        return
    if not it.root_ids:
        f["root-not-on-env"] = f"{it.root_key} has no text and edition on {ctx.env.name}"
        return
    refs = [str(s.get("reference")) for s in it.p["edition"]["segmentation"]["segments"]]
    missing = [r for r in refs if r not in set(it.root_live_refs or [])]
    if not it.root_live_refs and ctx.no_segmentation:
        missing = []   # the root was pushed without segments; this edition goes without them too
    elif not it.root_live_refs and not it.edition_id:
        f["refs-not-in-root"] = (f"the root edition on {ctx.env.name} has no segments yet (pushed with "
                                 "--no-segmentation): push this with --no-segmentation too, or segment the root first")
        missing = []
    if missing:
        f["refs-not-in-root"] = (f"{len(missing)} block id(s) are not segments of the root edition on "
                                 f"{ctx.env.name}: {', '.join(missing[:8])}")
    if "duplicate" in f:
        return
    if not it.edition_id:
        f["new"] = f"{len(refs)} segments, script {_script(it)}"
        return
    if getattr(it, "live_meta", None) is None:
        f["gone"] = f"edition {it.edition_id} is recorded but not on {ctx.env.name}"
        return
    m = it.live_meta
    if m.get("type") != "transliteration":
        f["gone"] = f"edition {it.edition_id} is a {m.get('type')!r} edition, not a transliteration"
        return
    if (m.get("script") or "") != _script(it):
        f["script-differs"] = f"{m.get('script')!r} on {ctx.env.name}, {_script(it)!r} in the note"
    want_pf = str(it.p["edition"].get("metadata", {}).get("phonetics_for") or "")
    if (ctx.edition_fields is None or "phonetics_for" in ctx.edition_fields) and (m.get("phonetics_for") or "") != want_pf:
        f["phonetics_for-differs"] = f"{m.get('phonetics_for')!r} on {ctx.env.name}, {want_pf!r} in the note"
    src = m.get("transliteration_of") or {}
    if src.get("edition_id") != it.root_ids[1]:
        f["root-differs"] = f"renders {src.get('edition_id')}, the root's edition is {it.root_ids[1]}"
    state, detail = T._compare_edition(it)
    if state != "ok":
        f[state] = detail
    if state in ("ok", "refs-renumbered"):
        T._compare_annotations(it)
    if src.get("stale"):
        f["stale"] = "the root's content changed after this transliteration was made"
    if not f:
        f["ok"] = ""


def collect(paths):
    return T.collect("transliteration", paths)


def assess_all(paths, ctx, progress=True, keep_edits=False):
    files = collect(paths)
    tty = progress and sys.stderr.isatty()
    with ThreadPoolExecutor(4) as ex:
        built = [it for it in ex.map(lambda p: build(p, keep_edits), files) if it is not None]

    def fetch(it):
        try:
            _fetch(it, ctx)
        except ApiError as exc:
            it.flags["gone"] = f"cannot read from {ctx.env.name}: {exc}"
        return it

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(fetch, built))
    if tty:
        print("\r" + " " * 70 + "\r", end="", file=sys.stderr)
    for it in built:
        _classify(it, ctx)
    return built


# ------------------------------------------------------------------ sending

def edition_body(it, ctx):
    """-> (body, fields not sent because this environment's API lacks them)."""
    ed = it.p["edition"]
    meta = dict(ed.get("metadata") or {})
    meta["type"] = "transliteration"
    allowed = ctx.edition_fields
    dropped = sorted(k for k in meta if allowed is not None and k not in allowed)
    meta = {k: v for k, v in meta.items() if k not in dropped and v not in (None, "")}
    body = {"metadata": meta, "content": ed["content"], "segmentation": ed["segmentation"],
            "transliteration_of": {"edition_id": it.root_ids[1]}}
    if ctx.no_segmentation:
        body.pop("segmentation")
    return body, dropped


def _post_edition(it, ctx):
    body, _ = edition_body(it, ctx)
    out = ctx.client.post(f"/v2/texts/{it.root_ids[0]}/editions", body, timeout=300)
    it.ids["edition_id"] = out["id"]
    msg = T._record(it, ctx, edition_id=out["id"], root_text_id=it.root_ids[0],
                    transliteration_of_edition_id=it.root_ids[1], script=body["metadata"].get("script"),
                    note=it.key)
    back = ctx.client.get(f"/v2/editions/{out['id']}")
    if back.get("type") != "transliteration" or (back.get("transliteration_of") or {}).get("edition_id") != it.root_ids[1]:
        raise ApiError(f"edition {out['id']} was stored, but it does not read back as a transliteration of "
                       f"{it.root_ids[1]}")
    segs = T._segments(ctx.client, out["id"])
    if ctx.no_segmentation:
        if segs:
            raise ApiError(f"edition {out['id']} was stored without segments, but segments read back")
        T._record(it, ctx, segmentation_pending=time.strftime("%Y-%m-%d"))
        return f"edition {out['id']}, no segments (as asked)" + msg
    if T._shape(segs) != T._shape(body["segmentation"]["segments"]):
        raise ApiError(f"edition {out['id']} was stored, but its segments read back differ")
    return f"edition {out['id']}, {len(segs)} segments read back" + msg


def _confirm(it, ctx):
    out = ctx.client.post(f"/v2/editions/{it.edition_id}/transliteration/confirm", None)
    if (out.get("transliteration_of") or {}).get("stale"):
        raise ApiError("confirmed, but it still reads back as stale")
    T._record(it, ctx, confirmed=time.strftime("%Y-%m-%d"))
    return "no longer stale"


def _blocked(it):
    for flag in NO_WRITE:
        if flag in it.flags:
            return f"{flag}: {it.flags[flag]}"
    return None


def _not_sent_note(it, ctx):
    _, dropped = edition_body(it, ctx)
    if not dropped:
        return ""
    vals = ", ".join(f"{k}={it.p['edition']['metadata'].get(k)!r}" for k in dropped)
    return f"; NOT sent, {ctx.env.name}'s API has no such field: {vals}"


def plan_push(states, ctx, only):
    plans = []
    for it in states:
        f = it.flags
        p = NotePlan(title=it.title, link=it.link)
        p.problem = _blocked(it)
        if p.problem and ("new" in f or "duplicate" in f):
            plans.append(p)
            continue
        if p.problem:
            continue
        new = "new" in f
        if new and "edition" in only:
            n = len(it.p["edition"]["segmentation"]["segments"])
            n = "no segmentation (--no-segmentation)" if ctx.no_segmentation else f"{n} segments"
            p.steps.append(Step(
                f"POST /v2/texts/{it.root_ids[0]}/editions  (transliteration, script {_script(it)}, {n}, "
                f"of root edition {it.root_ids[1]}{_not_sent_note(it, ctx)})",
                lambda it=it: _post_edition(it, ctx)))
        for a in ANNOTATIONS:
            if a in only and it.p.get(a) and a not in ctx.unsupported and (new or f"{a}-missing" in f):
                p.steps.append(Step(f"POST {a}  ({len(it.p[a])})", lambda it=it, a=a: T._post_annotations(it, ctx, a)))
        if p.steps:
            plans.append(p)
    return plans


def plan_update(states, ctx, only):
    plans = []
    for it in states:
        f = it.flags
        todo = [k for k in ("content", *ANNOTATIONS, "confirm") if k in only and (
            (k == "content" and "content-patchable" in f) or (k == "confirm" and "stale" in f)
            or f"{k}-differs" in f or f"{k}-extra" in f)]
        if not todo:
            continue
        p = NotePlan(title=it.title, link=it.link)
        p.problem = _blocked(it)
        if "confirm" in todo and any(k in f for k in ("content-patchable", "resegment-needed")):
            p.problem = "stale, and the content differs from the note: bring the content in line first"
        if not p.problem:
            if "content" in todo:
                p.steps.append(Step(f"PATCH /v2/editions/{it.edition_id}/content × {len(it.ops)}  (in place)",
                                    lambda it=it: T._patch_content(it, ctx)))
            for a in ANNOTATIONS:
                if a in todo:
                    p.steps.append(Step(f"sync {a} on {it.edition_id}  (delete what differs, post what is missing)",
                                        lambda it=it, a=a: T._sync_annotations(it, ctx, a)))
            if "confirm" in todo:
                p.steps.append(Step(f"POST /v2/editions/{it.edition_id}/transliteration/confirm  (matches the root again)",
                                    lambda it=it: _confirm(it, ctx)))
        plans.append(p)
    return plans


def plan_replace(states, ctx):
    raise SystemExit("transliteration replace: not supported yet (no re-segmentation for transliterations); "
                     "ask a developer")


def plan_delete(states, ctx, only):
    raise SystemExit("transliteration delete: not supported (editions are never deleted; annotations are "
                     "synced with `update --only <kind>`)")


def verify(states, ctx) -> list:
    out = []
    for it in states:
        probs = [f"{k}: {v}" for k, v in it.flags.items() if k != "ok"]
        if ctx.env.name == FRONTMATTER_ENV and it.id_source == "ledger":
            fm = FM.ids(it.path).get("edition_id")
            if fm and fm != it.edition_id:
                probs.append(f"frontmatter edition_id {fm} is not the ledger's {it.edition_id}")
        out.append((it, probs))
    return out
