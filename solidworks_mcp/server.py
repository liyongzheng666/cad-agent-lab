#!/usr/bin/env python3
"""MCP stdio bridge for controlling remote SolidWorks 2026 over Tailscale HTTP."""

from __future__ import annotations

import base64
import http.client
import json
import os
import subprocess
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
        "description": "Check connection to the remote Windows SolidWorks 2026 worker, SW revision, active doc, and open document count.",
        "inputSchema": _schema({}),
    },
    {
        "name": "list_documents",
        "description": "List all currently open documents in SolidWorks (title, doc_type, path, active).",
        "inputSchema": _schema({}),
    },
    {
        "name": "open_file",
        "description": "Open a CAD file (.SLDPRT, .SLDASM, .STEP/.STP, .x_t, .IGES) in SolidWorks. Provide either local_path (Mac file uploaded to Windows) or remote_path (path already on Windows).",
        "inputSchema": _schema(
            {
                "local_path": {"type": "string", "description": "Local file path on Mac to upload and open."},
                "remote_path": {"type": "string", "description": "File path already residing on the Windows machine."},
                "silent": {"type": "boolean", "description": "Open silently without dialogs (default true)."},
            }
        ),
    },
    {
        "name": "close_document",
        "description": "Close the active or named SolidWorks document without prompting to save.",
        "inputSchema": _schema(
            {
                "title": {"type": "string", "description": "Optional document title/path to close (default active document)."},
                "save": {"type": "boolean", "description": "Save before closing (default false)."},
            }
        ),
    },
    {
        "name": "export_file",
        "description": "Export the active SolidWorks document to STEP, Parasolid (.x_t), SLDPRT, or STL, saving to local_path (Mac) and/or remote_path (Windows).",
        "inputSchema": _schema(
            {
                "format": {"type": "string", "enum": ["step", "x_t", "sldprt", "stl"]},
                "local_path": {"type": "string", "description": "Destination file path on Mac."},
                "remote_path": {"type": "string", "description": "Optional destination file path on Windows."},
            },
            required=["format"],
        ),
    },
    {
        "name": "screenshot",
        "description": "Capture a viewport screenshot from SolidWorks (optionally changing standard view) and save as PNG on Mac.",
        "inputSchema": _schema(
            {
                "view": {
                    "type": "string",
                    "enum": ["iso", "front", "back", "top", "bottom", "left", "right", "fit"],
                    "description": "Optional standard view or fit before capture.",
                },
                "local_path": {"type": "string", "description": "Output PNG file path on Mac (optional; defaults to a temp PNG)."},
                "width": {"type": "integer", "description": "Image width in pixels (default 1280)."},
                "height": {"type": "integer", "description": "Image height in pixels (default 800)."},
            }
        ),
    },
    {
        "name": "list_features",
        "description": "List FeatureManager tree features of the active document with suppression and rebuild error/warning status.",
        "inputSchema": _schema({}),
    },
    {
        "name": "list_dimensions",
        "description": "List dimensions of the active document (including absorbed sketch sub-features) with units (mm/deg) and driving/driven status, optionally filtered by feature_name.",
        "inputSchema": _schema(
            {
                "feature_name": {"type": "string", "description": "Optional feature or parent-feature name filter."},
            }
        ),
    },
    {
        "name": "set_dimension",
        "description": "Modify one (name + value) or multiple (dimensions dict) driving dimensions in mm (or degrees for angular), and optionally rebuild.",
        "inputSchema": _schema(
            {
                "name": {"type": "string", "description": "Dimension full name (e.g. 'D1@Sketch1' or 'D1@Fillet1')."},
                "value": {"type": "number", "description": "New value in mm (or degrees for angular dimensions)."},
                "dimensions": {
                    "type": "object",
                    "additionalProperties": {"type": "number"},
                    "description": "Mapping of dimension full names to values in mm/deg.",
                },
                "config_scope": {
                    "type": "string",
                    "enum": ["this", "all"],
                    "description": "Apply dimension change to 'this' configuration (default) or 'all' configurations.",
                },
                "rebuild": {"type": "boolean", "description": "Run ForceRebuild3 after updating (default true)."},
            }
        ),
    },
    {
        "name": "configurations",
        "description": "List, switch, create, or delete configurations in the active SolidWorks document.",
        "inputSchema": _schema(
            {
                "action": {
                    "type": "string",
                    "enum": ["list", "switch", "create", "delete"],
                    "description": "Configuration operation (default 'list').",
                },
                "name": {"type": "string", "description": "Configuration name (required for switch/create/delete)."},
                "comment": {"type": "string", "description": "Optional comment when creating a configuration."},
                "parent_name": {"type": "string", "description": "Optional parent configuration name when creating a derived configuration."},
                "activate": {"type": "boolean", "description": "Activate newly created configuration (default true)."},
            }
        ),
    },
    {
        "name": "rebuild",
        "description": "Force rebuild the active SolidWorks document and return feature error status + body metrics.",
        "inputSchema": _schema({}),
    },
    {
        "name": "inspect_body",
        "description": "Inspect solid bodies in the active Part: volume (mm^3), surface area (mm^2), bounding box (mm), face/edge counts, and edge coordinates/lengths.",
        "inputSchema": _schema(
            {
                "include_edges": {"type": "boolean", "description": "Include per-edge details (default true)."},
                "max_edges": {"type": "integer", "description": "Maximum number of edges to return per body (default 500)."},
            }
        ),
    },
    {
        "name": "create_fillet",
        "description": "Create a constant-radius fillet feature on edges selected by 3D point coordinates (mm) or 1-based edge indices, with configurable OverflowType.",
        "inputSchema": _schema(
            {
                "radius_mm": {"type": "number", "description": "Fillet radius in mm."},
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
                "overflow_type": {
                    "type": "string",
                    "enum": ["default", "keep_edge", "keep_surface"],
                    "description": "swFilletOverFlowType_e setting (default 'default').",
                },
                "tangent_propagation": {"type": "boolean", "description": "Propagate to tangent edges (default false)."},
                "keep_features": {"type": "boolean", "description": "Keep features option (default true)."},
                "name": {"type": "string", "description": "Optional name to assign to the new fillet feature."},
                "dry_run": {"type": "boolean", "description": "Create fillet, capture 5-state diagnostics & delta, then delete feature (default false)."},
                "rollback_on_fail": {"type": "boolean", "description": "Delete failed feature on REFUSED status (default true)."},
            },
            required=["radius_mm"],
        ),
    },
    {
        "name": "bisect_fillet_radius",
        "description": "Single-RPC binary search for the critical failure radius R_max on target edges in SolidWorks, cleanly rolling back each probe.",
        "inputSchema": _schema(
            {
                "r_min_mm": {"type": "number", "description": "Lower radius bound in mm (expected to succeed)."},
                "r_max_mm": {"type": "number", "description": "Upper radius bound in mm (expected to fail)."},
                "tol_mm": {"type": "number", "description": "Target bracket precision in mm (default 0.05)."},
                "max_iters": {"type": "integer", "description": "Maximum bisection iterations (default 12, max 25)."},
                "edge_points": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                },
                "edge_indices": {"type": "array", "items": {"type": "integer"}},
                "overflow_type": {"type": "string", "enum": ["default", "keep_edge", "keep_surface"]},
                "tangent_propagation": {"type": "boolean"},
                "keep_features": {"type": "boolean"},
            },
            required=["r_min_mm", "r_max_mm"],
        ),
    },
    {
        "name": "create_chamfer",
        "description": "Create a chamfer feature (symmetric, two_offsets, or offset_and_angle) in SolidWorks returning standardized 5-state diagnostics and delta.",
        "inputSchema": _schema(
            {
                "distance1_mm": {"type": "number", "description": "Primary chamfer width/distance in mm."},
                "distance2_mm": {"type": "number", "description": "Second distance in mm (used when mode='two_offsets')."},
                "angle_deg": {"type": "number", "description": "Chamfer angle in degrees (used when mode='offset_and_angle', default 45)."},
                "mode": {
                    "type": "string",
                    "enum": ["symmetric", "two_offsets", "offset_and_angle"],
                    "description": "Chamfer mode (default 'symmetric').",
                },
                "flip_direction": {"type": "boolean", "description": "Flip asymmetric chamfer direction (default false)."},
                "keep_features": {"type": "boolean", "description": "Keep features option (default true)."},
                "tangent_propagation": {"type": "boolean", "description": "Propagate to tangent edges (default false)."},
                "edge_points": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                },
                "edge_indices": {"type": "array", "items": {"type": "integer"}},
                "dry_run": {"type": "boolean", "description": "Evaluate delta/status then delete chamfer (default false)."},
                "rollback_on_fail": {"type": "boolean", "description": "Delete failed feature on REFUSED (default true)."},
            },
            required=["distance1_mm"],
        ),
    },
    {
        "name": "get_tess_triangles",
        "description": "Extract lightweight tessellated triangles in mm directly from SolidWorks solid faces (immune to Windows lock-screen black screenshots).",
        "inputSchema": _schema(
            {
                "max_triangles": {"type": "integer", "description": "Maximum triangles to return (default 50000)."},
                "no_conversion": {"type": "boolean", "description": "Pass True to IFace2.GetTessTriangles (default true)."},
            }
        ),
    },
    {
        "name": "modify_fillet",
        "description": "Modify an existing fillet feature (radius_mm, overflow_type, suppress, or delete) and rebuild.",
        "inputSchema": _schema(
            {
                "feature_name": {"type": "string", "description": "Target fillet feature name."},
                "radius_mm": {"type": "number", "description": "New fillet radius in mm."},
                "overflow_type": {
                    "type": "string",
                    "enum": ["default", "keep_edge", "keep_surface"],
                    "description": "New OverflowType setting.",
                },
                "suppress": {"type": "boolean", "description": "True to suppress, False to unsuppress."},
                "delete": {"type": "boolean", "description": "True to delete the feature."},
            },
            required=["feature_name"],
        ),
    },
    {
        "name": "run_python",
        "description": "Execute a Python snippet inside the Windows STA worker with `sw`, `doc`, `swconst`, and `helpers` in scope.",
        "inputSchema": _schema(
            {
                "code": {"type": "string", "description": "Python code to execute; assign to `result` to return JSON data."},
            },
            required=["code"],
        ),
    },
]

TOOL_NAMES = {t["name"] for t in TOOLS}


def _load_runtime_config() -> tuple[str, str, float]:
    file_cfg: dict[str, Any] = {}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            file_cfg = json.load(fh)

    base_url = (os.environ.get("SW_MCP_URL") or str(file_cfg.get("base_url") or "")).strip().rstrip("/")
    token = (os.environ.get("SW_MCP_TOKEN") or str(file_cfg.get("token") or "")).strip()
    timeout_s = float(os.environ.get("SW_MCP_TIMEOUT_S") or file_cfg.get("timeout_s") or DEFAULT_TIMEOUT_S)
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


def _post_worker(base_url: str, token: str, action: str, params: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    if not base_url or "<WIN_TAILSCALE_IP>" in base_url:
        return {
            "ok": False,
            "error": (
                f"SolidWorks worker base_url is not configured ({base_url or 'empty'}). "
                f"Edit {CONFIG_PATH} with your Windows Tailscale IP (e.g. http://100.x.y.z:7879) "
                "or set SW_MCP_URL."
            ),
            "config_path": CONFIG_PATH,
        }

    if token == "REPLACE_WITH_SHARED_TOKEN":
        return {
            "ok": False,
            "error": (
                f"SolidWorks worker token is still the placeholder in {CONFIG_PATH}. "
                "Copy the token from Windows worker_token.txt or set SW_MCP_TOKEN."
            ),
            "config_path": CONFIG_PATH,
        }

    url = f"{base_url}/rpc"
    body = json.dumps({"action": action, "params": params, "timeout_s": timeout_s}).encode("utf-8")
    headers = {"Content-Type": "application/json", "Connection": "keep-alive"}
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
            "error": f"Failed to reach Windows SolidWorks worker at {url}: {exc}",
            "hint": "Ensure Tailscale is connected and start_worker.bat / sw_http_worker.py is running on Windows.",
        }
    except Exception as exc:  # pragma: no cover
        return {"ok": False, "error": f"Unexpected transport error: {exc}"}


def _convert_bmp_to_png_bytes(bmp_bytes: bytes) -> bytes:
    with tempfile.TemporaryDirectory(prefix="sw_bmp_") as tmpdir:
        bmp_path = os.path.join(tmpdir, "frame.bmp")
        png_path = os.path.join(tmpdir, "frame.png")
        with open(bmp_path, "wb") as fh:
            fh.write(bmp_bytes)
        proc = subprocess.run(
            ["sips", "-s", "format", "png", bmp_path, "--out", png_path],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0 or not os.path.exists(png_path):
            raise RuntimeError(f"sips BMP->PNG conversion failed: {proc.stderr.strip() or proc.stdout.strip()}")
        with open(png_path, "rb") as fh:
            return fh.read()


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
        call_args["return_bytes"] = True
        res = _post_worker(base_url, token, tool_name, call_args, timeout_s)
        if not res.get("ok"):
            return res
        result = dict(res.get("result") or {})
        img_b64 = result.pop("image_b64", None)
        img_fmt = str(result.get("image_format") or "").lower()
        if not img_b64:
            return {"ok": False, "error": "Worker did not return image_b64."}
        img_bytes = base64.b64decode(img_b64)
        if img_fmt == "bmp" or img_bytes[:2] == b"BM":
            img_bytes = _convert_bmp_to_png_bytes(img_bytes)
            img_fmt = "png"

        if local_path:
            abs_local = os.path.abspath(os.path.expanduser(str(local_path)))
            os.makedirs(os.path.dirname(abs_local), exist_ok=True)
            with open(abs_local, "wb") as fh:
                fh.write(img_bytes)
        else:
            fd, abs_local = tempfile.mkstemp(prefix="sw_shot_", suffix=".png")
            os.close(fd)
            with open(abs_local, "wb") as fh:
                fh.write(img_bytes)

        result["local_path"] = abs_local
        result["image_format"] = img_fmt or "png"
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
                        "serverInfo": {"name": "solidworks-2026-remote-mcp", "version": "0.2.0"},
                        "instructions": (
                            "Remote SolidWorks 2026 (Parasolid) MCP bridge over Tailscale HTTP. "
                            "All linear coordinates/dimensions use mm; angular dimensions use degrees."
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
