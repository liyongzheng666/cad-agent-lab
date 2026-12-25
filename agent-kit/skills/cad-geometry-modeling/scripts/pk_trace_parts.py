#!/usr/bin/env python3
"""Extract embedded Parasolid part snapshots (plm:XTData base64) from a PK_DEBUG report recorded with transmit_parts=1.

Usage: python3 pk_trace_parts.py TRACE.xml[.gz] OUT_DIR
Writes  OUT_DIR/<seq>_<RepId>_after_<funcName>@<funcIndex>.x_b|.x_t  and OUT_DIR/parts_index.json
(identical consecutive re-emissions are de-duplicated by sha1).
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import re


def open_text(path):
    if path.endswith(".gz"):
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8", errors="replace")
    return open(path, encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser(description="Extract embedded Parasolid X_B/X_T snapshots from PK_DEBUG XML.")
    ap.add_argument("trace", help="Path to PK_DEBUG .xml or .xml.gz file")
    ap.add_argument("out_dir", help="Output directory for extracted part files and parts_index.json")
    args = ap.parse_args()
    trace, out = args.trace, args.out_dir
    os.makedirs(out, exist_ok=True)
    last_func = None
    cur = None
    seen = {}
    index = []
    seq = 0
    with open_text(trace) as fh:
        for line in fh:
            m = re.match(r'<Function name="([A-Za-z0-9_]+)" funcIndex="(\d+)"', line)
            if m:
                last_func = (m.group(1), int(m.group(2)))
            if line.startswith("<plm:PLMXML"):
                cur = {"after": last_func, "lines": [line]}
            elif cur is not None:
                cur["lines"].append(line)
                if line.startswith("</plm:PLMXML>"):
                    txt = "".join(cur["lines"])
                    rid = re.search(r'<plm:Representation id="(Rep\d+)" name="([^"]*)" format="([^"]*)"', txt)
                    b64 = re.search(r"<plm:XTData>\s*(.*?)\s*</plm:XTData>", txt, re.S)
                    cur_after = cur["after"] or ("start", 0)
                    cur = None
                    if not rid or not b64:
                        continue
                    raw = base64.b64decode("".join(b64.group(1).split()))
                    h = hashlib.sha1(raw).hexdigest()[:12]
                    key = (rid.group(1), h)
                    if key in seen:
                        seen[key]["re_emitted_at"].append(cur_after[1])
                        continue
                    seq += 1
                    ext = "x_b" if raw.lstrip()[:3] not in (b"**A", b"**P") else "x_t"
                    fn = f"{seq:02d}_{rid.group(1)}_after_{cur_after[0]}@{cur_after[1]}.{ext}"
                    with open(os.path.join(out, fn), "wb") as f:
                        f.write(raw)
                    rec = {
                        "file": fn,
                        "rep": rid.group(1),
                        "after_func": cur_after[0],
                        "after_idx": cur_after[1],
                        "bytes": len(raw),
                        "sha1": h,
                        "head": raw[:16].hex(),
                        "re_emitted_at": [],
                    }
                    seen[key] = rec
                    index.append(rec)
    with open(os.path.join(out, "parts_index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print(json.dumps([(r["file"], r["bytes"], len(r["re_emitted_at"])) for r in index], ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
