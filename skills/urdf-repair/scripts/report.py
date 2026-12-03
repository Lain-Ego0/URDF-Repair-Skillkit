# -*- coding: utf-8 -*-
"""Write the data-driven part of the report: joint table, mass comparison, verification summary.

usage: python report.py -c config.json
Output: <output_dir>/REPORT.md  (tables + measured facts; write the narrative yourself)
"""
import argparse
import csv
import io
import json
import os
import xml.etree.ElementTree as ET


def raw_masses(raw_urdf):
    if not os.path.exists(raw_urdf):
        return {}
    root = ET.parse(raw_urdf).getroot()
    out = {}
    for l in root.findall("link"):
        m = l.find("inertial/mass")
        if m is not None:
            out[l.get("name")] = float(m.get("value"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    a = ap.parse_args()
    cfg = json.load(io.open(a.config, encoding="utf-8-sig"))
    out = cfg["output_dir"]
    man = json.load(io.open(os.path.join(out, "manifest.json"), encoding="utf-8"))
    ev = os.path.join(out, "evidence")

    def load(name):
        p = os.path.join(ev, name)
        return json.load(io.open(p, encoding="utf-8")) if os.path.exists(p) else None

    stat = load("validation_static.json")
    mj = load("validation_mujoco.json")
    render = load("render_report.json")
    viewer = load("viewer_robotsfan.json")

    rows = list(csv.DictReader(io.open(os.path.join(out, "joint_mapping.csv"), encoding="utf-8-sig")))
    joint_md = ["| joint | axis (adopted) | axis (CAD) | lower rad | upper rad | effort N·m | velocity rad/s | damping | friction |",
                "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        joint_md.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["joint"], r["adopted axis"], r["CAD axis"], r["lower rad"], r["upper rad"],
            r["effort Nm"], r["velocity rad/s"], r["damping"], r["friction"]))

    old = raw_masses(os.path.join(cfg["export_dir"], cfg["export_urdf"]))
    link_mp = load("link_mass_properties.json") or {"links": {}}
    mass_md = ["| link | mass kg (this build) | mass kg (raw export) | delta g |", "|---|---|---|---|"]
    total_new = 0.0
    for ln, info in sorted(link_mp["links"].items()):
        m = info["mass_kg"]
        total_new += m
        o = old.get(ln)
        mass_md.append("| %s | %.4f | %s | %s |" % (
            ln, m, "%.4f" % o if o is not None else "-",
            "%+.1f" % (1000 * (m - o)) if o is not None else "-"))
    mass_md.append("| **total** | **%.4f** | **%.4f** | **%+.1f** |" % (
        total_new, sum(old.values()), 1000 * (total_new - sum(old.values()))))

    mesh_md = ["| mesh | triangles | CAD triangles | simplified |", "|---|---|---|---|"]
    for m in man["meshes"]:
        mesh_md.append("| %s | %d | %d | %s |" % (m["file"], m["triangles"], m["triangles_cad"],
                                                 "yes" if m["simplified"] else "no"))

    verify = []
    if stat:
        s = stat["summary"]
        verify.append("- static: PASS - %d links, %d joints, total mass %.5f kg" % (
            s["links"], s["joints"], s["total_mass_kg"]))
    if mj:
        verify.append("- MuJoCo %s: delivered %d bodies / %d joints / %d meshes; floating-root check "
                      "%d bodies, max mass error %.1e kg, max inertia error %.1e" % (
                          mj["engine"].split()[-1], mj["delivered"]["nbody"], mj["delivered"]["njnt"],
                          mj["delivered"]["nmesh"], mj["floating_root"]["nbody"],
                          mj["max_mass_error_kg"], mj["max_principal_inertia_relative_error"]))
    if render:
        verify.append("- local WebGL renders: %d images, %d errors" % (
            len(render["shots"]), len(render["errors"])))
    if viewer:
        verify.append("- third-party viewer: %s (%d files uploaded)" % (
            "loaded" if viewer.get("ok") else "FAILED", viewer.get("files", 0)))

    doc = """# {robot} - corrected URDF

Source assembly: `{asm}`
Raw export: `{raw}`
Body frame: `{frame}` (origin {origin} m in assembly coordinates, +Z up / +X forward / +Y left)
Links / joints: {links} / {joints} - DOF {joints}
Total mass: {mass:.5f} kg

## Joints, limits and actuator parameters

{joints_table}

## Mass comparison against the raw export

{mass_table}

The raw exporter writes `mass = mesh volume x 1000 kg/m^3`. CAD density and mass overrides
(motor modules, batteries) are the physical values; recompute and explain every large delta.

## Meshes

{mesh_table}

## Verification

{verify}

## Known limitations

- Joint limits are inherited from the family contract, not measured on this structure.
- Collision meshes are the visual meshes; add simplified collision geometry for physics.
- The zero pose reproduces the CAD assembly pose.
- Mesh decimation keeps the shape within a few percent volume error but is not the raw CAD tessellation.
""".format(robot=man["robot"], asm=man["source_assembly"], raw=man["raw_export_urdf"],
           frame=man["body_frame"]["name"],
           origin=", ".join("%.5f" % v for v in man["body_frame"]["origin_in_assembly_m"]),
           links=man["links"], joints=man["joints"], mass=man["total_mass_kg"],
           joints_table="\n".join(joint_md), mass_table="\n".join(mass_md),
           mesh_table="\n".join(mesh_md),
           verify="\n".join(verify) if verify else "- not run yet")

    io.open(os.path.join(out, "REPORT.md"), "w", encoding="utf-8").write(doc)
    print("wrote", os.path.join(out, "REPORT.md"))


if __name__ == "__main__":
    main()
