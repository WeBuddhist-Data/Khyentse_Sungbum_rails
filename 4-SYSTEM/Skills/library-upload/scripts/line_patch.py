"""Content update in place by whole-line REPLACE operations (no re-segmentation).

Why: under the backend's span arithmetic (webuddhist/spans.py) an insert at a line's start
goes to the line before, and a replace that starts at a line's start but ends inside it
pushes its new text out of the line. Only a replace of exactly a line's span keeps the new
text in that line. So when the segments themselves are unchanged (same references, same
number of lines, same text between lines) but the minimal diff touches line starts and
`status` says `resegment-needed`, every changed line is replaced over its own span instead:
segment ids, references and alignments stay. See SKILL.md, "Content patches", and Rule 14.

What it does: reads the edition's live content and segment lines and the note's payload;
refuses unless references, line count and the text between lines are unchanged; builds one
replace per changed line (highest position first); replays them with the server's
arithmetic; sends only with --send and only if the replayed content and every line span
equal the note's; reads both back. Lines already equal are skipped, so a run stopped by a
network error is finished by running it again. Afterwards: `update --only toc`, then the
annotations, then `status`.

usage: line_patch.py <note.md> --kind <text|translation|commentary> --env <dev|testing|prod> [--send] [--confirm prod]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from webuddhist import envs, payloads, spans as SP          # noqa: E402
from webuddhist import frontmatter as FM                     # noqa: E402
from webuddhist.api import Client                            # noqa: E402
from webuddhist.ledger import Ledger                         # noqa: E402
from webuddhist.vault import FRONTMATTER_ENV, rel            # noqa: E402


def pages(c, path):
    out, off = [], 0
    while True:
        p = c.get(f"{path}?limit=200&offset={off}")
        items = p if isinstance(p, list) else p.get("items", [])
        out += items
        if isinstance(p, list) or not p.get("has_more") or not items:
            return out
        off += len(items)


def content_of(c, eid):
    x = c.get(f"/v2/editions/{eid}/content")
    return x if isinstance(x, str) else x.get("content")


def lines_of(segs):
    return [(l["start"], l["end"]) for s in segs for l in s["lines"]]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("note")
    ap.add_argument("--kind", required=True, choices=["text", "translation", "commentary"])
    ap.add_argument("--env", required=True)
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--confirm", default="")
    a = ap.parse_args(argv)
    env = envs.get(a.env)
    if a.send and env.name == "prod" and a.confirm != "prod":
        sys.exit("writing to prod needs --confirm prod (and the person's word for this action)")
    note = Path(a.note).resolve()
    key = rel(note)
    led = Ledger(env.name, "texts").get(key) or {}
    eid = led.get("edition_id")
    if not eid and env.name == FRONTMATTER_ENV:
        eid = str(FM.read(note).get("edition_id") or "") or None
    if not eid:
        sys.exit(f"no edition id for {key} on {env.name}")
    c = Client(env)
    p = payloads.build(note, a.kind)
    new = p["edition"]["content"]
    seg_new = p["edition"]["segmentation"]["segments"]
    old = content_of(c, eid)
    seg_old = pages(c, f"/v2/editions/{eid}/segmentation/segments")
    print(f"{env.name} {eid}: live {len(old)} chars, {len(seg_old)} segments; note {len(new)} chars, {len(seg_new)} segments")
    if [str(s.get("reference")) for s in seg_old] != [str(s.get("reference")) for s in seg_new]:
        sys.exit("segment references differ: this is a real re-segmentation (replace, Rule 6), not a line patch")
    L_old, L_new = lines_of(seg_old), lines_of(seg_new)
    if len(L_old) != len(L_new):
        sys.exit(f"number of lines differs ({len(L_old)} -> {len(L_new)}): not a line patch")

    def gaps(text, L):
        return [text[:L[0][0]], text[L[-1][1]:]] + [text[b:a2] for (_, b), (a2, _) in zip(L, L[1:])]
    if gaps(old, L_old) != gaps(new, L_new):
        sys.exit("text between lines differs: not a line patch")
    ops = [{"type": "replace", "start": s, "end": e, "text": new[x:y]}
           for (s, e), (x, y) in zip(L_old, L_new) if old[s:e] != new[x:y]]
    ops.sort(key=lambda op: op["start"], reverse=True)
    spans, text = list(L_old), old
    for op in ops:
        spans = SP.apply_op_to_spans(spans, op)
        text = SP.apply_op_to_text(text, op)
    ok_text, ok_spans = text == new, spans == L_new
    print(f"lines {len(L_old)}, to replace {len(ops)}; replayed content == note: {ok_text}; "
          f"replayed line spans == note: {ok_spans} ({sum(1 for u, v in zip(spans, L_new) if u != v)} differ)")
    if not a.send:
        print("dry run: add --send to send")
        return
    if not (ok_text and ok_spans):
        sys.exit("checks failed: nothing sent")
    for i, op in enumerate(ops):
        c.patch(f"/v2/editions/{eid}/content", op)
        if (i + 1) % 200 == 0:
            print(f"  sent {i + 1}/{len(ops)}", flush=True)
    live = content_of(c, eid)
    after = lines_of(pages(c, f"/v2/editions/{eid}/segmentation/segments"))
    print(f"sent {len(ops)} | live content == note: {live == new} | live line spans == note: {after == L_new}")
    print("next: update --only toc, then the annotations, then status")


if __name__ == "__main__":
    main()
