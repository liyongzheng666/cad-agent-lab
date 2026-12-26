#!/usr/bin/env python3
"""Parasolid PK_DEBUG (ParasolidFaultReport) trace parser, stdlib only, streaming.

Usage:
  python3 pk_trace_parser.py TRACE.xml[.gz] [--focus PK_BODY_fix_blends,PK_EDGE_set_blend_constant]
                             [--out-dir DIR]

Outputs (in --out-dir, default: alongside the trace):
  <stem>.calls.jsonl     one line per top-level non-query/focus call: {idx,name}
                         (query-only functions are summarised, not expanded)
  <stem>.focus.json      full argument trees of the focus functions + their window context
  <stem>.report.md       human-readable summary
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
from pk_session_diff import extract_session_baseline

QUERY_RE = re.compile(r"(_ask_|_ask$|_is$|_is_|_find_|_eval|_range|_ask|PK_MEMORY_free|PK_ENTITY_is)")
START_RE = re.compile(r'<Function name="([A-Za-z0-9_]+)" funcIndex="(\d+)"')


def is_query(name):
    return bool(QUERY_RE.search(name))


def open_text(path):
    if path.endswith(".gz"):
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8", errors="replace")
    return open(path, encoding="utf-8", errors="replace")


def iter_top_blocks(fh):
    """Yield (name, funcIndex, xml_text) for each TOP-LEVEL <Function> element (nesting-aware)."""
    depth = 0
    buf = []
    name = idx = None
    for line in fh:
        if line.startswith("<Function "):
            # multi-line start tag: name/funcIndex are on the first line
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
                yield name, idx, "".join(buf)
                buf = []


def arg_to_py(el):
    """Argument element -> python structure."""
    t = el.get("type")
    n = el.get("name")
    children = [c for c in el if c.tag == "Argument"]
    file_el = el.find("File")
    val = (el.text or "").strip()
    node = {"name": n, "type": t}
    if file_el is not None:
        node["entity"] = {
            "nodeID": file_el.get("nodeID"),
            "class": (file_el.get("class") or "").replace("PK_CLASS_", ""),
            "partRef": file_el.get("partRef"),
        }
    if children:
        node["children"] = [arg_to_py(c) for c in children]
    elif val:
        node["value"] = val
    return node


def flatten(node, prefix="", registry=None, fn_name=""):
    """Compact dict view of an argument tree: path -> value/entity."""
    out = {}
    key = (prefix + "." if prefix else "") + (node.get("name") or "?")
    if "entity" in node:
        e = node["entity"]
        out[key] = f"{e['class']}#{e['nodeID']}"
    if "value" in node:
        raw_v = node["value"]
        if registry is not None:
            out[key] = registry.format_value(raw_v, field_name=key, fn_name=fn_name)
        else:
            out[key] = raw_v
    for c in node.get("children", []):
        out.update(flatten(c, key, registry=registry, fn_name=fn_name))
    return out


def annotate_arg_tree(node, registry, fn_name="", prefix=""):
    """Add non-breaking 'decoded' field on numeric enum/error nodes in-place."""
    key = (prefix + "." if prefix else "") + (node.get("name") or "?")
    if "value" in node:
        sym = registry.decode(node["value"], field_name=key, fn_name=fn_name)
        if sym:
            node["decoded"] = sym
    for c in node.get("children", []):
        annotate_arg_tree(c, registry, fn_name=fn_name, prefix=key)


def parse_block(xml_text):
    root = ET.fromstring(xml_text)
    recv = root.find("ReceivedArguments")
    ret = root.find("ReturnedArguments")
    nested = [f.get("name") for f in root.iter("Function") if f is not root]
    return {
        "in": [arg_to_py(a) for a in (recv if recv is not None else []) if a.tag == "Argument"],
        "out": [arg_to_py(a) for a in (ret if ret is not None else []) if a.tag == "Argument"],
        "nested": nested,
        "lightWeight": root.get("lightWeight"),
    }


def main():
    ap = argparse.ArgumentParser(description="Streaming Parasolid PK_DEBUG XML trace parser (stdlib only).")
    ap.add_argument("trace")
    ap.add_argument("--focus", default="PK_EDGE_set_blend_constant,PK_BODY_fix_blends")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--tokens", default=None, help="Optional JSON token override from pk_token_registry.py.")
    ap.add_argument("--no-decode", action="store_true", help="Disable numeric PK token -> symbol decoding.")
    args = ap.parse_args()
    focus = set(s for s in args.focus.split(",") if s)
    out_dir = args.out_dir or os.path.dirname(os.path.abspath(args.trace))
    os.makedirs(out_dir, exist_ok=True)
    stem = re.sub(r"\.xml(\.gz)?$", "", os.path.basename(args.trace))
    reg = None if args.no_decode else TokenRegistry(args.tokens)

    counts = collections.Counter()
    q_counts = collections.Counter()
    focus_calls = []
    op_log = []
    since_prev = collections.Counter()
    prev_focus_idx = None

    jl_path = os.path.join(out_dir, stem + ".calls.jsonl")
    with open_text(args.trace) as fh, open(jl_path, "w", encoding="utf-8") as jl:
        for name, idx, text in iter_top_blocks(fh):
            counts[name] += 1
            if name in focus:
                info = parse_block(text)
                if reg is not None:
                    for a in info["in"]:
                        annotate_arg_tree(a, reg, fn_name=name)
                    for a in info["out"]:
                        annotate_arg_tree(a, reg, fn_name=name)
                rec = {"idx": idx, "name": name, **info}
                rec["queries_since_prev_focus"] = dict(since_prev.most_common(25))
                rec["prev_focus_idx"] = prev_focus_idx
                focus_calls.append(rec)
                since_prev = collections.Counter()
                prev_focus_idx = idx
                jl.write(json.dumps({"idx": idx, "name": name}, ensure_ascii=False) + "\n")
            elif is_query(name):
                q_counts[name] += 1
                since_prev[name] += 1
            else:
                op_log.append((idx, name))
                since_prev[name] += 1
                jl.write(json.dumps({"idx": idx, "name": name}, ensure_ascii=False) + "\n")

    runs = []
    for idx, name in op_log:
        if runs and runs[-1][1] == name:
            runs[-1][2] += 1
            runs[-1][3] = idx
        else:
            runs.append([idx, name, 1, idx])

    with open(os.path.join(out_dir, stem + ".focus.json"), "w", encoding="utf-8") as f:
        json.dump(focus_calls, f, ensure_ascii=False, indent=1)

    session_base = extract_session_baseline(args.trace, registry=reg or TokenRegistry(args.tokens))
    session_path = os.path.join(out_dir, stem + ".session.json")
    with open(session_path, "w", encoding="utf-8") as f:
        json.dump(session_base, f, ensure_ascii=False, indent=2)

    if focus_calls:
        lo, hi = focus_calls[0]["idx"], focus_calls[-1]["idx"]
    else:
        lo = hi = None
    win_runs = [r for r in runs if lo is not None and lo <= r[0] <= hi]
    tail_runs = [r for r in runs if hi is not None and r[0] > hi][:40]

    md = []
    md.append(f"# PK trace report: {stem}")
    md.append("")
    md.append(f"- Parasolid version: `{session_base['parasolid_version']}`")
    md.append(f"- top-level calls: {sum(counts.values())}, distinct functions: {len(counts)}")
    md.append(f"- query-class calls (not expanded): {sum(q_counts.values())}")
    md.append(
        f"- session baseline header: {session_base['header_session_calls']} `PK_SESSION_set_*` calls "
        f"({session_base['scalar_count']} scalar setters + {session_base['software_option_count']} software options -> `{stem}.session.json`)"
    )
    md.append(f"- focus functions: {', '.join(sorted(focus))}")
    if reg is not None:
        md.append(f"- token decoding: enabled (`{reg.source_label}`)")
    md.append("")
    if session_base["scalar_settings"]:
        md.append("## Session baseline (key scalar setters)")
        for fn, info in session_base["scalar_settings"].items():
            args_str = ", ".join(f"{k}={v}" for k, v in info["decoded"].items())
            md.append(f"- `{fn}`: {args_str}")
        md.append("")
    md.append("## Focus calls (arguments)")
    for rec in focus_calls:
        md.append(f"### {rec['name']} @funcIndex {rec['idx']}")
        md.append("IN:")
        for a in rec["in"]:
            for k, v in flatten(a, registry=reg, fn_name=rec["name"]).items():
                md.append(f"  - `{k}` = {v}")
        md.append("OUT:")
        for a in rec["out"]:
            for k, v in flatten(a, registry=reg, fn_name=rec["name"]).items():
                md.append(f"  - `{k}` = {v}")
        if rec["nested"]:
            md.append(f"NESTED CALLS: {rec['nested'][:30]}")
        qs = rec["queries_since_prev_focus"]
        if qs:
            md.append("queries/ops since previous focus call (top): " + ", ".join(f"{k}x{v}" for k, v in qs.items()))
        md.append("")
    md.append("## Operation (non-query) runs inside the focus window")
    for idx, name, n, last in win_runs[:200]:
        md.append(f"- @{idx}{'..'+str(last) if n>1 else ''} {name} x{n}")
    md.append("")
    md.append("## First operation runs after the last focus call")
    for idx, name, n, last in tail_runs:
        md.append(f"- @{idx}{'..'+str(last) if n>1 else ''} {name} x{n}")
    with open(os.path.join(out_dir, stem + ".report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print(json.dumps({
        "parasolid_version": session_base["parasolid_version"],
        "calls": sum(counts.values()),
        "session_baseline_calls": session_base["header_session_calls"],
        "focus_calls": [(r["name"], r["idx"]) for r in focus_calls],
        "window": [lo, hi],
        "outputs": [stem + ".calls.jsonl", stem + ".focus.json", stem + ".session.json", stem + ".report.md"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
