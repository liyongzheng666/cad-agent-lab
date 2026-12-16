#!/usr/bin/env python3
"""End-to-end stdio MCP verification for solidworks_mcp against a local mock HTTP worker."""

from __future__ import annotations

import base64
import json
import os
import struct
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
RUN_SH = os.path.join(HERE, "run.sh")
TOKEN = "test-shared-token-1234"


def _make_tiny_bmp() -> bytes:
    # Valid 2x2 24-bit BMP (rows padded to 4-byte boundary -> 8 bytes/row)
    pixel_data = b"\xff\x00\x00\x00\xff\x00\x00\x00" * 2
    file_size = 54 + len(pixel_data)
    fh = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, 54)
    ih = struct.pack("<IIIHHIIIIII", 40, 2, 2, 1, 24, 0, len(pixel_data), 0, 0, 0, 0)
    return fh + ih + pixel_data


def _start_mock_worker() -> tuple[ThreadingHTTPServer, list[dict[str, Any]]]:
    calls: list[dict[str, Any]] = []
    tiny_bmp = _make_tiny_bmp()

    class MockHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: dict[str, Any], close_conn: bool = False) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            if close_conn:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self) -> None:
            if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                self._send_json(401, {"ok": False, "error": "Unauthorized"}, close_conn=True)
                return
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            action = req["action"]
            params = req.get("params") or {}
            calls.append({"action": action, "params": params})

            if action == "version":
                self._send_json(200, {"ok": True, "result": {"revision": "34.0", "open_document_count": 1}})
            elif action == "open_file":
                data = base64.b64decode(params["file_b64"])
                self._send_json(200, {"ok": True, "result": {"filename": params["filename"], "received_bytes": len(data)}})
            elif action == "export_file":
                step_bytes = b"ISO-10303-21;\nHEADER;\nENDSEC;\n"
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "result": {
                            "format": params["format"],
                            "remote_path": "C:\\temp\\mock.step",
                            "file_b64": base64.b64encode(step_bytes).decode("ascii"),
                        },
                    },
                )
            elif action == "screenshot":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "result": {
                            "width": 2,
                            "height": 2,
                            "view": params.get("view"),
                            "image_format": "bmp",
                            "image_b64": base64.b64encode(tiny_bmp).decode("ascii"),
                        },
                    },
                )
            elif action == "create_fillet":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "result": {
                            "status": "OK",
                            "error_code": 0,
                            "error_message": "",
                            "feature_name": "Fillet1",
                            "rebuilt": True,
                            "error_count": 0,
                            "radius_mm": params["radius_mm"],
                            "overflow_type": params.get("overflow_type", "default"),
                            "delta": {"dVol": -125.0, "dArea": -12.0, "dFaces": 1, "dEdges": 2, "dBodies": 0},
                            "rolled_back": bool(params.get("dry_run", False)),
                        },
                    },
                )
            elif action == "bisect_fillet_radius":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "result": {
                            "bracketed": True,
                            "r_max_ok_mm": 12.34,
                            "r_min_fail_mm": 12.38,
                            "gap_mm": 0.04,
                            "selected_edge_indices": [1],
                            "probe_count": 8,
                            "probes": [],
                        },
                    },
                )
            elif action == "create_chamfer":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "result": {
                            "status": "OK",
                            "error_code": 0,
                            "error_message": "",
                            "feature_name": "Chamfer1",
                            "mode": params.get("mode", "symmetric"),
                            "distance1_mm": params["distance1_mm"],
                            "delta": {"dVol": -32.0, "dArea": -4.0, "dFaces": 1, "dEdges": 2, "dBodies": 0},
                            "rolled_back": bool(params.get("dry_run", False)),
                        },
                    },
                )
            elif action == "get_tess_triangles":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "result": {
                            "triangle_count": 1,
                            "truncated": False,
                            "triangles": [[[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [0.0, 10.0, 0.0]]],
                        },
                    },
                )
            elif action == "list_dimensions":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "result": {
                            "count": 2,
                            "dimensions": [
                                {
                                    "full_name": "D1@Sketch1",
                                    "name": "D1",
                                    "feature_name": "Sketch1",
                                    "parent_feature": "Boss-Extrude1",
                                    "value": 25.0,
                                    "unit": "mm",
                                    "driven_state": "driving",
                                    "is_driving": True,
                                },
                                {
                                    "full_name": "D2@Sketch1",
                                    "name": "D2",
                                    "feature_name": "Sketch1",
                                    "parent_feature": "Boss-Extrude1",
                                    "value": 9.5,
                                    "unit": "mm",
                                    "driven_state": "driven",
                                    "is_driving": False,
                                },
                            ],
                        },
                    },
                )
            elif action == "set_dimension":
                scope = params.get("config_scope", "this")
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "result": {
                            "updated": {
                                params["name"]: {
                                    "value": params["value"],
                                    "unit": "mm",
                                    "config_scope": scope,
                                    "status_code": 0,
                                }
                            },
                            "rebuilt": True,
                            "error_count": 0,
                        },
                    },
                )
            elif action == "configurations":
                sub = params.get("action", "list")
                if sub == "list":
                    self._send_json(200, {"ok": True, "result": {"active": "Default", "configurations": ["Default"]}})
                elif sub == "create":
                    cname = params["name"]
                    self._send_json(200, {"ok": True, "result": {"created": cname, "active": cname, "configurations": ["Default", cname]}})
                elif sub == "switch":
                    cname = params["name"]
                    self._send_json(200, {"ok": True, "result": {"active": cname, "configurations": ["Default", cname], "rebuilt": True, "error_count": 0}})
                else:
                    self._send_json(200, {"ok": True, "result": {"deleted": params.get("name"), "active": "Default", "configurations": ["Default"]}})
            else:
                self._send_json(200, {"ok": True, "result": {"action": action}})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, calls


class McpClient:
    def __init__(self, env: dict[str, str]) -> None:
        self.proc = subprocess.Popen(
            [RUN_SH],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=env,
        )
        self._id = 0

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._id += 1
        req_id = self._id
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            err = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"MCP server closed on {method}: {err}")
        return json.loads(line)

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> tuple[bool, dict[str, Any]]:
        resp = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        res = resp["result"]
        return bool(res.get("isError", False)), json.loads(res["content"][0]["text"])

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait(timeout=5)


def main() -> None:
    srv, calls = _start_mock_worker()
    port = srv.server_address[1]
    base_env = dict(os.environ)

    try:
        with tempfile.TemporaryDirectory(prefix="sw_mcp_test_") as tmpdir:
            # 1. Connected client test
            env_ok = dict(base_env, SW_MCP_URL=f"http://127.0.0.1:{port}", SW_MCP_TOKEN=TOKEN)
            client = McpClient(env_ok)
            try:
                init = client.request("initialize", {"protocolVersion": "2024-11-05"})["result"]
                assert init["serverInfo"]["name"] == "solidworks-2026-remote-mcp"

                tools = client.request("tools/list")["result"]["tools"]
                tool_names = {t["name"] for t in tools}
                expected_tools = {
                    "version", "list_documents", "open_file", "close_document",
                    "export_file", "screenshot", "list_features", "list_dimensions",
                    "set_dimension", "configurations", "rebuild", "inspect_body",
                    "create_fillet", "modify_fillet", "bisect_fillet_radius",
                    "create_chamfer", "get_tess_triangles", "run_python",
                }
                assert tool_names == expected_tools, f"Mismatch tools: {tool_names ^ expected_tools}"

                is_err, ver = client.call_tool("version")
                assert not is_err and ver["revision"] == "34.0"

                src_step = os.path.join(tmpdir, "in.step")
                with open(src_step, "wb") as fh:
                    fh.write(b"STEP_DATA_12345")
                is_err, opened = client.call_tool("open_file", {"local_path": src_step})
                assert not is_err and opened["received_bytes"] == 15

                out_step = os.path.join(tmpdir, "out.step")
                is_err, exported = client.call_tool("export_file", {"format": "step", "local_path": out_step})
                assert not is_err and os.path.isfile(out_step) and exported["bytes"] > 0

                out_png = os.path.join(tmpdir, "shot.png")
                is_err, shot = client.call_tool("screenshot", {"view": "iso", "local_path": out_png})
                assert not is_err and shot["image_format"] == "png"
                with open(out_png, "rb") as fh:
                    assert fh.read(8) == b"\x89PNG\r\n\x1a\n", "Converted file is not valid PNG"

                is_err, fillet = client.call_tool(
                    "create_fillet",
                    {"radius_mm": 28.0, "edge_points": [[0.0, 15.0, 0.0]], "overflow_type": "keep_edge", "dry_run": True},
                )
                assert not is_err and fillet["feature_name"] == "Fillet1" and fillet["status"] == "OK" and fillet["rolled_back"] is True

                is_err, bis = client.call_tool(
                    "bisect_fillet_radius",
                    {"r_min_mm": 2.0, "r_max_mm": 20.0, "edge_points": [[0.0, 15.0, 0.0]]},
                )
                assert not is_err and bis["bracketed"] is True and bis["r_max_ok_mm"] == 12.34

                is_err, ch = client.call_tool(
                    "create_chamfer",
                    {"distance1_mm": 4.0, "mode": "symmetric", "edge_indices": [1]},
                )
                assert not is_err and ch["status"] == "OK" and ch["feature_name"] == "Chamfer1"

                is_err, tess = client.call_tool("get_tess_triangles")
                assert not is_err and tess["triangle_count"] == 1

                is_err, dims = client.call_tool("list_dimensions")
                assert not is_err and dims["count"] == 2
                assert dims["dimensions"][0]["parent_feature"] == "Boss-Extrude1"
                assert dims["dimensions"][0]["is_driving"] is True
                assert dims["dimensions"][1]["is_driving"] is False

                is_err, dim = client.call_tool(
                    "set_dimension",
                    {"name": "D1@Fillet1", "value": 35.0, "config_scope": "this"},
                )
                assert not is_err and dim["updated"]["D1@Fillet1"]["value"] == 35.0
                assert dim["updated"]["D1@Fillet1"]["config_scope"] == "this"

                is_err, cfg_list = client.call_tool("configurations", {"action": "list"})
                assert not is_err and cfg_list["active"] == "Default"
                is_err, cfg_new = client.call_tool("configurations", {"action": "create", "name": "R35_L10"})
                assert not is_err and cfg_new["created"] == "R35_L10"
                is_err, cfg_sw = client.call_tool("configurations", {"action": "switch", "name": "Default"})
                assert not is_err and cfg_sw["active"] == "Default" and cfg_sw["rebuilt"] is True
            finally:
                client.close()

            # 2. Bad token -> clean MCP isError=True (HTTP 401)
            client_bad_tok = McpClient(dict(base_env, SW_MCP_URL=f"http://127.0.0.1:{port}", SW_MCP_TOKEN="wrong-token"))
            try:
                is_err, payload = client_bad_tok.call_tool("version")
                assert is_err and payload["http_status"] == 401
            finally:
                client_bad_tok.close()

            # 3. Placeholder URL & placeholder token -> clean MCP isError=True
            client_placeholder = McpClient(dict(base_env, SW_MCP_URL="http://<WIN_TAILSCALE_IP>:7879", SW_MCP_TOKEN=TOKEN))
            try:
                is_err, payload = client_placeholder.call_tool("version")
                assert is_err and "not configured" in payload["error"]
            finally:
                client_placeholder.close()

            client_ph_tok = McpClient(dict(base_env, SW_MCP_URL=f"http://127.0.0.1:{port}", SW_MCP_TOKEN="REPLACE_WITH_SHARED_TOKEN"))
            try:
                is_err, payload = client_ph_tok.call_tool("version")
                assert is_err and "placeholder" in payload["error"]
            finally:
                client_ph_tok.close()

            # 4. Unreachable port -> clean MCP isError=True
            client_unreach = McpClient(dict(base_env, SW_MCP_URL="http://127.0.0.1:1", SW_MCP_TOKEN=TOKEN, SW_MCP_TIMEOUT_S="2"))
            try:
                is_err, payload = client_unreach.call_tool("version")
                assert is_err and "Failed to reach" in payload["error"]
            finally:
                client_unreach.close()

        print(f"[PASS] All solidworks_mcp stdio tests passed ({len(calls)} mock RPC calls verified).")
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()
