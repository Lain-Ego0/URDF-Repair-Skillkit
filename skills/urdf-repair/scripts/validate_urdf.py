# -*- coding: utf-8 -*-
"""Static validation of the corrected URDF: structure, inertia, meshes, kinematics, renders.

usage: python validate_urdf.py -c config.json
Writes <output_dir>/evidence/validation_static.json and pose renders, and exits non-zero on failure.
"""
import argparse
import io
import json
import math
import os
import struct

import numpy as np
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont


def read_stl(p):
    raw = open(p, "rb").read()
    n = struct.unpack_from("<I", raw, 80)[0]
    assert len(raw) == 84 + 50 * n, p
    a = np.frombuffer(raw[84:], dtype=np.uint8).reshape(n, 50)
    return a[:, 12:48].copy().view("<f4").astype(np.float64).reshape(n, 3, 3)


def rpy_R(rpy):
    a, b, c = rpy
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    return (np.array([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]]) @
            np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]]) @
            np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]))


def axis_rot(axis, q):
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(q) * K + (1 - math.cos(q)) * (K @ K)


def parse(path):
    r = ET.parse(path).getroot()
    links = {}
    for l in r.findall("link"):
        ine = l.find("inertial")
        o = ine.find("origin")
        i = ine.find("inertia")
        T = np.array([[float(i.get("ixx")), float(i.get("ixy")), float(i.get("ixz"))],
                      [float(i.get("ixy")), float(i.get("iyy")), float(i.get("iyz"))],
                      [float(i.get("ixz")), float(i.get("iyz")), float(i.get("izz"))]])
        links[l.get("name")] = {
            "mass": float(ine.find("mass").get("value")),
            "com": np.array([float(v) for v in o.get("xyz").split()]), "T": T,
            "mesh": l.find("visual/geometry/mesh").get("filename")}
    joints = []
    for j in r.findall("joint"):
        o, lim, dyn = j.find("origin"), j.find("limit"), j.find("dynamics")
        joints.append({
            "name": j.get("name"), "type": j.get("type"),
            "parent": j.find("parent").get("link"), "child": j.find("child").get("link"),
            "xyz": np.array([float(v) for v in o.get("xyz", "0 0 0").split()]),
            "rpy": np.array([float(v) for v in o.get("rpy", "0 0 0").split()]),
            "axis": np.array([float(v) for v in j.find("axis").get("xyz").split()]),
            "lower": float(lim.get("lower")) if lim is not None else 0.0,
            "upper": float(lim.get("upper")) if lim is not None else 0.0,
            "effort": float(lim.get("effort")) if lim is not None else 0.0,
            "velocity": float(lim.get("velocity")) if lim is not None else 0.0,
            "damping": float(dyn.get("damping")) if dyn is not None else None,
            "friction": float(dyn.get("friction")) if dyn is not None else None})
    return r.get("name"), links, joints


def fk(links, joints, q=None):
    q = q or {}
    T = {}
    roots = [l for l in links if l not in {j["child"] for j in joints}]
    assert len(roots) == 1, roots
    T[roots[0]] = np.eye(4)
    rem = list(joints)
    while rem:
        ready = [j for j in rem if j["parent"] in T]
        assert ready, "disconnected tree"
        for j in ready:
            A = np.eye(4)
            A[:3, :3] = rpy_R(j["rpy"])
            A[:3, 3] = j["xyz"]
            B = np.eye(4)
            if j["type"] in ("revolute", "continuous"):
                B[:3, :3] = axis_rot(j["axis"], q.get(j["name"], 0.0))
            T[j["child"]] = T[j["parent"]] @ A @ B
            rem.remove(j)
    return T


PALETTE = [(222, 86, 72), (74, 144, 226), (242, 201, 76), (86, 190, 128), (186, 96, 216),
           (44, 190, 190), (238, 150, 46), (140, 140, 240), (126, 220, 96), (238, 108, 166),
           (150, 120, 80), (90, 130, 170)]


def render(links, T, mesh_dir, out_png, views, title, size=(760, 760)):
    pts = {}
    for name, L in links.items():
        tri = read_stl(os.path.join(mesh_dir, os.path.basename(L["mesh"])))
        v = tri.reshape(-1, 3)
        A = T[name]
        pts[name] = (A[:3, :3] @ v.T).T + A[:3, 3]
    P = np.vstack(list(pts.values()))
    lo, hi = P.min(0), P.max(0)
    ctr, rng = (lo + hi) / 2, max((hi - lo).max(), 1e-6)
    W, H = size
    canvas = Image.new("RGB", (W * len(views), H), (248, 248, 250))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
    except Exception:
        font = ImageFont.load_default()
    for k, (label, R) in enumerate(views):
        order = sorted(links, key=lambda n: (R @ (pts[n] - ctr).T)[2].mean())
        scale = 0.8 * min(W, H) / rng
        for i, name in enumerate(order):
            Q = (R @ (pts[name] - ctr).T).T
            px = (Q[:, 0] * scale + W / 2).astype(int)
            py = (-Q[:, 1] * scale + H / 2).astype(int)
            col = np.array(PALETTE[(i * 5 + len(name)) % len(PALETTE)])
            depth = Q[:, 2]
            shade = 0.55 + 0.45 * (depth - depth.min()) / max(1e-9, np.ptp(depth))
            ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
            for j in np.nonzero(ok)[0]:
                canvas.putpixel((k * W + px[j], py[j]), tuple(int(x) for x in col * shade[j]))
        d.text((k * W + 10, 8), "%s | %s" % (title, label), fill=(30, 30, 30), font=font)
    canvas.save(out_png)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    a = ap.parse_args()
    cfg = json.load(io.open(a.config, encoding="utf-8-sig"))
    out = cfg["output_dir"]
    urdf = os.path.join(out, "urdf", "%s.urdf" % cfg["robot"])
    mesh_dir = os.path.join(out, "meshes")
    ev = os.path.join(out, "evidence")
    os.makedirs(ev, exist_ok=True)

    name, links, joints = parse(urdf)
    print("robot=%s links=%d joints=%d" % (name, len(links), len(joints)))
    checks = {}

    # ---- structure
    children = {j["child"] for j in joints}
    roots = [l for l in links if l not in children]
    assert roots == ["base_link"], roots
    assert len(links) == len(joints) + 1, (len(links), len(joints))
    assert all(j["type"] == "revolute" for j in joints), [j["name"] for j in joints if j["type"] != "revolute"]
    assert all(j["lower"] < j["upper"] for j in joints), [j["name"] for j in joints if j["lower"] >= j["upper"]]
    assert all(j["effort"] > 0 and j["velocity"] > 0 for j in joints)
    assert all(abs(np.linalg.norm(j["axis"]) - 1) < 1e-9 for j in joints)
    assert all(np.allclose(j["rpy"], 0) for j in joints), "joint rpy should be 0 in a body frame"
    checks["structure"] = {"links": len(links), "joints": len(joints),
                           "dof": sum(1 for j in joints if j["type"] != "fixed")}

    # ---- inertia
    inertia_rows = []
    for ln, L in links.items():
        eig = np.sort(np.linalg.eigvalsh(L["T"]))
        assert eig.min() > 0, (ln, eig)
        assert eig[2] <= eig[0] + eig[1] + 1e-9 * eig[2], (ln, eig)
        inertia_rows.append({"link": ln, "mass_kg": L["mass"], "eigen": eig.tolist()})
    checks["inertia"] = inertia_rows

    # ---- meshes
    mesh_rows = []
    for ln, L in links.items():
        p = os.path.join(mesh_dir, os.path.basename(L["mesh"]))
        assert os.path.exists(p), p
        tri = read_stl(p)
        v = tri.reshape(-1, 3)
        assert np.isfinite(v).all()
        ext = np.ptp(v, axis=0)
        assert 1e-3 < ext.max() < 5.0, (ln, ext)
        assert len(tri) <= int(cfg.get("max_faces", 120000)), (ln, len(tri))
        mesh_rows.append({"file": os.path.basename(p), "triangles": len(tri),
                          "bounds_min": v.min(0).tolist(), "bounds_max": v.max(0).tolist()})
    checks["meshes"] = mesh_rows

    # ---- zero pose geometry
    T = fk(links, joints)
    allv = {n: (T[n][:3, :3] @ read_stl(os.path.join(mesh_dir, os.path.basename(L["mesh"]))).reshape(-1, 3).T).T + T[n][:3, 3]
            for n, L in links.items()}
    P = np.vstack(list(allv.values()))
    lo, hi = P.min(0), P.max(0)
    kc = cfg.get("kinematics_checks") or {}
    up = {"X": 0, "Y": 1, "Z": 2}.get(kc.get("up_axis", "Z"), 2)
    if kc.get("lowest_links"):
        lowest = min(float(allv[n][:, up].min()) for n in kc["lowest_links"] if n in allv)
        assert lowest < 0, lowest
    if kc.get("highest_link") and kc["highest_link"] in allv:
        highest = float(allv[kc["highest_link"]][:, up].max())
        assert highest > 0, highest
    checks["zero_pose"] = {"bounds_min": lo.tolist(), "bounds_max": hi.tolist(),
                           "size": (hi - lo).tolist(), "up_axis": kc.get("up_axis", "Z")}

    # ---- random admissible poses stay finite
    rng = np.random.default_rng(3)
    for _ in range(20):
        q = {j["name"]: float(rng.uniform(j["lower"], j["upper"])) for j in joints}
        Tp = fk(links, joints, q)
        for n in links:
            assert np.isfinite(Tp[n]).all()

    total = sum(L["mass"] for L in links.values())
    com = sum(L["mass"] * L["com"] for L in links.values()) / total
    print("total mass %.5f kg  com %s" % (total, np.round(com, 4)))

    views = [("iso", np.array([[0.821, 0.462, 0.336], [0, 0.588, -0.809], [-0.574, 0.667, 0.483]])),
             ("front +X", np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float)),
             ("side +Y", np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]], float))]
    render(links, T, mesh_dir, os.path.join(out, "URDF_preview.png"), views, name)
    flex = {j["name"]: (0.7 * j["upper"] if abs(j["upper"]) > abs(j["lower"]) else 0.7 * j["lower"])
            for j in joints}
    render(links, fk(links, joints, flex), mesh_dir, os.path.join(ev, "render_flex.png"), views, name + " flex")
    checks["render"] = ["URDF_preview.png", "evidence/render_flex.png"]

    checks["summary"] = {"status": "PASS", "robot": name, "links": len(links), "joints": len(joints),
                         "total_mass_kg": total, "com_m": com.tolist()}
    json.dump(checks, io.open(os.path.join(ev, "validation_static.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(json.dumps(checks["summary"], indent=2))


if __name__ == "__main__":
    main()
