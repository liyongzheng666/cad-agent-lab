#!/usr/bin/env python3
"""Describe PK_BODY_fix_blends input/output as models with isometric wireframe SVGs.

Usage:
  python3 pk_fix_blends_io.py --focus FOCUS.json --call-index N(0-based among fix_blends, -1 for last) \
      --before BEFORE.x_b --after AFTER.x_b --out-dir DIR [--name TAG]

Inputs:  focus.json from pk_trace_parser.py; BEFORE = part snapshot before the feature;
         AFTER = SW/NX state after the feature (nodeIDs align with PK_DEBUG XML).
Outputs: DIR/<TAG>.md (report), DIR/<TAG>_before.svg, DIR/<TAG>_after.svg (isometric wireframes).
Requires: parasolid-kit (pip install parasolid-kit).
"""
import argparse
import json
import math
import os

MM = 1000.0


def load(path):
    try:
        from parasolid_kit import read_brep
    except ImportError as exc:
        raise RuntimeError(
            "parasolid-kit is required to parse .x_b/.x_t files. Install via: pip install parasolid-kit"
        ) from exc

    b = read_brep(path).brep
    faces, edges = {}, {}
    he = {h.id: h for h in b.half_edges}
    lf = {l.id: l.face for l in b.loops}
    for f in b.faces:
        s = b.surfaces[f.surface]
        d = s.definition
        info = {"node_id": f.source.node_id, "kind": s.kind.name}
        if s.kind.name == "CYLINDER":
            info["r_mm"] = round(d.radius * MM, 4)
            info["axis"] = (round(d.axis.x, 3), round(d.axis.y, 3), round(d.axis.z, 3))
        if s.kind.name == "PLANE":
            info["normal"] = (round(d.normal.x, 3), round(d.normal.y, 3), round(d.normal.z, 3))
            info["point_mm"] = (round(d.point.x * MM, 3), round(d.point.y * MM, 3), round(d.point.z * MM, 3))
        faces[f.source.node_id] = {**info, "fid": f.id, "edges": []}
    fid2nid = {v["fid"]: k for k, v in faces.items()}
    for e in b.edges:
        c = b.curves[e.curve] if e.curve is not None else None
        sp = b.points[b.vertices[e.start_vertex].point].position
        ep = b.points[b.vertices[e.end_vertex].point].position
        adj = sorted({fid2nid[lf[he[h].loop]] for h in e.half_edges})
        rec = {
            "fid": e.id,
            "start": (sp.x, sp.y, sp.z),
            "end": (ep.x, ep.y, ep.z),
            "faces": adj,
            "kind": c.kind.name if c else "?",
        }
        if c is not None and c.kind.name == "CIRCLE":
            d = c.definition
            rec["circle"] = {
                "c": (d.center.x, d.center.y, d.center.z),
                "n": (d.normal.x, d.normal.y, d.normal.z),
                "x": (d.x_axis.x, d.x_axis.y, d.x_axis.z),
                "r": d.radius,
            }
        edges[e.source.node_id] = rec
        for n in adj:
            faces[n]["edges"].append(e.source.node_id)
    return faces, edges


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def polyline(e, n=14):
    if e["kind"] != "CIRCLE" or "circle" not in e:
        return [e["start"], e["end"]]
    ci = e["circle"]
    yax = cross(ci["n"], ci["x"])

    def ang(p):
        v = sub(p, ci["c"])
        return math.atan2(dot(v, yax), dot(v, ci["x"]))

    a0, a1 = ang(e["start"]), ang(e["end"])
    da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    pts = []
    for i in range(n + 1):
        a = a0 + da * i / n
        pts.append(tuple(ci["c"][k] + ci["r"] * (math.cos(a) * ci["x"][k] + math.sin(a) * yax[k]) for k in range(3)))
    return pts


def proj(p):
    x, y, z = (p[0] * MM, p[1] * MM, p[2] * MM)
    c30, s30 = math.cos(math.radians(30)), math.sin(math.radians(30))
    return ((x - y) * c30, -(z - (x + y) * s30 * 0.5))


def svg(edges, highlight=(), new=(), title=""):
    allpts = [proj(p) for e in edges.values() for p in polyline(e)]
    minx = min(p[0] for p in allpts) - 8
    maxx = max(p[0] for p in allpts) + 8
    miny = min(p[1] for p in allpts) - 20
    maxy = max(p[1] for p in allpts) + 8
    sc = 9.0
    w, h = (maxx - minx) * sc, (maxy - miny) * sc
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" height="{h:.0f}" font-family="sans-serif">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="10" y="18" font-size="14" fill="#111">{title}</text>',
    ]
    order = sorted(edges.items(), key=lambda kv: (kv[0] in highlight or kv[0] in new))
    for nid, e in order:
        pts = [proj(p) for p in polyline(e)]
        d = "M " + " L ".join(f"{(x - minx) * sc:.1f},{(y - miny) * sc:.1f}" for x, y in pts)
        col, wd = "#8a8f98", 1.6
        if nid in highlight:
            col, wd = "#1d4ed8", 3.2
        if nid in new:
            col, wd = "#dc2626", 3.2
        out.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{wd}" stroke-linecap="round"/>')
    out.append("</svg>")
    return "\n".join(out)


def flat(n, p=""):
    o = {}
    k = (p + "." if p else "") + (n.get("name") or "?")
    if "entity" in n:
        o[k] = f"{n['entity']['class']}#{n['entity']['nodeID']}"
    if "value" in n:
        o[k] = n["value"]
    for c in n.get("children", []):
        o.update(flat(c, k))
    return o


def main():
    ap = argparse.ArgumentParser(description="Analyze PK_BODY_fix_blends input/output models and render SVG wireframes.")
    ap.add_argument("--focus", required=True)
    ap.add_argument("--call-index", type=int, default=0)
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--name", default="fix_blends_io")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    with open(a.focus, encoding="utf-8") as fh:
        calls = json.load(fh)
    fixes = [c for c in calls if c["name"] == "PK_BODY_fix_blends"]
    sets = [c for c in calls if c["name"] == "PK_EDGE_set_blend_constant"]
    fx = fixes[a.call_index]
    prev_sets = [s for s in sets if s["idx"] < fx["idx"]]
    st = prev_sets[-1] if prev_sets else None
    I, O = {}, {}
    for x in fx["in"]:
        I.update(flat(x))
    for x in fx["out"]:
        O.update(flat(x))
    SI, SO = {}, {}
    if st:
        for x in st["in"]:
            SI.update(flat(x))
        for x in st["out"]:
            SO.update(flat(x))

    fb, eb = load(a.before)
    fa, ea = load(a.after)
    new_f = sorted(set(fa) - set(fb))
    gone_f = sorted(set(fb) - set(fa))
    new_e = sorted(set(ea) - set(eb))
    gone_e = sorted(set(eb) - set(ea))
    chg_f = [n for n in sorted(set(fa) & set(fb)) if len(fa[n]["edges"]) != len(fb[n]["edges"])]

    tgt = SI.get("edges_array.edges_array[0]", "")
    tgt_id = int(tgt.split("#")[1]) if "#" in tgt else None
    sup = [int(v.split("#")[1]) for k, v in O.items() if k.startswith("unknown") and "#" in v]
    blend_id = int(O["blends.blends[0]"].split("#")[1]) if "blends.blends[0]" in O else None

    def fdesc(n, F):
        f = F[n]
        if f["kind"] == "CYLINDER":
            return f"face#{n} CYLINDER r={f['r_mm']} mm axis={f['axis']}"
        if f["kind"] == "PLANE":
            return f"face#{n} PLANE normal={f['normal']} through {f['point_mm']} mm"
        return f"face#{n} {f['kind']}"

    def edesc(n, E):
        e = E[n]
        s = tuple(round(v * MM, 3) for v in e["start"])
        t = tuple(round(v * MM, 3) for v in e["end"])
        return f"edge#{n} {e['kind']} {s} -> {t} mm, faces {e['faces']}"

    md = []
    md.append(f"# PK_BODY_fix_blends 输入输出模型（funcIndex {fx['idx']}）")
    md.append("")
    md.append("## 1. 输入")
    md.append(f"- 输入部件：`{os.path.basename(a.before)}`，**{len(fb)} 个面 / {len(eb)} 条边**，1 个 body。")
    for n in sorted(fb):
        md.append(f"  - {fdesc(n, fb)}（{len(fb[n]['edges'])} 条边）")
    md.append("")
    if st:
        md.append(
            f"- 前置调用 `PK_EDGE_set_blend_constant` @{st['idx']}：在 **{tgt}** 上设置常半径圆角，半径 **{SI.get('radius')} m = {float(SI.get('radius', 0))*MM:g} mm**，"
            f"截面 `xs_shape={SI.get('local_opts.xs_shape')}`，`propagate={SI.get('local_opts.properties.propagate')}`，`vary={SI.get('local_opts.properties.vary')}`。"
        )
        if tgt_id in eb:
            md.append(f"  - 目标边：{edesc(tgt_id, eb)}")
            for n in eb[tgt_id]["faces"]:
                md.append(f"    - 邻面 {fdesc(n, fb)}")
    md.append("- `fix_blends` 的主要选项：")
    for k in (
        "body",
        "options.checks.check_su_X",
        "options.checks.check_fa",
        "options.checks.check_fa_fa",
        "options.transfer",
        "options.propagate.propagate",
        "options.propagate.tolerance",
        "options.tolerance",
        "options.update",
        "options.repair_su_X",
        "options.repair_fa_X",
        "options.tracking_type",
        "options.laminar_trim",
        "options.vx_blend_data.vertex_blend",
        "options.y_blend_data.y_blend",
        "options.preserve_notch",
        "options.inside_tight",
        "options.report",
    ):
        if k in I:
            md.append(f"  - `{k}` = {I[k]}")
    md.append("")
    md.append("## 2. 输出（调用返回值）")
    for k, v in O.items():
        md.append(f"- `{k}` = {v}")
    md.append(
        f"- 解读：`blends[0]` = 新生成的圆角面 **face#{blend_id}**；`unknown[0][0..1]` = 圆角两侧的支撑面 **{sup}**；"
        f"`fault` = {O.get('fault')}（16061 为失败类故障码；18391 在成功调用中出现）。"
    )
    md.append("")
    md.append("## 3. 输出模型（特征执行后导出）")
    md.append(f"- 输出部件：`{os.path.basename(a.after)}`，**{len(fa)} 个面 / {len(ea)} 条边**。")
    md.append("- 新增面：" + ("; ".join(fdesc(n, fa) for n in new_f) or "无"))
    md.append("- 消失面：" + ("; ".join(fdesc(n, fb) for n in gone_f) or "无"))
    md.append("- 边数变化的已有面：" + (", ".join(f"face#{n}（{len(fb[n]['edges'])}→{len(fa[n]['edges'])} 条边）" for n in chg_f) or "无"))
    md.append("- 新增边：")
    for n in new_e:
        md.append(f"  - {edesc(n, ea)}")
    md.append("- 消失边：")
    for n in gone_e:
        md.append(f"  - {edesc(n, eb)}")
    md.append("")
    md.append("## 4. 一致性校验")
    md.append(
        f"- 返回的 `blends[0]` = face#{blend_id}，输出模型新增面 = {new_f}："
        + ("一致" if blend_id in new_f else "不一致（该调用来自特征重建，节点编号可能与最终导出不同）")
    )
    md.append(f"- 支撑面 {sup} 均存在于输入模型：" + ("是" if all(s in fb for s in sup) else "否"))
    md.append(f"- 目标边 edge#{tgt_id} 是否在输出模型中消失：" + ("是（被圆角吞掉）" if tgt_id in gone_e else "否"))
    with open(os.path.join(a.out_dir, a.name + ".md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    with open(os.path.join(a.out_dir, a.name + "_before.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg(eb, highlight={tgt_id}, title=f"INPUT  {len(fb)} faces / {len(eb)} edges  (blue = edge#{tgt_id} to be filleted)"))
    with open(os.path.join(a.out_dir, a.name + "_after.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg(ea, new=set(new_e), title=f"OUTPUT {len(fa)} faces / {len(ea)} edges  (red = new edges, new face#{blend_id})"))
    print("\n".join(md))


if __name__ == "__main__":
    main()
