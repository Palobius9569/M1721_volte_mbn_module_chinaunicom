#!/usr/bin/env python3
"""Build a flashable Magisk zip for the M6 Note Unicom VoLTE MBN module.

Usage:
    python build.py

No third-party dependencies.  The source tree lives in ./src; README.md and
docs/FULL_SETUP.md are included in the zip as human-readable documentation.
"""

from __future__ import annotations

import hashlib
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DIST = ROOT / "dist"
VERSION = "v1.0.0"
ZIP_NAME = f"m6n_volte_mbn_module-{VERSION}.zip"
MBN_REL = "system/etc/firmware/modem_config/AA1/AA_CU_mcfg_sw.mbn"
MBN_SHA256 = "cf6d2595d5522a9922e013406e955d3c4a8a477aaed7f2d0f5d715a9dcd46511"
MBN_SIZE = 32972
EXECUTABLES = {
    "post-fs-data.sh",
    "META-INF/com/google/android/update-binary",
}
DOCS = ("README.md", "docs/FULL_SETUP.md")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_sources() -> list[tuple[str, bytes, int]]:
    """Return (arcname, data, mode) entries in stable order."""
    entries: list[tuple[str, bytes, int]] = []
    for p in sorted(SRC.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(SRC).as_posix()
        mode = 0o755 if rel in EXECUTABLES else 0o644
        entries.append((rel, p.read_bytes(), mode))
    # Put entry points first for readability in zip listings.
    preferred = [
        "META-INF/com/google/android/update-binary",
        "META-INF/com/google/android/updater-script",
        "module.prop",
        "post-fs-data.sh",
    ]
    rank = {name: i for i, name in enumerate(preferred)}
    entries.sort(key=lambda item: (rank.get(item[0], 10_000), item[0]))
    # Documentation is optional for Magisk but useful when the zip is opened.
    for rel in DOCS:
        p = ROOT / rel
        entries.append((rel, p.read_bytes(), 0o644))
    return entries


def main() -> int:
    # ---- sanity checks on the source tree ---------------------------------
    mbn = SRC / MBN_REL
    if not mbn.is_file():
        print(f"ERROR: missing {mbn}", file=sys.stderr)
        return 1
    data = mbn.read_bytes()
    if len(data) != MBN_SIZE or sha256(data) != MBN_SHA256:
        print("ERROR: MBN checksum/size mismatch", file=sys.stderr)
        print("  got size", len(data), "sha256", sha256(data), file=sys.stderr)
        return 1

    module_prop = (SRC / "module.prop").read_text(encoding="utf-8")
    for must in ("id=m6n_volte_mbn_test", "version=" + VERSION, "versionCode=2"):
        if must not in module_prop:
            print("ERROR: module.prop missing:", must, file=sys.stderr)
            return 1
    shell = (SRC / "post-fs-data.sh").read_bytes()
    if b"\r" in shell:
        print("ERROR: post-fs-data.sh has CRLF line endings", file=sys.stderr)
        return 1
    if not shell.startswith(b"#!/system/bin/sh\n") or b"resetprop ro.meizu.voip.support true" not in shell:
        print("ERROR: unexpected post-fs-data.sh content", file=sys.stderr)
        return 1
    updater = (SRC / "META-INF/com/google/android/updater-script").read_bytes()
    if updater != b"#MAGISK\n":
        print("ERROR: updater-script must be '#MAGISK\\n'", file=sys.stderr)
        return 1
    installer = (SRC / "META-INF/com/google/android/update-binary").read_bytes()
    if b"install_module" not in installer or b"util_functions.sh" not in installer:
        print("ERROR: update-binary is not the Magisk module installer", file=sys.stderr)
        return 1

    # ---- build zip ---------------------------------------------------------
    DIST.mkdir(exist_ok=True)
    out = DIST / ZIP_NAME
    entries = read_sources()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        # Explicit directory entries with sane 0755 permissions are nice for
        # unzip/7-Zip/busybox implementations used by Magisk.
        dirs = set()
        for arcname, _, _ in entries:
            parts = arcname.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                d = "/".join(parts[:i]) + "/"
                if d not in dirs:
                    dirs.add(d)
                    zi = zipfile.ZipInfo(d)
                    zi.create_system = 3
                    zi.external_attr = (0o40755 << 16) | 0x10
                    zi.compress_type = zipfile.ZIP_STORED
                    zf.writestr(zi, b"")
        for arcname, payload, mode in entries:
            zi = zipfile.ZipInfo(arcname)
            zi.create_system = 3  # Unix attributes are honoured by unzip
            zi.external_attr = (0o100000 | mode) << 16
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.date_time = (2026, 12, 19, 0, 0, 0)
            zf.writestr(zi, payload)

    # ---- verify the built artifact ----------------------------------------
    with zipfile.ZipFile(out) as zf:
        bad = zf.testzip()
        if bad is not None:
            print("ERROR: corrupt zip entry:", bad, file=sys.stderr)
            return 1
        names = zf.namelist()
        required = {
            "META-INF/com/google/android/update-binary",
            "META-INF/com/google/android/updater-script",
            "module.prop",
            "post-fs-data.sh",
            MBN_REL,
            "README.md",
            "docs/FULL_SETUP.md",
        }
        missing = required - set(names)
        if missing:
            print("ERROR: zip is missing:", sorted(missing), file=sys.stderr)
            return 1
        if zf.read(MBN_REL) != data:
            print("ERROR: packaged MBN differs from source", file=sys.stderr)
            return 1
        for exe in EXECUTABLES:
            info = zf.getinfo(exe)
            if (info.external_attr >> 16) & 0o111 == 0:
                print("ERROR: not marked executable:", exe, file=sys.stderr)
                return 1
        if zf.read("README.md") != (ROOT / "README.md").read_bytes():
            print("ERROR: README mismatch", file=sys.stderr)
            return 1

    digest = sha256(out.read_bytes())
    (DIST / "SHA256SUMS.txt").write_text(f"{digest}  {out.name}\n", encoding="ascii")
    print(f"built: {out}")
    print(f"size:  {out.stat().st_size} bytes")
    print(f"sha256: {digest}")
    print("entries:")
    with zipfile.ZipFile(out) as zf:
        for info in zf.infolist():
            if not info.is_dir():
                print(f"  {info.file_size:7d}  {(info.external_attr >> 16) & 0o777:04o}  {info.filename}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
