# -*- coding: utf-8 -*-
"""Classify exported mesh files: plaintext binary STL vs unusable (encrypted / too dense).

usage: python inspect_meshes.py <meshes-dir> [--max-faces 200000] [--json out.json]

For every *.STL it reports the header, byte entropy, whether the size matches the binary STL
layout (length == 84 + 50 * triangles), 4 KiB padding (encryption signal) and the triangle count.
Exit code 1 when at least one mesh is unusable.
"""
import argparse
import collections
import json
import math
import os
import struct
import sys


def inspect(path):
    raw = open(path, "rb").read()
    size = len(raw)
    n = struct.unpack_from("<I", raw, 80)[0] if size >= 84 else 0
    hist = collections.Counter(raw)
    entropy = -sum((c / size) * math.log2(c / size) for c in hist.values()) if size else 0.0
    exact = size == 84 + 50 * n and n > 0
    return {
        "file": os.path.basename(path),
        "size_bytes": size,
        "header_ascii": raw[:16].decode("latin1"),
        "header_hex": raw[:16].hex(),
        "entropy_bits_per_byte": round(entropy, 3),
        "size_multiple_of_4096": size % 4096 == 0,
        "binary_stl_layout_ok": exact,
        "triangles": n if exact else None,
        "verdict": ("ok" if exact and n <= 200000 else
                    "too_dense" if exact else "unreadable_ciphertext_or_not_binary_stl"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("meshes")
    ap.add_argument("--max-faces", type=int, default=200000)
    ap.add_argument("--json")
    a = ap.parse_args()

    files = sorted(f for f in os.listdir(a.meshes) if f.lower().endswith(".stl"))
    rows = [inspect(os.path.join(a.meshes, f)) for f in files]
    for r in rows:
        if r["triangles"] and r["triangles"] > a.max_faces:
            r["verdict"] = "too_dense"
    bad = [r for r in rows if r["verdict"] != "ok"]

    print("%-34s %10s %8s %6s %6s %-28s" % ("file", "size", "entropy", "84+50n", "4KiB", "verdict"))
    for r in rows:
        print("%-34s %10d %8.2f %6s %6s %-28s" % (
            r["file"], r["size_bytes"], r["entropy_bits_per_byte"],
            "yes" if r["binary_stl_layout_ok"] else "no",
            "yes" if r["size_multiple_of_4096"] else "no", r["verdict"]))
    print("\n%d files, %d usable, %d unusable" % (len(rows), len(rows) - len(bad), len(bad)))
    if bad and all(r["verdict"] == "unreadable_ciphertext_or_not_binary_stl" for r in bad):
        print("All meshes unreadable: re-tessellate from CAD (skill step 4).")
    elif bad:
        print("Some meshes exceed the face limit: decimate (skill step 5).")
    if a.json:
        json.dump({"max_faces": a.max_faces, "files": rows}, open(a.json, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
