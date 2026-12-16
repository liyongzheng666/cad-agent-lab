#!/usr/bin/env python3
"""Windows Siemens NX 2606 In-Process Headless/GUI HTTP Worker for remote MCP control over Tailscale.

Recommended launch (Route B2 - Persistent Headless Daemon, single license checkout, zero GUI overhead):
    "%UGII_BASE_DIR%\\NXBIN\\run_journal.exe" nx_http_worker.py

Optional GUI launch (Route B1 - Inside active NX GUI via Alt+F8 Play Journal -> start_gui_bridge.py).

Architecture:
- ThreadingHTTPServer runs on a background daemon thread and NEVER touches NXOpen.
- All NXOpen / UFSession calls execute strictly on the original NX main thread via a single-consumer queue.
- Staging files are isolated under %TEMP%\\cad_mcp_stage\\nx with per-call unique filenames.
- Modeling operators return the standardized 5-state diagnostic contract:
  OK | WARN_OK | REFUSED | SILENT_NOOP (INVALID_RESULT is evaluated downstream by OCCT BOPCheck on Mac).
"""

from __future__ import annotations

import argparse
import base64
import hmac
import json
import math
import os
import queue
import socket
import sys
import tempfile
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 7880
MAX_QUEUE_DEPTH = 4
STAGE_MAX_FILES = 80
STAGE_MAX_AGE_S = 3600.0
STAGE_DIR = os.environ.get(
    "NX_STAGE_DIR",
    os.path.join(tempfile.gettempdir(), "cad_mcp_stage", "nx"),
)

# Optional lazy-loaded NX modules (allows unit testing with injected mock modules on macOS/Linux)
NXOpen: Any = None
NXOpen_UF: Any = None
NXOpen_Features: Any = None


def _load_nx_modules() -> tuple[Any, Any]:
    global NXOpen, NXOpen_UF, NXOpen_Features
    if NXOpen is None:
        import NXOpen as _nx  # type: ignore
        import NXOpen.UF as _uf  # type: ignore
        import NXOpen.Features as _feat  # type: ignore

        NXOpen = _nx
        NXOpen_UF = _uf
        NXOpen_Features = _feat
    return NXOpen, NXOpen_UF


def _safe_str(val: Any) -> str:
    try:
        return str(val) if val is not None else ""
    except Exception:
        return ""


def _nx_error_info(exc: Exception) -> tuple[int, str]:
    code = 0
    for attr in ("ErrorCode", "error_code", "code"):
        if hasattr(exc, attr):
            try:
                code = int(getattr(exc, attr))
                break
            except Exception:
                pass
    msg = ""
    for attr in ("Message", "message"):
        if hasattr(exc, attr):
            try:
                msg = str(getattr(exc, attr))
                if msg:
                    break
            except Exception:
                pass
    if not msg:
        msg = str(exc)
    return code, msg


def _round_vec(vals: Any, ndigits: int = 6) -> list[float]:
    return [round(float(v), ndigits) for v in vals]


def _dist3(a: list[float], b: list[float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _find_nx_def_file(rel_candidates: list[str]) -> str:
    base = os.environ.get("UGII_BASE_DIR", "")
    if not base:
        return ""
    for rel in rel_candidates:
        cand = os.path.join(base, rel)
        if os.path.isfile(cand):
            return cand
    return ""


def _unique_stage_path(prefix: str, ext: str) -> str:
    os.makedirs(STAGE_DIR, exist_ok=True)
    ext_clean = ext if ext.startswith(".") else f".{ext}"
    return os.path.join(STAGE_DIR, f"{prefix}_{uuid.uuid4().hex[:10]}{ext_clean}")


def _cleanup_stage_dir(protected_paths: set[str] | None = None, max_files: int = STAGE_MAX_FILES, max_age_s: float = STAGE_MAX_AGE_S) -> int:
    if not os.path.isdir(STAGE_DIR):
        return 0
    protected = {os.path.normcase(os.path.abspath(p)) for p in (protected_paths or set()) if p}
    now = time.time()
    entries: list[tuple[float, str]] = []
    for name in os.listdir(STAGE_DIR):
        full = os.path.join(STAGE_DIR, name)
        if not os.path.isfile(full):
            continue
        if os.path.normcase(os.path.abspath(full)) in protected:
            continue
        try:
            mtime = os.path.getmtime(full)
        except OSError:
            continue
        entries.append((mtime, full))
    entries.sort(key=lambda x: x[0])  # oldest first
    removed = 0
    # Remove expired files (> max_age_s) or excess beyond max_files, but never files < 60s old
    for idx, (mtime, full) in enumerate(entries):
        age = now - mtime
        if age < 60.0:
            continue
        excess = (len(entries) - removed) > max_files
        if age > max_age_s or excess:
            try:
                os.remove(full)
                removed += 1
            except OSError:
                pass
    return removed


def _resolve_enum_attr(enum_cls: Any, candidates: list[str]) -> Any:
    if enum_cls is None:
        return None
    for name in candidates:
        if hasattr(enum_cls, name):
            return getattr(enum_cls, name)
    return None


_EDGE_TYPE_MAP = {
    0: "rubber",
    1: "linear",
    2: "circular",
    3: "elliptical",
    4: "intersection",
    5: "spline",
    6: "sp_curve",
    7: "foreign",
    8: "constant_parameter",
    9: "trimmed_curve",
    10: "convergent",
    11: "undefined",
}

_FACE_TYPE_MAP = {
    0: "rubber",
    1: "planar",
    2: "cylindrical",
    3: "conical",
    4: "spherical",
    5: "surface_of_revolution",
    6: "parametric",
    7: "blending",
    8: "offset",
    9: "swept",
    10: "convergent",
    11: "undefined",
}


class _MainThreadTask:
    def __init__(self, action: str, params: dict[str, Any]) -> None:
        self.action = action
        self.params = params
        self.done = threading.Event()
        self.response: dict[str, Any] = {"ok": False, "error": "uninitialized"}


class NxMainThreadWorker:
    """Executes all NXOpen / UFSession calls strictly on the NX main thread."""

    def __init__(
        self,
        mode: str = "headless",
        session_override: Any = None,
        uf_override: Any = None,
    ) -> None:
        self.mode = mode
        self._queue: queue.Queue[_MainThreadTask | None] = queue.Queue()
        self._stop_event = threading.Event()
        self._main_thread_id = threading.get_ident()
        self._session_override = session_override
        self._uf_override = uf_override
        self._session: Any = None
        self._uf: Any = None
        self._undo_marks: dict[str, Any] = {}
        self._part_counter = 0
        self._state_lock = threading.Lock()
        self._busy_action: str | None = None
        self._busy_since: float | None = None
        self._pending_count = 0

    def health_state(self) -> dict[str, Any]:
        with self._state_lock:
            busy_s = round(time.time() - self._busy_since, 2) if self._busy_since else 0.0
            return {
                "busy": self._busy_action is not None,
                "busy_action": self._busy_action,
                "busy_seconds": busy_s,
                "pending_count": self._pending_count,
            }

    def enqueue_and_wait(self, action: str, params: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        if self._stop_event.is_set():
            return {"ok": False, "error": "NX worker is shutting down."}
        with self._state_lock:
            if self._pending_count >= MAX_QUEUE_DEPTH:
                busy_s = round(time.time() - self._busy_since, 2) if self._busy_since else 0.0
                return {
                    "ok": False,
                    "http_status": 503,
                    "error": (
                        f"NX worker queue saturated (pending={self._pending_count}, "
                        f"busy_action={self._busy_action}, busy_s={busy_s}s)."
                    ),
                    "busy_action": self._busy_action,
                    "busy_seconds": busy_s,
                }
            self._pending_count += 1
        task = _MainThreadTask(action, params)
        self._queue.put(task)
        if not task.done.wait(timeout=timeout_s):
            return {
                "ok": False,
                "error": f"NX operation '{action}' timed out after {timeout_s}s.",
            }
        return task.response

    def request_stop(self) -> None:
        self._stop_event.set()
        self._queue.put(None)

    def serve_main_thread_forever(self) -> None:
        """Blocking loop intended to run on the NX main thread."""
        self._main_thread_id = threading.get_ident()
        # Eagerly attach session on main thread at startup so license/runtime issues surface immediately.
        self._ensure_nx()
        while not self._stop_event.is_set():
            try:
                task = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if task is None:
                break
            self._run_task_inline(task)

    def pump_pending_once(self) -> int:
        """Non-blocking pump for optional GUI timer integration."""
        processed = 0
        while True:
            try:
                task = self._queue.get_nowait()
            except queue.Empty:
                break
            if task is None:
                self._stop_event.set()
                break
            self._run_task_inline(task)
            processed += 1
        return processed

    def _run_task_inline(self, task: _MainThreadTask) -> None:
        t0 = time.perf_counter()
        with self._state_lock:
            self._busy_action = task.action
            self._busy_since = time.time()
        try:
            res = self._dispatch(task.action, task.params)
            if isinstance(res, dict):
                res.setdefault("elapsed_ms", round((time.perf_counter() - t0) * 1000.0, 2))
            task.response = {"ok": True, "result": res}
        except Exception as exc:
            err_code, err_msg = _nx_error_info(exc)
            task.response = {
                "ok": False,
                "error": err_msg,
                "error_code": err_code,
                "traceback": traceback.format_exc(limit=8),
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }
        finally:
            with self._state_lock:
                self._busy_action = None
                self._busy_since = None
                self._pending_count = max(0, self._pending_count - 1)
            task.done.set()

    def _ensure_nx(self) -> tuple[Any, Any]:
        if self._session is not None and self._uf is not None:
            return self._session, self._uf
        if self._session_override is not None:
            self._session = self._session_override
            self._uf = self._uf_override
            return self._session, self._uf
        nx_mod, uf_mod = _load_nx_modules()
        self._session = nx_mod.Session.GetSession()
        self._uf = uf_mod.UFSession.GetUFSession()
        return self._session, self._uf

    def _work_part(self) -> Any:
        session, _ = self._ensure_nx()
        wp = session.Parts.Work
        if wp is None:
            raise RuntimeError("No active NX work part. Call open_file first.")
        return wp

    def _collect_update_errors(self, session: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        try:
            err_list = session.UpdateManager.ErrorList
            if err_list is None:
                return out
            count = int(err_list.Length)
            for i in range(count):
                info = err_list.GetErrorInfo(i)
                out.append(
                    {
                        "code": int(getattr(info, "ErrorCode", 0) or 0),
                        "description": _safe_str(getattr(info, "Description", "")),
                        "object": _safe_str(getattr(info, "ErrorObjectDescription", "")),
                    }
                )
        except Exception:
            pass
        return out

    def _clear_update_errors(self, session: Any) -> None:
        try:
            err_list = session.UpdateManager.ErrorList
            if err_list is not None and hasattr(err_list, "Clear"):
                err_list.Clear()
        except Exception:
            pass

    def _part_info(self, part: Any, work_part: Any = None, display_part: Any = None) -> dict[str, Any]:
        leaf = _safe_str(getattr(part, "Leaf", ""))
        full_path = _safe_str(getattr(part, "FullPath", ""))
        tag = int(getattr(part, "Tag", 0) or 0)
        return {
            "leaf": leaf,
            "full_path": full_path,
            "tag": tag,
            "is_work": work_part is not None and part is work_part,
            "is_display": display_part is not None and part is display_part,
        }

    def _new_empty_mm_part(self, session: Any, name_hint: str = "nx_work") -> Any:
        os.makedirs(STAGE_DIR, exist_ok=True)
        self._part_counter += 1
        stem = os.path.splitext(os.path.basename(name_hint))[0] or "nx_work"
        safe_stem = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in stem)[:40]
        prt_path = os.path.join(STAGE_DIR, f"{safe_stem}_{self._part_counter}_{uuid.uuid4().hex[:6]}.prt")
        units_mm = getattr(getattr(NXOpen, "Part", None), "Units", None)
        mm_val = getattr(units_mm, "Millimeters", 1) if units_mm is not None else 1
        part = session.Parts.NewDisplay(prt_path, mm_val)
        return part

    def _edge_type_name(self, edge: Any) -> str:
        etype = getattr(edge, "SolidEdgeType", None)
        if etype is not None:
            raw_s = _safe_str(etype).strip()
            try:
                ival = int(raw_s)
                if ival in _EDGE_TYPE_MAP:
                    return _EDGE_TYPE_MAP[ival]
            except Exception:
                pass
            name = getattr(etype, "name", None)
            if name:
                return str(name).lower()
            return raw_s.split(".")[-1].lower()
        return "unknown"

    def _face_type_name(self, face: Any) -> str:
        ftype = getattr(face, "SolidFaceType", None)
        if ftype is not None:
            raw_s = _safe_str(ftype).strip()
            try:
                ival = int(raw_s)
                if ival in _FACE_TYPE_MAP:
                    return _FACE_TYPE_MAP[ival]
            except Exception:
                pass
            name = getattr(ftype, "name", None)
            if name:
                return str(name).lower()
            return raw_s.split(".")[-1].lower()
        return "unknown"

    def _eval_edge_points_mm(self, edge: Any, uf: Any) -> tuple[list[float], list[float], list[float], float]:
        p_start: list[float] | None = None
        p_mid: list[float] | None = None
        p_end: list[float] | None = None
        length_mm = 0.0

        try:
            length_mm = round(float(edge.GetLength()), 6)
        except Exception:
            length_mm = 0.0

        # Prefer UFSession.ModlGeneral.AskCurveProps (NX 2606 real location) with fallback to uf.Modl
        try:
            curve_api = None
            if uf is not None:
                for mod_name in ("ModlGeneral", "Modl"):
                    cand = getattr(uf, mod_name, None)
                    if cand is not None and hasattr(cand, "AskCurveProps"):
                        curve_api = cand
                        break
            if curve_api is not None:
                c0 = curve_api.AskCurveProps(edge.Tag, 0.0)
                cm = curve_api.AskCurveProps(edge.Tag, 0.5)
                c1 = curve_api.AskCurveProps(edge.Tag, 1.0)
                p_start = _round_vec(c0[0] if isinstance(c0, (tuple, list)) else getattr(c0, "point", c0))
                p_mid = _round_vec(cm[0] if isinstance(cm, (tuple, list)) else getattr(cm, "point", cm))
                p_end = _round_vec(c1[0] if isinstance(c1, (tuple, list)) else getattr(c1, "point", c1))
        except Exception:
            pass

        if p_start is None or p_end is None:
            try:
                v1, v2 = edge.GetVertices()
                p_start = _round_vec([v1.X, v1.Y, v1.Z])
                p_end = _round_vec([v2.X, v2.Y, v2.Z])
                if p_mid is None:
                    p_mid = _round_vec([(p_start[i] + p_end[i]) * 0.5 for i in range(3)])
            except Exception:
                p_start = p_start or [0.0, 0.0, 0.0]
                p_end = p_end or [0.0, 0.0, 0.0]
                p_mid = p_mid or [0.0, 0.0, 0.0]

        if p_mid is None:
            p_mid = _round_vec([(p_start[i] + p_end[i]) * 0.5 for i in range(3)])
        return p_start, p_mid, p_end, length_mm

    def _body_mass_and_bbox(self, body: Any, uf: Any) -> tuple[float | None, float | None, list[float] | None, dict[str, float] | None]:
        vol_mm3: float | None = None
        area_mm2: float | None = None
        com_mm: list[float] | None = None
        bbox_dict: dict[str, float] | None = None

        if uf is not None:
            box_api = getattr(uf, "ModlGeneral", None) or getattr(uf, "Modl", None)
            if box_api is not None and hasattr(box_api, "AskBoundingBox"):
                try:
                    bb = box_api.AskBoundingBox(body.Tag)
                    if bb and len(bb) >= 6:
                        bbox_dict = {
                            "xmin": round(float(bb[0]), 6),
                            "ymin": round(float(bb[1]), 6),
                            "zmin": round(float(bb[2]), 6),
                            "xmax": round(float(bb[3]), 6),
                            "ymax": round(float(bb[4]), 6),
                            "zmax": round(float(bb[5]), 6),
                        }
                except Exception:
                    pass

            try:
                # UF_MODL_ask_mass_props_3d units: 1=lb/in, 2=lb/ft, 3=g/cm, 4=kg/m.
                # Use units=3 (cm, cm^2, cm^3) and convert cleanly to mm / mm^2 / mm^3.
                btype = 1 if bool(getattr(body, "IsSolidBody", True)) else 2
                acc = [0.99] + [0.0] * 10
                modl_api = getattr(uf, "Modeling", None) or getattr(uf, "Modl", None)
                if modl_api is not None and hasattr(modl_api, "AskMassProps3d"):
                    mp_res = modl_api.AskMassProps3d([body.Tag], 1, btype, 3, 1.0, 1, acc)
                    mp = mp_res[0] if isinstance(mp_res, tuple) and len(mp_res) == 2 else mp_res
                    if mp and len(mp) >= 6:
                        area_mm2 = round(float(mp[0]) * 100.0, 6)
                        vol_mm3 = round(float(mp[1]) * 1000.0, 6)
                        com_mm = _round_vec([float(c) * 10.0 for c in mp[3:6]])
            except Exception:
                pass

        return vol_mm3, area_mm2, com_mm, bbox_dict

    def _inspect_body_internal(
        self,
        part: Any,
        uf: Any,
        include_edges: bool = True,
        include_sheets: bool = False,
        max_edges: int = 500,
    ) -> dict[str, Any]:
        bodies = list(part.Bodies)
        out_bodies: list[dict[str, Any]] = []
        solid_count = 0
        sheet_count = 0

        for body in bodies:
            is_solid = bool(getattr(body, "IsSolidBody", True))
            if is_solid:
                solid_count += 1
            else:
                sheet_count += 1
                if not include_sheets:
                    continue

            faces = list(body.GetFaces())
            edges = list(body.GetEdges())
            vol_mm3, area_mm2, com_mm, bbox_dict = self._body_mass_and_bbox(body, uf)

            edge_items: list[dict[str, Any]] = []
            if include_edges:
                for e_idx, edge in enumerate(edges[:max_edges], start=1):
                    p0, pm, p1, length_mm = self._eval_edge_points_mm(edge, uf)
                    adj_faces: list[str] = []
                    try:
                        adj_faces = [self._face_type_name(f) for f in edge.GetFaces()]
                    except Exception:
                        pass
                    edge_items.append(
                        {
                            "index": e_idx,
                            "tag": int(getattr(edge, "Tag", 0) or 0),
                            "curve_type": self._edge_type_name(edge),
                            "start_mm": p0,
                            "mid_mm": pm,
                            "end_mm": p1,
                            "length_mm": length_mm,
                            "adjacent_faces": adj_faces,
                        }
                    )

            out_bodies.append(
                {
                    "index": len(out_bodies) + 1,
                    "name": _safe_str(getattr(body, "Name", "") or getattr(body, "JournalIdentifier", f"Body{len(out_bodies) + 1}")),
                    "tag": int(getattr(body, "Tag", 0) or 0),
                    "is_solid": is_solid,
                    "volume_mm3": vol_mm3,
                    "surface_area_mm2": area_mm2,
                    "center_of_mass_mm": com_mm,
                    "bbox_mm": bbox_dict,
                    "face_count": len(faces),
                    "edge_count": len(edges),
                    "edges": edge_items,
                }
            )

        return {
            "body_count": len(out_bodies),
            "solid_count": solid_count,
            "sheet_count": sheet_count,
            "bodies": out_bodies,
        }

    def _aggregate_metrics(self, summary: dict[str, Any]) -> dict[str, float | int]:
        vol = 0.0
        area = 0.0
        faces = 0
        edges = 0
        for b in summary.get("bodies", []):
            if b.get("volume_mm3") is not None:
                vol += float(b["volume_mm3"])
            if b.get("surface_area_mm2") is not None:
                area += float(b["surface_area_mm2"])
            faces += int(b.get("face_count", 0))
            edges += int(b.get("edge_count", 0))
        return {"vol": vol, "area": area, "faces": faces, "edges": edges}

    def _compute_delta(self, before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
        mb = self._aggregate_metrics(before)
        ma = self._aggregate_metrics(after)
        return {
            "dVol": round(float(ma["vol"]) - float(mb["vol"]), 6),
            "dArea": round(float(ma["area"]) - float(mb["area"]), 6),
            "dFaces": int(ma["faces"]) - int(mb["faces"]),
            "dEdges": int(ma["edges"]) - int(mb["edges"]),
            "dBodies": int(after.get("body_count", 0)) - int(before.get("body_count", 0)),
            "dSheets": int(after.get("sheet_count", 0)) - int(before.get("sheet_count", 0)),
        }

    def _classify_5state(
        self,
        delta: dict[str, Any],
        update_errors: list[dict[str, Any]],
        expect_sheet_only: bool = False,
    ) -> str:
        changed = (
            abs(float(delta.get("dVol", 0.0))) > 1e-6
            or abs(float(delta.get("dArea", 0.0))) > 1e-6
            or int(delta.get("dFaces", 0)) != 0
            or int(delta.get("dEdges", 0)) != 0
            or (expect_sheet_only and int(delta.get("dSheets", 0)) > 0)
        )
        if not changed:
            return "SILENT_NOOP"
        if update_errors:
            return "WARN_OK"
        return "OK"

    def _all_solid_edges(self, part: Any) -> list[Any]:
        edges: list[Any] = []
        for body in part.Bodies:
            if bool(getattr(body, "IsSolidBody", True)):
                edges.extend(list(body.GetEdges()))
        return edges

    def _all_solid_faces(self, part: Any) -> list[Any]:
        faces: list[Any] = []
        for body in part.Bodies:
            if bool(getattr(body, "IsSolidBody", True)):
                faces.extend(list(body.GetFaces()))
        return faces

    def _dist_point_to_entity_mm(self, entity: Any, pt_mm: list[float], uf: Any) -> float:
        # Try exact UF.Modeling.AskMinimumDist first (verified NX 2606 location; fallback to uf.Modl)
        if uf is not None:
            for mod_name in ("Modeling", "Modl"):
                dist_api = getattr(uf, mod_name, None)
                if dist_api is not None and hasattr(dist_api, "AskMinimumDist"):
                    try:
                        res = dist_api.AskMinimumDist(0, entity.Tag, 1, pt_mm, 0, [0.0, 0.0, 0.0])
                        if isinstance(res, (tuple, list)):
                            return float(res[0])
                        return float(res)
                    except Exception:
                        pass
        # Fallback for edges: min distance to start/mid/end points
        if hasattr(entity, "GetVertices"):
            p0, pm, p1, _ = self._eval_edge_points_mm(entity, uf)
            return min(_dist3(pt_mm, p0), _dist3(pt_mm, pm), _dist3(pt_mm, p1))
        # Fallback for faces: bounding box center distance
        box_api = (getattr(uf, "ModlGeneral", None) or getattr(uf, "Modl", None)) if uf is not None else None
        if box_api is not None and hasattr(box_api, "AskBoundingBox"):
            try:
                bb = box_api.AskBoundingBox(entity.Tag)
                cx = 0.5 * (float(bb[0]) + float(bb[3]))
                cy = 0.5 * (float(bb[1]) + float(bb[4]))
                cz = 0.5 * (float(bb[2]) + float(bb[5]))
                return _dist3(pt_mm, [cx, cy, cz])
            except Exception:
                pass
        return float("inf")

    def _resolve_edges(
        self,
        part: Any,
        uf: Any,
        edge_points: list[list[float]] | None,
        edge_indices: list[int] | None,
    ) -> tuple[list[Any], list[int]]:
        all_edges = self._all_solid_edges(part)
        if not all_edges:
            raise RuntimeError("No edges found on solid bodies in active work part.")

        chosen_indices: list[int] = []
        if edge_indices:
            for idx in edge_indices:
                i = int(idx)
                if i < 1 or i > len(all_edges):
                    raise ValueError(f"Edge index {i} out of range 1..{len(all_edges)}")
                if i not in chosen_indices:
                    chosen_indices.append(i)

        if edge_points:
            for pt in edge_points:
                pt_f = [float(pt[0]), float(pt[1]), float(pt[2])]
                best_idx: int | None = None
                best_d = float("inf")
                for idx, edge in enumerate(all_edges, start=1):
                    d = self._dist_point_to_entity_mm(edge, pt_f, uf)
                    if d < best_d:
                        best_d = d
                        best_idx = idx
                if best_idx is None:
                    raise RuntimeError(f"Failed to match edge near point {pt_f}")
                if best_idx not in chosen_indices:
                    chosen_indices.append(best_idx)

        if not chosen_indices:
            raise ValueError("Provide edge_points and/or edge_indices.")

        return [all_edges[i - 1] for i in chosen_indices], chosen_indices

    def _resolve_faces(
        self,
        part: Any,
        uf: Any,
        face_points: list[list[float]] | None,
        face_indices: list[int] | None,
    ) -> tuple[list[Any], list[int]]:
        all_faces = self._all_solid_faces(part)
        if not all_faces:
            raise RuntimeError("No faces found on solid bodies in active work part.")

        chosen_indices: list[int] = []
        if face_indices:
            for idx in face_indices:
                i = int(idx)
                if i < 1 or i > len(all_faces):
                    raise ValueError(f"Face index {i} out of range 1..{len(all_faces)}")
                if i not in chosen_indices:
                    chosen_indices.append(i)

        if face_points:
            for pt in face_points:
                pt_f = [float(pt[0]), float(pt[1]), float(pt[2])]
                best_idx: int | None = None
                best_d = float("inf")
                for idx, face in enumerate(all_faces, start=1):
                    d = self._dist_point_to_entity_mm(face, pt_f, uf)
                    if d < best_d:
                        best_d = d
                        best_idx = idx
                if best_idx is None:
                    raise RuntimeError(f"Failed to match face near point {pt_f}")
                if best_idx not in chosen_indices:
                    chosen_indices.append(best_idx)

        if not chosen_indices:
            raise ValueError("Provide face_points and/or face_indices.")

        return [all_faces[i - 1] for i in chosen_indices], chosen_indices

    def _set_undo_mark(self, session: Any, name: str) -> Any:
        vis_cls = getattr(getattr(NXOpen, "Session", None), "MarkVisibility", None)
        invis = getattr(vis_cls, "Invisible", 1) if vis_cls is not None else 1
        return session.SetUndoMark(invis, name)

    def _undo_to_mark(self, session: Any, mark_id: Any) -> None:
        try:
            session.UndoToMark(mark_id, None)
        finally:
            try:
                session.DeleteUndoMark(mark_id, None)
            except Exception:
                pass

    def _run_edge_blend_once(
        self,
        session: Any,
        uf: Any,
        part: Any,
        edges: list[Any],
        selected_indices: list[int],
        radius_mm: float,
        params: dict[str, Any],
        dry_run: bool = False,
    ) -> dict[str, Any]:
        before_summary = self._inspect_body_internal(part, uf, include_edges=False)
        self._clear_update_errors(session)
        mark_id = self._set_undo_mark(session, f"nx_mcp_edge_blend_R{radius_mm}")

        builder = None
        try:
            builder = part.Features.CreateEdgeBlendBuilder(None)
            collector = part.ScCollectors.CreateCollector()
            if bool(params.get("tangent_propagation", False)) and hasattr(part.ScRuleFactory, "CreateRuleEdgeTangent"):
                angle_tol = float(params.get("tangent_angle_deg", 0.5))
                rules = [part.ScRuleFactory.CreateRuleEdgeTangent(e, None, False, angle_tol, False, False) for e in edges]
            else:
                rules = [part.ScRuleFactory.CreateRuleEdgeDumb(edges)]
            collector.ReplaceRules(rules, False)

            builder.AddChainset(collector, f"{radius_mm:.6f}")

            if hasattr(builder, "Tolerance"):
                builder.Tolerance = float(params.get("tolerance_mm", 0.01))
            if hasattr(builder, "RemoveSelfIntersection"):
                builder.RemoveSelfIntersection = bool(params.get("remove_self_intersection", True))
            if hasattr(builder, "PatchComplexGeometryAreas"):
                builder.PatchComplexGeometryAreas = bool(params.get("patch_complex_geometry", True))
            if hasattr(builder, "LimitFailingAreas"):
                builder.LimitFailingAreas = bool(params.get("limit_failing_areas", False))

            # Explicit CliffEdges support (for cliff-edge / swept-fillet oracle benchmarks)
            cliff_pts = params.get("cliff_edge_points")
            cliff_idxs = params.get("cliff_edge_indices")
            if (cliff_pts or cliff_idxs) and hasattr(builder, "CliffEdges"):
                cliff_edges, _cliff_sel = self._resolve_edges(part, uf, cliff_pts, cliff_idxs)
                cliff_coll = part.ScCollectors.CreateCollector()
                cliff_coll.ReplaceRules([part.ScRuleFactory.CreateRuleEdgeDumb(cliff_edges)], False)
                builder.CliffEdges = cliff_coll

            # Overlap / Overflow option (NX 2606 real enum: AnyConvexityRollOver, DifferentConvexityRollOver, MaintainAndIntersect)
            ov_key = str(params.get("overflow_option") or "default").lower()
            if ov_key != "default" and hasattr(builder, "OverlapOption"):
                ov_enum = getattr(type(builder), "Overlap", None) or getattr(
                    getattr(NXOpen_Features, "EdgeBlendBuilder", None), "Overlap", None
                )
                ov_map = {
                    "roll_over": ["AnyConvexityRollOver", "RollOver"],
                    "any_convexity_roll_over": ["AnyConvexityRollOver"],
                    "different_convexity_roll_over": ["DifferentConvexityRollOver"],
                    "maintain_and_intersect": ["MaintainAndIntersect"],
                    "maintain_blend_and_move_sharp": ["MaintainAndIntersect", "MaintainBlendAndMoveSharpEdges"],
                    "move_sharp_and_maintain_blend": ["DifferentConvexityRollOver", "MoveSharpEdgesAndMaintainBlend"],
                    "preserve_shape": ["MaintainAndIntersect", "PreserveShape"],
                }
                ov_val = _resolve_enum_attr(ov_enum, ov_map.get(ov_key, []))
                if ov_val is not None:
                    builder.OverlapOption = ov_val

            # Blend order
            ord_key = str(params.get("blend_order") or "convex_first").lower()
            if hasattr(builder, "BlendOrder"):
                ord_enum = getattr(type(builder), "OrderOfBlending", None) or getattr(
                    getattr(NXOpen_Features, "EdgeBlendBuilder", None), "OrderOfBlending", None
                )
                ord_val = _resolve_enum_attr(
                    ord_enum,
                    ["ConvexFirst"] if ord_key == "convex_first" else ["ConcaveFirst"],
                )
                if ord_val is not None:
                    builder.BlendOrder = ord_val

            feat = builder.CommitFeature() if hasattr(builder, "CommitFeature") else builder.Commit()
            update_errors = self._collect_update_errors(session)
            after_summary = self._inspect_body_internal(part, uf, include_edges=False)
            delta = self._compute_delta(before_summary, after_summary)
            status = self._classify_5state(delta, update_errors)
            fname = _safe_str(feat.GetFeatureName() if hasattr(feat, "GetFeatureName") else getattr(feat, "Name", ""))

            if dry_run:
                self._undo_to_mark(session, mark_id)
            else:
                try:
                    session.DeleteUndoMark(mark_id, None)
                except Exception:
                    pass

            return {
                "status": status,
                "error_code": update_errors[0]["code"] if update_errors else 0,
                "error_message": update_errors[0]["description"] if update_errors else "",
                "update_errors": update_errors,
                "feature_name": fname,
                "radius_mm": radius_mm,
                "selected_edge_indices": selected_indices,
                "overflow_option": ov_key,
                "delta": delta,
                "body_summary": after_summary,
                "rolled_back": bool(dry_run),
            }
        except Exception as exc:
            err_code, err_msg = _nx_error_info(exc)
            update_errors = self._collect_update_errors(session)
            rollback = bool(params.get("rollback_on_fail", True)) or dry_run
            if rollback:
                self._undo_to_mark(session, mark_id)
            return {
                "status": "REFUSED",
                "error_code": err_code,
                "error_message": err_msg,
                "update_errors": update_errors,
                "feature_name": "",
                "radius_mm": radius_mm,
                "selected_edge_indices": selected_indices,
                "overflow_option": str(params.get("overflow_option") or "default").lower(),
                "delta": {"dVol": 0.0, "dArea": 0.0, "dFaces": 0, "dEdges": 0, "dBodies": 0, "dSheets": 0},
                "body_summary": before_summary,
                "rolled_back": rollback,
            }
        finally:
            if builder is not None:
                try:
                    builder.Destroy()
                except Exception:
                    pass

    def _dispatch(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        session, uf = self._ensure_nx()

        if action == "version":
            parts = list(session.Parts)
            wp = session.Parts.Work
            dp = session.Parts.Display
            nx_release = ""
            try:
                nx_release = _safe_str(session.GetEnvironmentVariableValue("UGII_FULL_VERSION"))
            except Exception:
                pass
            if not nx_release and uf is not None and hasattr(uf, "AskRelease"):
                try:
                    nx_release = _safe_str(uf.AskRelease())
                except Exception:
                    pass
            return {
                "nx_release": nx_release or os.environ.get("UGII_FULL_VERSION", "unknown"),
                "ugii_base_dir": os.environ.get("UGII_BASE_DIR", ""),
                "python_version": sys.version.split()[0],
                "mode": self.mode,
                "main_thread_id": self._main_thread_id,
                "stage_dir": STAGE_DIR,
                "open_part_count": len(parts),
                "work_part": self._part_info(wp, wp, dp) if wp is not None else None,
            }

        if action == "list_documents":
            wp = session.Parts.Work
            dp = session.Parts.Display
            docs = [self._part_info(p, wp, dp) for p in list(session.Parts)]
            return {"count": len(docs), "documents": docs}

        if action == "open_file":
            os.makedirs(STAGE_DIR, exist_ok=True)
            if params.get("file_b64"):
                orig_name = os.path.basename(str(params.get("filename") or "model.step"))
                stem, ext = os.path.splitext(orig_name)
                target_path = _unique_stage_path(stem or "model", ext or ".step")
                with open(target_path, "wb") as fh:
                    fh.write(base64.b64decode(params["file_b64"]))
            else:
                target_path = os.path.abspath(str(params["remote_path"]))
                if not os.path.isfile(target_path):
                    raise FileNotFoundError(f"Remote file not found on Windows: {target_path}")

            ext = os.path.splitext(target_path)[1].lower()
            if bool(params.get("close_existing", False)):
                self._close_all_parts(session)

            if ext == ".prt":
                open_res = session.Parts.OpenBaseDisplay(target_path)
                part = open_res[0] if isinstance(open_res, tuple) else open_res
            elif ext in (".x_t", ".x_b"):
                part = self._new_empty_mm_part(session, target_path)
                if uf is not None and hasattr(uf, "Ps") and hasattr(uf.Ps, "ImportData"):
                    uf.Ps.ImportData(target_path)
                else:
                    open_res = session.Parts.OpenBaseDisplay(target_path)
                    part = open_res[0] if isinstance(open_res, tuple) else open_res
            elif ext in (".step", ".stp"):
                part = self._new_empty_mm_part(session, target_path)
                dex = session.DexManager
                importer = (
                    dex.CreateStep214Importer()
                    if hasattr(dex, "CreateStep214Importer")
                    else dex.CreateStepImporter()
                )
                try:
                    importer.InputFile = target_path
                    settings = _find_nx_def_file(
                        [
                            os.path.join("step214ug", "step214ug.def"),
                            os.path.join("STEP214UG", "step214ug.def"),
                        ]
                    )
                    if settings and hasattr(importer, "SettingsFile"):
                        importer.SettingsFile = settings
                    if hasattr(importer, "ImportTo"):
                        imp_to_enum = getattr(type(importer), "ImportToOption", None)
                        work_opt = _resolve_enum_attr(imp_to_enum, ["WorkPart"])
                        if work_opt is not None:
                            importer.ImportTo = work_opt
                    if hasattr(importer, "ObjectTypes"):
                        for attr in ("Solids", "Surfaces", "Curves"):
                            if hasattr(importer.ObjectTypes, attr):
                                setattr(importer.ObjectTypes, attr, True)
                    if hasattr(importer, "SimplifyGeometry"):
                        importer.SimplifyGeometry = bool(params.get("simplify_geometry", False))
                    if hasattr(importer, "FileSaveFlag"):
                        importer.FileSaveFlag = False
                    if hasattr(importer, "ProcessHoldFlag"):
                        importer.ProcessHoldFlag = True
                    importer.Commit()
                finally:
                    try:
                        importer.Destroy()
                    except Exception:
                        pass
            else:
                raise ValueError(f"Unsupported CAD file extension: {ext}")

            wp = session.Parts.Work or part
            dp = session.Parts.Display
            protected = {_safe_str(getattr(p, "FullPath", "")) for p in list(session.Parts)}
            protected.add(target_path)
            _cleanup_stage_dir(protected_paths=protected)
            return {
                "opened_path": target_path,
                "format": ext.lstrip("."),
                "document": self._part_info(wp, wp, dp),
                "body_summary": self._inspect_body_internal(wp, uf, include_edges=False, include_sheets=True),
            }

        if action == "close_document":
            if bool(params.get("close_all", False)):
                closed = self._close_all_parts(session)
                _cleanup_stage_dir()
                return {"closed": closed, "count": len(closed)}
            leaf_or_path = params.get("name") or params.get("title")
            target = None
            if leaf_or_path:
                for p in list(session.Parts):
                    if _safe_str(getattr(p, "Leaf", "")) == leaf_or_path or _safe_str(getattr(p, "FullPath", "")) == leaf_or_path:
                        target = p
                        break
                if target is None:
                    raise RuntimeError(f"Open part not found: {leaf_or_path}")
            else:
                target = self._work_part()
            closed_name = _safe_str(getattr(target, "Leaf", "") or getattr(target, "FullPath", ""))
            self._close_single_part(target)
            protected = {_safe_str(getattr(p, "FullPath", "")) for p in list(session.Parts)}
            _cleanup_stage_dir(protected_paths=protected)
            return {"closed": closed_name}

        if action == "export_file":
            part = self._work_part()
            fmt = str(params["format"]).lower()
            ext_map = {"step": ".step", "step214": ".step", "step242": ".step", "x_t": ".x_t", "prt": ".prt", "stl": ".stl"}
            if fmt not in ext_map:
                raise ValueError(f"Unsupported export format: {fmt}")

            remote_path = params.get("remote_path")
            if remote_path:
                out_path = os.path.abspath(str(remote_path))
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
            else:
                out_path = _unique_stage_path("nx_export", ext_map[fmt])

            include_sheets = bool(params.get("include_sheets", False))

            if fmt in ("step", "step214", "step242"):
                creator = session.DexManager.CreateStepCreator()
                try:
                    if hasattr(creator, "ExportFrom") and hasattr(creator, "ExportFromOption"):
                        disp_opt = _resolve_enum_attr(creator.ExportFromOption, ["DisplayPart"])
                        if disp_opt is not None:
                            creator.ExportFrom = disp_opt
                    else:
                        src_prt = _safe_str(getattr(part, "FullPath", ""))
                        if not src_prt or not os.path.isfile(src_prt):
                            src_prt = _unique_stage_path("nx_tmp_src", ".prt")
                            self._save_part(part, src_prt)
                        else:
                            self._save_part(part, None)
                        creator.InputFile = src_prt
                    if hasattr(creator, "ExportAs"):
                        exp_enum = getattr(type(creator), "ExportAsOption", None)
                        target_ap = ["Ap242"] if fmt == "step242" else ["Ap214"]
                        ap_val = _resolve_enum_attr(exp_enum, target_ap)
                        if ap_val is not None:
                            creator.ExportAs = ap_val
                    settings = _find_nx_def_file(
                        [
                            os.path.join("step214ug", "ugstep214.def"),
                            os.path.join("STEP214UG", "ugstep214.def"),
                        ]
                    )
                    if settings and hasattr(creator, "SettingsFile"):
                        creator.SettingsFile = settings
                    creator.OutputFile = out_path
                    if hasattr(creator, "ObjectTypes"):
                        if hasattr(creator.ObjectTypes, "Solids"):
                            creator.ObjectTypes.Solids = True
                        if hasattr(creator.ObjectTypes, "Surfaces"):
                            creator.ObjectTypes.Surfaces = include_sheets
                    if hasattr(creator, "FileSaveFlag"):
                        creator.FileSaveFlag = False
                    if hasattr(creator, "ProcessHoldFlag"):
                        creator.ProcessHoldFlag = True
                    creator.Commit()
                finally:
                    try:
                        creator.Destroy()
                    except Exception:
                        pass

            elif fmt == "x_t":
                tags = [
                    b.Tag
                    for b in part.Bodies
                    if bool(getattr(b, "IsSolidBody", True)) or include_sheets
                ]
                if not tags:
                    raise RuntimeError("No bodies available to export to Parasolid (.x_t).")
                uf.Ps.ExportData(tags, out_path)

            elif fmt == "prt":
                self._save_part(part, out_path)

            elif fmt == "stl":
                stl_creator = session.DexManager.CreateSTLCreator()
                try:
                    stl_creator.OutputFile = out_path
                    if hasattr(stl_creator, "FileSaveFlag"):
                        stl_creator.FileSaveFlag = False
                    if hasattr(stl_creator, "ProcessHoldFlag"):
                        stl_creator.ProcessHoldFlag = True
                    stl_creator.Commit()
                finally:
                    try:
                        stl_creator.Destroy()
                    except Exception:
                        pass

            if not os.path.isfile(out_path):
                raise RuntimeError(f"Export succeeded without producing expected file: {out_path}")

            res: dict[str, Any] = {
                "remote_path": out_path,
                "format": fmt,
                "bytes": os.path.getsize(out_path),
            }
            if params.get("return_bytes"):
                with open(out_path, "rb") as fh:
                    res["file_b64"] = base64.b64encode(fh.read()).decode("ascii")
            return res

        if action == "inspect_body":
            part = self._work_part()
            return self._inspect_body_internal(
                part,
                uf,
                include_edges=bool(params.get("include_edges", True)),
                include_sheets=bool(params.get("include_sheets", False)),
                max_edges=int(params.get("max_edges") or 500),
            )

        if action == "list_features":
            part = self._work_part()
            update_errors = self._collect_update_errors(session)
            feats: list[dict[str, Any]] = []
            for f in list(part.Features):
                fname = _safe_str(f.GetFeatureName() if hasattr(f, "GetFeatureName") else getattr(f, "Name", ""))
                ftype = _safe_str(getattr(f, "FeatureType", ""))
                suppressed = bool(getattr(f, "Suppressed", False))
                feats.append(
                    {
                        "name": fname,
                        "type": ftype,
                        "tag": int(getattr(f, "Tag", 0) or 0),
                        "suppressed": suppressed,
                    }
                )
            return {"count": len(feats), "features": feats, "update_errors": update_errors}

        if action == "create_edge_blend":
            part = self._work_part()
            radius_mm = float(params["radius_mm"])
            edges, selected_indices = self._resolve_edges(
                part,
                uf,
                params.get("edge_points"),
                params.get("edge_indices"),
            )
            return self._run_edge_blend_once(
                session,
                uf,
                part,
                edges,
                selected_indices,
                radius_mm,
                params,
                dry_run=bool(params.get("dry_run", False)),
            )

        if action == "bisect_edge_blend_radius":
            part = self._work_part()
            r_low = float(params["r_min_mm"])
            r_high = float(params["r_max_mm"])
            tol_mm = max(1e-4, float(params.get("tol_mm", 0.05)))
            max_iters = max(1, min(int(params.get("max_iters", 12)), 25))
            if r_low <= 0.0 or r_high <= r_low:
                raise ValueError("Require 0 < r_min_mm < r_max_mm.")

            edges, selected_indices = self._resolve_edges(
                part,
                uf,
                params.get("edge_points"),
                params.get("edge_indices"),
            )

            probes: list[dict[str, Any]] = []

            def _probe(r_val: float) -> dict[str, Any]:
                res = self._run_edge_blend_once(session, uf, part, edges, selected_indices, r_val, params, dry_run=True)
                ok_flag = res["status"] in ("OK", "WARN_OK")
                probes.append(
                    {
                        "radius_mm": round(r_val, 6),
                        "status": res["status"],
                        "error_code": res["error_code"],
                        "error_message": res["error_message"],
                        "dVol": res["delta"]["dVol"],
                    }
                )
                return {"ok": ok_flag, "raw": res}

            p_low = _probe(r_low)
            if not p_low["ok"]:
                return {
                    "bracketed": False,
                    "reason": "r_min_mm already failed",
                    "r_max_ok_mm": None,
                    "r_min_fail_mm": round(r_low, 6),
                    "selected_edge_indices": selected_indices,
                    "probes": probes,
                }

            p_high = _probe(r_high)
            if p_high["ok"]:
                return {
                    "bracketed": False,
                    "reason": "r_max_mm still succeeded",
                    "r_max_ok_mm": round(r_high, 6),
                    "r_min_fail_mm": None,
                    "selected_edge_indices": selected_indices,
                    "probes": probes,
                }

            lo, hi = r_low, r_high
            for _ in range(max_iters):
                if (hi - lo) <= tol_mm:
                    break
                mid = 0.5 * (lo + hi)
                pm = _probe(mid)
                if pm["ok"]:
                    lo = mid
                else:
                    hi = mid

            return {
                "bracketed": True,
                "r_max_ok_mm": round(lo, 6),
                "r_min_fail_mm": round(hi, 6),
                "gap_mm": round(hi - lo, 6),
                "selected_edge_indices": selected_indices,
                "probe_count": len(probes),
                "probes": probes,
            }

        if action == "create_face_blend":
            part = self._work_part()
            radius_mm = float(params["radius_mm"])
            faces1, idx1 = self._resolve_faces(part, uf, params.get("face_points_1"), params.get("face_indices_1"))
            faces2, idx2 = self._resolve_faces(part, uf, params.get("face_points_2"), params.get("face_indices_2"))
            trim_opt = str(params.get("trim_option") or "no_trim").lower()

            before_summary = self._inspect_body_internal(part, uf, include_edges=False, include_sheets=True)
            self._clear_update_errors(session)
            mark_id = self._set_undo_mark(session, f"nx_mcp_face_blend_R{radius_mm}")

            builder = None
            try:
                null_feat = getattr(getattr(NXOpen_Features, "Feature", None), "Null", None)
                builder = part.Features.CreateFaceBlendBuilder(null_feat)

                # Attach Face Set 1 & Face Set 2 collectors (NX 2606 verified names: FirstFaceCollector / SecondFaceCollector)
                c1 = part.ScCollectors.CreateCollector()
                c1.ReplaceRules([part.ScRuleFactory.CreateRuleFaceDumb(faces1)], False)
                c2 = part.ScCollectors.CreateCollector()
                c2.ReplaceRules([part.ScRuleFactory.CreateRuleFaceDumb(faces2)], False)
                if hasattr(builder, "FirstFaceCollector"):
                    builder.FirstFaceCollector = c1
                elif hasattr(builder, "FirstFaceChain"):
                    builder.FirstFaceChain = c1
                if hasattr(builder, "SecondFaceCollector"):
                    builder.SecondFaceCollector = c2
                elif hasattr(builder, "SecondFaceChain"):
                    builder.SecondFaceChain = c2

                if hasattr(builder, "ReverseFirstFaceNormal"):
                    builder.ReverseFirstFaceNormal = bool(params.get("reverse_normal_1", False))
                if hasattr(builder, "ReverseSecondFaceNormal"):
                    builder.ReverseSecondFaceNormal = bool(params.get("reverse_normal_2", False))

                # Constant radius expression (NX 2606 CircularCrossSection.SetRadius / Radius.RightHandSide)
                if hasattr(builder, "CircularCrossSection"):
                    ccs = builder.CircularCrossSection
                    if hasattr(ccs, "SetRadius"):
                        ccs.SetRadius(f"{radius_mm:.6f}")
                    elif hasattr(ccs, "Radius") and hasattr(ccs.Radius, "RightHandSide"):
                        ccs.Radius.RightHandSide = f"{radius_mm:.6f}"
                elif hasattr(builder, "Radius"):
                    rad = builder.Radius
                    if isinstance(rad, (list, tuple)) and rad:
                        rad[0].RightHandSide = f"{radius_mm:.6f}"
                    elif hasattr(rad, "RightHandSide"):
                        rad.RightHandSide = f"{radius_mm:.6f}"

                # Trim option (NX 2606 verified: TrimmingOption is property of enum TrimmingMethod;
                # TrimInputFacesToBlendFaces=False + SewAllFaces=False emits raw untrimmed sheet body!)
                if hasattr(builder, "TrimInputFacesToBlendFaces"):
                    builder.TrimInputFacesToBlendFaces = trim_opt != "no_trim"
                if hasattr(builder, "SewAllFaces"):
                    builder.SewAllFaces = trim_opt == "trim_all"
                if hasattr(builder, "TrimmingOption") and hasattr(builder, "TrimmingMethod"):
                    tm_enum = builder.TrimmingMethod
                    tm_map = {
                        "no_trim": ["Short", "NotSet", "NoTrim"],
                        "trim_input": ["Short", "Long", "TrimInputFacesToBlendFaces"],
                        "trim_all": ["ToAllFaces", "Short"],
                    }
                    tm_val = _resolve_enum_attr(tm_enum, tm_map.get(trim_opt, ["Short"]))
                    if tm_val is not None:
                        builder.TrimmingOption = tm_val
                elif hasattr(builder, "SetTrimInputFacesToBlendFaces"):
                    builder.SetTrimInputFacesToBlendFaces(trim_opt != "no_trim")

                if hasattr(builder, "Tolerance"):
                    builder.Tolerance = float(params.get("tolerance_mm", 0.01))

                feat = builder.CommitFeature() if hasattr(builder, "CommitFeature") else builder.Commit()
                update_errors = self._collect_update_errors(session)
                after_summary = self._inspect_body_internal(part, uf, include_edges=False, include_sheets=True)
                delta = self._compute_delta(before_summary, after_summary)
                status = self._classify_5state(delta, update_errors, expect_sheet_only=(trim_opt == "no_trim"))
                fname = _safe_str(feat.GetFeatureName() if hasattr(feat, "GetFeatureName") else getattr(feat, "Name", ""))
                try:
                    session.DeleteUndoMark(mark_id, None)
                except Exception:
                    pass
                return {
                    "status": status,
                    "error_code": update_errors[0]["code"] if update_errors else 0,
                    "error_message": update_errors[0]["description"] if update_errors else "",
                    "update_errors": update_errors,
                    "feature_name": fname,
                    "radius_mm": radius_mm,
                    "trim_option": trim_opt,
                    "face_indices_1": idx1,
                    "face_indices_2": idx2,
                    "delta": delta,
                    "body_summary": after_summary,
                }
            except Exception as exc:
                err_code, err_msg = _nx_error_info(exc)
                update_errors = self._collect_update_errors(session)
                if bool(params.get("rollback_on_fail", True)):
                    self._undo_to_mark(session, mark_id)
                return {
                    "status": "REFUSED",
                    "error_code": err_code,
                    "error_message": err_msg,
                    "update_errors": update_errors,
                    "feature_name": "",
                    "radius_mm": radius_mm,
                    "trim_option": trim_opt,
                    "face_indices_1": idx1,
                    "face_indices_2": idx2,
                    "delta": {"dVol": 0.0, "dArea": 0.0, "dFaces": 0, "dEdges": 0, "dBodies": 0, "dSheets": 0},
                    "body_summary": before_summary,
                }
            finally:
                if builder is not None:
                    try:
                        builder.Destroy()
                    except Exception:
                        pass

        if action == "create_chamfer":
            part = self._work_part()
            edges, selected_indices = self._resolve_edges(
                part,
                uf,
                params.get("edge_points"),
                params.get("edge_indices"),
            )
            mode_key = str(params.get("mode") or "symmetric").lower()
            d1_mm = float(params["distance1_mm"])
            d2_mm = float(params.get("distance2_mm") if params.get("distance2_mm") is not None else d1_mm)
            angle_deg = float(params.get("angle_deg") if params.get("angle_deg") is not None else 45.0)
            dry_run = bool(params.get("dry_run", False))

            before_summary = self._inspect_body_internal(part, uf, include_edges=False)
            self._clear_update_errors(session)
            mark_id = self._set_undo_mark(session, f"nx_mcp_chamfer_{d1_mm}")

            builder = None
            try:
                null_feat = getattr(getattr(NXOpen_Features, "Feature", None), "Null", None)
                builder = part.Features.CreateChamferBuilder(null_feat)

                collector = part.ScCollectors.CreateCollector()
                if bool(params.get("tangent_propagation", False)) and hasattr(part.ScRuleFactory, "CreateRuleEdgeTangent"):
                    angle_tol = float(params.get("tangent_angle_deg", 0.5))
                    rules = [part.ScRuleFactory.CreateRuleEdgeTangent(e, None, False, angle_tol, False, False) for e in edges]
                else:
                    rules = [part.ScRuleFactory.CreateRuleEdgeDumb(edges)]
                collector.ReplaceRules(rules, False)
                builder.SmartCollector = collector

                if hasattr(builder, "Option") and hasattr(builder, "ChamferOption"):
                    opt_map = {
                        "symmetric": ["SymmetricOffsets"],
                        "two_offsets": ["TwoOffsets"],
                        "asymmetric": ["TwoOffsets"],
                        "offset_and_angle": ["OffsetAndAngle"],
                        "distance_angle": ["OffsetAndAngle"],
                    }
                    opt_val = _resolve_enum_attr(builder.ChamferOption, opt_map.get(mode_key, ["SymmetricOffsets"]))
                    if opt_val is not None:
                        builder.Option = opt_val

                if hasattr(builder, "Method") and hasattr(builder, "OffsetMethod"):
                    om_key = str(params.get("offset_method") or "edges_along_faces").lower()
                    om_val = _resolve_enum_attr(
                        builder.OffsetMethod,
                        ["FacesAndTrim"] if om_key == "faces_and_trim" else ["EdgesAlongFaces"],
                    )
                    if om_val is not None:
                        builder.Method = om_val

                builder.FirstOffset = f"{d1_mm:.6f}"
                if hasattr(builder, "SecondOffset") and mode_key in ("two_offsets", "asymmetric"):
                    builder.SecondOffset = f"{d2_mm:.6f}"
                if hasattr(builder, "Angle") and mode_key in ("offset_and_angle", "distance_angle"):
                    builder.Angle = f"{angle_deg:.6f}"
                if hasattr(builder, "ReverseOffsets"):
                    builder.ReverseOffsets = bool(params.get("reverse_offsets", False))
                if hasattr(builder, "Tolerance"):
                    builder.Tolerance = float(params.get("tolerance_mm", 0.01))

                feat = builder.CommitFeature() if hasattr(builder, "CommitFeature") else builder.Commit()
                update_errors = self._collect_update_errors(session)
                after_summary = self._inspect_body_internal(part, uf, include_edges=False)
                delta = self._compute_delta(before_summary, after_summary)
                status = self._classify_5state(delta, update_errors)
                fname = _safe_str(feat.GetFeatureName() if hasattr(feat, "GetFeatureName") else getattr(feat, "Name", ""))

                if dry_run:
                    self._undo_to_mark(session, mark_id)
                else:
                    try:
                        session.DeleteUndoMark(mark_id, None)
                    except Exception:
                        pass

                return {
                    "status": status,
                    "error_code": update_errors[0]["code"] if update_errors else 0,
                    "error_message": update_errors[0]["description"] if update_errors else "",
                    "update_errors": update_errors,
                    "feature_name": fname,
                    "mode": mode_key,
                    "distance1_mm": d1_mm,
                    "distance2_mm": d2_mm,
                    "angle_deg": angle_deg,
                    "selected_edge_indices": selected_indices,
                    "delta": delta,
                    "body_summary": after_summary,
                    "rolled_back": dry_run,
                }
            except Exception as exc:
                err_code, err_msg = _nx_error_info(exc)
                update_errors = self._collect_update_errors(session)
                rollback = bool(params.get("rollback_on_fail", True)) or dry_run
                if rollback:
                    self._undo_to_mark(session, mark_id)
                return {
                    "status": "REFUSED",
                    "error_code": err_code,
                    "error_message": err_msg,
                    "update_errors": update_errors,
                    "feature_name": "",
                    "mode": mode_key,
                    "distance1_mm": d1_mm,
                    "distance2_mm": d2_mm,
                    "angle_deg": angle_deg,
                    "selected_edge_indices": selected_indices,
                    "delta": {"dVol": 0.0, "dArea": 0.0, "dFaces": 0, "dEdges": 0, "dBodies": 0, "dSheets": 0},
                    "body_summary": before_summary,
                    "rolled_back": rollback,
                }
            finally:
                if builder is not None:
                    try:
                        builder.Destroy()
                    except Exception:
                        pass

        if action == "modify_feature":
            part = self._work_part()
            fname = str(params["feature_name"])
            sub = str(params.get("action") or "delete").lower()
            target_feat = None
            for f in list(part.Features):
                cur = _safe_str(f.GetFeatureName() if hasattr(f, "GetFeatureName") else getattr(f, "Name", ""))
                if cur == fname:
                    target_feat = f
                    break
            if target_feat is None:
                raise RuntimeError(f"Feature not found: {fname}")

            self._clear_update_errors(session)
            if sub == "suppress":
                part.Features.SuppressFeatures([target_feat])
            elif sub == "unsuppress":
                part.Features.UnsuppressFeatures([target_feat])
            elif sub == "delete":
                mark_id = self._set_undo_mark(session, f"nx_mcp_delete_{fname}")
                session.UpdateManager.ClearErrorList() if hasattr(session.UpdateManager, "ClearErrorList") else None
                session.UpdateManager.AddObjectsToDeleteList([target_feat])
                session.UpdateManager.DoUpdate(mark_id)
                try:
                    session.DeleteUndoMark(mark_id, None)
                except Exception:
                    pass
            else:
                raise ValueError(f"Unsupported modify_feature action: {sub}")

            update_errors = self._collect_update_errors(session)
            return {
                "feature_name": fname,
                "action": sub,
                "update_errors": update_errors,
                "body_summary": self._inspect_body_internal(part, uf, include_edges=False),
            }

        if action == "undo_mark":
            sub = str(params.get("action") or "list").lower()
            name = str(params.get("name") or "default")
            if sub == "list":
                return {"marks": sorted(self._undo_marks.keys())}
            if sub == "set":
                mid = self._set_undo_mark(session, name)
                self._undo_marks[name] = mid
                return {"action": "set", "name": name, "marks": sorted(self._undo_marks.keys())}
            if sub == "undo_to":
                if name not in self._undo_marks:
                    raise KeyError(f"Undo mark not found: {name}")
                mid = self._undo_marks[name]
                session.UndoToMark(mid, None)
                if bool(params.get("delete_after", False)):
                    self._undo_marks.pop(name, None)
                    try:
                        session.DeleteUndoMark(mid, None)
                    except Exception:
                        pass
                return {"action": "undo_to", "name": name}
            if sub == "delete":
                mid = self._undo_marks.pop(name, None)
                if mid is not None:
                    try:
                        session.DeleteUndoMark(mid, None)
                    except Exception:
                        pass
                return {"action": "delete", "name": name}
            raise ValueError(f"Unsupported undo_mark action: {sub}")

        if action == "get_tess_triangles":
            part = self._work_part()
            max_triangles = int(params.get("max_triangles") or 50000)
            include_sheets = bool(params.get("include_sheets", False))
            if uf is None or not hasattr(uf, "Facet"):
                raise RuntimeError("UFSession.Facet is unavailable in current NX session.")

            tris: list[list[list[float]]] = []
            for body in part.Bodies:
                if not bool(getattr(body, "IsSolidBody", True)) and not include_sheets:
                    continue
                fparams = uf.Facet.AskDefaultParameters()
                if params.get("surface_dist_tol_mm") is not None and hasattr(fparams, "SurfaceDistTolerance"):
                    fparams.SurfaceDistTolerance = float(params["surface_dist_tol_mm"])
                fmodel = uf.Facet.FacetSolid(body.Tag, fparams)
                null_fid = getattr(getattr(NXOpen_UF, "Facet", None), "NULL_FACET_ID", -1)
                try:
                    facet_id = uf.Facet.CycleFacets(fmodel, null_fid if null_fid != 0 else 0)
                    # Note: some NX builds accept 0 or NULL_FACET_ID (-1) to start cycling
                    if facet_id == null_fid or facet_id <= 0:
                        facet_id = uf.Facet.CycleFacets(fmodel, 0)
                    while facet_id != null_fid and facet_id > 0 and len(tris) < max_triangles:
                        raw_verts = uf.Facet.AskVerticesOfFacet(fmodel, facet_id)
                        # NX 2606 returns (num_verts, [[x,y,z], ...]) 2-tuple; mock may return list directly
                        if (
                            isinstance(raw_verts, (tuple, list))
                            and len(raw_verts) == 2
                            and isinstance(raw_verts[0], int)
                            and isinstance(raw_verts[1], (tuple, list))
                        ):
                            verts = list(raw_verts[1])
                        else:
                            verts = list(raw_verts)
                        if len(verts) >= 3:
                            # Fan-triangulate polygon facet
                            v0 = _round_vec(verts[0], 4)
                            for k in range(1, len(verts) - 1):
                                tris.append([v0, _round_vec(verts[k], 4), _round_vec(verts[k + 1], 4)])
                                if len(tris) >= max_triangles:
                                    break
                        facet_id = uf.Facet.CycleFacets(fmodel, facet_id)
                finally:
                    if hasattr(uf, "Obj") and hasattr(uf.Obj, "DeleteObject"):
                        try:
                            uf.Obj.DeleteObject(fmodel)
                        except Exception:
                            pass

            return {"triangle_count": len(tris), "truncated": len(tris) >= max_triangles, "triangles": tris}

        if action == "screenshot":
            if self.mode != "gui":
                raise RuntimeError(
                    "screenshot requires GUI mode (start_gui_bridge.py). "
                    "In headless B2 mode, use export_file(step/x_t) or get_tess_triangles instead."
                )
            if uf is None or not hasattr(uf, "Disp") or not hasattr(uf.Disp, "CreateImage"):
                raise RuntimeError("UFSession.Disp.CreateImage is unavailable.")
            out_png = _unique_stage_path("nx_shot", ".png")
            img_fmt = getattr(getattr(NXOpen_UF, "Disp", None), "ImageFormat", None)
            png_enum = getattr(img_fmt, "Png", 0) if img_fmt is not None else 0
            bg_enum_cls = getattr(getattr(NXOpen_UF, "Disp", None), "BackgroundColor", None)
            bg_enum = getattr(bg_enum_cls, "White", 0) if bg_enum_cls is not None else 0
            uf.Disp.CreateImage(out_png, png_enum, bg_enum)
            if not os.path.isfile(out_png):
                raise RuntimeError(f"NX CreateImage did not produce file: {out_png}")
            with open(out_png, "rb") as fh:
                raw = fh.read()
            return {
                "image_format": "png",
                "bytes": len(raw),
                "image_b64": base64.b64encode(raw).decode("ascii"),
            }

        if action == "run_python":
            code = str(params["code"])
            wp = session.Parts.Work
            ns: dict[str, Any] = {
                "session": session,
                "uf": uf,
                "work_part": wp,
                "NXOpen": NXOpen,
                "NXOpen_UF": NXOpen_UF,
                "NXOpen_Features": NXOpen_Features,
                "helpers": {
                    "inspect_body": lambda include_edges=True, include_sheets=False: self._inspect_body_internal(
                        session.Parts.Work, uf, include_edges=include_edges, include_sheets=include_sheets
                    ),
                    "resolve_edges": lambda edge_points=None, edge_indices=None: self._resolve_edges(
                        session.Parts.Work, uf, edge_points, edge_indices
                    ),
                    "resolve_faces": lambda face_points=None, face_indices=None: self._resolve_faces(
                        session.Parts.Work, uf, face_points, face_indices
                    ),
                    "stage_path": _unique_stage_path,
                    "collect_update_errors": lambda: self._collect_update_errors(session),
                },
                "result": None,
            }
            exec(compile(code, "<nx_mcp_run_python>", "exec"), ns, ns)
            return {"result": ns.get("result")}

        raise ValueError(f"Unknown action: {action}")

    def _save_part(self, part: Any, target_path: str | None) -> None:
        if target_path and hasattr(part, "SaveAs"):
            part.SaveAs(target_path)
            return
        save_comp = getattr(getattr(NXOpen, "BasePart", None), "SaveComponents", None)
        close_after = getattr(getattr(NXOpen, "BasePart", None), "CloseAfterSave", None)
        sc_true = getattr(save_comp, "TrueValue", getattr(save_comp, "True", True))
        ca_false = getattr(close_after, "FalseValue", getattr(close_after, "False", False))
        part.Save(sc_true, ca_false)

    def _close_single_part(self, part: Any) -> None:
        whole_cls = getattr(getattr(NXOpen, "BasePart", None), "CloseWholeTree", None)
        mod_cls = getattr(getattr(NXOpen, "BasePart", None), "CloseModified", None)
        wt_true = getattr(whole_cls, "TrueValue", getattr(whole_cls, "True", True))
        cm_close = getattr(mod_cls, "CloseModified", getattr(mod_cls, "UseResponses", 1))
        part.Close(wt_true, cm_close, None)

    def _close_all_parts(self, session: Any) -> list[str]:
        closed: list[str] = []
        for p in list(session.Parts):
            name = _safe_str(getattr(p, "Leaf", "") or getattr(p, "FullPath", ""))
            try:
                self._close_single_part(p)
                closed.append(name)
            except Exception:
                pass
        return closed


def make_handler(worker: NxMainThreadWorker, token: str):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write(f"[nx-worker] {self.address_string()} - {fmt % args}\n")

        def _send_json(self, status: int, payload: dict[str, Any], close_conn: bool = False) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            if close_conn:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path == "/health":
                payload = {
                    "ok": True,
                    "service": "nx-2606-worker",
                    "mode": worker.mode,
                    "host": socket.gethostname(),
                    "python": sys.version.split()[0],
                }
                payload.update(worker.health_state())
                self._send_json(200, payload)
                return
            self._send_json(404, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:
            if self.path == "/shutdown":
                if token and not hmac.compare_digest(self.headers.get("Authorization", ""), f"Bearer {token}"):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"}, close_conn=True)
                    return
                self._send_json(200, {"ok": True, "message": "Shutting down NX worker."}, close_conn=True)
                worker.request_stop()
                return

            if self.path != "/rpc":
                self._send_json(404, {"ok": False, "error": "Not found"}, close_conn=True)
                return

            if token:
                auth = self.headers.get("Authorization", "")
                if not hmac.compare_digest(auth, f"Bearer {token}"):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"}, close_conn=True)
                    return

            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"ok": False, "error": "Invalid Content-Length"}, close_conn=True)
                return

            raw = self.rfile.read(length)
            try:
                req = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as exc:
                self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
                return

            action = str(req.get("action") or "")
            params = req.get("params") or {}
            timeout_s = max(1.0, min(float(req.get("timeout_s") or 60.0), 300.0))
            if not action:
                self._send_json(400, {"ok": False, "error": "Missing action"})
                return

            res = worker.enqueue_and_wait(action, params, timeout_s)
            status_code = int(res.get("http_status") or 200) if not res.get("ok") else 200
            self._send_json(status_code, res, close_conn=(status_code >= 500))

    return Handler


def start_http_server_thread(
    worker: NxMainThreadWorker,
    host: str,
    port: int,
    token: str,
) -> tuple[ThreadingHTTPServer, threading.Thread]:
    server = ThreadingHTTPServer((host, port), make_handler(worker, token))
    th = threading.Thread(target=server.serve_forever, name="nx-http-server", daemon=True)
    th.start()
    return server, th


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Siemens NX 2606 Persistent Headless/GUI HTTP Worker")
    parser.add_argument("--host", default=os.environ.get("NX_WORKER_HOST", DEFAULT_HOST))
    parser.add_argument("--port", type=int, default=int(os.environ.get("NX_WORKER_PORT", str(DEFAULT_PORT))))
    parser.add_argument("--token", default=os.environ.get("NX_WORKER_TOKEN", ""))
    parser.add_argument("--mode", choices=["headless", "gui"], default=os.environ.get("NX_WORKER_MODE", "headless"))
    # Ignore unknown flags passed by run_journal.exe wrapper if any
    args, _unknown = parser.parse_known_args(argv)
    return args


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    os.makedirs(STAGE_DIR, exist_ok=True)
    worker = NxMainThreadWorker(mode=args.mode)
    server, _th = start_http_server_thread(worker, args.host, args.port, args.token)
    print(
        f"[nx-worker] listening on http://{args.host}:{args.port} "
        f"(mode={args.mode}, auth={'on' if args.token else 'off'}, stage={STAGE_DIR})",
        flush=True,
    )
    try:
        worker.serve_main_thread_forever()
    except KeyboardInterrupt:
        pass
    finally:
        worker.request_stop()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
