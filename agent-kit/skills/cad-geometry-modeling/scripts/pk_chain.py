#!/usr/bin/env python3
"""Build an annotated PK call chain from a PK_DEBUG trace.

Usage:
  python3 pk_chain.py TRACE.xml[.gz] --from IDX --to IDX [--model before.x_b --model after.x_b] [--out chain.md] [--json chain.json]

- consecutive query-class calls are collapsed into one line "queries: name xN, ..."
- non-query calls are printed with flattened arguments; entity ids are annotated (face#N / edge#N)
  with geometry taken from the supplied models (union of node_ids; later --model wins on conflicts).
"""
import argparse
import collections
import gzip
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pk_token_registry import TokenRegistry

QUERY_RE = re.compile(r"(_ask_|_ask$|_is$|_is_|_find_|_eval|_range|PK_MEMORY_free|PK_ENTITY_is)")
INTERESTING_QUERIES = {
    "PK_EDGE_find_g1_edges",
    "PK_BODY_ask_faces",
    "PK_BODY_ask_edges",
    "PK_FACE_ask_edges",
    "PK_TOPOL_render_facet",
    "PK_PMARK_ask_identifier",
}
START_RE = re.compile(r'<Function name="([A-Za-z0-9_]+)" funcIndex="(\d+)"')
MM = 1000.0


def open_text(p):
    if p.endswith(".gz"):
        return io.TextIOWrapper(gzip.open(p, "rb"), encoding="utf-8", errors="replace")
    return open(p, encoding="utf-8", errors="replace")


def blocks(fh, lo, hi):
    depth = 0
    buf = []
    name = idx = None
    for line in fh:
        if line.startswith("<Function "):
            if depth == 0:
                m = START_RE.match(line)
                name, idx = (m.group(1), int(m.group(2))) if m else (None, None)
                buf = []
            depth += 1
        if depth > 0:
            buf.append(line)
        if line.startswith("</Function>") and depth > 0:
            depth -= 1
            if depth == 0:
                if idx is not None and lo <= idx <= hi:
                    yield name, idx, "".join(buf)
                if idx is not None and idx > hi:
                    return


def flat(el, prefix=""):
    out = []
    for a in el:
        if a.tag != "Argument":
            continue
        k = (prefix + "." if prefix else "") + (a.get("name") or "?")
        f = a.find("File")
        kids = [c for c in a if c.tag == "Argument"]
        if f is not None:
            out.append((k, f"{(f.get('class') or '').replace('PK_CLASS_', '')}#{f.get('nodeID')}"))
        elif kids:
            out += flat(a, k)
        else:
            v = (a.text or "").strip()
            if v != "":
                out.append((k, v))
    return out


def load_models(paths):
    from pk_model_dump import dump

    face, edge = {}, {}
    for p in paths:
        m = dump(p)
        for f in m["faces"].values():
            s = f["surface"]
            if s["kind"] == "CYLINDER":
                face[f["node_id"]] = f"CYL r={s['radius_mm']}mm"
            elif s["kind"] == "PLANE":
                n = s["normal"]
                face[f["node_id"]] = f"PLANE n=({n[0]:g},{n[1]:g},{n[2]:g})"
            else:
                face[f["node_id"]] = s["kind"]
        for e in m["edges"].values():
            cv = e["curve"]["kind"] if e["curve"] else "?"
            edge[e["node_id"]] = f"{cv} {e['start_mm']}->{e['end_mm']} faces{[m['faces'][x]['node_id'] for x in e['faces']]}"
    return face, edge


def annotate(v, face, edge, field_name="", fn_name="", registry=None):
    m = re.match(r"(face|edge)#(\d+)$", v)
    if m:
        kind, n = m.group(1), int(m.group(2))
        d = (face if kind == "face" else edge).get(n)
        return f"{v} [{d}]" if d else v
    if registry is not None:
        return registry.format_value(v, field_name=field_name, fn_name=fn_name)
    return v


def main():
    ap = argparse.ArgumentParser(description="Build an annotated Parasolid PK call chain over a funcIndex window.")
    ap.add_argument("trace")
    ap.add_argument("--from", dest="lo", type=int, required=True)
    ap.add_argument("--to", dest="hi", type=int, required=True)
    ap.add_argument("--model", action="append", default=[])
    ap.add_argument("--out")
    ap.add_argument("--json")
    ap.add_argument("--max-args", type=int, default=18)
    ap.add_argument("--tokens", default=None, help="Optional JSON token override from pk_token_registry.py.")
    ap.add_argument("--no-decode", action="store_true", help="Disable numeric PK token -> symbol decoding.")
    a = ap.parse_args()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    face, edge = load_models(a.model) if a.model else ({}, {})
    reg = None if a.no_decode else TokenRegistry(a.tokens)

    items = []
    qacc = collections.Counter()

    def flush():
        nonlocal qacc
        if qacc:
            items.append({"kind": "queries", "counts": dict(qacc.most_common())})
            qacc = collections.Counter()

    with open_text(a.trace) as fh:
        for name, idx, text in blocks(fh, a.lo, a.hi):
            is_q = bool(QUERY_RE.search(name)) and name not in INTERESTING_QUERIES
            if is_q:
                qacc[name] += 1
                continue
            flush()
            try:
                root = ET.fromstring(text)
            except ET.ParseError:
                items.append({"kind": "call", "idx": idx, "name": name, "in": [("(unparsed block)", "")], "out": []})
                continue
            recv = root.find("ReceivedArguments")
            ret = root.find("ReturnedArguments")
            items.append({
                "kind": "call",
                "idx": idx,
                "name": name,
                "in": flat(recv) if recv is not None else [],
                "out": flat(ret) if ret is not None else [],
            })
    flush()

    md = [f"# PK call chain  funcIndex {a.lo}..{a.hi}", ""]
    for it in items:
        if it["kind"] == "queries":
            tot = sum(it["counts"].values())
            top = ", ".join(f"{k}x{v}" for k, v in list(it["counts"].items())[:6])
            md.append(f"- _(queries x{tot}: {top})_")
            continue
        md.append(f"- **@{it['idx']} {it['name']}**")
        for tag, lst in (("IN", it["in"]), ("OUT", it["out"])):
            if lst:
                shown = [
                    f"{k}={annotate(v, face, edge, field_name=k, fn_name=it['name'], registry=reg)}"
                    for k, v in lst[: a.max_args]
                ]
                more = f" ... (+{len(lst) - a.max_args})" if len(lst) > a.max_args else ""
                md.append(f"    - {tag}: " + "; ".join(shown) + more)
    txt = "\n".join(md) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(txt)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(items, fh, ensure_ascii=False, indent=1)
    print(txt[:30000])


if __name__ == "__main__":
    main()
