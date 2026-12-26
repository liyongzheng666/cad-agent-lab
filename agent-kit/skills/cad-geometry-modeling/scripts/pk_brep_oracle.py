#!/usr/bin/env python3
"""Transform-invariant B-Rep topology & geometry fingerprint oracle for Parasolid XT (.x_b/.x_t).

Computes a rigid-transform-invariant & nodeID-independent structural fingerprint
from Parasolid transmit files using `parasolid-kit`, and automatically compares
two models (e.g., SolidWorks vs Siemens NX outputs on the same part, or before vs
after feature execution).

Usage:
  python3 pk_brep_oracle.py fingerprint MODEL.x_b [--json out.json]
  python3 pk_brep_oracle.py compare MODEL_A.x_b MODEL_B.x_b \
      --label-a "SW 2026" --label-b "NX 2606" [--out diff.md] [--json diff.json]

Requires: parasolid-kit (pip install parasolid-kit).
"""
import argparse
import collections
import hashlib
import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple

MM = 1000.0


def _read_brep(path: str, schema_dir: Optional[str] = None):
    try:
        from parasolid_kit import read_brep
        from parasolid_kit.errors import SchemaError
    except ImportError as exc:
        raise RuntimeError(
            "parasolid-kit is required to parse .x_b/.x_t files. Install via: pip install parasolid-kit"
        ) from exc
    try:
        kwargs = {"schema_dir": schema_dir} if schema_dir else {}
        return read_brep(path, **kwargs).brep
    except SchemaError as exc:
        raise RuntimeError(
            f"SchemaError reading {os.path.basename(path)}: {exc}. "
            "Hint: for Parasolid V38+ exports, pass --schema-dir <dir> or export .x_b at schema <= V37."
        ) from exc


def _dist(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _sub(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> Tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> Tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _quant(v: float, decimals: int = 3) -> float:
    r = round(float(v), decimals)
    return 0.0 if r == 0.0 else r


def _surface_tag(surf: Any, tol_dec: int = 2) -> str:
    kind = surf.kind.name
    d = surf.definition
    if kind in ("CYLINDER", "SPHERE") and hasattr(d, "radius"):
        return f"{kind}(r={_quant(d.radius * MM, tol_dec):g})"
    if kind == "CONE" and hasattr(d, "half_angle"):
        deg = math.degrees(d.half_angle)
        return f"CONE(a={_quant(deg, 2):g})"
    if kind == "TORUS" and hasattr(d, "major_radius") and hasattr(d, "minor_radius"):
        return f"TORUS(R={_quant(d.major_radius * MM, tol_dec):g},r={_quant(d.minor_radius * MM, tol_dec):g})"
    return kind


def _edge_length_mm(curve: Any, sp: Optional[Tuple[float, float, float]], ep: Optional[Tuple[float, float, float]]) -> Optional[float]:
    if sp is None or ep is None:
        return None
    chord = _dist(sp, ep) * MM
    if curve is None:
        return chord
    kind = curve.kind.name
    d = curve.definition
    if kind == "CIRCLE" and hasattr(d, "radius") and hasattr(d, "center"):
        r_mm = d.radius * MM
        if chord < 1e-6:
            return 2.0 * math.pi * r_mm
        c = (d.center.x, d.center.y, d.center.z)
        n = (d.normal.x, d.normal.y, d.normal.z)
        xax = (d.x_axis.x, d.x_axis.y, d.x_axis.z)
        yax = _cross(n, xax)
        v0 = _sub(sp, c)
        v1 = _sub(ep, c)
        a0 = math.atan2(_dot(v0, yax), _dot(v0, xax))
        a1 = math.atan2(_dot(v1, yax), _dot(v1, xax))
        da = abs((a1 - a0 + math.pi) % (2.0 * math.pi) - math.pi)
        return r_mm * da
    return chord


def _sha256_json(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def compute_fingerprint(
    path: str, geom_decimals: int = 2, schema_dir: Optional[str] = None
) -> Dict[str, Any]:
    """Compute a transform-invariant & nodeID-independent B-Rep fingerprint."""
    b = _read_brep(path, schema_dir=schema_dir)

    he_by_id = {h.id: h for h in b.half_edges}
    loop_face = {l.id: l.face for l in b.loops}

    face_meta: Dict[int, Dict[str, Any]] = {}
    surf_counts: collections.Counter = collections.Counter()
    analytic_radii: Dict[str, List[float]] = collections.defaultdict(list)

    for f in b.faces:
        s = b.surfaces[f.surface]
        kind = s.kind.name
        surf_counts[kind] += 1
        d = s.definition
        r_mm = None
        if kind in ("CYLINDER", "SPHERE") and hasattr(d, "radius"):
            r_mm = _quant(d.radius * MM, geom_decimals)
            analytic_radii[kind].append(r_mm)
        elif kind == "TORUS" and hasattr(d, "minor_radius"):
            r_mm = _quant(d.minor_radius * MM, geom_decimals)
            analytic_radii["TORUS_MINOR"].append(r_mm)
            if hasattr(d, "major_radius"):
                analytic_radii["TORUS_MAJOR"].append(_quant(d.major_radius * MM, geom_decimals))

        face_meta[f.id] = {
            "node_id": f.source.node_id,
            "kind": kind,
            "surf_tag": _surface_tag(s, tol_dec=geom_decimals),
            "r_mm": r_mm,
            "n_loops": len(f.loops),
            "inc_edges": [],
        }

    curve_counts: collections.Counter = collections.Counter()
    edge_lengths_mm: List[float] = []
    open_edges: List[int] = []
    non_manifold_edges: List[int] = []
    vertex_coords_mm: List[Tuple[float, float, float]] = []

    for v in b.vertices:
        p = b.points[v.point].position
        vertex_coords_mm.append((p.x * MM, p.y * MM, p.z * MM))

    for e in b.edges:
        c = b.curves[e.curve] if e.curve is not None else None
        ckind = c.kind.name if c is not None else "NONE"
        curve_counts[ckind] += 1

        sv = b.vertices[e.start_vertex] if e.start_vertex is not None else None
        ev = b.vertices[e.end_vertex] if e.end_vertex is not None else None
        sp = (
            (b.points[sv.point].position.x, b.points[sv.point].position.y, b.points[sv.point].position.z)
            if sv is not None
            else None
        )
        ep = (
            (b.points[ev.point].position.x, b.points[ev.point].position.y, b.points[ev.point].position.z)
            if ev is not None
            else None
        )
        elen = _edge_length_mm(c, sp, ep)
        if elen is not None:
            edge_lengths_mm.append(_quant(elen, geom_decimals))

        adj_faces = sorted({loop_face[he_by_id[h].loop] for h in e.half_edges})
        if len(adj_faces) < 2:
            open_edges.append(e.source.node_id)
        elif len(adj_faces) > 2:
            non_manifold_edges.append(e.source.node_id)

        for fid in adj_faces:
            others = [face_meta[o]["surf_tag"] for o in adj_faces if o != fid]
            if not others:
                others = ["<OPEN>"]
            face_meta[fid]["inc_edges"].append(
                {
                    "curve": ckind,
                    "adj": sorted(others),
                    "len_mm": _quant(elen, geom_decimals) if elen is not None else None,
                }
            )

    # 1-hop transform-invariant face signatures (topology-only & geometry-aware)
    topo_face_sigs: List[str] = []
    geom_face_sigs: List[str] = []
    sig_to_node_ids: Dict[str, List[int]] = collections.defaultdict(list)

    for fid, fm in face_meta.items():
        # Topology-only 1-hop signature (invariant to scaling/radii/rigid motion/nodeID)
        t_adj = sorted(f"{ie['curve']}:{'/'.join(a.split('(')[0] for a in ie['adj'])}" for ie in fm["inc_edges"])
        t_sig = f"{fm['kind']}|L{fm['n_loops']}|E{len(t_adj)}|[{','.join(t_adj)}]"
        topo_face_sigs.append(t_sig)

        # Geometry-aware 1-hop signature (includes analytic radii + quantized edge lengths, rigid-motion invariant)
        g_adj = sorted(
            f"{ie['curve']}@{ie['len_mm']}:{'/'.join(ie['adj'])}" for ie in fm["inc_edges"]
        )
        g_sig = f"{fm['surf_tag']}|L{fm['n_loops']}|E{len(g_adj)}|[{','.join(g_adj)}]"
        geom_face_sigs.append(g_sig)
        sig_to_node_ids[g_sig].append(fm["node_id"])

    topo_face_sigs.sort()
    geom_face_sigs.sort()

    # Axis-aligned bbox extents (sorted descending for rotation-by-90-deg invariance; raw spans also kept)
    bbox_spans_mm: List[float] = []
    if vertex_coords_mm:
        xs = [p[0] for p in vertex_coords_mm]
        ys = [p[1] for p in vertex_coords_mm]
        zs = [p[2] for p in vertex_coords_mm]
        bbox_spans_mm = sorted(
            [
                _quant(max(xs) - min(xs), geom_decimals),
                _quant(max(ys) - min(ys), geom_decimals),
                _quant(max(zs) - min(zs), geom_decimals),
            ],
            reverse=True,
        )

    radii_sorted = {k: sorted(v) for k, v in sorted(analytic_radii.items())}
    edge_lengths_sorted = sorted(edge_lengths_mm)
    n_v, n_e, n_f = len(b.vertices), len(b.edges), len(b.faces)
    n_loops = len(b.loops)
    n_shells = len(getattr(b, "shells", [])) if hasattr(b, "shells") else None

    macro = {
        "faces": n_f,
        "edges": n_e,
        "vertices": n_v,
        "loops": n_loops,
        "shells": n_shells,
        "euler_chi": n_v - n_e + n_f,
        "open_edge_count": len(open_edges),
        "non_manifold_edge_count": len(non_manifold_edges),
        "closed_manifold": len(open_edges) == 0 and len(non_manifold_edges) == 0,
    }

    topo_hash = _sha256_json({"macro": macro, "surf": dict(sorted(surf_counts.items())), "curve": dict(sorted(curve_counts.items())), "faces": topo_face_sigs})
    geom_hash = _sha256_json({"topo": topo_hash, "radii": radii_sorted, "edge_lengths": edge_lengths_sorted, "geom_faces": geom_face_sigs})

    return {
        "file": os.path.basename(path),
        "hashes": {
            "topo_1hop_sha256": topo_hash,
            "geom_1hop_sha256": geom_hash,
        },
        "macro": macro,
        "surface_counts": dict(sorted(surf_counts.items())),
        "curve_counts": dict(sorted(curve_counts.items())),
        "analytic_radii_mm": radii_sorted,
        "bbox_sorted_spans_mm": bbox_spans_mm,
        "edge_length_total_mm": _quant(sum(edge_lengths_mm), geom_decimals),
        "edge_lengths_mm": edge_lengths_sorted,
        "open_edge_node_ids": sorted(open_edges),
        "non_manifold_edge_node_ids": sorted(non_manifold_edges),
        "topo_face_signatures": dict(collections.Counter(topo_face_sigs)),
        "geom_face_signatures": dict(collections.Counter(geom_face_sigs)),
        "geom_sig_node_ids": {k: sorted(v) for k, v in sig_to_node_ids.items()},
    }


def _counter_diff(ca: Dict[str, int], cb: Dict[str, int]) -> Tuple[Dict[str, int], Dict[str, int]]:
    only_a: Dict[str, int] = {}
    only_b: Dict[str, int] = {}
    for k in sorted(set(ca) | set(cb)):
        da = ca.get(k, 0) - cb.get(k, 0)
        if da > 0:
            only_a[k] = da
        elif da < 0:
            only_b[k] = -da
    return only_a, only_b


def compare_fingerprints(
    fp_a: Dict[str, Any],
    fp_b: Dict[str, Any],
    label_a: str = "Model A",
    label_b: str = "Model B",
) -> Dict[str, Any]:
    """Compare two B-Rep fingerprints and classify geometric/topological equivalence."""
    ma, mb = fp_a["macro"], fp_b["macro"]
    topo_eq = fp_a["hashes"]["topo_1hop_sha256"] == fp_b["hashes"]["topo_1hop_sha256"]
    geom_eq = fp_a["hashes"]["geom_1hop_sha256"] == fp_b["hashes"]["geom_1hop_sha256"]

    if not mb["closed_manifold"] and ma["closed_manifold"]:
        verdict = "INVALID_OPEN"
    elif geom_eq:
        verdict = "EXACT_ISO"
    elif topo_eq:
        verdict = "TOPO_EQ_GEOM_DIFF"
    else:
        verdict = "TOPO_DIFF"

    macro_delta = {}
    for k in ("faces", "edges", "vertices", "loops", "euler_chi", "open_edge_count", "non_manifold_edge_count"):
        va, vb = ma.get(k), mb.get(k)
        if va != vb:
            macro_delta[k] = {"a": va, "b": vb, "delta": (vb - va) if (va is not None and vb is not None) else None}

    surf_delta = {}
    for k in sorted(set(fp_a["surface_counts"]) | set(fp_b["surface_counts"])):
        va, vb = fp_a["surface_counts"].get(k, 0), fp_b["surface_counts"].get(k, 0)
        if va != vb:
            surf_delta[k] = {"a": va, "b": vb, "delta": vb - va}

    curve_delta = {}
    for k in sorted(set(fp_a["curve_counts"]) | set(fp_b["curve_counts"])):
        va, vb = fp_a["curve_counts"].get(k, 0), fp_b["curve_counts"].get(k, 0)
        if va != vb:
            curve_delta[k] = {"a": va, "b": vb, "delta": vb - va}

    topo_only_a, topo_only_b = _counter_diff(fp_a["topo_face_signatures"], fp_b["topo_face_signatures"])
    geom_only_a, geom_only_b = _counter_diff(fp_a["geom_face_signatures"], fp_b["geom_face_signatures"])

    # Attach sample nodeIDs for pinpoint localization
    only_a_detail = [
        {"sig": s, "count": c, "node_ids_a": fp_a["geom_sig_node_ids"].get(s, [])}
        for s, c in geom_only_a.items()
    ]
    only_b_detail = [
        {"sig": s, "count": c, "node_ids_b": fp_b["geom_sig_node_ids"].get(s, [])}
        for s, c in geom_only_b.items()
    ]

    return {
        "label_a": label_a,
        "label_b": label_b,
        "verdict": verdict,
        "topo_hash_equal": topo_eq,
        "geom_hash_equal": geom_eq,
        "hashes": {
            "a": fp_a["hashes"],
            "b": fp_b["hashes"],
        },
        "macro_a": ma,
        "macro_b": mb,
        "macro_delta": macro_delta,
        "surface_delta": surf_delta,
        "curve_delta": curve_delta,
        "analytic_radii_mm": {
            "a": fp_a["analytic_radii_mm"],
            "b": fp_b["analytic_radii_mm"],
        },
        "bbox_sorted_spans_mm": {
            "a": fp_a["bbox_sorted_spans_mm"],
            "b": fp_b["bbox_sorted_spans_mm"],
        },
        "edge_length_total_mm": {
            "a": fp_a["edge_length_total_mm"],
            "b": fp_b["edge_length_total_mm"],
            "delta": _quant(fp_b["edge_length_total_mm"] - fp_a["edge_length_total_mm"], 3),
        },
        "topo_face_sig_only_a": topo_only_a,
        "topo_face_sig_only_b": topo_only_b,
        "geom_face_sig_only_a": only_a_detail,
        "geom_face_sig_only_b": only_b_detail,
    }


def render_compare_md(res: Dict[str, Any]) -> str:
    la, lb = res["label_a"], res["label_b"]
    ma, mb = res["macro_a"], res["macro_b"]
    lines = [
        f"# B-Rep Fingerprint Oracle: {la} vs {lb}",
        "",
        f"- **Verdict**: `{res['verdict']}` "
        f"(topo_1hop={'MATCH' if res['topo_hash_equal'] else 'DIFF'}, "
        f"geom_1hop={'MATCH' if res['geom_hash_equal'] else 'DIFF'})",
        f"- **{la}** hashes: `topo={res['hashes']['a']['topo_1hop_sha256']}` / `geom={res['hashes']['a']['geom_1hop_sha256']}`",
        f"- **{lb}** hashes: `topo={res['hashes']['b']['topo_1hop_sha256']}` / `geom={res['hashes']['b']['geom_1hop_sha256']}`",
        "",
        "## 1. Macro Topology & Geometry Summary",
        "",
        f"| Metric | {la} | {lb} | Delta (B − A) |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for k in ("faces", "edges", "vertices", "loops", "euler_chi", "open_edge_count", "non_manifold_edge_count"):
        va, vb = ma.get(k), mb.get(k)
        d = (vb - va) if (va is not None and vb is not None) else "—"
        lines.append(f"| `{k}` | `{va}` | `{vb}` | `{d:+d}` |" if isinstance(d, int) else f"| `{k}` | `{va}` | `{vb}` | {d} |")
    et = res["edge_length_total_mm"]
    lines.append(f"| `edge_length_total_mm` | `{et['a']}` | `{et['b']}` | `{et['delta']:+g}` |")
    lines.append(
        f"| `bbox_sorted_spans_mm` | `{res['bbox_sorted_spans_mm']['a']}` | `{res['bbox_sorted_spans_mm']['b']}` | — |"
    )

    if res["surface_delta"] or res["curve_delta"]:
        lines.extend(["", "## 2. Surface & Curve Type Deltas", ""])
        for k, v in res["surface_delta"].items():
            lines.append(f"- Surface `{k}`: {v['a']} → {v['b']} ({v['delta']:+d})")
        for k, v in res["curve_delta"].items():
            lines.append(f"- Curve `{k}`: {v['a']} → {v['b']} ({v['delta']:+d})")

    lines.extend(["", "## 3. Analytic Radii (mm)", ""])
    lines.append(f"- **{la}**: `{res['analytic_radii_mm']['a']}`")
    lines.append(f"- **{lb}**: `{res['analytic_radii_mm']['b']}`")

    if res["geom_face_sig_only_a"] or res["geom_face_sig_only_b"]:
        lines.extend(["", "## 4. Unmatched 1-Hop Face Signatures (Pinpoint Localization)", ""])
        if res["geom_face_sig_only_a"]:
            lines.append(f"### Only in {la} ({sum(x['count'] for x in res['geom_face_sig_only_a'])} faces)")
            for item in res["geom_face_sig_only_a"][:15]:
                lines.append(f"- x{item['count']} `face#{item['node_ids_a']}`: `{item['sig']}`")
        if res["geom_face_sig_only_b"]:
            lines.append(f"### Only in {lb} ({sum(x['count'] for x in res['geom_face_sig_only_b'])} faces)")
            for item in res["geom_face_sig_only_b"][:15]:
                lines.append(f"- x{item['count']} `face#{item['node_ids_b']}`: `{item['sig']}`")

    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Transform-invariant B-Rep fingerprint & comparator for Parasolid .x_b/.x_t models."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_fp = sub.add_parser("fingerprint", help="Compute fingerprint JSON for one .x_b/.x_t model.")
    p_fp.add_argument("model")
    p_fp.add_argument("--decimals", type=int, default=2)
    p_fp.add_argument("--schema-dir", default=None, help="Optional Parasolid schema directory (for V38+).")
    p_fp.add_argument("--json", default=None)

    p_cmp = sub.add_parser("compare", help="Compare two .x_b/.x_t models.")
    p_cmp.add_argument("model_a")
    p_cmp.add_argument("model_b")
    p_cmp.add_argument("--label-a", default=None)
    p_cmp.add_argument("--label-b", default=None)
    p_cmp.add_argument("--decimals", type=int, default=2)
    p_cmp.add_argument("--schema-dir", default=None, help="Optional Parasolid schema directory (for V38+).")
    p_cmp.add_argument("--out", default=None, help="Write Markdown comparison report.")
    p_cmp.add_argument("--json", default=None, help="Write JSON comparison report.")

    args = ap.parse_args()
    if args.cmd == "fingerprint":
        fp = compute_fingerprint(args.model, geom_decimals=args.decimals, schema_dir=args.schema_dir)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump(fp, fh, ensure_ascii=False, indent=2)
        print(json.dumps({
            "file": fp["file"],
            "hashes": fp["hashes"],
            "macro": fp["macro"],
            "surface_counts": fp["surface_counts"],
            "analytic_radii_mm": fp["analytic_radii_mm"],
            "bbox_sorted_spans_mm": fp["bbox_sorted_spans_mm"],
        }, ensure_ascii=False, indent=2))
    elif args.cmd == "compare":
        fp_a = compute_fingerprint(args.model_a, geom_decimals=args.decimals, schema_dir=args.schema_dir)
        fp_b = compute_fingerprint(args.model_b, geom_decimals=args.decimals, schema_dir=args.schema_dir)
        la = args.label_a or os.path.basename(args.model_a)
        lb = args.label_b or os.path.basename(args.model_b)
        res = compare_fingerprints(fp_a, fp_b, label_a=la, label_b=lb)
        md = render_compare_md(res)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(md)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump(res, fh, ensure_ascii=False, indent=2)
        print(md)


if __name__ == "__main__":
    main()
