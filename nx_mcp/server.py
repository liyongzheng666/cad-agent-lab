#!/usr/bin/env python3
"""MCP stdio bridge for controlling remote Siemens NX 2606 over Tailscale HTTP (Keep-Alive)."""

from __future__ import annotations

import base64
import http.client
import json
import os
import sys
import tempfile
import urllib.parse
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")
PROTOCOL_VERSION = "2024-11-05"
DEFAULT_TIMEOUT_S = 60.0
MAX_TIMEOUT_S = 300.0

_TIMEOUT_PROP = {
    "type": "number",
    "description": "Optional execution timeout in seconds (default 60, max 300).",
}


def _schema(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    merged = dict(props)
    merged["timeout_s"] = _TIMEOUT_PROP
    out: dict[str, Any] = {"type": "object", "properties": merged}
    if required:
        out["required"] = required
    return out


TOOLS: list[dict[str, Any]] = [
    {
        "name": "version",
        "description": "Check connection to the remote Windows NX 2606 worker, NX release, mode (headless/gui), Python runtime, and active part.",
        "inputSchema": _schema({}),
    },
    {
        "name": "list_documents",
        "description": "List all currently open parts in the NX 2606 session (leaf, full_path, tag, is_work, is_display).",
        "inputSchema": _schema({}),
    },
    {
        "name": "open_file",
        "description": "Open or import a CAD file (.step/.stp, .x_t/.x_b, .prt) into NX 2606. Provide local_path (Mac file uploaded to Windows) or remote_path (path on Windows).",
        "inputSchema": _schema(
            {
                "local_path": {"type": "string", "description": "Local file path on Mac to upload and open/import."},
                "remote_path": {"type": "string", "description": "File path already residing on the Windows machine."},
                "close_existing": {"type": "boolean", "description": "Close all previously open parts before opening (default false)."},
                "simplify_geometry": {"type": "boolean", "description": "Simplify geometry during STEP import (default false)."},
            }
        ),
    },
    {
        "name": "close_document",
        "description": "Close the active work part, a named part, or all open parts without saving.",
        "inputSchema": _schema(
            {
                "name": {"type": "string", "description": "Optional part leaf name or full path to close (default active work part)."},
                "close_all": {"type": "boolean", "description": "Close all open parts in session (default false)."},
            }
        ),
    },
    {
        "name": "export_file",
        "description": "Export the active NX part to STEP (AP214/AP242), Parasolid (.x_t), native .prt, or STL, saving to local_path (Mac) and/or remote_path (Windows).",
        "inputSchema": _schema(
            {
                "format": {"type": "string", "enum": ["step", "step214", "step242", "x_t", "prt", "stl"]},
                "local_path": {"type": "string", "description": "Destination file path on Mac."},
                "remote_path": {"type": "string", "description": "Optional destination file path on Windows."},
                "include_sheets": {"type": "boolean", "description": "Include sheet bodies in export (useful for FaceBlend no_trim autopsy, default false)."},
            },
            required=["format"],
        ),
    },
    {
        "name": "inspect_body",
        "description": "Inspect solid (and optionally sheet) bodies in the active NX part: volume (mm^3), surface area (mm^2), COM, bbox (mm), face/edge counts, and per-edge geometric fingerprints.",
        "inputSchema": _schema(
            {
                "include_edges": {"type": "boolean", "description": "Include per-edge coordinate fingerprints (default true)."},
                "include_sheets": {"type": "boolean", "description": "Include sheet bodies alongside solid bodies (default false)."},
                "max_edges": {"type": "integer", "description": "Maximum number of edges to return per body (default 500)."},
            }
        ),
    },
    {
        "name": "list_features",
        "description": "List features in the active NX part along with session Update.ErrorList entries.",
        "inputSchema": _schema({}),
    },
    {
        "name": "create_edge_blend",
        "description": "Create an NX EdgeBlend feature on edges selected by 3D mm points or 1-based indices, returning standardized 5-state diagnostics (OK/WARN_OK/REFUSED/SILENT_NOOP), exact NXException error code, and volume/topology delta.",
        "inputSchema": _schema(
            {
                "radius_mm": {"type": "number", "description": "Constant blend radius in mm."},
                "edge_points": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "description": "3D points [x, y, z] in mm near target edges (closest edge per point is selected).",
                },
                "edge_indices": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "1-based edge indices matching inspect_body output.",
                },
                "cliff_edge_points": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "description": "Optional 3D mm points near explicit cliff edges (EdgeBlendBuilder.CliffEdges).",
                },
                "cliff_edge_indices": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Optional 1-based indices for explicit cliff edges.",
                },
                "overflow_option": {
                    "type": "string",
                    "enum": [
                        "default",
                        "roll_over",
                        "any_convexity_roll_over",
                        "different_convexity_roll_over",
                        "maintain_and_intersect",
                        "maintain_blend_and_move_sharp",
                        "move_sharp_and_maintain_blend",
                        "preserve_shape",
                    ],
                    "description": "EdgeBlendBuilder overlap/overflow behavior (default 'default').",
                },
                "blend_order": {
                    "type": "string",
                    "enum": ["convex_first", "concave_first"],
                    "description": "Order of blending (default 'convex_first').",
                },
                "tangent_propagation": {"type": "boolean", "description": "Propagate along tangent edges (default false)."},
                "tolerance_mm": {"type": "number", "description": "Modeling tolerance in mm (default 0.01)."},
                "remove_self_intersection": {"type": "boolean", "description": "Remove self-intersections (default true)."},
                "patch_complex_geometry": {"type": "boolean", "description": "Patch complex geometry areas (default true)."},
                "limit_failing_areas": {"type": "boolean", "description": "Limit failing areas (default false)."},
                "rollback_on_fail": {"type": "boolean", "description": "Rollback via UndoMark when REFUSED (default true)."},
                "dry_run": {"type": "boolean", "description": "Test blend, capture delta/status, then UndoToMark immediately (default false)."},
            },
            required=["radius_mm"],
        ),
    },
    {
        "name": "bisect_edge_blend_radius",
        "description": "Fast in-memory binary search for the critical failure radius R_max on target edges using NX UndoMark rollback in a single RPC call.",
        "inputSchema": _schema(
            {
                "r_min_mm": {"type": "number", "description": "Lower radius bound in mm (expected to succeed)."},
                "r_max_mm": {"type": "number", "description": "Upper radius bound in mm (expected to fail)."},
                "tol_mm": {"type": "number", "description": "Target bracket precision in mm (default 0.05)."},
                "max_iters": {"type": "integer", "description": "Maximum bisection iterations (default 12, max 25)."},
                "edge_points": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "description": "3D points [x, y, z] in mm near target edges.",
                },
                "edge_indices": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "1-based edge indices matching inspect_body output.",
                },
                "overflow_option": {
                    "type": "string",
                    "enum": [
                        "default",
                        "roll_over",
                        "any_convexity_roll_over",
                        "different_convexity_roll_over",
                        "maintain_and_intersect",
                        "maintain_blend_and_move_sharp",
                        "move_sharp_and_maintain_blend",
                        "preserve_shape",
                    ],
                },
                "tolerance_mm": {"type": "number"},
            },
            required=["r_min_mm", "r_max_mm"],
        ),
    },
    {
        "name": "create_face_blend",
        "description": "Create an NX FaceBlend feature (defaults to trim_option='no_trim' to emit raw untrimmed sheet body for failure autopsy when EdgeBlend fails during trimming/capping).",
        "inputSchema": _schema(
            {
                "radius_mm": {"type": "number", "description": "Constant face blend radius in mm."},
                "face_points_1": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "description": "3D points [x, y, z] in mm near Face Set 1.",
                },
                "face_indices_1": {"type": "array", "items": {"type": "integer"}, "description": "1-based face indices for Face Set 1."},
                "face_points_2": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "description": "3D points [x, y, z] in mm near Face Set 2.",
                },
                "face_indices_2": {"type": "array", "items": {"type": "integer"}, "description": "1-based face indices for Face Set 2."},
                "trim_option": {
                    "type": "string",
                    "enum": ["no_trim", "trim_input", "trim_all"],
                    "description": "Trimming mode (default 'no_trim' for sheet-body preview/autopsy).",
                },
                "reverse_normal_1": {"type": "boolean", "description": "Flip Face Set 1 normal (default false)."},
                "reverse_normal_2": {"type": "boolean", "description": "Flip Face Set 2 normal (default false)."},
                "tolerance_mm": {"type": "number", "description": "Modeling tolerance in mm (default 0.01)."},
                "rollback_on_fail": {"type": "boolean", "description": "Rollback via UndoMark on failure (default true)."},
            },
            required=["radius_mm"],
        ),
    },
    {
        "name": "create_chamfer",
        "description": "Create an NX Chamfer feature (symmetric, two_offsets, or offset_and_angle) on edges selected by 3D mm points or 1-based indices, returning standardized 5-state diagnostics and delta.",
        "inputSchema": _schema(
            {
                "distance1_mm": {"type": "number", "description": "Primary chamfer offset distance in mm."},
                "distance2_mm": {"type": "number", "description": "Second offset distance in mm (used when mode='two_offsets')."},
                "angle_deg": {"type": "number", "description": "Chamfer angle in degrees (used when mode='offset_and_angle', default 45)."},
                "mode": {
                    "type": "string",
                    "enum": ["symmetric", "two_offsets", "offset_and_angle"],
                    "description": "Chamfer parameterization (default 'symmetric').",
                },
                "offset_method": {
                    "type": "string",
                    "enum": ["edges_along_faces", "faces_and_trim"],
                    "description": "Chamfer offset computation method (default 'edges_along_faces').",
                },
                "reverse_offsets": {"type": "boolean", "description": "Flip asymmetric offset/angle direction (default false)."},
                "edge_points": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "description": "3D mm points near target edges.",
                },
                "edge_indices": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "1-based edge indices matching inspect_body output.",
                },
                "tangent_propagation": {"type": "boolean", "description": "Propagate along tangent edges (default false)."},
                "tolerance_mm": {"type": "number", "description": "Modeling tolerance in mm (default 0.01)."},
                "rollback_on_fail": {"type": "boolean", "description": "Rollback via UndoMark on failure (default true)."},
                "dry_run": {"type": "boolean", "description": "Evaluate delta/status then rollback via UndoMark (default false)."},
            },
            required=["distance1_mm"],
        ),
    },
    {
        "name": "modify_feature",
        "description": "Suppress, unsuppress, or delete an existing NX feature by name.",
        "inputSchema": _schema(
            {
                "feature_name": {"type": "string", "description": "Exact feature name from list_features or create_*."},
                "action": {
                    "type": "string",
                    "enum": ["suppress", "unsuppress", "delete"],
                    "description": "Modification action (default 'delete').",
                },
            },
            required=["feature_name"],
        ),
    },
    {
        "name": "undo_mark",
        "description": "Manage NX session UndoMarks for instantaneous in-memory snapshot and rollback (list/set/undo_to/delete).",
        "inputSchema": _schema(
            {
                "action": {"type": "string", "enum": ["list", "set", "undo_to", "delete"], "description": "Operation (default 'list')."},
                "name": {"type": "string", "description": "Logical mark name (default 'default')."},
                "delete_after": {"type": "boolean", "description": "Delete mark after undo_to (default false)."},
            }
        ),
    },
    {
        "name": "get_tess_triangles",
        "description": "Extract lightweight tessellated triangles via UFSession.Facet without STEP translation (works in headless mode).",
        "inputSchema": _schema(
            {
                "surface_dist_tol_mm": {"type": "number", "description": "Optional facet surface distance tolerance in mm."},
                "include_sheets": {"type": "boolean", "description": "Include sheet bodies (default false)."},
                "max_triangles": {"type": "integer", "description": "Maximum triangles to return (default 50000)."},
            }
        ),
    },
    {
        "name": "screenshot",
        "description": "Capture a viewport PNG screenshot from NX 2606 (requires GUI mode start_gui_bridge.py; returns clear guidance in headless mode).",
        "inputSchema": _schema(
            {
                "local_path": {"type": "string", "description": "Output PNG file path on Mac (optional; defaults to a temp PNG)."},
            }
        ),
    },
    {
        "name": "run_python",
        "description": "Execute arbitrary Python inside the NX 2606 main thread with `session`, `uf`, `work_part`, `NXOpen`, `NXOpen_UF`, `NXOpen_Features`, and `helpers` in scope; assign `result` to return JSON data.",
        "inputSchema": _schema(
            {
                "code": {"type": "string", "description": "Python code to execute on NX main thread; assign to `result`."},
            },
            required=["code"],
        ),
    },
]

TOOL_NAMES = {t["name"] for t in TOOLS}


class _KeepAliveClient:
    """Single-connection HTTP/1.1 Keep-Alive client bypassing system proxies."""

    def __init__(self) -> None:
        self._key: tuple[str, str, int] | None = None
        self._conn: http.client.HTTPConnection | None = None

    def _close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
            self._key = None

    def _get_conn(self, scheme: str, host: str, port: int, timeout_s: float) -> http.client.HTTPConnection:
        key = (scheme, host, port)
        if self._conn is not None and self._key == key:
            if self._conn.sock is not None:
                self._conn.sock.settimeout(timeout_s)
            self._conn.timeout = timeout_s
            return self._conn
        self._close()
        if scheme == "https":
            self._conn = http.client.HTTPSConnection(host, port, timeout=timeout_s)
        else:
            self._conn = http.client.HTTPConnection(host, port, timeout=timeout_s)
        self._key = key
        return self._conn

    def post_json(self, base_url: str, path: str, headers: dict[str, str], body: bytes, timeout_s: float) -> tuple[int, str]:
        parsed = urllib.parse.urlparse(base_url)
        scheme = parsed.scheme or "http"
        host = parsed.hostname or ""
        port = parsed.port or (443 if scheme == "https" else 80)
        req_path = (parsed.path.rstrip("/") + path) if parsed.path else path

        last_exc: Exception | None = None
        for attempt in range(2):
            conn = self._get_conn(scheme, host, port, timeout_s)
            try:
                conn.request("POST", req_path, body=body, headers=headers)
                resp = conn.getresponse()
                raw = resp.read().decode("utf-8", errors="replace")
                return resp.status, raw
            except (http.client.RemoteDisconnected, http.client.CannotSendRequest, ConnectionResetError, BrokenPipeError) as exc:
                self._close()
                last_exc = exc
                if attempt == 0:
                    continue
                raise
            except Exception:
                self._close()
                raise
        assert last_exc is not None
        raise last_exc


_HTTP_CLIENT = _KeepAliveClient()


def _load_runtime_config() -> tuple[str, str, float]:
    file_cfg: dict[str, Any] = {}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            file_cfg = json.load(fh)

    base_url = (os.environ.get("NX_MCP_URL") or str(file_cfg.get("base_url") or "")).strip().rstrip("/")
    token = (os.environ.get("NX_MCP_TOKEN") or str(file_cfg.get("token") or "")).strip()
    timeout_s = float(os.environ.get("NX_MCP_TIMEOUT_S") or file_cfg.get("timeout_s") or DEFAULT_TIMEOUT_S)
    timeout_s = max(1.0, min(timeout_s, MAX_TIMEOUT_S))
    return base_url, token, timeout_s


def _clamp_timeout(raw: Any, default_s: float) -> float:
    if raw is None:
        return default_s
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return default_s
    return max(1.0, min(val, MAX_TIMEOUT_S))


def _post_worker(base_url: str, token: str, action: str, params: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    if not base_url or "<WIN_TAILSCALE_IP>" in base_url:
        return {
            "ok": False,
            "error": (
                f"NX 2606 worker base_url is not configured ({base_url or 'empty'}). "
                f"Edit {CONFIG_PATH} with your Windows Tailscale IP (e.g. http://100.x.y.z:7880) "
                "or set NX_MCP_URL."
            ),
            "config_path": CONFIG_PATH,
        }

    if token == "REPLACE_WITH_SHARED_TOKEN":
        return {
            "ok": False,
            "error": (
                f"NX 2606 worker token is still the placeholder in {CONFIG_PATH}. "
                "Copy the token from Windows worker_token.txt or set NX_MCP_TOKEN."
            ),
            "config_path": CONFIG_PATH,
        }

    url = f"{base_url}/rpc"
    body = json.dumps({"action": action, "params": params, "timeout_s": timeout_s}).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Connection": "keep-alive",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        status, raw = _HTTP_CLIENT.post_json(base_url, "/rpc", headers, body, timeout_s + 5.0)
        if status >= 400:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    parsed.setdefault("http_status", status)
                    parsed.setdefault("ok", False)
                    return parsed
            except json.JSONDecodeError:
                pass
            return {"ok": False, "http_status": status, "error": raw or f"HTTP {status}", "url": url}
        return json.loads(raw)
    except TimeoutError:
        return {"ok": False, "error": f"Request to {url} timed out after {timeout_s}s"}
    except OSError as exc:
        return {
            "ok": False,
            "error": f"Failed to reach Windows NX 2606 worker at {url}: {exc}",
            "hint": "Ensure Tailscale is connected and start_worker.ps1 / start_worker.bat is running on Windows.",
        }
    except Exception as exc:
        return {"ok": False, "error": f"Unexpected transport error: {exc}"}


def _handle_tool(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        base_url, token, default_timeout = _load_runtime_config()
    except Exception as exc:
        return {"ok": False, "error": f"Failed to load config {CONFIG_PATH}: {exc}"}

    call_args = dict(args)
    timeout_s = _clamp_timeout(call_args.pop("timeout_s", None), default_timeout)

    if tool_name == "open_file":
        local_path = call_args.pop("local_path", None)
        remote_path = call_args.get("remote_path")
        if local_path:
            abs_local = os.path.abspath(os.path.expanduser(str(local_path)))
            if not os.path.isfile(abs_local):
                return {"ok": False, "error": f"Local file not found: {abs_local}"}
            with open(abs_local, "rb") as fh:
                raw_bytes = fh.read()
            call_args["filename"] = os.path.basename(abs_local)
            call_args["file_b64"] = base64.b64encode(raw_bytes).decode("ascii")
        elif not remote_path:
            return {"ok": False, "error": "Provide either local_path or remote_path."}

    elif tool_name == "export_file":
        local_path = call_args.pop("local_path", None)
        if local_path:
            call_args["return_bytes"] = True
        elif not call_args.get("remote_path"):
            return {"ok": False, "error": "Provide local_path and/or remote_path."}

        res = _post_worker(base_url, token, tool_name, call_args, timeout_s)
        if not res.get("ok"):
            return res
        result = dict(res.get("result") or {})
        file_b64 = result.pop("file_b64", None)
        if local_path:
            if not file_b64:
                return {"ok": False, "error": "Worker did not return exported file_b64."}
            abs_local = os.path.abspath(os.path.expanduser(str(local_path)))
            os.makedirs(os.path.dirname(abs_local), exist_ok=True)
            data = base64.b64decode(file_b64)
            with open(abs_local, "wb") as fh:
                fh.write(data)
            result["local_path"] = abs_local
            result["bytes"] = len(data)
        return {"ok": True, "result": result}

    elif tool_name == "screenshot":
        local_path = call_args.pop("local_path", None)
        res = _post_worker(base_url, token, tool_name, call_args, timeout_s)
        if not res.get("ok"):
            return res
        result = dict(res.get("result") or {})
        img_b64 = result.pop("image_b64", None)
        if not img_b64:
            return {"ok": False, "error": "Worker did not return image_b64."}
        img_bytes = base64.b64decode(img_b64)
        if local_path:
            abs_local = os.path.abspath(os.path.expanduser(str(local_path)))
            os.makedirs(os.path.dirname(abs_local), exist_ok=True)
            with open(abs_local, "wb") as fh:
                fh.write(img_bytes)
        else:
            fd, abs_local = tempfile.mkstemp(prefix="nx_shot_", suffix=".png")
            os.close(fd)
            with open(abs_local, "wb") as fh:
                fh.write(img_bytes)
        result["local_path"] = abs_local
        result["bytes"] = len(img_bytes)
        return {"ok": True, "result": result}

    return _post_worker(base_url, token, tool_name, call_args, timeout_s)


def _send_rpc(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _send_rpc({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}})
            continue

        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}

        if req_id is None:
            continue

        if method == "initialize":
            _send_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": PROTOCOL_VERSION,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "nx-2606-remote-mcp", "version": "0.1.0"},
                        "instructions": (
                            "Remote Siemens NX 2606 (Parasolid V39) persistent headless/GUI MCP bridge over Tailscale HTTP. "
                            "All linear coordinates/dimensions use mm; modeling tools return standardized 5-state diagnostics."
                        ),
                    },
                }
            )
        elif method == "ping":
            _send_rpc({"jsonrpc": "2.0", "id": req_id, "result": {}})
        elif method == "tools/list":
            _send_rpc({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "resources/list":
            _send_rpc({"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}})
        elif method == "prompts/list":
            _send_rpc({"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}})
        elif method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            if tool_name not in TOOL_NAMES:
                _send_rpc(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": f"Unknown tool: {tool_name}"},
                    }
                )
                continue

            res = _handle_tool(tool_name, tool_args)
            if res.get("ok"):
                text = json.dumps(res.get("result", {}), indent=2, ensure_ascii=False)
                _send_rpc(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"content": [{"type": "text", "text": text}], "isError": False},
                    }
                )
            else:
                err_payload = {k: v for k, v in res.items() if k != "ok"}
                _send_rpc(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(err_payload, indent=2, ensure_ascii=False)}],
                            "isError": True,
                        },
                    }
                )
        else:
            _send_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            )


if __name__ == "__main__":
    main()
