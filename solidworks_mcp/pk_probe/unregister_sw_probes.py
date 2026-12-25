#!/usr/bin/env python3
"""Unregister all SolidWorks white-box probe add-ins from HKCU & HKLM (64-bit registry).

Covers legacy prototype GUIDs (Addin..Addin3) as well as current production GUIDs
(PkProbeAddin4 PK_DEBUG probe and PkProbeAddin5/Addin6 PartDoc event probes).

Run in an elevated Windows PowerShell / Administrator cmd:
    python unregister_sw_probes.py
"""
from __future__ import annotations

import sys

try:
    import winreg
except ImportError:
    winreg = None

GUIDS = [
    "{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F03}",  # PkProbe.Addin  (legacy)
    "{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F04}",  # PkProbe.Addin2 (legacy)
    "{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F05}",  # PkProbe.Addin3 (legacy)
    "{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06}",  # PkProbe.Addin4 (PK_DEBUG)
    "{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F07}",  # PkProbe.Addin5 (PartDoc events v5)
    "{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08}",  # PkProbe.Addin6 (PartDoc events v6)
]

PROGIDS = [
    "PkProbe.Addin",
    "PkProbe.Addin2",
    "PkProbe.Addin3",
    "PkProbe.Addin4",
    "PkProbe.Addin5",
    "PkProbe.Addin6",
]


def delete_tree(root: int, path: str) -> str:
    assert winreg is not None
    w64 = winreg.KEY_WOW64_64KEY
    try:
        k = winreg.OpenKey(root, path, 0, winreg.KEY_ALL_ACCESS | w64)
    except OSError:
        return f"absent  {path}"
    try:
        while True:
            try:
                sub = winreg.EnumKey(k, 0)
            except OSError:
                break
            delete_tree(root, f"{path}\\{sub}")
    finally:
        winreg.CloseKey(k)
    winreg.DeleteKeyEx(root, path, w64, 0)
    return f"deleted {path}"


def main() -> int:
    if sys.platform != "win32" or winreg is None:
        print("ERROR: unregister_sw_probes.py must be executed on Windows.", file=sys.stderr)
        return 1

    for hive_name, root, pre in (
        ("HKCU", winreg.HKEY_CURRENT_USER, "Software"),
        ("HKLM", winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
    ):
        for guid in GUIDS:
            for sub in (
                f"{pre}\\Classes\\CLSID\\{guid}",
                f"{pre}\\SolidWorks\\Addins\\{guid}",
                f"{pre}\\SolidWorks\\AddInsStartup\\{guid}",
            ):
                print(hive_name, delete_tree(root, sub))
        for pid in PROGIDS:
            print(hive_name, delete_tree(root, f"{pre}\\Classes\\{pid}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
