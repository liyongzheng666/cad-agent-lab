#!/usr/bin/env python3
"""
CAD Geometry Modeling — HTML Research Report Delivery Gate
Zero-dependency validator checking:
  1. Source-extension redline (non-OCCT/FreeCAD C/C++ suffix leakage)
  2. Sensitive credentials / Tailscale IPs / hardcoded local user home paths
  3. Zero external CDN dependencies (unless --allow-cdn is specified)
  4. Document structure, accessibility, and offline-readiness checks
"""

import argparse
import os
import re
import sys
from typing import List, Tuple

# Regex for C/C++ implementation/header suffixes (never embeds forbidden literals)
SRC_SUFFIX_RE = re.compile(r"([A-Za-z0-9_./\\-]*\.[ch]pp)\b", re.IGNORECASE)

# Explicit OCCT / FreeCAD exemption keywords in immediate match context
EXEMPT_CONTEXT_RE = re.compile(
    r"(?:OCCT|Open\s*CASCADE|FreeCAD|ChFi\w*|BRep\w*|TopoDS\w*|TopOpe\w*|"
    r"Geom\w*|ShapeFix\w*|TKFillet|TKFeat|TKBO|Mod/Part|src/Mod/)",
    re.IGNORECASE,
)

# Tailscale CGNAT range 100.64.0.0/10
TAILSCALE_IP_RE = re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b")
LOCAL_HOME_RE = re.compile(r"(?:/Users/[A-Za-z0-9._-]+/|C:\\Users\\[A-Za-z0-9._-]+\\)")
BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}", re.IGNORECASE)
EXTERNAL_ASSET_RE = re.compile(
    r"<(?:script|link)\b[^>]*(?:src|href)\s*=\s*[\"']https?://([^\"']+)[\"']",
    re.IGNORECASE,
)
PLACEHOLDER_RE = re.compile(r"\b(?:__PLACEHOLDER__|TBD_[A-Z0-9_]+|TODO:)\b")


def collect_targets(paths: List[str]) -> List[str]:
    result: List[str] = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__")]
                for f in sorted(files):
                    if f.lower().endswith(".html"):
                        result.append(os.path.join(root, f))
        else:
            result.append(p)
    return result


def check_file(path: str, allow_cdn: bool, strict_no_exempt: bool) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    if not os.path.isfile(path):
        return [f"File not found: {path}"], []

    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        content = fh.read()

    # 1. Source extension redline check
    for m in SRC_SUFFIX_RE.finditer(content):
        line_no = content.count("\n", 0, m.start()) + 1
        ctx_start = max(0, m.start() - 80)
        ctx_end = min(len(content), m.end() + 40)
        snippet = content[ctx_start:ctx_end]
        if strict_no_exempt or not EXEMPT_CONTEXT_RE.search(snippet):
            errors.append(
                f"L{line_no}: Non-exempt C/C++ source suffix detected (redline violation): '{m.group(1)}'"
            )

    # 2. Sensitive IP / token / hardcoded user path check
    for m in TAILSCALE_IP_RE.finditer(content):
        line_no = content.count("\n", 0, m.start()) + 1
        errors.append(f"L{line_no}: Tailscale IP address found in output: {m.group(0)}")

    for m in BEARER_RE.finditer(content):
        line_no = content.count("\n", 0, m.start()) + 1
        errors.append(f"L{line_no}: Potential Bearer token detected")

    for m in LOCAL_HOME_RE.finditer(content):
        line_no = content.count("\n", 0, m.start()) + 1
        errors.append(f"L{line_no}: Hardcoded local machine user path detected: {m.group(0)}")

    # 3. External CDN check
    if not allow_cdn:
        for m in EXTERNAL_ASSET_RE.finditer(content):
            line_no = content.count("\n", 0, m.start()) + 1
            errors.append(f"L{line_no}: External CDN asset breaks offline zero-CDN rule: https://{m.group(1)}")

    # 4. Document structure & placeholders
    head_sample = content[:4000]
    if "<!doctype html" not in head_sample.lower():
        errors.append("Missing <!DOCTYPE html> declaration")
    if not re.search(r"<html\b[^>]*\blang\s*=", head_sample, re.IGNORECASE):
        warnings.append("Missing lang attribute on <html> (recommended: lang=\"zh-CN\")")
    if not re.search(r"<meta\b[^>]*charset", head_sample, re.IGNORECASE):
        errors.append("Missing <meta charset=\"UTF-8\">")
    if not re.search(r"<meta\b[^>]*name\s*=\s*[\"']viewport[\"']", head_sample, re.IGNORECASE):
        errors.append("Missing responsive <meta name=\"viewport\"> tag")

    title_m = re.search(r"<title>(.*?)</title>", content, re.IGNORECASE | re.DOTALL)
    if not title_m or not title_m.group(1).strip():
        errors.append("Missing or empty <title>")
    if not re.search(r"<h1\b[^>]*>.*?</h1>", content, re.IGNORECASE | re.DOTALL):
        warnings.append("No <h1> primary heading detected")

    for m in PLACEHOLDER_RE.finditer(content):
        line_no = content.count("\n", 0, m.start()) + 1
        errors.append(f"L{line_no}: Unresolved placeholder marker '{m.group(0)}'")

    # 5. Modern Web & CAD report hygiene recommendations
    if "tabular-nums" not in content:
        warnings.append("Consider adding font-variant-numeric: tabular-nums for aligned coordinates/metrics")
    if "<dialog" in content.lower() and "closedby" not in content.lower():
        warnings.append("<dialog> detected without closedby=\"any\" / Safari backdrop-close fallback")
    if "<table" in content.lower() and "table-wrapper" not in content and "tbl-wrap" not in content:
        warnings.append("<table> detected without scrollable responsive wrapper (.table-wrapper)")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate CAD HTML research reports before delivery.")
    parser.add_argument("paths", nargs="+", help="HTML file(s) or directory(ies) to validate")
    parser.add_argument("--allow-cdn", action="store_true", help="Allow external http(s) script/link tags")
    parser.add_argument(
        "--strict-no-exempt",
        action="store_true",
        help="Flag every C/C++ suffix match even when OCCT/FreeCAD context is present",
    )
    args = parser.parse_args()

    targets = collect_targets(args.paths)
    if not targets:
        print("No HTML files found.", file=sys.stderr)
        return 1

    total_errors = 0
    total_warnings = 0

    for fp in targets:
        errs, warns = check_file(fp, args.allow_cdn, args.strict_no_exempt)
        total_errors += len(errs)
        total_warnings += len(warns)
        status = "PASS" if not errs else "FAIL"
        print(f"[{status}] {fp}  (errors={len(errs)}, warnings={len(warns)})")
        for e in errs:
            print(f"  ERROR: {e}")
        for w in warns:
            print(f"  WARN : {w}")

    print(f"\nSummary: checked {len(targets)} file(s), errors={total_errors}, warnings={total_warnings}")
    return 0 if total_errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
