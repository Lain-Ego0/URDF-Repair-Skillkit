# -*- coding: utf-8 -*-
"""Build the corrected URDF package from the CAD extraction and the config joint contract.

usage: python build_urdf.py -c config.json

Inputs : <work_dir>/evidence/sw_extract.json (extract_cad.ps1), <work_dir>/meshes/*.STL
         <export_dir>/<export_urdf>  (kinematic tree and joint names of the raw export)
         config.joints / config.extras / config.frames / config.max_faces
Outputs: <output_dir>/urdf/<robot>.urdf, meshes/, joint_mapping.csv, manifest.json,
         evidence/decimation.json, evidence/link_mass_properties.json

Conventions implemented here (see references/conventions.md):
  * body frame from CAD (config.frames.body), every joint rpy = 0 when the CAD link frames share it;
  * inertia off-diagonals negated (SolidWorks products of inertia -> URDF tensor);
  * decimation to config.max_faces with a signed-volume guard.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET

import numpy as np

# ----------------------------------------------------------------------------- helpers


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def read_stl(path):
    raw = open(path, "rb").read()
    n = struct.unpack_from("<I", raw, 80)[0]
    if len(raw) != 84 + 50 * n:
        raise SystemExit("%s is not a plaintext binary STL" % path)
    a = np.frombuffer(raw[84:], dtype=np.uint8).reshape(n, 50)
    return a[:, 12:48].copy().view("<f4").astype(np.float64).reshape(n, 3, 3)


def write_stl(path, tri, note):
    tri = np.asarray(tri, dtype=np.float64)
    with open(path, "wb") as f:
        head = bytearray(80)
        text = note.encode("ascii", "replace")[:80]
        head[:len(text)] = text
        f.write(bytes(head))
        f.write(struct.pack("<I", len(tri)))
        a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
        nrm = np.cross(b - a, c - a)
        ln = np.linalg.norm(nrm, axis=1, keepdims=True)
        ln[ln == 0] = 1.0
        nrm = nrm / ln
        buf = np.zeros((len(tri), 50), dtype=np.uint8)
        buf[:, 0:12] = np.ascontiguousarray(nrm.astype("<f4")).view(np.uint8).reshape(-1, 12)
        buf[:, 12:48] = np.ascontiguousarray(tri.astype("<f4")).view(np.uint8).reshape(-1, 36)
        f.write(buf.tobytes())


def cs(arr):
    """SolidWorks IMathTransform.ArrayData -> (R, t); p_assembly = R @ p_frame + t."""
    t = np.array(arr, float)
    R = np.array([[t[0], t[3], t[6]], [t[1], t[4], t[7]], [t[2], t[5], t[8]]])
    if abs(t[12] - 1.0) > 1e-9:
        raise SystemExit("coordinate system scale != 1: %r" % t[12])
    return R, t[9:12]


def tensor_from_sw(v):
    """SolidWorks 3x3 (row major, products of inertia) -> URDF inertia tensor."""
    a = np.array(v, float)
    M = a.reshape(3, 3) if a.size == 9 else np.array(
        [[a[0], a[1], a[2]], [a[1], a[3], a[4]], [a[2], a[4], a[5]]])
    T = M.copy()
    for i in range(3):
        for j in range(3):
            if i != j:
                T[i, j] = -M[i, j]
    return T


def sw_from_tensor(T):
    return [T[0, 0], -T[0, 1], -T[0, 2], T[1, 1], -T[1, 2], T[2, 2]]


def combine(parts):
    m = sum(p[0] for p in parts)
    com = sum(p[0] * np.asarray(p[1]) for p in parts) / m
    T = np.zeros((3, 3))
    for mi, ci, Ti in parts:
        r = np.asarray(ci) - com
        T += np.asarray(Ti) + mi * (r.dot(r) * np.eye(3) - np.outer(r, r))
    return m, com, T


def signed_volume(tri):
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def simplify(tri, max_faces, label):
    if len(tri) <= max_faces:
        return tri, {"link": label, "triangles_before": len(tri), "triangles_after": len(tri),
                     "simplified": False}
    import fast_simplification
    pts = tri.reshape(-1, 3)
    uniq, inv = np.unique(np.round(pts, 7), axis=0, return_inverse=True)   # weld: STL is unindexed
    faces = inv.reshape(-1, 3).astype(np.int64)
    v2, f2 = fast_simplification.simplify(uniq.astype(np.float32), faces, target_count=int(max_faces))
    out = v2[f2].astype(np.float64)
    v0, v1 = signed_volume(tri), signed_volume(out)
    if abs(v1) < 1e-12 or v1 * v0 <= 0:
        raise SystemExit("decimation broke the shell of " + label)
    area = np.linalg.norm(np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0]), axis=1) / 2
    out = out[area > 1e-12]
    return out, {"link": label, "triangles_before": len(tri), "triangles_after": int(len(out)),
                 "simplified": True, "volume_before_m3": v0, "volume_after_m3": signed_volume(out),
                 "volume_relative_error": abs(signed_volume(out) - v0) / abs(v0)}


def fmt(v):
    return format(float(v), ".12g")


def vec(v):
    return " ".join(fmt(x) for x in v)


# ----------------------------------------------------------------------------- load
ap = argparse.ArgumentParser()
ap.add_argument("-c", "--config", required=True)
args = ap.parse_args()
cfg = json.load(io.open(args.config, encoding="utf-8-sig"))
robot = cfg["robot"]
work = cfg["work_dir"]
out = cfg["output_dir"]
export_dir = cfg["export_dir"]
raw_urdf = os.path.join(export_dir, cfg["export_urdf"])

ev = json.load(io.open(os.path.join(work, "evidence", "sw_extract.json"), encoding="utf-8-sig"))
if ev.get("Errors"):
    raise SystemExit("extraction reported errors: %s" % ev["Errors"])
links_mp = {x["Link"]: x for x in ev["Links"]}
frames = {f["Name"]: f["Array"] for f in ev["Frames"]}
extras = {os.path.basename(e["File"]): e for e in ev["Extras"]}
groups = {g["link"]: g for g in json.load(io.open(os.path.join(work, "groups.json"), encoding="utf-8"))}

Rb, tb = cs(frames[cfg["frames"]["body"]])
Rg, tg = cs(frames[cfg["frames"]["export_root"]])
if not np.allclose(Rb, np.eye(3), atol=1e-6):
    print("WARNING: body frame %s is not axis aligned with the assembly (check it)" % cfg["frames"]["body"])


def frame_cs(link):
    """Coordinate system used as the link frame: the body frame replaces the export root."""
    return cfg["frames"]["body"] if link == "base_link" else groups[link]["cs"]


def frame_rt(link):
    return cs(frames[frame_cs(link)])


# ----------------------------------------------------------------------------- link data
link_info = {}
for name, mp in links_mp.items():
    T = tensor_from_sw(mp["Inertia"])
    com = np.array(mp["COM"], float)
    if name == "base_link":
        com = Rg @ com - Rb.T @ tb          # export root -> body frame
        T = Rg @ T @ Rg.T
    link_info[name] = {"mass": float(mp["MassKg"]), "com": com, "T": T,
                       "components": [c["Name"] for c in mp["Components"]], "extra": []}

extra_rows = []
for part, target in (cfg.get("extras") or {}).items():
    safe = re.sub(r'[\\/:*?"<>|]', "_", part)
    key = "extra_" + safe + ".STL"
    if key not in extras:
        raise SystemExit("extra part not extracted: %s (expected %s)" % (part, key))
    e = extras[key]
    tri_asm = read_stl(os.path.join(work, "evidence", e["File"]))
    R, t = frame_rt(target)
    v = (R.T @ (tri_asm.reshape(-1, 3) - t).T).T.reshape(tri_asm.shape)
    T_asm = tensor_from_sw(e["Inertia"])
    com = R.T @ (np.array(e["COM"], float) - t)
    T = R.T @ T_asm @ R
    tri_path = os.path.join(work, "evidence", "_x_" + safe + ".STL")
    write_stl(tri_path, v, "extra part %s; link frame" % safe[:40])
    link_info[target]["extra"].append({"part": part, "file": tri_path, "mass": float(e["MassKg"]),
                                       "com": com, "T": T})
    extra_rows.append({"part": part, "target_link": target, "mass_kg": float(e["MassKg"])})

# ----------------------------------------------------------------------------- kinematics
raw = ET.parse(raw_urdf).getroot()
raw_joints = []
for j in raw.findall("joint"):
    o = j.find("origin")
    ax = j.find("axis")
    raw_joints.append({
        "name": j.get("name"), "type": j.get("type"),
        "parent": j.find("parent").get("link"), "child": j.find("child").get("link"),
        "axis_cad": [float(v) for v in ax.get("xyz").split()] if ax is not None else [0, 0, 0]})

contract = {j["name"]: j for j in cfg["joints"]}
missing = [j["name"] for j in raw_joints if j["name"] not in contract]
if missing:
    raise SystemExit("config.joints has no entry for: %s" % missing)

pos_link = {name: cs(frames[frame_cs(name)])[1] for name in link_info}
joint_rows = []
for j in raw_joints:
    R_rel = frame_rt(j["parent"])[0].T @ frame_rt(j["child"])[0]
    ang = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(R_rel) - 1) / 2))))
    if ang > 1e-4:
        raise SystemExit("link frames of %s differ by %.4f deg - fix the coordinate systems first"
                         % (j["name"], ang))
    c = contract[j["name"]]
    joint_rows.append({"name": j["name"], "parent": j["parent"], "child": j["child"],
                       "origin": pos_link[j["child"]] - pos_link[j["parent"]],
                       "axis_cad": j["axis_cad"], "type_raw": j["type"],
                       "axis": list(c["axis"]), "lower": float(c["lower"]), "upper": float(c["upper"]),
                       "effort": float(c["effort"]), "velocity": float(c["velocity"]),
                       "damping": float(c["damping"]), "friction": float(c["friction"])})

# ----------------------------------------------------------------------------- write package
mesh_dir = os.path.join(out, "meshes")
urdf_dir = os.path.join(out, "urdf")
ev_dir = os.path.join(out, "evidence")
for d in (mesh_dir, urdf_dir, ev_dir):
    os.makedirs(d, exist_ok=True)

COLOURS = {"base_link": "0.72 0.74 0.78", "torso": "0.66 0.69 0.74", "leg": "0.86 0.80 0.68",
           "arm": "0.62 0.76 0.90", "foot": "0.28 0.30 0.33"}


def colour_for(link):
    if link == "base_link":
        return COLOURS["base_link"]
    if "torso" in link:
        return COLOURS["torso"]
    if "ankle_roll" in link or "foot" in link:
        return COLOURS["foot"]
    if "arm" in link or "elbow" in link or "hand" in link:
        return COLOURS["arm"]
    return COLOURS["leg"]


robot_el = ET.Element("robot", name=robot)
mesh_records, decimation, final_mass = [], [], {}
for name, info in link_info.items():
    tri = read_stl(os.path.join(work, "meshes", name + ".STL")).reshape(-1, 3, 3)
    if name == "base_link":
        tri = (Rg @ tri.reshape(-1, 3).T).T + (-Rb.T @ tb)
        tri = tri.reshape(-1, 3, 3)
    parts = [(info["mass"], info["com"], info["T"])]
    for ex in info["extra"]:
        tri = np.concatenate([tri, read_stl(ex["file"])])
        parts.append((ex["mass"], ex["com"], ex["T"]))
    mass, com, T = combine(parts)
    final_mass[name] = mass
    tri, dec = simplify(tri, int(cfg.get("max_faces", 120000)), name)
    decimation.append(dec)
    stl = os.path.join(mesh_dir, name + ".STL")
    write_stl(stl, tri, "CAD tessellation; link frame; SI meters; %s" % name)
    v = tri.reshape(-1, 3)
    mesh_records.append({"file": name + ".STL", "link": name, "triangles": int(len(tri)),
                         "triangles_cad": dec["triangles_before"], "simplified": dec["simplified"],
                         "bounds_min": v.min(0).tolist(), "bounds_max": v.max(0).tolist(),
                         "sha256": sha256(stl), "size_bytes": os.path.getsize(stl)})

    L = ET.SubElement(robot_el, "link", name=name)
    ine = ET.SubElement(L, "inertial")
    ET.SubElement(ine, "origin", xyz=vec(com), rpy="0 0 0")
    ET.SubElement(ine, "mass", value=fmt(mass))
    ET.SubElement(ine, "inertia", **{k: fmt(x) for k, x in zip(
        ("ixx", "ixy", "ixz", "iyy", "iyz", "izz"), sw_from_tensor(T))})
    for kind in ("visual", "collision"):
        V = ET.SubElement(L, kind)
        ET.SubElement(V, "origin", xyz="0 0 0", rpy="0 0 0")
        g = ET.SubElement(V, "geometry")
        ET.SubElement(g, "mesh", filename="../meshes/%s.STL" % name)
        if kind == "visual":
            m = ET.SubElement(V, "material", name="%s_material" % name)
            ET.SubElement(m, "color", rgba=colour_for(name) + " 1")

for j in joint_rows:
    J = ET.SubElement(robot_el, "joint", name=j["name"], type="revolute")
    ET.SubElement(J, "origin", xyz=vec(j["origin"]), rpy="0 0 0")
    ET.SubElement(J, "parent", link=j["parent"])
    ET.SubElement(J, "child", link=j["child"])
    ET.SubElement(J, "axis", xyz=" ".join("%g" % a for a in j["axis"]))
    ET.SubElement(J, "limit", lower=fmt(j["lower"]), upper=fmt(j["upper"]),
                  effort=fmt(j["effort"]), velocity=fmt(j["velocity"]))
    ET.SubElement(J, "dynamics", damping=fmt(j["damping"]), friction=fmt(j["friction"]))

ET.indent(robot_el, space="  ")
urdf_path = os.path.join(urdf_dir, "%s.urdf" % robot)
ET.ElementTree(robot_el).write(urdf_path, encoding="utf-8", xml_declaration=True)

# ----------------------------------------------------------------------------- reports
with io.open(os.path.join(out, "joint_mapping.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["joint", "parent", "child", "CAD axis", "adopted axis", "same as CAD",
                "lower rad", "upper rad", "effort Nm", "velocity rad/s", "damping", "friction",
                "raw export type"])
    for j in joint_rows:
        w.writerow([j["name"], j["parent"], j["child"],
                    " ".join("%g" % a for a in j["axis_cad"]),
                    " ".join("%g" % a for a in j["axis"]),
                    "yes" if list(j["axis"]) == [float(a) for a in j["axis_cad"]] else "no",
                    fmt(j["lower"]), fmt(j["upper"]), fmt(j["effort"]), fmt(j["velocity"]),
                    fmt(j["damping"]), fmt(j["friction"]), j["type_raw"]])

total = sum(final_mass.values())
manifest = {
    "robot": robot, "config": os.path.abspath(args.config),
    "source_assembly": cfg["assembly"], "source_assembly_sha256": sha256(cfg["assembly"]),
    "raw_export_urdf": raw_urdf, "raw_export_sha256": sha256(raw_urdf),
    "urdf": "urdf/%s.urdf" % robot, "urdf_sha256": sha256(urdf_path),
    "links": len(link_info), "joints": len(joint_rows),
    "total_mass_kg": total,
    "body_frame": {"name": cfg["frames"]["body"],
                   "origin_in_assembly_m": tb.tolist(),
                   "convention": "+Z up, +X forward, +Y left; joint rpy = 0"},
    "max_faces": int(cfg.get("max_faces", 120000)),
    "mesh_triangles_total": sum(m["triangles"] for m in mesh_records),
    "mesh_bytes_total": sum(m["size_bytes"] for m in mesh_records),
    "meshes": mesh_records, "decimation": decimation, "added_parts": extra_rows,
}
json.dump(manifest, io.open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
json.dump({"links": {k: {"mass_kg": v["mass"], "com": v["com"].tolist(),
                         "inertia_urdf": sw_from_tensor(v["T"]),
                         "components": v["components"],
                         "extra_parts": [e["part"] for e in v["extra"]]}
                     for k, v in link_info.items()}},
          io.open(os.path.join(ev_dir, "link_mass_properties.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
json.dump(decimation, io.open(os.path.join(ev_dir, "decimation.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("wrote %s\nlinks=%d joints=%d total_mass=%.5f kg triangles=%d"
      % (urdf_path, len(link_info), len(joint_rows), total,
         manifest["mesh_triangles_total"]))
