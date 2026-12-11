#!/usr/bin/env python3
"""Windows SolidWorks 2026 COM STA HTTP worker for remote MCP control over Tailscale."""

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
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pythoncom
import win32com.client
from win32com.client import VARIANT

MM_TO_M = 1e-3
M_TO_MM = 1000.0
STAGE_DIR = os.path.join(tempfile.gettempdir(), "sw_mcp_stage")

# Verified baseline constants; augmented dynamically from swconst.tlb at runtime.
FALLBACK_CONSTS: dict[str, int] = {
    "swDocNONE": 0,
    "swDocPART": 1,
    "swDocASSEMBLY": 2,
    "swDocDRAWING": 3,
    "swOpenDocOptions_Silent": 1,
    "swSaveAsOptions_Silent": 1,
    "swSaveAsCurrentVersion": 0,
    "swSolidBody": 0,
    "swFmFillet": 1,
    "swConstRadiusFillet": 0,
    "swFilletOverFlowType_Default": 0,
    "swFilletOverFlowType_KeepEdge": 1,
    "swFilletOverFlowType_KeepSurface": 2,
    "swThisConfiguration": 1,
    "swAllConfiguration": 2,
    "swDimensionDriving": 1,
    "swDimensionDriven": 2,
    "swSetValue_Successful": 0,
    "swFeatureSuppression_Suppress": 0,
    "swFeatureSuppression_UnSuppress": 1,
    "swStandardViews_e_Front": 1,
    "swStandardViews_e_Back": 2,
    "swStandardViews_e_Left": 3,
    "swStandardViews_e_Right": 4,
    "swStandardViews_e_Top": 5,
    "swStandardViews_e_Bottom": 6,
    "swStandardViews_e_Isometric": 7,
    "swRebuildAll": 1,
}

DOC_TYPE_NAMES = {
    0: "none",
    1: "part",
    2: "assembly",
    3: "drawing",
}

VIEW_MAP = {
    "front": 1,
    "back": 2,
    "left": 3,
    "right": 4,
    "top": 5,
    "bottom": 6,
    "iso": 7,
}

OVERFLOW_MAP = {
    "default": "swFilletOverFlowType_Default",
    "keep_edge": "swFilletOverFlowType_KeepEdge",
    "keep_surface": "swFilletOverFlowType_KeepSurface",
}


def _byref_i4(init_val: int = 0) -> VARIANT:
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, init_val)


def _byref_val(var: VARIANT) -> int:
    try:
        return int(var.value)
    except Exception:
        return 0


def _get0(obj: Any, attr: str) -> Any:
    """Safely invoke a 0-arg SolidWorks COM method or read a property across CDispatch & early-bound/mock objects."""
    val = getattr(obj, attr)
    if callable(val) and not isinstance(val, (win32com.client.CDispatch, win32com.client.DispatchBaseClass)):
        if type(val).__name__ != "PyIDispatch":
            return val()
    return val


def _as_list(raw: Any) -> list[Any]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return list(raw)
    return [raw]


def _load_swconst_from_tlb(sw_app: Any) -> dict[str, int]:
    consts = dict(FALLBACK_CONSTS)
    exe_path = ""
    try:
        exe_path = str(_get0(sw_app, "GetExecutablePath") or "")
    except Exception:
        exe_path = ""
    tlb_candidates = []
    if exe_path:
        tlb_candidates.append(os.path.join(os.path.dirname(exe_path), "swconst.tlb"))
        tlb_candidates.append(os.path.join(exe_path, "swconst.tlb"))

    tlb_path = next((p for p in tlb_candidates if os.path.isfile(p)), None)
    if not tlb_path:
        return consts

    try:
        tlib = pythoncom.LoadTypeLib(tlb_path)
        count = tlib.GetTypeInfoCount()
        for i in range(count):
            if tlib.GetTypeInfoType(i) != pythoncom.TKIND_ENUM:
                continue
            ti = tlib.GetTypeInfo(i)
            attr = ti.GetTypeAttr()
            for j in range(attr.cVars):
                vd = ti.GetVarDesc(j)
                memid = vd.memid if hasattr(vd, "memid") else vd[0]
                val = getattr(vd, "value", getattr(vd, "lpvarValue", None))
                names = ti.GetNames(memid)
                if names and isinstance(val, int):
                    consts[str(names[0])] = int(val)
    except Exception as exc:
        sys.stderr.write(f"[sw-worker] warning: failed loading swconst.tlb ({tlb_path}): {exc}\n")
    return consts


class _StaTask:
    def __init__(self, action: str, params: dict[str, Any]) -> None:
        self.action = action
        self.params = params
        self.done = threading.Event()
        self.response: dict[str, Any] = {"ok": False, "error": "uninitialized"}


class SolidWorksStaWorker:
    """Single-threaded STA apartment owner for all SolidWorks COM calls."""

    def __init__(self) -> None:
        self._queue: queue.Queue[_StaTask | None] = queue.Queue()
        self._sw: Any = None
        self._swconst: dict[str, int] = dict(FALLBACK_CONSTS)
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="sw-sta-worker", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=10.0)

    def execute(self, action: str, params: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        task = _StaTask(action, params)
        self._queue.put(task)
        if not task.done.wait(timeout=timeout_s):
            return {
                "ok": False,
                "error": f"SolidWorks STA operation '{action}' timed out after {timeout_s}s.",
            }
        return task.response

    def shutdown(self) -> None:
        self._queue.put(None)
        self._thread.join(timeout=3.0)

    def _loop(self) -> None:
        pythoncom.CoInitialize()
        self._thread_id = threading.get_ident()
        self._ready.set()
        try:
            while True:
                task = self._queue.get()
                if task is None:
                    break
                try:
                    res = self._dispatch(task.action, task.params)
                    task.response = {"ok": True, "result": res}
                except Exception as exc:
                    task.response = {
                        "ok": False,
                        "error": str(exc),
                        "traceback": traceback.format_exc(limit=8),
                    }
                finally:
                    task.done.set()
        finally:
            self._sw = None
            pythoncom.CoUninitialize()

    def _ensure_sw(self) -> Any:
        if self._sw is not None:
            try:
                _ = _get0(self._sw, "RevisionNumber")
                return self._sw
            except Exception:
                self._sw = None

        try:
            sw = win32com.client.GetActiveObject("SldWorks.Application")
        except Exception:
            sw = win32com.client.Dispatch("SldWorks.Application")

        try:
            sw.Visible = True
            sw.UserControl = True
        except Exception:
            pass

        self._sw = sw
        self._swconst = _load_swconst_from_tlb(sw)
        return sw

    def _active_doc(self) -> Any:
        sw = self._ensure_sw()
        doc = sw.ActiveDoc
        if doc is None:
            raise RuntimeError("No active SolidWorks document.")
        return doc

    def _doc_info(self, doc: Any, active_doc: Any = None) -> dict[str, Any]:
        dtype = int(_get0(doc, "GetType"))
        title = str(_get0(doc, "GetTitle") or "")
        path = str(_get0(doc, "GetPathName") or "")
        is_active = False
        if active_doc is not None:
            try:
                is_active = (_get0(doc, "GetTitle") == _get0(active_doc, "GetTitle")) and (
                    _get0(doc, "GetPathName") == _get0(active_doc, "GetPathName")
                )
            except Exception:
                is_active = False
        return {
            "title": title,
            "doc_type": DOC_TYPE_NAMES.get(dtype, str(dtype)),
            "path": path,
            "active": is_active,
        }

    def _open_docs_list(self, sw: Any) -> list[Any]:
        return _as_list(_get0(sw, "GetDocuments"))

    def _list_features_internal(self, doc: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        feat = _get0(doc, "FirstFeature")
        while feat is not None:
            name = str(feat.Name or "")
            tname = str(_get0(feat, "GetTypeName2") or "")
            suppressed = False
            try:
                sup_arr = feat.IsSuppressed2(self._swconst["swThisConfiguration"], None)
                suppressed = bool(sup_arr[0]) if isinstance(sup_arr, (list, tuple)) else bool(sup_arr)
            except Exception:
                try:
                    suppressed = bool(_get0(feat, "IsSuppressed"))
                except Exception:
                    suppressed = False

            err_code = 0
            try:
                err_code = int(feat.GetErrorCode2(VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False))[0])
            except Exception:
                try:
                    err_code = int(feat.GetErrorCode2(False))
                except Exception:
                    err_code = 0

            out.append(
                {
                    "name": name,
                    "type_name": tname,
                    "suppressed": suppressed,
                    "error_code": err_code,
                    "has_error": err_code != 0,
                }
            )
            feat = _get0(feat, "GetNextFeature")
        return out

    def _edge_curve_type_name(self, curve: Any) -> str:
        try:
            if _get0(curve, "IsLine"):
                return "line"
            if _get0(curve, "IsCircle"):
                return "circle"
            if _get0(curve, "IsEllipse"):
                return "ellipse"
            if _get0(curve, "IsBcurve"):
                return "bspline"
        except Exception:
            pass
        try:
            return f"curve_{int(_get0(curve, 'Identity'))}"
        except Exception:
            return "unknown"

    def _surface_type_name(self, surf: Any) -> str:
        try:
            if _get0(surf, "IsPlane"):
                return "plane"
            if _get0(surf, "IsCylinder"):
                return "cylinder"
            if _get0(surf, "IsCone"):
                return "cone"
            if _get0(surf, "IsSphere"):
                return "sphere"
            if _get0(surf, "IsTorus"):
                return "torus"
        except Exception:
            pass
        try:
            return f"surface_{int(_get0(surf, 'Identity'))}"
        except Exception:
            return "unknown"

    def _edge_endpoints_and_length_mm(self, edge: Any) -> tuple[list[float], list[float], list[float], float]:
        curve = _get0(edge, "GetCurve")
        # ICurveParamData / GetCurveParams3 or Evaluate2
        u_min = 0.0
        u_max = 1.0
        try:
            cp = _get0(edge, "GetCurveParams2")
            # [x0,y0,z0, x1,y1,z1, umin, umax, ...]
            if cp and len(cp) >= 8:
                u_min = float(cp[6])
                u_max = float(cp[7])
        except Exception:
            try:
                params = _get0(edge, "GetCurveParams3")
                if params is not None:
                    u_min = float(params.UMinValue)
                    u_max = float(params.UMaxValue)
            except Exception:
                pass

        def _eval_pt(u: float) -> list[float]:
            ev = edge.Evaluate2(u, 0)
            return [round(float(ev[0]) * M_TO_MM, 6), round(float(ev[1]) * M_TO_MM, 6), round(float(ev[2]) * M_TO_MM, 6)]

        p_start = _eval_pt(u_min)
        p_mid = _eval_pt(0.5 * (u_min + u_max))
        p_end = _eval_pt(u_max)
        length_m = float(curve.GetLength3(u_min, u_max))
        return p_start, p_mid, p_end, round(length_m * M_TO_MM, 6)

    def _inspect_body_internal(self, doc: Any, include_edges: bool = True, max_edges: int = 500) -> dict[str, Any]:
        if int(_get0(doc, "GetType")) != self._swconst["swDocPART"]:
            raise RuntimeError("inspect_body requires an active Part document.")
        bodies = _as_list(doc.GetBodies2(self._swconst["swSolidBody"], True))
        out_bodies: list[dict[str, Any]] = []

        for b_idx, body in enumerate(bodies, start=1):
            faces = _as_list(_get0(body, "GetFaces"))
            edges = _as_list(_get0(body, "GetEdges"))
            bbox_raw = _get0(body, "GetBodyBox")
            bbox_mm = [round(float(v) * M_TO_MM, 6) for v in bbox_raw]

            vol_mm3 = None
            area_mm2 = None
            com_mm = None
            try:
                mp = body.GetMassProperties(1.0)
                if mp and len(mp) >= 5:
                    com_mm = [round(float(mp[0]) * M_TO_MM, 6), round(float(mp[1]) * M_TO_MM, 6), round(float(mp[2]) * M_TO_MM, 6)]
                    vol_mm3 = round(float(mp[3]) * (M_TO_MM ** 3), 6)
                    area_mm2 = round(float(mp[4]) * (M_TO_MM ** 2), 6)
            except Exception:
                pass

            edge_items: list[dict[str, Any]] = []
            if include_edges:
                for e_idx, edge in enumerate(edges[:max_edges], start=1):
                    p0, pm, p1, length_mm = self._edge_endpoints_and_length_mm(edge)
                    adj_types: list[str] = []
                    try:
                        adj = _as_list(_get0(edge, "GetTwoAdjacentFaces2"))
                        for f in adj:
                            if f is not None:
                                adj_types.append(self._surface_type_name(_get0(f, "GetSurface")))
                    except Exception:
                        pass
                    edge_items.append(
                        {
                            "index": e_idx,
                            "curve_type": self._edge_curve_type_name(_get0(edge, "GetCurve")),
                            "start_mm": p0,
                            "mid_mm": pm,
                            "end_mm": p1,
                            "length_mm": length_mm,
                            "adjacent_faces": adj_types,
                        }
                    )

            out_bodies.append(
                {
                    "index": b_idx,
                    "name": str(body.Name or f"Body{b_idx}"),
                    "volume_mm3": vol_mm3,
                    "surface_area_mm2": area_mm2,
                    "center_of_mass_mm": com_mm,
                    "bbox_mm": {
                        "xmin": bbox_mm[0],
                        "ymin": bbox_mm[1],
                        "zmin": bbox_mm[2],
                        "xmax": bbox_mm[3],
                        "ymax": bbox_mm[4],
                        "zmax": bbox_mm[5],
                    },
                    "face_count": len(faces),
                    "edge_count": len(edges),
                    "edges": edge_items,
                }
            )

        return {"body_count": len(out_bodies), "bodies": out_bodies}

    def _all_edges(self, doc: Any) -> list[Any]:
        bodies = _as_list(doc.GetBodies2(self._swconst["swSolidBody"], True))
        edges: list[Any] = []
        for body in bodies:
            edges.extend(_as_list(_get0(body, "GetEdges")))
        return edges

    def _dist_point_to_edge_mm(self, edge: Any, pt_mm: list[float]) -> float:
        pt_m = [float(pt_mm[0]) * MM_TO_M, float(pt_mm[1]) * MM_TO_M, float(pt_mm[2]) * MM_TO_M]
        closest = edge.GetClosestPointOn(pt_m[0], pt_m[1], pt_m[2])
        dx = (float(closest[0]) - pt_m[0]) * M_TO_MM
        dy = (float(closest[1]) - pt_m[1]) * M_TO_MM
        dz = (float(closest[2]) - pt_m[2]) * M_TO_MM
        return math.sqrt(dx * dx + dy * dy + dz * dz)

    def _select_edges(self, doc: Any, edge_points: list[list[float]] | None, edge_indices: list[int] | None) -> list[int]:
        all_edges = self._all_edges(doc)
        if not all_edges:
            raise RuntimeError("No edges found on solid bodies.")

        chosen_indices: list[int] = []
        if edge_indices:
            for idx in edge_indices:
                if idx < 1 or idx > len(all_edges):
                    raise ValueError(f"Edge index {idx} out of range 1..{len(all_edges)}")
                if idx not in chosen_indices:
                    chosen_indices.append(idx)

        if edge_points:
            for pt in edge_points:
                best_idx = None
                best_dist = float("inf")
                for idx, edge in enumerate(all_edges, start=1):
                    d = self._dist_point_to_edge_mm(edge, pt)
                    if d < best_dist:
                        best_dist = d
                        best_idx = idx
                if best_idx is None:
                    raise RuntimeError(f"Failed to match edge near point {pt}")
                if best_idx not in chosen_indices:
                    chosen_indices.append(best_idx)

        if not chosen_indices:
            raise ValueError("Provide edge_points and/or edge_indices.")

        doc.ClearSelection2(True)
        sel_mgr = doc.SelectionManager
        sel_data = _get0(sel_mgr, "CreateSelectData")
        sel_data.Mark = 1

        for idx in chosen_indices:
            ent = all_edges[idx - 1]
            ok = bool(ent.Select4(True, sel_data))
            if not ok:
                raise RuntimeError(f"Failed to select edge index {idx} via IEntity.Select4.")

        return chosen_indices

    def _iter_features_with_subfeatures(self, doc: Any) -> list[tuple[Any, str | None]]:
        items: list[tuple[Any, str | None]] = []
        feat = _get0(doc, "FirstFeature")
        while feat is not None:
            fname = str(feat.Name or "")
            items.append((feat, None))
            try:
                sub = _get0(feat, "GetFirstSubFeature")
                while sub is not None:
                    items.append((sub, fname))
                    sub = _get0(sub, "GetNextSubFeature")
            except Exception:
                pass
            feat = _get0(feat, "GetNextFeature")
        return items

    def _collect_dimensions(self, doc: Any, feature_filter: str | None = None) -> list[dict[str, Any]]:
        dims: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        driving_code = self._swconst.get("swDimensionDriving", 1)
        driven_code = self._swconst.get("swDimensionDriven", 2)

        for feat, parent_name in self._iter_features_with_subfeatures(doc):
            fname = str(feat.Name or "")
            if feature_filter and fname != feature_filter and parent_name != feature_filter:
                continue
            disp_dim = _get0(feat, "GetFirstDisplayDimension")
            while disp_dim is not None:
                dim = disp_dim.GetDimension2(0)
                if dim is not None:
                    full_name = str(dim.FullName or "")
                    dedup_key = (full_name, fname)
                    if dedup_key not in seen:
                        seen.add(dedup_key)
                        dim_type = int(_get0(dim, "GetType"))
                        # swDimensionType: 1 = angular (radians in SystemValue), 0/2 = linear (meters in SystemValue)
                        raw_val = float(dim.SystemValue)
                        if dim_type == 1:
                            val = round(math.degrees(raw_val), 6)
                            unit = "deg"
                        else:
                            val = round(raw_val * M_TO_MM, 6)
                            unit = "mm"

                        driven_state = "unknown"
                        is_driving = True
                        try:
                            st = int(dim.DrivenState)
                            if st == driving_code:
                                driven_state = "driving"
                                is_driving = True
                            elif st == driven_code:
                                driven_state = "driven"
                                is_driving = False
                        except Exception:
                            pass

                        dims.append(
                            {
                                "full_name": full_name,
                                "name": str(dim.Name or ""),
                                "feature_name": fname,
                                "parent_feature": parent_name,
                                "value": val,
                                "unit": unit,
                                "driven_state": driven_state,
                                "is_driving": is_driving,
                            }
                        )
                disp_dim = feat.GetNextDisplayDimension(disp_dim)
        return dims

    def _rebuild_and_report(self, doc: Any) -> dict[str, Any]:
        rebuilt = bool(doc.ForceRebuild3(False))
        features = self._list_features_internal(doc)
        errors = [f for f in features if f["has_error"]]
        body_summary = None
        if int(_get0(doc, "GetType")) == self._swconst["swDocPART"]:
            body_summary = self._inspect_body_internal(doc, include_edges=False)
        return {
            "rebuilt": rebuilt,
            "error_count": len(errors),
            "feature_errors": errors,
            "body_summary": body_summary,
        }

    def _dispatch(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        sw = self._ensure_sw()

        if action == "version":
            docs = self._open_docs_list(sw)
            active = sw.ActiveDoc
            return {
                "revision": str(_get0(sw, "RevisionNumber") or ""),
                "executable": str(_get0(sw, "GetExecutablePath") or ""),
                "open_document_count": len(docs),
                "active_document": self._doc_info(active, active) if active is not None else None,
                "sta_thread_id": self._thread_id,
                "swconst_count": len(self._swconst),
            }

        if action == "list_documents":
            active = sw.ActiveDoc
            docs = [self._doc_info(d, active) for d in self._open_docs_list(sw)]
            return {"count": len(docs), "documents": docs}

        if action == "open_file":
            os.makedirs(STAGE_DIR, exist_ok=True)
            if params.get("file_b64"):
                fname = os.path.basename(str(params.get("filename") or "model.step"))
                target_path = os.path.join(STAGE_DIR, fname)
                with open(target_path, "wb") as fh:
                    fh.write(base64.b64decode(params["file_b64"]))
            else:
                target_path = os.path.abspath(str(params["remote_path"]))
                if not os.path.isfile(target_path):
                    raise FileNotFoundError(f"Remote file not found on Windows: {target_path}")

            ext = os.path.splitext(target_path)[1].lower()
            silent = bool(params.get("silent", True))
            err_ref = _byref_i4(0)
            warn_ref = _byref_i4(0)

            if ext in (".sldprt", ".sldasm", ".slddrw"):
                doc_type = {".sldprt": 1, ".sldasm": 2, ".slddrw": 3}[ext]
                opts = self._swconst["swOpenDocOptions_Silent"] if silent else 0
                doc = sw.OpenDoc6(target_path, doc_type, opts, "", err_ref, warn_ref)
                err_code = _byref_val(err_ref)
                warn_code = _byref_val(warn_ref)
            else:
                imp_data = sw.GetImportFileData(target_path)
                doc = sw.LoadFile4(target_path, "", imp_data, err_ref)
                err_code = _byref_val(err_ref)
                warn_code = 0

            if doc is None:
                raise RuntimeError(f"SolidWorks failed to open '{target_path}' (errors={err_code}, warnings={warn_code}).")

            try:
                sw.ActivateDoc3(_get0(doc, "GetTitle"), True, 0, _byref_i4(0))
            except Exception:
                pass

            return {
                "opened_path": target_path,
                "errors": err_code,
                "warnings": warn_code,
                "document": self._doc_info(doc, sw.ActiveDoc),
            }

        if action == "close_document":
            title = params.get("title")
            if title:
                target = None
                for d in self._open_docs_list(sw):
                    if _get0(d, "GetTitle") == title or _get0(d, "GetPathName") == title:
                        target = d
                        break
                if target is None:
                    raise RuntimeError(f"Open document not found: {title}")
            else:
                target = self._active_doc()

            doc_title = str(_get0(target, "GetTitle") or "")
            if params.get("save"):
                target.Save3(self._swconst["swSaveAsOptions_Silent"], _byref_i4(0), _byref_i4(0))
            sw.QuitDoc(doc_title)
            return {"closed": doc_title}

        if action == "export_file":
            doc = self._active_doc()
            fmt = str(params["format"]).lower()
            ext_map = {"step": ".step", "x_t": ".x_t", "sldprt": ".SLDPRT", "stl": ".stl"}
            if fmt not in ext_map:
                raise ValueError(f"Unsupported export format: {fmt}")

            os.makedirs(STAGE_DIR, exist_ok=True)
            remote_path = params.get("remote_path")
            if remote_path:
                out_path = os.path.abspath(str(remote_path))
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
            else:
                out_path = os.path.join(STAGE_DIR, f"sw_export_{os.getpid()}{ext_map[fmt]}")

            err_ref = _byref_i4(0)
            warn_ref = _byref_i4(0)
            ok = bool(
                doc.Extension.SaveAs3(
                    out_path,
                    self._swconst["swSaveAsCurrentVersion"],
                    self._swconst["swSaveAsOptions_Silent"],
                    None,
                    None,
                    err_ref,
                    warn_ref,
                )
            )
            if not ok or not os.path.isfile(out_path):
                raise RuntimeError(
                    f"SaveAs3 failed for '{out_path}' (errors={_byref_val(err_ref)}, warnings={_byref_val(warn_ref)})."
                )

            res: dict[str, Any] = {
                "remote_path": out_path,
                "format": fmt,
                "errors": _byref_val(err_ref),
                "warnings": _byref_val(warn_ref),
            }
            if params.get("return_bytes"):
                with open(out_path, "rb") as fh:
                    res["file_b64"] = base64.b64encode(fh.read()).decode("ascii")
            return res

        if action == "screenshot":
            doc = self._active_doc()
            view = params.get("view")
            if view:
                vkey = str(view).lower()
                if vkey in VIEW_MAP:
                    doc.ShowNamedView2("", VIEW_MAP[vkey])
                _get0(doc, "ViewZoomtofit2")

            width = int(params.get("width") or 1280)
            height = int(params.get("height") or 800)
            os.makedirs(STAGE_DIR, exist_ok=True)
            bmp_path = os.path.join(STAGE_DIR, f"sw_view_{os.getpid()}.bmp")
            if not bool(doc.SaveBMP(bmp_path, width, height)) or not os.path.isfile(bmp_path):
                raise RuntimeError("SolidWorks SaveBMP failed.")
            with open(bmp_path, "rb") as fh:
                raw = fh.read()
            return {
                "width": width,
                "height": height,
                "view": view,
                "image_format": "bmp",
                "image_b64": base64.b64encode(raw).decode("ascii"),
            }

        if action == "list_features":
            doc = self._active_doc()
            feats = self._list_features_internal(doc)
            return {"count": len(feats), "features": feats}

        if action == "list_dimensions":
            doc = self._active_doc()
            dims = self._collect_dimensions(doc, params.get("feature_name"))
            return {"count": len(dims), "dimensions": dims}

        if action == "set_dimension":
            doc = self._active_doc()
            updates: dict[str, float] = {}
            if params.get("dimensions"):
                for k, v in dict(params["dimensions"]).items():
                    updates[str(k)] = float(v)
            if params.get("name") is not None and params.get("value") is not None:
                updates[str(params["name"])] = float(params["value"])
            if not updates:
                raise ValueError("Provide 'name'+'value' or 'dimensions' dict.")

            config_scope = str(params.get("config_scope") or "this").lower()
            if config_scope == "this":
                scope_val = self._swconst["swThisConfiguration"]
            elif config_scope == "all":
                scope_val = self._swconst["swAllConfiguration"]
            else:
                raise ValueError(f"Unsupported config_scope: {config_scope}")

            driven_code = self._swconst.get("swDimensionDriven", 2)
            ok_code = self._swconst.get("swSetValue_Successful", 0)
            applied: dict[str, dict[str, Any]] = {}
            for dname, target_val in updates.items():
                dim = doc.Parameter(dname)
                if dim is None:
                    raise RuntimeError(f"Dimension not found: {dname}")
                try:
                    if int(dim.DrivenState) == driven_code:
                        raise RuntimeError(f"Dimension '{dname}' is a driven/reference dimension and cannot be modified.")
                except RuntimeError:
                    raise
                except Exception:
                    pass

                dim_type = int(_get0(dim, "GetType"))
                if dim_type == 1:
                    sys_val = math.radians(target_val)
                    unit = "deg"
                else:
                    sys_val = target_val * MM_TO_M
                    unit = "mm"
                rc = int(dim.SetSystemValue3(sys_val, scope_val, None))
                if rc != ok_code:
                    raise RuntimeError(f"SetSystemValue3 failed for '{dname}' with status code {rc}.")
                applied[dname] = {
                    "value": target_val,
                    "unit": unit,
                    "config_scope": config_scope,
                    "status_code": rc,
                }

            res: dict[str, Any] = {"updated": applied}
            if params.get("rebuild", True):
                res.update(self._rebuild_and_report(doc))
            return res

        if action == "configurations":
            doc = self._active_doc()
            sub_action = str(params.get("action") or "list").lower()
            cfg_mgr = doc.ConfigurationManager

            def _cfg_names() -> list[str]:
                return [str(c) for c in _as_list(_get0(doc, "GetConfigurationNames"))]

            def _active_cfg_name() -> str:
                ac = cfg_mgr.ActiveConfiguration
                return str(ac.Name or "") if ac is not None else ""

            if sub_action == "list":
                return {"active": _active_cfg_name(), "configurations": _cfg_names()}

            if sub_action == "switch":
                cname = str(params.get("name") or "")
                if not cname:
                    raise ValueError("Missing 'name' for configurations switch.")
                if not bool(doc.ShowConfiguration2(cname)):
                    raise RuntimeError(f"Failed to switch configuration to '{cname}'.")
                res = {"active": _active_cfg_name(), "configurations": _cfg_names()}
                res.update(self._rebuild_and_report(doc))
                return res

            if sub_action == "create":
                cname = str(params.get("name") or "")
                if not cname:
                    raise ValueError("Missing 'name' for configurations create.")
                comment = str(params.get("comment") or "")
                parent_name = str(params.get("parent_name") or "")
                activate = bool(params.get("activate", True))
                try:
                    new_cfg = cfg_mgr.AddConfiguration2(cname, comment, "", 0, parent_name, "")
                except Exception:
                    new_cfg = cfg_mgr.AddConfiguration(cname, comment, "", 0, parent_name, "")
                if new_cfg is None:
                    raise RuntimeError(f"Failed to create configuration '{cname}'.")
                if activate:
                    doc.ShowConfiguration2(cname)
                return {"created": cname, "active": _active_cfg_name(), "configurations": _cfg_names()}

            if sub_action == "delete":
                cname = str(params.get("name") or "")
                if not cname:
                    raise ValueError("Missing 'name' for configurations delete.")
                if not bool(doc.DeleteConfiguration2(cname)):
                    raise RuntimeError(f"Failed to delete configuration '{cname}'.")
                return {"deleted": cname, "active": _active_cfg_name(), "configurations": _cfg_names()}

            raise ValueError(f"Unsupported configurations action: {sub_action}")

        if action == "rebuild":
            doc = self._active_doc()
            return self._rebuild_and_report(doc)

        if action == "inspect_body":
            doc = self._active_doc()
            return self._inspect_body_internal(
                doc,
                include_edges=bool(params.get("include_edges", True)),
                max_edges=int(params.get("max_edges") or 500),
            )

        if action == "create_fillet":
            doc = self._active_doc()
            radius_mm = float(params["radius_mm"])
            overflow_key = str(params.get("overflow_type") or "default").lower()
            if overflow_key not in OVERFLOW_MAP:
                raise ValueError(f"Unsupported overflow_type: {overflow_key}")
            overflow_val = self._swconst[OVERFLOW_MAP[overflow_key]]

            selected_indices = self._select_edges(
                doc,
                params.get("edge_points"),
                params.get("edge_indices"),
            )

            fm = doc.FeatureManager
            if "swFmFillet" not in self._swconst:
                raise RuntimeError("swFmFillet constant not found in swconst.tlb.")
            fdata = fm.CreateDefinition(self._swconst["swFmFillet"])
            if fdata is None:
                raise RuntimeError("FeatureManager.CreateDefinition(swFmFillet) returned None.")

            fdata.Initialize(self._swconst.get("swConstRadiusFillet", 0))
            fdata.DefaultRadius = radius_mm * MM_TO_M
            fdata.OverflowType = overflow_val
            fdata.PropagateToTangentFaces = bool(params.get("tangent_propagation", False))
            try:
                fdata.KeepFeatures = bool(params.get("keep_features", True))
            except Exception:
                pass

            feat = fm.CreateFeature(fdata)
            doc.ClearSelection2(True)
            if feat is None:
                raise RuntimeError(
                    f"CreateFeature(fillet) returned None (radius_mm={radius_mm}, overflow={overflow_key}, edges={selected_indices})."
                )
            if params.get("name"):
                try:
                    feat.Name = str(params["name"])
                except Exception:
                    pass

            report = self._rebuild_and_report(doc)
            report["feature_name"] = str(feat.Name or "")
            report["selected_edge_indices"] = selected_indices
            report["radius_mm"] = radius_mm
            report["overflow_type"] = overflow_key
            return report

        if action == "modify_fillet":
            doc = self._active_doc()
            fname = str(params["feature_name"])
            feat = doc.FeatureByName(fname)
            if feat is None:
                raise RuntimeError(f"Feature not found: {fname}")

            if params.get("delete"):
                doc.ClearSelection2(True)
                feat.Select2(False, 0)
                ok = bool(doc.Extension.DeleteSelection2(0))
                if not ok:
                    raise RuntimeError(f"Failed to delete feature: {fname}")
                report = self._rebuild_and_report(doc)
                report["deleted"] = fname
                return report

            if params.get("suppress") is not None:
                sup_flag = (
                    self._swconst["swFeatureSuppression_Suppress"]
                    if bool(params["suppress"])
                    else self._swconst["swFeatureSuppression_UnSuppress"]
                )
                feat.SetSuppression2(sup_flag, self._swconst["swThisConfiguration"], None)

            if params.get("radius_mm") is not None or params.get("overflow_type") is not None:
                fdata = _get0(feat, "GetDefinition")
                if fdata is None:
                    raise RuntimeError(f"GetDefinition() returned None for {fname}")
                if not bool(fdata.AccessSelections(doc, None)):
                    raise RuntimeError(f"AccessSelections() failed for {fname}")
                try:
                    if params.get("radius_mm") is not None:
                        fdata.DefaultRadius = float(params["radius_mm"]) * MM_TO_M
                    if params.get("overflow_type") is not None:
                        okey = str(params["overflow_type"]).lower()
                        if okey not in OVERFLOW_MAP:
                            raise ValueError(f"Unsupported overflow_type: {okey}")
                        fdata.OverflowType = self._swconst[OVERFLOW_MAP[okey]]
                    if not bool(feat.ModifyDefinition(fdata, doc, None)):
                        raise RuntimeError(f"ModifyDefinition() returned False for {fname}")
                except Exception:
                    try:
                        _get0(fdata, "ReleaseSelectionAccess")
                    except Exception:
                        pass
                    raise

            report = self._rebuild_and_report(doc)
            report["feature_name"] = fname
            return report

        if action == "run_python":
            code = str(params["code"])
            doc = sw.ActiveDoc
            ns: dict[str, Any] = {
                "sw": sw,
                "doc": doc,
                "swconst": self._swconst,
                "helpers": {
                    "byref_i4": _byref_i4,
                    "byref_val": _byref_val,
                    "get0": _get0,
                    "as_list": _as_list,
                    "mm_to_m": MM_TO_M,
                    "m_to_mm": M_TO_MM,
                },
                "result": None,
            }
            exec(compile(code, "<sw_mcp_run_python>", "exec"), ns, ns)
            return {"result": ns.get("result")}

        raise ValueError(f"Unknown action: {action}")


def make_handler(worker: SolidWorksStaWorker, token: str):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write(f"[sw-worker] {self.address_string()} - {fmt % args}\n")

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send_json(
                    200,
                    {"ok": True, "service": "solidworks-com-worker", "host": socket.gethostname()},
                )
                return
            self._send_json(404, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:
            if self.path != "/rpc":
                self._send_json(404, {"ok": False, "error": "Not found"})
                return

            if token:
                auth = self.headers.get("Authorization", "")
                expected = f"Bearer {token}"
                if not hmac.compare_digest(auth, expected):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return

            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"ok": False, "error": "Invalid Content-Length"})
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

            res = worker.execute(action, params, timeout_s)
            self._send_json(200, res)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="SolidWorks 2026 COM STA HTTP Worker")
    parser.add_argument("--host", default=os.environ.get("SW_WORKER_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("SW_WORKER_PORT", "7879")))
    parser.add_argument("--token", default=os.environ.get("SW_WORKER_TOKEN", ""))
    args = parser.parse_args()

    worker = SolidWorksStaWorker()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(worker, args.token))
    print(f"[sw-worker] listening on http://{args.host}:{args.port} (auth={'on' if args.token else 'off'})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        worker.shutdown()


if __name__ == "__main__":
    main()
