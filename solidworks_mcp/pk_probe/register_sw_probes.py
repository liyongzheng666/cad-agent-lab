#!/usr/bin/env python3
"""Compile and register the SolidWorks in-process white-box probe add-ins (Windows only).

Builds PkProbeAddin4.dll (PK_DEBUG recorder) and/or PkProbeAddin6.dll (PartDoc event probe)
with 64-bit .NET Framework csc.exe, registers COM via 64-bit RegAsm /codebase, and writes
HKLM + HKCU SolidWorks Addin registry keys so both standard and elevated SLDWORKS.exe load them.

Run in an elevated Windows PowerShell / Administrator cmd:
    python register_sw_probes.py [--only all|pk_debug|events] [--out-dir C:\\sw_mcp\\pk_probe] [--sw-dir "..."]
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys

try:
    import winreg
except ImportError:
    winreg = None  # Allows syntax checks / --help on macOS/Linux

NET64 = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319"
CSC = os.path.join(NET64, "csc.exe")
REGASM = os.path.join(NET64, "RegAsm.exe")

ADDINS = {
    "pk_debug": {
        "cs": "PkProbeAddin4.cs",
        "dll": "PkProbeAddin4.dll",
        "guid": "{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06}",
        "progid": "PkProbe.Addin4",
        "title": "PK_DEBUG White-Box Probe (Addin4)",
        "desc": "Read-only in-process Parasolid PK_DEBUG start/stop probe on SW main thread.",
    },
    "events": {
        "cs": "PkProbeAddin6.cs",
        "dll": "PkProbeAddin6.dll",
        "guid": "{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08}",
        "progid": "PkProbe.Addin6",
        "title": "PartDoc Event Probe (Addin6)",
        "desc": "Read-only in-process DPartDocEvents_Event recorder on SW main thread.",
    },
}


def find_sw_interop_dir(explicit: str | None) -> str:
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
        candidates.append(os.path.join(explicit, "api", "redist"))
    candidates.extend(
        [
            r"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\api\redist",
            r"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS",
        ]
    )
    for pat in (
        r"C:\Program Files\SOLIDWORKS Corp*\SOLIDWORKS*\api\redist",
        r"C:\Program Files\SOLIDWORKS Corp*\SOLIDWORKS*",
    ):
        candidates.extend(sorted(glob.glob(pat)))

    req = ("SolidWorks.Interop.sldworks.dll", "SolidWorks.Interop.swpublished.dll")
    for d in candidates:
        if d and all(os.path.isfile(os.path.join(d, f)) for f in req):
            return d
    raise FileNotFoundError(
        "Could not locate SolidWorks.Interop.sldworks.dll & SolidWorks.Interop.swpublished.dll. "
        "Pass --sw-dir pointing to your SOLIDWORKS install or api\\redist folder."
    )


def write_sw_addin_keys(guid: str, title: str, desc: str) -> None:
    assert winreg is not None
    w64 = winreg.KEY_WOW64_64KEY
    for root, prefix in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\SolidWorks\Addins"),
        (winreg.HKEY_CURRENT_USER, r"Software\SolidWorks\AddInsStartup"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\SolidWorks\AddInsStartup"),
    ):
        key_path = f"{prefix}\\{guid}"
        with winreg.CreateKeyEx(root, key_path, 0, winreg.KEY_ALL_ACCESS | w64) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_DWORD, 1)
            if prefix.endswith("Addins"):
                winreg.SetValueEx(k, "Title", 0, winreg.REG_SZ, title)
                winreg.SetValueEx(k, "Description", 0, winreg.REG_SZ, desc)


def main() -> int:
    ap = argparse.ArgumentParser(description="Compile and register SolidWorks white-box probe add-ins.")
    ap.add_argument("--only", choices=("all", "pk_debug", "events"), default="all")
    ap.add_argument("--out-dir", default=r"C:\sw_mcp\pk_probe", help="Target directory for compiled DLLs.")
    ap.add_argument("--sw-dir", default=None, help="SOLIDWORKS install or api\\redist directory.")
    ap.add_argument("--skip-register", action="store_true", help="Compile DLLs only without touching registry.")
    args = ap.parse_args()

    if sys.platform != "win32" or winreg is None:
        print("ERROR: register_sw_probes.py must be executed on Windows.", file=sys.stderr)
        return 1

    for tool in (CSC, REGASM):
        if not os.path.isfile(tool):
            print(f"ERROR: Missing 64-bit .NET Framework tool: {tool}", file=sys.stderr)
            return 1

    src_dir = os.path.dirname(os.path.abspath(__file__))
    interop_dir = find_sw_interop_dir(args.sw_dir)
    os.makedirs(args.out_dir, exist_ok=True)

    # Copy interop assemblies next to compiled DLLs for deterministic runtime resolution
    interop_dlls = []
    for fname in ("SolidWorks.Interop.sldworks.dll", "SolidWorks.Interop.swpublished.dll"):
        src = os.path.join(interop_dir, fname)
        dst = os.path.join(args.out_dir, fname)
        if os.path.abspath(src).lower() != os.path.abspath(dst).lower():
            shutil.copy2(src, dst)
        interop_dlls.append(dst)

    targets = list(ADDINS.keys()) if args.only == "all" else [args.only]
    for key in targets:
        spec = ADDINS[key]
        cs_src = os.path.join(src_dir, spec["cs"])
        cs_dst = os.path.join(args.out_dir, spec["cs"])
        if os.path.abspath(cs_src).lower() != os.path.abspath(cs_dst).lower():
            shutil.copy2(cs_src, cs_dst)
        dll_out = os.path.join(args.out_dir, spec["dll"])

        cmd = [
            CSC,
            "/nologo",
            "/target:library",
            "/platform:x64",
            "/r:System.Windows.Forms.dll",
            f"/r:{interop_dlls[0]}",
            f"/r:{interop_dlls[1]}",
            f"/out:{dll_out}",
            cs_dst,
        ]
        print(f"[BUILD] {spec['cs']} -> {dll_out}")
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout)
            print(r.stderr, file=sys.stderr)
            return r.returncode

        if not args.skip_register:
            print(f"[REGASM] {dll_out}")
            r2 = subprocess.run([REGASM, "/nologo", "/codebase", dll_out], capture_output=True, text=True)
            if r2.returncode != 0:
                print(r2.stdout)
                print(r2.stderr, file=sys.stderr)
                return r2.returncode
            write_sw_addin_keys(spec["guid"], spec["title"], spec["desc"])
            print(f"[OK] Registered {spec['progid']} {spec['guid']}")

    print("\nDone. Load inside SolidWorks (or via solidworks.run_python):")
    for key in targets:
        spec = ADDINS[key]
        dll_out = os.path.join(args.out_dir, spec["dll"])
        print(f"  sw.LoadAddIn(r'{dll_out}')")
        print(f"  obj = sw.GetAddInObject('{spec['guid']}')  # -> {spec['progid']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
