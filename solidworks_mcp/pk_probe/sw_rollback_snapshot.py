"""SolidWorks feature-level topology rollback snapshot channel.

Execute inside `solidworks.run_python` (expects `sw` and `helpers` in scope).
Steps through features with `EditRollback(4, name)` (`swMoveRollbackBarToAfterFeature`),
exports `.x_b` and `.x_t` at each intermediate state (with MD5 fingerprint and face/edge
counts), and always restores the rollback bar to the end inside `finally:`.

Verified on SOLIDWORKS 2026 (34.3.2, PSKERNEL 37.01.250):
- Exported `.x_b` node_ids align 1:1 with `PK_DEBUG` XML `nodeID` attributes.
- COM empty dispatch argument MUST be `VARIANT(pythoncom.VT_DISPATCH, None)` to avoid
  "Type mismatch" errors on `Extension.SaveAs`.
"""
import hashlib
import os
import pythoncom
from win32com.client import VARIANT

FEATURES = None  # None = auto-collect all solid features; or e.g. ['Boss-Extrude1', 'Fillet1']
OUT_DIR = r"C:\sw_mcp\probe_snap"

null_dispatch = VARIANT(pythoncom.VT_DISPATCH, None)
d = sw.ActiveDoc
if d is None:
    raise RuntimeError("No active SolidWorks document.")
os.makedirs(OUT_DIR, exist_ok=True)
fm = d.FeatureManager

if FEATURES is None:
    skip = {
        "FavoriteFolder",
        "HistoryFolder",
        "SelectionSetFolder",
        "SensorFolder",
        "DocsFolder",
        "DetailCabinet",
        "InkMarkupFolder",
        "EnvFolder",
        "SolidBodyFolder",
        "SurfaceBodyFolder",
        "CommentsFolder",
        "EqnFolder",
        "MaterialFolder",
        "RefPlane",
        "OriginProfileFeature",
        "ConfigTableFolder",
        "ProfileFeature",
        "Reference",
    }
    FEATURES = []
    f = d.FirstFeature
    while f is not None:
        if f.GetTypeName2 not in skip:
            FEATURES.append(f.Name)
        f = f.GetNextFeature

rows = []
try:
    for i, name in enumerate(FEATURES):
        ok = fm.EditRollback(4, name)  # swMoveRollbackBarToAfterFeature
        bodies = d.GetBodies2(0, False)
        b = bodies[0] if bodies else None
        row = {
            "step": i,
            "after": name,
            "rollback_ok": bool(ok),
            "faces": b.GetFaceCount() if b else None,
            "edges": b.GetEdgeCount() if b else None,
        }
        for ext in ("x_b", "x_t"):
            p = os.path.join(OUT_DIR, f"step{i}.{ext}")
            if os.path.exists(p):
                os.remove(p)
            e = helpers["byref_i4"](0)
            w = helpers["byref_i4"](0)
            d.Extension.SaveAs(p, 0, 1, null_dispatch, e, w)
            with open(p, "rb") as fh:
                digest = hashlib.md5(fh.read()).hexdigest()[:10]
            row[ext] = {"size": os.path.getsize(p), "md5": digest}
        rows.append(row)
finally:
    fm.EditRollback(1, "")  # swMoveRollbackBarToEnd

result = {"features": FEATURES, "rows": rows}
