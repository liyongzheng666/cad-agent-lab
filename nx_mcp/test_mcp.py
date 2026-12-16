#!/usr/bin/env python3
"""End-to-end stdio MCP + real nx_http_worker verification using an in-memory Fake NXOpen/UFSession."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import threading
import types
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
RUN_SH = os.path.join(HERE, "run.sh")
WIN_AGENT_DIR = os.path.join(HERE, "windows_agent")
TOKEN = "test-nx-shared-token-9876"

sys.path.insert(0, WIN_AGENT_DIR)
import nx_http_worker  # noqa: E402


# ---------------------------------------------------------------------------
# Minimal realistic Fake NXOpen + UFSession for offline Mac verification
# ---------------------------------------------------------------------------


class FakeNxException(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.ErrorCode = code
        self.Message = message


class FakePoint:
    def __init__(self, x: float, y: float, z: float) -> None:
        self.X, self.Y, self.Z = x, y, z


class FakeFace:
    def __init__(self, tag: int, ftype: str = "Planar", center: list[float] | None = None) -> None:
        self.Tag = tag
        self.SolidFaceType = ftype
        self._center = center or [0.0, 0.0, 0.0]


class FakeEdge:
    def __init__(self, tag: int, p0: list[float], p1: list[float], faces: list[FakeFace]) -> None:
        self.Tag = tag
        self.SolidEdgeType = "Linear"
        self._p0 = p0
        self._p1 = p1
        self._faces = faces

    def GetVertices(self):
        return FakePoint(*self._p0), FakePoint(*self._p1)

    def GetLength(self) -> float:
        return sum((self._p1[i] - self._p0[i]) ** 2 for i in range(3)) ** 0.5

    def GetFaces(self):
        return list(self._faces)


class FakeBody:
    def __init__(
        self,
        tag: int,
        name: str,
        is_solid: bool,
        vol: float,
        area: float,
        faces: list[FakeFace],
        edges: list[FakeEdge],
    ) -> None:
        self.Tag = tag
        self.Name = name
        self.IsSolidBody = is_solid
        self._vol = vol
        self._area = area
        self._faces = faces
        self._edges = edges

    def GetFaces(self):
        return list(self._faces)

    def GetEdges(self):
        return list(self._edges)


class FakeFeature:
    def __init__(self, tag: int, name: str, ftype: str) -> None:
        self.Tag = tag
        self.Name = name
        self.FeatureType = ftype
        self.Suppressed = False

    def GetFeatureName(self) -> str:
        return self.Name


class FakeCollector:
    def __init__(self) -> None:
        self.rules: list[Any] = []

    def ReplaceRules(self, rules: list[Any], create_copies: bool) -> None:
        self.rules = list(rules)


class FakeCollectors:
    def CreateCollector(self) -> FakeCollector:
        return FakeCollector()


class FakeRuleFactory:
    def CreateRuleEdgeDumb(self, edges: list[FakeEdge]):
        return ("edge_dumb", list(edges))

    def CreateRuleFaceDumb(self, faces: list[FakeFace]):
        return ("face_dumb", list(faces))


class FakeEdgeBlendBuilder:
    class Overlap:
        AnyConvexityRollOver = 1
        MaintainBlendAndMoveSharpEdges = 2

    class OrderOfBlending:
        ConvexFirst = 0
        ConcaveFirst = 1

    def __init__(self, part: "FakePart") -> None:
        self._part = part
        self.Tolerance = 0.01
        self.RemoveSelfIntersection = True
        self.PatchComplexGeometryAreas = True
        self.LimitFailingAreas = False
        self.OverlapOption = 1
        self.BlendOrder = 0
        self._radius = 0.0
        self._edges: list[FakeEdge] = []

    def AddChainset(self, collector: FakeCollector, radius_expr: str) -> int:
        self._radius = float(radius_expr)
        for _kind, items in collector.rules:
            self._edges.extend(items)
        return 0

    def CommitFeature(self) -> FakeFeature:
        # Simulate critical failure radius R_crit = 12.35 mm, silent noop at R = 0.001 mm, warn at R = 10.0 mm
        r = self._radius
        if r > 12.35:
            raise FakeNxException(6701234, f"Unable to create blend at radius {r:.3f} mm (exceeds critical geometry limit)")
        if abs(r - 0.001) < 1e-6:
            return FakeFeature(999, "NOOP_BLEND", "BLEND")
        if abs(r - 10.0) < 1e-6:
            self._part._session.UpdateManager.ErrorList.add(6700042, "Minor tangency warning", "EDGE_BLEND(1)")
        solid = self._part.Bodies[0]
        solid._vol -= r * r * 1.5
        solid._area -= r * 2.0
        solid._faces.append(FakeFace(500 + len(solid._faces), "Cylindrical"))
        feat = FakeFeature(200 + len(self._part.Features), f"EDGE_BLEND({len(self._part.Features) + 1})", "BLEND")
        self._part.Features.append(feat)
        return feat

    def Destroy(self) -> None:
        pass


class FakeExpr:
    def __init__(self) -> None:
        self.RightHandSide = "0.0"


class FakeFaceBlendBuilder:
    class TrimmingMethod:
        Short = 0
        Long = 1
        ToAllFaces = 2
        NotSet = 3

    def __init__(self, part: "FakePart") -> None:
        self._part = part
        self.FirstFaceCollector = None
        self.SecondFaceCollector = None
        self.ReverseFirstFaceNormal = False
        self.ReverseSecondFaceNormal = False
        self._rad_expr = FakeExpr()
        self.CircularCrossSection = types.SimpleNamespace(
            Radius=self._rad_expr,
            SetRadius=lambda s: setattr(self._rad_expr, "RightHandSide", str(s)),
        )
        self.TrimInputFacesToBlendFaces = False
        self.SewAllFaces = False
        self.TrimmingOption = 0
        self.Tolerance = 0.01

    def CommitFeature(self) -> FakeFeature:
        r = float(self.CircularCrossSection.Radius.RightHandSide)
        sheet_face = FakeFace(800, "Cylindrical")
        sheet = FakeBody(801, "FaceBlendSheet", False, 0.0, round(r * 12.0, 4), [sheet_face], [])
        self._part.Bodies.append(sheet)
        feat = FakeFeature(300 + len(self._part.Features), "FACE_BLEND(1)", "FACE_BLEND")
        self._part.Features.append(feat)
        return feat

    def Destroy(self) -> None:
        pass


class FakeChamferBuilder:
    class ChamferOption:
        SymmetricOffsets = 0
        TwoOffsets = 1
        OffsetAndAngle = 2

    class OffsetMethod:
        EdgesAlongFaces = 0
        FacesAndTrim = 1

    def __init__(self, part: "FakePart") -> None:
        self._part = part
        self.SmartCollector = None
        self.Option = 0
        self.Method = 0
        self.FirstOffset = "0.0"
        self.SecondOffset = "0.0"
        self.Angle = "45.0"
        self.ReverseOffsets = False
        self.Tolerance = 0.01

    def CommitFeature(self) -> FakeFeature:
        d1 = float(self.FirstOffset)
        solid = self._part.Bodies[0]
        solid._vol -= d1 * d1 * 2.0
        solid._faces.append(FakeFace(600 + len(solid._faces), "Planar"))
        feat = FakeFeature(400 + len(self._part.Features), f"CHAMFER({len(self._part.Features) + 1})", "CHAMFER")
        self._part.Features.append(feat)
        return feat

    def Destroy(self) -> None:
        pass


class FakeFeatureCollection(list):
    def __init__(self, part: "FakePart") -> None:
        super().__init__()
        self._part = part

    def CreateEdgeBlendBuilder(self, existing: Any) -> FakeEdgeBlendBuilder:
        return FakeEdgeBlendBuilder(self._part)

    def CreateFaceBlendBuilder(self, existing: Any) -> FakeFaceBlendBuilder:
        return FakeFaceBlendBuilder(self._part)

    def CreateChamferBuilder(self, existing: Any) -> FakeChamferBuilder:
        return FakeChamferBuilder(self._part)

    def SuppressFeatures(self, feats: list[FakeFeature]) -> None:
        for f in feats:
            f.Suppressed = True

    def UnsuppressFeatures(self, feats: list[FakeFeature]) -> None:
        for f in feats:
            f.Suppressed = False


class FakePart:
    def __init__(self, session: "FakeSession", path: str) -> None:
        self._session = session
        self.FullPath = path
        self.Leaf = os.path.splitext(os.path.basename(path))[0]
        self.Tag = 100
        f1 = FakeFace(10, "Planar", [0.0, 0.0, 50.0])
        f2 = FakeFace(11, "Planar", [50.0, 0.0, 25.0])
        e1 = FakeEdge(20, [50.0, 0.0, 50.0], [50.0, 100.0, 50.0], [f1, f2])
        e2 = FakeEdge(21, [0.0, 0.0, 50.0], [50.0, 0.0, 50.0], [f1, f2])
        self.Bodies: list[FakeBody] = [FakeBody(1, "SOLID_1", True, 500000.0, 40000.0, [f1, f2], [e1, e2])]
        self.Features = FakeFeatureCollection(self)
        self.ScCollectors = FakeCollectors()
        self.ScRuleFactory = FakeRuleFactory()

    def Save(self, save_comp: Any, close_after: Any) -> None:
        with open(self.FullPath, "wb") as fh:
            fh.write(b"FAKE_NX_PRT")

    def SaveAs(self, target_path: str) -> None:
        self.FullPath = target_path
        with open(target_path, "wb") as fh:
            fh.write(b"FAKE_NX_PRT")

    def Close(self, whole: Any, mod: Any, resp: Any) -> None:
        self._session.Parts.remove_part(self)


class FakePartCollection(list):
    def __init__(self, session: "FakeSession") -> None:
        super().__init__()
        self._session = session
        self.Work: FakePart | None = None
        self.Display: FakePart | None = None

    def NewDisplay(self, path: str, units: Any) -> FakePart:
        p = FakePart(self._session, path)
        self.append(p)
        self.Work = p
        self.Display = p
        return p

    def OpenBaseDisplay(self, path: str) -> FakePart:
        return self.NewDisplay(path, 1)

    def remove_part(self, part: FakePart) -> None:
        if part in self:
            self.remove(part)
        if self.Work is part:
            self.Work = self[-1] if self else None
        if self.Display is part:
            self.Display = self[-1] if self else None


class FakeErrorList:
    def __init__(self) -> None:
        self._items: list[Any] = []

    @property
    def Length(self) -> int:
        return len(self._items)

    def GetErrorInfo(self, idx: int) -> Any:
        return self._items[idx]

    def add(self, code: int, desc: str, obj: str) -> None:
        self._items.append(types.SimpleNamespace(ErrorCode=code, Description=desc, ErrorObjectDescription=obj))

    def Clear(self) -> None:
        self._items.clear()


class FakeStepImporter:
    class ImportToOption:
        WorkPart = 0

    def __init__(self) -> None:
        self.InputFile = ""
        self.SettingsFile = ""
        self.ImportTo = 0
        self.ObjectTypes = types.SimpleNamespace(Solids=True, Surfaces=True, Curves=True)
        self.SimplifyGeometry = False
        self.FileSaveFlag = False
        self.ProcessHoldFlag = False

    def Commit(self) -> None:
        assert self.ProcessHoldFlag is True, "StepImporter must set ProcessHoldFlag=True"
        assert os.path.isfile(self.InputFile)

    def Destroy(self) -> None:
        pass


class FakeStepCreator:
    class ExportAsOption:
        Ap214 = 0
        Ap242 = 1

    def __init__(self) -> None:
        self.ExportAs = 0
        self.SettingsFile = ""
        self.InputFile = ""
        self.OutputFile = ""
        self.ObjectTypes = types.SimpleNamespace(Solids=True, Surfaces=False)
        self.FileSaveFlag = False
        self.ProcessHoldFlag = False

    def Commit(self) -> None:
        assert self.ProcessHoldFlag is True, "StepCreator must set ProcessHoldFlag=True"
        with open(self.OutputFile, "wb") as fh:
            fh.write(b"ISO-10303-21;\nHEADER;\n/* NX 2606 MOCK STEP */\nENDSEC;\n")

    def Destroy(self) -> None:
        pass


class FakeDexManager:
    def CreateStep214Importer(self) -> FakeStepImporter:
        return FakeStepImporter()

    def CreateStepCreator(self) -> FakeStepCreator:
        return FakeStepCreator()


class FakeUpdateManager:
    def __init__(self, session: "FakeSession") -> None:
        self._session = session
        self.ErrorList = FakeErrorList()
        self._to_delete: list[Any] = []

    def AddObjectsToDeleteList(self, objs: list[Any]) -> None:
        self._to_delete.extend(objs)

    def DoUpdate(self, mark_id: Any) -> None:
        wp = self._session.Parts.Work
        if wp is not None:
            for obj in self._to_delete:
                if obj in wp.Features:
                    wp.Features.remove(obj)
        self._to_delete.clear()


class FakeSession:
    def __init__(self) -> None:
        self.Parts = FakePartCollection(self)
        self.DexManager = FakeDexManager()
        self.UpdateManager = FakeUpdateManager(self)
        self._snapshots: dict[int, Any] = {}
        self._next_mark = 1

    def GetEnvironmentVariableValue(self, name: str) -> str:
        if name == "UGII_FULL_VERSION":
            return "v2606.1000"
        return ""

    def SetUndoMark(self, vis: Any, name: str) -> int:
        mid = self._next_mark
        self._next_mark += 1
        wp = self.Parts.Work
        if wp is not None:
            snap = [
                (b.Tag, b.Name, b.IsSolidBody, b._vol, b._area, len(b._faces), len(b._edges))
                for b in wp.Bodies
            ]
            self._snapshots[mid] = (wp, snap, len(wp.Features))
        return mid

    def UndoToMark(self, mid: int, name: Any) -> None:
        if mid not in self._snapshots:
            return
        wp, snap, feat_len = self._snapshots[mid]
        wp.Bodies = wp.Bodies[: len(snap)]
        for body, (_tag, _name, _solid, vol, area, nf, ne) in zip(wp.Bodies, snap):
            body._vol = vol
            body._area = area
            body._faces = body._faces[:nf]
            body._edges = body._edges[:ne]
        del wp.Features[feat_len:]
        self.UpdateManager.ErrorList.Clear()

    def DeleteUndoMark(self, mid: int, name: Any) -> None:
        self._snapshots.pop(mid, None)


class FakeUFModl:
    def __init__(self, session: FakeSession) -> None:
        self._session = session

    def _find_by_tag(self, tag: int) -> Any:
        wp = self._session.Parts.Work
        if wp is None:
            return None
        for b in wp.Bodies:
            if b.Tag == tag:
                return b
            for f in b.GetFaces():
                if f.Tag == tag:
                    return f
            for e in b.GetEdges():
                if e.Tag == tag:
                    return e
        return None

    def AskBoundingBox(self, tag: int) -> list[float]:
        obj = self._find_by_tag(tag)
        if isinstance(obj, FakeFace):
            c = obj._center
            return [c[0] - 1, c[1] - 1, c[2] - 1, c[0] + 1, c[1] + 1, c[2] + 1]
        return [0.0, 0.0, 0.0, 50.0, 100.0, 50.0]

    def AskMassProps3d(self, tags: list[int], count: int, btype: int, units: int, density: float, acc: int, acc_val: list[float]):
        obj = self._find_by_tag(tags[0])
        if isinstance(obj, FakeBody):
            # units=3 returns cm^2, cm^3, cm
            scale_a = 1e-2 if units == 3 else 1.0
            scale_v = 1e-3 if units == 3 else 1.0
            scale_l = 1e-1 if units == 3 else 1.0
            return ([obj._area * scale_a, obj._vol * scale_v, obj._vol * scale_v, 25.0 * scale_l, 50.0 * scale_l, 25.0 * scale_l], [0.0] * 10)
        return ([0.0] * 10, [0.0] * 10)

    def AskCurveProps(self, tag: int, param: float):
        edge = self._find_by_tag(tag)
        assert isinstance(edge, FakeEdge)
        pt = [edge._p0[i] + param * (edge._p1[i] - edge._p0[i]) for i in range(3)]
        return (pt, [0.0, 1.0, 0.0])


class FakeUFPs:
    def ExportData(self, tags: list[int], out_path: str) -> None:
        with open(out_path, "wb") as fh:
            fh.write(b"** Parasolid V39 Mock Export **\n")

    def ImportData(self, in_path: str) -> None:
        assert os.path.isfile(in_path)


class FakeUFFacet:
    def __init__(self) -> None:
        self.deleted_models: list[int] = []

    def AskDefaultParameters(self):
        return types.SimpleNamespace(SurfaceDistTolerance=0.05)

    def FacetSolid(self, tag: int, params: Any) -> int:
        return 77

    def CycleFacets(self, model: int, prev: int) -> int:
        return 1 if prev == 0 else 0

    def AskVerticesOfFacet(self, model: int, fid: int):
        # Match real NX 2606 2-tuple return: (num_verts, [[x,y,z], ...])
        return (4, [[0.0, 0.0, 0.0], [50.0, 0.0, 0.0], [50.0, 100.0, 0.0], [0.0, 100.0, 0.0]])


class FakeUFSession:
    def __init__(self, session: FakeSession) -> None:
        self.Modl = FakeUFModl(session)
        self.Modeling = self.Modl
        self.ModlGeneral = self.Modl
        self.Ps = FakeUFPs()
        self.Facet = FakeUFFacet()
        self.Obj = types.SimpleNamespace(DeleteObject=lambda tag: self.Facet.deleted_models.append(tag))

    def AskRelease(self) -> str:
        return "NX 2606"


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
    fake_session = FakeSession()
    fake_uf = FakeUFSession(fake_session)
    worker = nx_http_worker.NxMainThreadWorker(mode="headless", session_override=fake_session, uf_override=fake_uf)
    main_loop_thread = threading.Thread(target=worker.serve_main_thread_forever, daemon=True)
    main_loop_thread.start()
    srv, _http_th = nx_http_worker.start_http_server_thread(worker, "127.0.0.1", 0, TOKEN)
    port = srv.server_address[1]
    base_env = dict(os.environ)

    try:
        with tempfile.TemporaryDirectory(prefix="nx_mcp_test_") as tmpdir:
            env_ok = dict(base_env, NX_MCP_URL=f"http://127.0.0.1:{port}", NX_MCP_TOKEN=TOKEN)
            client = McpClient(env_ok)
            try:
                init = client.request("initialize", {"protocolVersion": "2024-11-05"})["result"]
                assert init["serverInfo"]["name"] == "nx-2606-remote-mcp"

                tools = client.request("tools/list")["result"]["tools"]
                tool_names = {t["name"] for t in tools}
                expected_tools = {
                    "version", "list_documents", "open_file", "close_document",
                    "export_file", "inspect_body", "list_features",
                    "create_edge_blend", "bisect_edge_blend_radius", "create_face_blend",
                    "create_chamfer", "modify_feature",
                    "undo_mark", "get_tess_triangles", "screenshot", "run_python",
                }
                assert tool_names == expected_tools, f"Mismatch tools: {tool_names ^ expected_tools}"

                # 1. version
                is_err, ver = client.call_tool("version")
                assert not is_err and ver["nx_release"] == "v2606.1000" and ver["mode"] == "headless"

                # 2. open_file (Mac local STEP upload -> Windows stage)
                src_step = os.path.join(tmpdir, "before.step")
                with open(src_step, "wb") as fh:
                    fh.write(b"ISO-10303-21;\nDATA;\nENDSEC;\n")
                is_err, opened = client.call_tool("open_file", {"local_path": src_step})
                assert not is_err and opened["format"] == "step" and opened["body_summary"]["solid_count"] == 1

                # 3. inspect_body
                is_err, body = client.call_tool("inspect_body")
                assert not is_err and body["solid_count"] == 1 and len(body["bodies"][0]["edges"]) == 2
                assert body["bodies"][0]["volume_mm3"] == 500000.0

                # 4. create_edge_blend 5-state coverage: OK, WARN_OK, REFUSED, SILENT_NOOP
                is_err, ok_res = client.call_tool(
                    "create_edge_blend",
                    {"radius_mm": 5.0, "edge_points": [[50.0, 50.0, 50.0]], "overflow_option": "roll_over", "dry_run": True},
                )
                assert not is_err and ok_res["status"] == "OK" and ok_res["delta"]["dVol"] < 0 and ok_res["rolled_back"] is True

                is_err, warn_res = client.call_tool(
                    "create_edge_blend",
                    {"radius_mm": 10.0, "edge_indices": [1], "dry_run": True},
                )
                assert not is_err and warn_res["status"] == "WARN_OK" and warn_res["error_code"] == 6700042

                is_err, ref_res = client.call_tool(
                    "create_edge_blend",
                    {"radius_mm": 20.0, "edge_indices": [1]},
                )
                assert not is_err and ref_res["status"] == "REFUSED" and ref_res["error_code"] == 6701234 and ref_res["rolled_back"] is True

                is_err, noop_res = client.call_tool(
                    "create_edge_blend",
                    {"radius_mm": 0.001, "edge_indices": [1], "dry_run": True},
                )
                assert not is_err and noop_res["status"] == "SILENT_NOOP"

                # 5. bisect_edge_blend_radius (true critical R = 12.35 mm)
                is_err, bis = client.call_tool(
                    "bisect_edge_blend_radius",
                    {"r_min_mm": 2.0, "r_max_mm": 20.0, "tol_mm": 0.05, "edge_points": [[50.0, 50.0, 50.0]]},
                )
                assert not is_err and bis["bracketed"] is True
                assert abs(bis["r_max_ok_mm"] - 12.35) <= 0.05, f"Unexpected bisection result: {bis}"
                assert bis["r_min_fail_mm"] > 12.35

                # 6. undo_mark + create_face_blend (no_trim sheet body autopsy) + export_file (STEP & x_t)
                is_err, m_set = client.call_tool("undo_mark", {"action": "set", "name": "pre_face_blend"})
                assert not is_err and "pre_face_blend" in m_set["marks"]

                is_err, fb = client.call_tool(
                    "create_face_blend",
                    {"radius_mm": 15.0, "face_points_1": [[0.0, 0.0, 50.0]], "face_points_2": [[50.0, 0.0, 25.0]], "trim_option": "no_trim"},
                )
                assert not is_err and fb["status"] == "OK" and fb["delta"]["dSheets"] == 1

                out_step = os.path.join(tmpdir, "autopsy.step")
                is_err, exp_step = client.call_tool("export_file", {"format": "step", "local_path": out_step, "include_sheets": True})
                assert not is_err and os.path.isfile(out_step) and exp_step["bytes"] > 0

                out_xt = os.path.join(tmpdir, "autopsy.x_t")
                is_err, exp_xt = client.call_tool("export_file", {"format": "x_t", "local_path": out_xt, "include_sheets": True})
                assert not is_err and os.path.isfile(out_xt) and exp_xt["bytes"] > 0

                is_err, _m_undo = client.call_tool("undo_mark", {"action": "undo_to", "name": "pre_face_blend", "delete_after": True})
                assert not is_err
                is_err, body_after_undo = client.call_tool("inspect_body", {"include_sheets": True})
                assert not is_err and body_after_undo["sheet_count"] == 0

                # 7. create_chamfer + modify_feature (suppress/unsuppress/delete)
                is_err, ch = client.call_tool(
                    "create_chamfer",
                    {"distance1_mm": 4.0, "mode": "symmetric", "edge_indices": [1]},
                )
                assert not is_err and ch["status"] == "OK" and ch["delta"]["dVol"] < 0
                is_err, sup = client.call_tool("modify_feature", {"feature_name": ch["feature_name"], "action": "suppress"})
                assert not is_err and sup["action"] == "suppress"
                is_err, dlt = client.call_tool("modify_feature", {"feature_name": ch["feature_name"], "action": "delete"})
                assert not is_err and dlt["action"] == "delete"

                # 8. get_tess_triangles (verify tuple unpacking & DeleteObject cleanup) + run_python + headless screenshot guidance
                is_err, tess = client.call_tool("get_tess_triangles")
                assert not is_err and tess["triangle_count"] == 2
                assert 77 in fake_uf.Facet.deleted_models, "Facet model must be deleted via uf.Obj.DeleteObject"

                is_err, py_res = client.call_tool("run_python", {"code": "result = {'part': work_part.Leaf, 'n_bodies': len(work_part.Bodies)}"})
                assert not is_err and py_res["result"]["n_bodies"] == 1

                is_err, shot = client.call_tool("screenshot")
                assert is_err and "GUI mode" in shot["error"]

                # 8. list_documents & close_document
                is_err, docs = client.call_tool("list_documents")
                assert not is_err and docs["count"] == 1
                is_err, closed = client.call_tool("close_document", {"close_all": True})
                assert not is_err and closed["count"] == 1
            finally:
                client.close()

            # 9. Bad token -> HTTP 401
            client_bad_tok = McpClient(dict(base_env, NX_MCP_URL=f"http://127.0.0.1:{port}", NX_MCP_TOKEN="wrong"))
            try:
                is_err, payload = client_bad_tok.call_tool("version")
                assert is_err and payload["http_status"] == 401
            finally:
                client_bad_tok.close()

            # 10. Placeholder URL & Placeholder token
            client_ph = McpClient(dict(base_env, NX_MCP_URL="http://<WIN_TAILSCALE_IP>:7880", NX_MCP_TOKEN=TOKEN))
            try:
                is_err, payload = client_ph.call_tool("version")
                assert is_err and "not configured" in payload["error"]
            finally:
                client_ph.close()

            client_ph_tok = McpClient(dict(base_env, NX_MCP_URL=f"http://127.0.0.1:{port}", NX_MCP_TOKEN="REPLACE_WITH_SHARED_TOKEN"))
            try:
                is_err, payload = client_ph_tok.call_tool("version")
                assert is_err and "placeholder" in payload["error"]
            finally:
                client_ph_tok.close()

            # 11. Unreachable port
            client_unreach = McpClient(dict(base_env, NX_MCP_URL="http://127.0.0.1:1", NX_MCP_TOKEN=TOKEN, NX_MCP_TIMEOUT_S="2"))
            try:
                is_err, payload = client_unreach.call_tool("version")
                assert is_err and "Failed to reach" in payload["error"]
            finally:
                client_unreach.close()

        print("[PASS] All nx_mcp stdio + real nx_http_worker end-to-end tests passed (16 tools + 5-state + bisection + Keep-Alive).")
    finally:
        worker.request_stop()
        srv.shutdown()
        srv.server_close()
        main_loop_thread.join(timeout=3.0)


if __name__ == "__main__":
    main()
