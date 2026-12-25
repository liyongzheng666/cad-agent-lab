#!/usr/bin/env python3
"""Dump a Parasolid X_B/X_T B-Rep as readable faces/edges with XT node_ids (the ids PK_DEBUG reports as nodeID).

Usage: python3 pk_model_dump.py MODEL.x_b [--json out.json] [--focus face:88,edge:145]
Units: transmit units = metres (SolidWorks); lengths are printed in mm.
Requires: parasolid-kit (pip install parasolid-kit).
"""
import argparse
import json

MM = 1000.0


def _read_brep(path):
    try:
        from parasolid_kit import read_brep
    except ImportError as exc:
        raise RuntimeError(
            "parasolid-kit is required to parse .x_b/.x_t files. Install via: pip install parasolid-kit"
        ) from exc
    return read_brep(path)


def v3(v):
    return (round(v.x * MM, 4), round(v.y * MM, 4), round(v.z * MM, 4))


def surf_desc(s):
    d = s.definition
    k = s.kind.name
    n = type(d).__name__
    if k == "PLANE":
        return {"kind": k, "point_mm": v3(d.point), "normal": tuple(round(x, 4) for x in (d.normal.x, d.normal.y, d.normal.z))}
    if k == "CYLINDER":
        return {"kind": k, "radius_mm": round(d.radius * MM, 4), "axis": (d.axis.x, d.axis.y, d.axis.z), "point_mm": v3(d.point)}
    return {"kind": k, "def": n}


def curve_desc(c):
    if c is None:
        return None
    d = c.definition
    k = c.kind.name
    if k == "LINE":
        return {"kind": k}
    if k == "CIRCLE":
        return {"kind": k, "radius_mm": round(d.radius * MM, 4), "center_mm": v3(d.center)}
    return {"kind": k}


def dump(path):
    b = _read_brep(path).brep
    faces = {}
    for f in b.faces:
        s = b.surfaces[f.surface]
        faces[f.id] = {
            "id": f.id,
            "node_id": f.source.node_id,
            "sense": f.sense.name,
            "surface": surf_desc(s),
            "loops": list(f.loops),
            "edges": [],
            "sw_attrs": [],
        }
    he_by_id = {h.id: h for h in b.half_edges}
    loop_face = {l.id: l.face for l in b.loops}
    edges = {}
    for e in b.edges:
        c = b.curves[e.curve] if e.curve is not None else None
        sv = b.vertices[e.start_vertex] if e.start_vertex is not None else None
        ev = b.vertices[e.end_vertex] if e.end_vertex is not None else None
        sp = b.points[sv.point].position if sv is not None else None
        ep = b.points[ev.point].position if ev is not None else None
        adj = sorted({loop_face[he_by_id[h].loop] for h in e.half_edges})
        edges[e.id] = {
            "id": e.id,
            "node_id": e.source.node_id,
            "curve": curve_desc(c),
            "start_mm": v3(sp) if sp else None,
            "end_mm": v3(ep) if ep else None,
            "faces": adj,
        }
        for fid in adj:
            faces[fid]["edges"].append(e.id)
    for a in b.attributes:
        if a.owner.kind.name == "FACE" and a.owner.id in faces:
            faces[a.owner.id]["sw_attrs"].append(a.identifier)
    return {
        "path": path,
        "counts": {"faces": len(faces), "edges": len(edges)},
        "faces": faces,
        "edges": edges,
        "node_id_to_face": {f["node_id"]: f["id"] for f in faces.values()},
        "node_id_to_edge": {e["node_id"]: e["id"] for e in edges.values()},
    }


def main():
    ap = argparse.ArgumentParser(description="Dump Parasolid X_B/X_T faces & edges with XT node_ids.")
    ap.add_argument("model")
    ap.add_argument("--json")
    ap.add_argument("--focus", default="")
    a = ap.parse_args()
    m = dump(a.model)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(m, fh, indent=1, default=str)
    print(f"{a.model}: faces={m['counts']['faces']} edges={m['counts']['edges']}")
    for f in m["faces"].values():
        s = f["surface"]
        extra = f"r={s['radius_mm']}mm" if s["kind"] == "CYLINDER" else ""
        print(f"  face id={f['id']:>2} node_id={f['node_id']:>5} {s['kind']:<8} {extra:<10} edges={len(f['edges'])}")
    if a.focus:
        for tok in a.focus.split(","):
            kind, nid = tok.split(":")
            nid = int(nid)
            if kind == "edge":
                i = m["node_id_to_edge"].get(nid)
                print(f"FOCUS edge#{nid}:", m["edges"].get(i) if i is not None else "NOT IN THIS MODEL")
            else:
                i = m["node_id_to_face"].get(nid)
                print(f"FOCUS face#{nid}:", m["faces"].get(i) if i is not None else "NOT IN THIS MODEL")


if __name__ == "__main__":
    main()
