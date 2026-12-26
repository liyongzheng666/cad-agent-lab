#!/usr/bin/env python3
"""Extract & diff Parasolid PK_SESSION_set_* baselines from PK_DEBUG XML traces (stdlib only).

Every PK_DEBUG XML report replays ~280-340 PK_SESSION_set_* calls at the top
(scalar precision/check/behaviour setters + PK_SESSION_set_software_option flags).
This script extracts that structured baseline and computes clean cross-host diffs
(e.g., SolidWorks 2026 vs Siemens NX 2606).

Usage:
  python3 pk_session_diff.py extract TRACE.xml[.gz] [--out baseline.json] [--tokens PATH]
  python3 pk_session_diff.py diff TRACE_A.xml[.gz] TRACE_B.xml[.gz] \
      --label-a "SW 2026" --label-b "NX 2606" [--out diff.md] [--json diff.json]
"""
import argparse
import gzip
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pk_token_registry import TokenRegistry

START_RE = re.compile(r'<Function name="([A-Za-z0-9_]+)" funcIndex="(\d+)"')
VER_RE = re.compile(r"<(MajorRevision|MinorRevision|BuildNumber)>([^<]+)</")


def open_text(path: str):
    if path.endswith(".gz"):
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8", errors="replace")
    return open(path, encoding="utf-8", errors="replace")


def _flatten_args(el: Optional[ET.Element], prefix: str = "") -> Dict[str, str]:
    out: Dict[str, str] = {}
    if el is None:
        return out
    for a in el:
        if a.tag != "Argument":
            continue
        name = a.get("name") or "?"
        key = f"{prefix}.{name}" if prefix else name
        kids = [c for c in a if c.tag == "Argument"]
        if kids:
            out.update(_flatten_args(a, key))
        else:
            val = (a.text or "").strip()
            if val != "":
                out[key] = val
    return out


def extract_session_baseline(
    trace_path: str,
    registry: Optional[TokenRegistry] = None,
    include_runtime: bool = False,
) -> Dict[str, Any]:
    """Stream a PK_DEBUG XML/.xml.gz trace and extract its PK_SESSION_set_* baseline."""
    reg = registry or TokenRegistry()
    version: Dict[str, str] = {}
    scalar_settings: Dict[str, Dict[str, Any]] = {}
    software_options: Dict[str, str] = {}
    runtime_changes: List[Dict[str, Any]] = []

    depth = 0
    buf: List[str] = []
    cur_name: Optional[str] = None
    cur_idx: Optional[int] = None
    in_header_burst = True
    header_call_count = 0
    total_session_calls = 0

    with open_text(trace_path) as fh:
        for line in fh:
            if not version or len(version) < 3:
                mv = VER_RE.search(line)
                if mv:
                    version[mv.group(1)] = mv.group(2).strip()
            if line.startswith("<Function "):
                if depth == 0:
                    m = START_RE.match(line)
                    cur_name, cur_idx = (m.group(1), int(m.group(2))) if m else (None, None)
                    buf = []
                depth += 1
            if depth > 0:
                buf.append(line)
            if line.startswith("</Function>") and depth > 0:
                depth -= 1
                if depth == 0 and cur_name is not None:
                    is_sess = cur_name.startswith("PK_SESSION_set_")
                    if not is_sess and header_call_count > 0:
                        in_header_burst = False
                        if not include_runtime:
                            break
                    if is_sess:
                        total_session_calls += 1
                        try:
                            root = ET.fromstring("".join(buf))
                        except ET.ParseError:
                            buf = []
                            continue
                        recv = _flatten_args(root.find("ReceivedArguments"))
                        decoded = {
                            k: reg.format_value(v, field_name=k, fn_name=cur_name)
                            for k, v in recv.items()
                        }
                        if in_header_burst:
                            header_call_count += 1
                            if cur_name == "PK_SESSION_set_software_option" and "option" in recv:
                                opt_id = str(recv["option"])
                                val = recv.get(
                                    "ival",
                                    recv.get("setting", recv.get("whether", str(recv))),
                                )
                                software_options[opt_id] = val
                            else:
                                scalar_settings[cur_name] = {
                                    "funcIndex": cur_idx,
                                    "raw": recv,
                                    "decoded": decoded,
                                }
                        else:
                            runtime_changes.append(
                                {
                                    "funcIndex": cur_idx,
                                    "name": cur_name,
                                    "raw": recv,
                                    "decoded": decoded,
                                }
                            )
                    buf = []

    ver_str = (
        f"{version.get('MajorRevision', '?')}."
        f"{version.get('MinorRevision', '?')}."
        f"{version.get('BuildNumber', '?')}"
    )
    return {
        "trace": os.path.basename(trace_path),
        "parasolid_version": ver_str,
        "header_session_calls": header_call_count,
        "total_session_calls_scanned": total_session_calls,
        "scalar_count": len(scalar_settings),
        "software_option_count": len(software_options),
        "scalar_settings": dict(sorted(scalar_settings.items())),
        "software_options": dict(
            sorted(software_options.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999999)
        ),
        "runtime_changes": runtime_changes,
    }


def diff_baselines(
    base_a: Dict[str, Any],
    base_b: Dict[str, Any],
    label_a: str = "Trace A",
    label_b: str = "Trace B",
) -> Dict[str, Any]:
    """Compare two extracted PK_SESSION_set_* baselines."""
    sa = base_a["scalar_settings"]
    sb = base_b["scalar_settings"]
    all_scalars = sorted(set(sa) | set(sb))
    scalar_diffs = []
    scalar_same = []

    for fn in all_scalars:
        va = sa.get(fn, {}).get("decoded")
        vb = sb.get(fn, {}).get("decoded")
        if va == vb:
            scalar_same.append(fn)
        else:
            scalar_diffs.append(
                {
                    "function": fn,
                    "a": va,
                    "b": vb,
                    "status": (
                        "only_a"
                        if vb is None
                        else ("only_b" if va is None else "changed")
                    ),
                }
            )

    oa = base_a["software_options"]
    ob = base_b["software_options"]
    all_opts = sorted(
        set(oa) | set(ob), key=lambda k: int(k) if k.isdigit() else 999999
    )
    swopt_changed = []
    swopt_only_a = []
    swopt_only_b = []
    swopt_same = 0

    for opt in all_opts:
        in_a = opt in oa
        in_b = opt in ob
        if in_a and in_b:
            if oa[opt] == ob[opt]:
                swopt_same += 1
            else:
                swopt_changed.append({"option": opt, "a": oa[opt], "b": ob[opt]})
        elif in_a:
            swopt_only_a.append({"option": opt, "a": oa[opt]})
        else:
            swopt_only_b.append({"option": opt, "b": ob[opt]})

    return {
        "label_a": label_a,
        "label_b": label_b,
        "version_a": base_a["parasolid_version"],
        "version_b": base_b["parasolid_version"],
        "summary": {
            "header_calls_a": base_a["header_session_calls"],
            "header_calls_b": base_b["header_session_calls"],
            "scalar_same": len(scalar_same),
            "scalar_diff": len(scalar_diffs),
            "swopt_same": swopt_same,
            "swopt_changed": len(swopt_changed),
            "swopt_only_a": len(swopt_only_a),
            "swopt_only_b": len(swopt_only_b),
        },
        "scalar_diffs": scalar_diffs,
        "swopt_changed": swopt_changed,
        "swopt_only_a": swopt_only_a,
        "swopt_only_b": swopt_only_b,
    }


def _fmt_args(d: Optional[Dict[str, str]]) -> str:
    if d is None:
        return "*(absent)*"
    return ", ".join(f"`{k}={v}`" for k, v in d.items()) or "*(empty)*"


def render_diff_md(diff: Dict[str, Any]) -> str:
    la, lb = diff["label_a"], diff["label_b"]
    s = diff["summary"]
    lines = [
        f"# Parasolid Session Baseline Diff: {la} vs {lb}",
        "",
        f"- **{la}**: Parasolid `{diff['version_a']}` ({s['header_calls_a']} header `PK_SESSION_set_*` calls)",
        f"- **{lb}**: Parasolid `{diff['version_b']}` ({s['header_calls_b']} header `PK_SESSION_set_*` calls)",
        f"- **Scalar setters**: {s['scalar_same']} identical, **{s['scalar_diff']} different**",
        f"- **Software options (`PK_SESSION_set_software_option`)**: {s['swopt_same']} identical, "
        f"**{s['swopt_changed']} flipped (T↔F)**, {s['swopt_only_a']} only in {la}, {s['swopt_only_b']} only in {lb}",
        "",
        "## 1. Scalar Session Differences",
        "",
        f"| Function | Status | {la} | {lb} |",
        "| :--- | :--- | :--- | :--- |",
    ]
    if diff["scalar_diffs"]:
        for row in diff["scalar_diffs"]:
            lines.append(
                f"| `{row['function']}` | `{row['status']}` | {_fmt_args(row['a'])} | {_fmt_args(row['b'])} |"
            )
    else:
        lines.append("| *(none)* | — | — | — |")

    lines.extend(
        [
            "",
            "## 2. Flipped `PK_SESSION_set_software_option` Flags (0 ↔ 1 / T ↔ F)",
            "",
            f"| Option ID | {la} | {lb} |",
            "| :--- | :---: | :---: |",
        ]
    )
    if diff["swopt_changed"]:
        for row in diff["swopt_changed"]:
            lines.append(f"| `{row['option']}` | `{row['a']}` | `{row['b']}` |")
    else:
        lines.append("| *(none)* | — | — |")

    if diff["swopt_only_a"] or diff["swopt_only_b"]:
        lines.extend(["", "## 3. Version/Host-Exclusive Software Options", ""])
        if diff["swopt_only_a"]:
            sample_a = ", ".join(f"{r['option']}={r['a']}" for r in diff["swopt_only_a"][:40])
            more_a = f" ... (+{len(diff['swopt_only_a']) - 40})" if len(diff["swopt_only_a"]) > 40 else ""
            lines.append(f"- **Only in {la} ({len(diff['swopt_only_a'])})**: `{sample_a}{more_a}`")
        if diff["swopt_only_b"]:
            sample_b = ", ".join(f"{r['option']}={r['b']}" for r in diff["swopt_only_b"][:40])
            more_b = f" ... (+{len(diff['swopt_only_b']) - 40})" if len(diff["swopt_only_b"]) > 40 else ""
            lines.append(f"- **Only in {lb} ({len(diff['swopt_only_b'])})**: `{sample_b}{more_b}`")

    return "\n".join(lines) + "\n"


def _load_or_extract(path: str, reg: TokenRegistry, include_runtime: bool) -> Dict[str, Any]:
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return extract_session_baseline(path, registry=reg, include_runtime=include_runtime)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Extract & diff Parasolid PK_SESSION_set_* baselines from PK_DEBUG traces."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ex = sub.add_parser("extract", help="Extract session baseline JSON from a PK_DEBUG trace.")
    p_ex.add_argument("trace")
    p_ex.add_argument("--out", default=None)
    p_ex.add_argument("--tokens", default=None)
    p_ex.add_argument("--full-trace", action="store_true", help="Also scan runtime PK_SESSION_set_* changes.")

    p_df = sub.add_parser("diff", help="Diff two traces or baseline JSONs.")
    p_df.add_argument("trace_a")
    p_df.add_argument("trace_b")
    p_df.add_argument("--label-a", default=None)
    p_df.add_argument("--label-b", default=None)
    p_df.add_argument("--out", default=None, help="Write Markdown diff report.")
    p_df.add_argument("--json", default=None, help="Write JSON diff.")
    p_df.add_argument("--tokens", default=None)

    args = ap.parse_args()
    reg = TokenRegistry(getattr(args, "tokens", None))

    if args.cmd == "extract":
        base = extract_session_baseline(args.trace, registry=reg, include_runtime=args.full_trace)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                json.dump(base, fh, ensure_ascii=False, indent=2)
            print(json.dumps({
                "out": args.out,
                "parasolid_version": base["parasolid_version"],
                "header_session_calls": base["header_session_calls"],
                "scalar_count": base["scalar_count"],
                "software_option_count": base["software_option_count"],
            }, ensure_ascii=False))
        else:
            print(json.dumps(base, ensure_ascii=False, indent=2))
    elif args.cmd == "diff":
        ba = _load_or_extract(args.trace_a, reg, include_runtime=False)
        bb = _load_or_extract(args.trace_b, reg, include_runtime=False)
        la = args.label_a or os.path.basename(args.trace_a)
        lb = args.label_b or os.path.basename(args.trace_b)
        d = diff_baselines(ba, bb, label_a=la, label_b=lb)
        md = render_diff_md(d)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(md)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump(d, fh, ensure_ascii=False, indent=2)
        print(md)


if __name__ == "__main__":
    main()
