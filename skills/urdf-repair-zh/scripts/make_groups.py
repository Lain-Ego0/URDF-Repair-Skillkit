# -*- coding: utf-8 -*-
"""Turn the SolidWorks exporter CSV into a link -> component grouping and audit the leftovers.

usage: python make_groups.py -c config.json

Reads  <export_csv>  (columns "Link Name", "Coordinate System", "SW Components", "Mass")
and    <work_dir>/probe.json  (written by probe_solidworks.ps1).
Writes <work_dir>/groups.json  [{link, cs, names}]
       <work_dir>/extras.json  [part names the exporter never used, excluding obvious jigs]
Prints a coverage report. Exit code 1 if an exported component is missing from the assembly.
"""
import argparse
import csv
import io
import json
import os
import re
import sys

JIG_PATTERNS = ("零位校准", "标记板", "calibration", "marking", "jig", "fixture", "参考件")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    a = ap.parse_args()
    cfg = json.load(io.open(a.config, encoding="utf-8-sig"))
    work = cfg["work_dir"]
    os.makedirs(work, exist_ok=True)

    csv_path = os.path.join(cfg["export_dir"], cfg["export_csv"])
    rows = list(csv.DictReader(io.open(csv_path, encoding="utf-8")))
    groups = []
    for r in rows:
        names = [n.strip() for n in (r.get("SW Components") or "").split(";") if n.strip()]
        groups.append({"link": r["Link Name"], "cs": r["Coordinate System"],
                       "names": names, "mass_exported": float(r["Mass"] or 0)})

    probe = json.load(io.open(os.path.join(work, "probe.json"), encoding="utf-8-sig"))
    comp_names = [c["Name"] for c in probe["Components"]]
    known = set(comp_names)
    frames = {f["Name"] for f in probe["Frames"]}

    used = set()
    missing = []
    for g in groups:
        for n in g["names"]:
            used.add(n)
            if n not in known:
                missing.append((g["link"], n))
    unused = [n for n in comp_names if n not in used]
    leftovers = [n for n in unused if "/" in n and not any(p in n for p in JIG_PATTERNS)]

    json.dump(groups, io.open(os.path.join(work, "groups.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump(leftovers, io.open(os.path.join(work, "extras.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print("links=%d grouped_components=%d assembly_components=%d"
          % (len(groups), len(used), len(known)))
    print("coordinate systems in assembly: %d (body frame '%s' %s)"
          % (len(frames), cfg["frames"]["body"],
             "present" if cfg["frames"]["body"] in frames else "MISSING"))
    print("exported components missing from the assembly: %d" % len(missing))
    for l, n in missing[:20]:
        print("  MISSING  %-26s %s" % (l, n))
    print("assembly components not used by any link: %d" % len(unused))
    for n in unused:
        tag = "REAL PART" if n in leftovers else "skip (jig / sub-assembly / obsolete)"
        print("  %-58s %s" % (n, tag))
    print("\nnext: put the REAL PARTs into config.extras{part: target_link}, then run extract_cad.ps1")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
