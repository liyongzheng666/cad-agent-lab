#!/usr/bin/env python3
"""True-concurrent Tri-Kernel (Local OCCT/FreeCAD + SolidWorks + Siemens NX) Oracle Verification Runner.

Sends the same input STEP model and 3D edge-point coordinates concurrently to:
  1. Remote SolidWorks worker (:7879 over Tailscale, via solidworks_mcp/config.json)
  2. Remote Siemens NX worker (:7880 headless B2 over Tailscale, via nx_mcp/config.json)
  3. Optional local FreeCAD / OCCT CLI (--fc-cmd or $FC_CMD_SH or FreeCADCmd on PATH)

Then optionally runs local OCCT `isValid()` + `BOPCheck` on every exported `after_*.step` to complete
the standardized 5-state diagnostic protocol (OK | WARN_OK | REFUSED | SILENT_NOOP | INVALID_RESULT).
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from typing import Any

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SW_CFG = os.path.join(REPO_ROOT, "solidworks_mcp", "config.json")
DEFAULT_NX_CFG = os.path.join(REPO_ROOT, "nx_mcp", "config.json")


def _resolve_fc_cmd(cli_arg: str) -> str:
    if cli_arg:
        return os.path.expanduser(cli_arg)
    env_cmd = os.environ.get("FC_CMD_SH", "").strip()
    if env_cmd:
        return os.path.expanduser(env_cmd)
    for cand in ("freecadcmd", "FreeCADCmd"):
        found = shutil.which(cand)
        if found:
            return found
    return ""


def _load_cfg(path: str, url_env: str, tok_env: str) -> dict[str, Any]:
    cfg: dict[str, Any] = {}
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
    base_url = (os.environ.get(url_env) or str(cfg.get("base_url") or "")).strip()
    token = (os.environ.get(tok_env) or str(cfg.get("token") or "")).strip()
    return {"base_url": base_url, "token": token}


def _rpc(cfg: dict[str, Any], action: str, params: dict[str, Any], timeout_s: float = 60.0) -> dict[str, Any]:
    base_url = cfg.get("base_url", "").rstrip("/")
    if not base_url or "<WIN_TAILSCALE_IP>" in base_url:
        raise RuntimeError(f"Worker base_url is not configured: {base_url or 'empty'}")
    url = base_url + "/rpc"
    body = json.dumps({"action": action, "params": params, "timeout_s": timeout_s}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if cfg.get("token"):
        headers["Authorization"] = f"Bearer {cfg['token']}"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout_s + 5.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _run_remote_engine(
    engine: str,
    cfg: dict[str, Any],
    step_path: str,
    op: str,
    edge_points: list[list[float]],
    radius_mm: float,
    d1_mm: float,
    d2_mm: float,
    chamfer_mode: str,
    out_step: str,
    bisect_range: tuple[float, float] | None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    with open(step_path, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode("ascii")
    out: dict[str, Any] = {"engine": engine, "status": "ERROR", "after_step": None}
    try:
        open_params: dict[str, Any] = {"filename": os.path.basename(step_path), "file_b64": b64}
        if engine == "nx":
            open_params["close_existing"] = True
        r_open = _rpc(cfg, "open_file", open_params)
        if not r_open.get("ok"):
            out["error"] = r_open.get("error")
            return out

        if bisect_range is not None and op == "fillet":
            b_action = "bisect_edge_blend_radius" if engine == "nx" else "bisect_fillet_radius"
            r_bis = _rpc(
                cfg,
                b_action,
                {
                    "r_min_mm": bisect_range[0],
                    "r_max_mm": bisect_range[1],
                    "tol_mm": 0.1,
                    "max_iters": 10,
                    "edge_points": edge_points,
                },
                timeout_s=90.0,
            )
            out["bisect"] = r_bis.get("result") if r_bis.get("ok") else {"error": r_bis.get("error")}

        if op == "fillet":
            op_action = "create_edge_blend" if engine == "nx" else "create_fillet"
            r_op = _rpc(cfg, op_action, {"radius_mm": radius_mm, "edge_points": edge_points})
        else:
            r_op = _rpc(
                cfg,
                "create_chamfer",
                {
                    "distance1_mm": d1_mm,
                    "distance2_mm": d2_mm,
                    "mode": chamfer_mode,
                    "edge_points": edge_points,
                },
            )

        if not r_op.get("ok"):
            out["status"] = "REFUSED"
            out["error"] = r_op.get("error")
            return out

        res = r_op["result"]
        out["status"] = res.get("status", "OK")
        out["error_code"] = res.get("error_code", 0)
        out["error_message"] = res.get("error_message", "")
        out["delta"] = res.get("delta", {})
        bodies = (res.get("body_summary") or {}).get("bodies") or []
        if bodies:
            out["volume_mm3"] = bodies[0].get("volume_mm3")
            out["surface_area_mm2"] = bodies[0].get("surface_area_mm2")
            out["face_count"] = bodies[0].get("face_count")
            out["edge_count"] = bodies[0].get("edge_count")

        if out["status"] in ("OK", "WARN_OK"):
            r_exp = _rpc(cfg, "export_file", {"format": "step", "return_bytes": True})
            if r_exp.get("ok") and r_exp["result"].get("file_b64"):
                os.makedirs(os.path.dirname(out_step), exist_ok=True)
                with open(out_step, "wb") as fh:
                    fh.write(base64.b64decode(r_exp["result"]["file_b64"]))
                out["after_step"] = out_step
        return out
    except Exception as exc:
        out["error"] = str(exc)
        return out
    finally:
        try:
            _rpc(cfg, "close_document", {"close_all": True} if engine == "nx" else {})
        except Exception:
            pass
        out["wall_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)


def _run_occt_local(
    fc_cmd: str,
    step_path: str,
    op: str,
    edge_points: list[list[float]],
    radius_mm: float,
    d1_mm: float,
    d2_mm: float,
    out_step: str,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    if not fc_cmd or not os.path.isfile(fc_cmd):
        return {
            "engine": "occt",
            "status": "SKIPPED",
            "error": "FreeCAD/OCCT CLI not configured (pass --fc-cmd or set FC_CMD_SH).",
        }

    py_script = f"""
import json, Part, FreeCAD
shape = Part.read({json.dumps(os.path.abspath(step_path))})
vol0 = shape.Volume
area0 = shape.Area
f0, e0 = len(shape.Faces), len(shape.Edges)
pts = {json.dumps(edge_points)}
chosen = []
for pt in pts:
    v = FreeCAD.Vector(pt[0], pt[1], pt[2])
    best_e, best_d = None, 1e18
    for e in shape.Edges:
        d = e.distToShape(Part.Vertex(v))[0]
        if d < best_d:
            best_d, best_e = d, e
    if best_e is not None and best_e not in chosen:
        chosen.append(best_e)

out = {{"engine": "occt", "status": "REFUSED", "error_code": 0, "error_message": ""}}
try:
    if {json.dumps(op)} == "fillet":
        res = shape.makeFillet({radius_mm}, chosen)
    else:
        res = shape.makeChamfer({d1_mm}, {d2_mm}, chosen)
    valid = bool(res.isValid())
    vol1, area1 = res.Volume, res.Area
    f1, e1 = len(res.Faces), len(res.Edges)
    delta = {{
        "dVol": round(vol1 - vol0, 6),
        "dArea": round(area1 - area0, 6),
        "dFaces": f1 - f0,
        "dEdges": e1 - e0,
    }}
    changed = abs(delta["dVol"]) > 1e-6 or delta["dFaces"] != 0
    out.update({{
        "status": ("OK" if valid else "INVALID_RESULT") if changed else "SILENT_NOOP",
        "bop_valid": valid,
        "volume_mm3": round(vol1, 6),
        "surface_area_mm2": round(area1, 6),
        "face_count": f1,
        "edge_count": e1,
        "delta": delta,
    }})
    if changed:
        res.exportStep({json.dumps(out_step)})
        out["after_step"] = {json.dumps(out_step)}
except Exception as exc:
    out["status"] = "REFUSED"
    out["error_message"] = str(exc)
print("TRI_OCCT_JSON:" + json.dumps(out))
"""
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(py_script)
        script_file = tf.name
    try:
        proc = subprocess.run([fc_cmd, script_file], capture_output=True, text=True, env=env, timeout=60)
        for line in proc.stdout.splitlines():
            if line.startswith("TRI_OCCT_JSON:"):
                data = json.loads(line[len("TRI_OCCT_JSON:"):])
                data["wall_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
                return data
        return {
            "engine": "occt",
            "status": "ERROR",
            "error": (proc.stderr or proc.stdout)[-400:],
            "wall_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }
    finally:
        try:
            os.remove(script_file)
        except OSError:
            pass


def _bopcheck_step_files(fc_cmd: str, step_map: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Run local OCCT isValid() + BOPCheck on exported after.step files (5th state judge)."""
    if not step_map or not fc_cmd or not os.path.isfile(fc_cmd):
        return {}
    py_script = f"""
import json, Part
items = {json.dumps(step_map)}
out = {{}}
for eng, path in items.items():
    try:
        s = Part.read(path)
        valid = bool(s.isValid())
        bop_ok = valid
        bop_msg = ""
        try:
            res = s.check(True)
            if res:
                bop_ok = False
                bop_msg = str(res)[:200]
        except Exception:
            pass
        out[eng] = {{
            "occt_valid": valid,
            "bop_ok": bop_ok,
            "bop_msg": bop_msg,
            "occt_vol_mm3": round(s.Volume, 6),
            "occt_area_mm2": round(s.Area, 6),
            "occt_faces": len(s.Faces),
            "occt_edges": len(s.Edges),
        }}
    except Exception as exc:
        out[eng] = {{"occt_valid": False, "bop_ok": False, "bop_msg": str(exc)}}
print("BOP_JUDGE_JSON:" + json.dumps(out))
"""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(py_script)
        script_file = tf.name
    try:
        proc = subprocess.run([fc_cmd, script_file], capture_output=True, text=True, timeout=60)
        for line in proc.stdout.splitlines():
            if line.startswith("BOP_JUDGE_JSON:"):
                return json.loads(line[len("BOP_JUDGE_JSON:"):])
        return {}
    finally:
        try:
            os.remove(script_file)
        except OSError:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Concurrent Tri-Kernel (OCCT + SolidWorks + Siemens NX) Oracle Benchmark")
    parser.add_argument("--step", required=True, help="Input before.step path on Mac")
    parser.add_argument("--op", choices=["fillet", "chamfer"], default="fillet")
    parser.add_argument("--radius", type=float, default=5.0, help="Fillet radius in mm")
    parser.add_argument("--d1", type=float, default=5.0, help="Chamfer distance1 in mm")
    parser.add_argument("--d2", type=float, default=None, help="Chamfer distance2 in mm")
    parser.add_argument("--chamfer-mode", choices=["symmetric", "two_offsets", "offset_and_angle"], default="symmetric")
    parser.add_argument("--edge-point", action="append", required=True, help="Target edge 3D point x,y,z in mm (repeatable)")
    parser.add_argument("--bisect", default="", help="Optional fillet bisection range r_min,r_max (mm)")
    parser.add_argument("--engines", default="occt,solidworks,nx", help="Comma-separated engines to run (occt,solidworks,nx)")
    parser.add_argument("--sw-config", default=DEFAULT_SW_CFG, help="Path to solidworks_mcp/config.json")
    parser.add_argument("--nx-config", default=DEFAULT_NX_CFG, help="Path to nx_mcp/config.json")
    parser.add_argument("--fc-cmd", default="", help="Optional FreeCAD/OCCT CLI path (overrides $FC_CMD_SH)")
    parser.add_argument("--out-dir", default="", help="Optional output directory for exported after_*.step & report.json")
    args = parser.parse_args()

    selected = [e.strip().lower() for e in args.engines.split(",") if e.strip()]
    alias_map = {"sw": "solidworks", "solidworks": "solidworks", "nx": "nx", "occt": "occt", "freecad": "occt"}
    engines: list[str] = []
    for item in selected:
        norm = alias_map.get(item)
        if not norm:
            raise ValueError(f"Unsupported engine '{item}'. Choose from: occt, solidworks, nx.")
        if norm not in engines:
            engines.append(norm)

    edge_points = [[float(x) for x in raw.split(",")] for raw in args.edge_point]
    d2_mm = args.d2 if args.d2 is not None else args.d1
    bisect_range = tuple(float(x) for x in args.bisect.split(",")) if args.bisect else None

    out_dir = args.out_dir or tempfile.mkdtemp(prefix="tri_kernel_")
    os.makedirs(out_dir, exist_ok=True)
    fc_cmd = _resolve_fc_cmd(args.fc_cmd)

    t_all = time.perf_counter()
    futures: dict[str, concurrent.futures.Future[dict[str, Any]]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(engines))) as pool:
        if "solidworks" in engines:
            sw_cfg = _load_cfg(args.sw_config, "SW_MCP_URL", "SW_MCP_TOKEN")
            futures["solidworks"] = pool.submit(
                _run_remote_engine,
                "solidworks", sw_cfg, args.step, args.op, edge_points,
                args.radius, args.d1, d2_mm, args.chamfer_mode,
                os.path.join(out_dir, "after_sw.step"), bisect_range,
            )
        if "nx" in engines:
            nx_cfg = _load_cfg(args.nx_config, "NX_MCP_URL", "NX_MCP_TOKEN")
            futures["nx"] = pool.submit(
                _run_remote_engine,
                "nx", nx_cfg, args.step, args.op, edge_points,
                args.radius, args.d1, d2_mm, args.chamfer_mode,
                os.path.join(out_dir, "after_nx.step"), bisect_range,
            )
        if "occt" in engines:
            futures["occt"] = pool.submit(
                _run_occt_local,
                fc_cmd, args.step, args.op, edge_points, args.radius, args.d1, d2_mm,
                os.path.join(out_dir, "after_occt.step"),
            )
        results = {eng: futures[eng].result() for eng in engines}

    step_map = {k: v["after_step"] for k, v in results.items() if v.get("after_step") and os.path.isfile(v["after_step"])}
    judge = _bopcheck_step_files(fc_cmd, step_map)
    for eng, j in judge.items():
        results[eng]["occt_judge"] = j
        if results[eng].get("status") in ("OK", "WARN_OK") and not j.get("bop_ok", True):
            results[eng]["status"] = "INVALID_RESULT"

    total_ms = round((time.perf_counter() - t_all) * 1000.0, 1)
    report = {
        "input_step": os.path.abspath(args.step),
        "op": args.op,
        "radius_mm": args.radius if args.op == "fillet" else None,
        "chamfer": {"mode": args.chamfer_mode, "d1_mm": args.d1, "d2_mm": d2_mm} if args.op == "chamfer" else None,
        "edge_points": edge_points,
        "total_wall_ms": total_ms,
        "out_dir": out_dir,
        "engines": results,
    }
    report_path = os.path.join(out_dir, "tri_kernel_report.json")
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    print(f"\n=== Tri-Kernel Concurrent Verification ({args.op}, total_wall={total_ms}ms) ===")
    print(f"{'Engine':<12} {'Status':<15} {'Vol(mm^3)':>12} {'dVol':>11} {'F/E':>9} {'BOP':>6} {'Wall(ms)':>10}")
    print("-" * 82)
    for eng in engines:
        r = results[eng]
        vol = f"{r['volume_mm3']:.2f}" if r.get("volume_mm3") is not None else "-"
        dvol = f"{r.get('delta', {}).get('dVol', 0.0):.2f}" if r.get("delta") else "-"
        fe = f"{r.get('face_count', '-')}/{r.get('edge_count', '-')}"
        bop = "PASS" if (r.get("occt_judge") or {}).get("bop_ok") else ("FAIL" if r.get("occt_judge") else "-")
        print(f"{eng:<12} {str(r.get('status')):<15} {vol:>12} {dvol:>11} {fe:>9} {bop:>6} {str(r.get('wall_ms', '-')):>10}")
        if r.get("bisect"):
            b = r["bisect"]
            print(f"   -> bisect R_max: ok={b.get('r_max_ok_mm')} fail={b.get('r_min_fail_mm')} probes={b.get('probe_count')}")
    print(f"\nReport saved: {report_path}")


if __name__ == "__main__":
    main()
