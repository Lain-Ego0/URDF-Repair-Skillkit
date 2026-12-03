# -*- coding: utf-8 -*-
"""Engine check: load the corrected URDF in MuJoCo and verify masses, inertias and dynamics.

usage: python validate_mujoco.py -c config.json

MuJoCo welds the URDF root link to the world and drops its inertia, so this script runs the model
twice: as delivered (root welded) and through a temporary copy whose root is attached by a floating
joint, which makes every link a real body so all inertias can be compared.
"""
import argparse
import io
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_urdf import parse  # noqa: E402

import mujoco  # noqa: E402

FLOATING_ROOT = """
  <link name="dummy_root">
    <inertial><origin xyz="0 0 0" rpy="0 0 0"/><mass value="1e-06"/>
      <inertia ixx="1e-09" ixy="0" ixz="0" iyy="1e-09" iyz="0" izz="1e-09"/></inertial>
  </link>
  <joint name="base_floating" type="floating">
    <origin xyz="0 0 0" rpy="0 0 0"/>
    <parent link="dummy_root"/>
    <child link="base_link"/>
  </joint>
</robot>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    a = ap.parse_args()
    cfg = json.load(io.open(a.config, encoding="utf-8-sig"))
    out = cfg["output_dir"]
    urdf = os.path.join(out, "urdf", "%s.urdf" % cfg["robot"])
    ev = os.path.join(out, "evidence")
    os.makedirs(ev, exist_ok=True)
    _, links, joints = parse(urdf)

    delivered = mujoco.MjModel.from_xml_path(urdf)
    tmp = os.path.join(os.path.dirname(urdf), "_floating_check.urdf")
    io.open(tmp, "w", encoding="utf-8").write(
        io.open(urdf, encoding="utf-8").read().replace("</robot>", FLOATING_ROOT))
    try:
        floating = mujoco.MjModel.from_xml_path(tmp)
    finally:
        os.remove(tmp)

    result = {"engine": "MuJoCo %s" % mujoco.__version__,
              "delivered": {"nbody": int(delivered.nbody), "njnt": int(delivered.njnt),
                            "nq": int(delivered.nq), "nmesh": int(delivered.nmesh),
                            "ngeom": int(delivered.ngeom),
                            "max_mesh_faces": int(max(delivered.mesh_facenum)),
                            "total_mass_kg": float(delivered.body_mass.sum())},
              "floating_root": {"nbody": int(floating.nbody), "njnt": int(floating.njnt),
                                "nq": int(floating.nq), "nv": int(floating.nv),
                                "total_mass_kg": float(floating.body_mass.sum()) - 1e-6}}

    n_links, n_joints = len(links), len(joints)
    assert delivered.nbody == n_links, (delivered.nbody, n_links)      # root welded: world + links-1
    assert delivered.nmesh == n_links
    assert floating.nbody == n_links + 1
    assert floating.njnt == n_joints + 1

    data = mujoco.MjData(floating)
    body_names = [mujoco.mj_id2name(floating, mujoco.mjtObj.mjOBJ_BODY, i) for i in range(floating.nbody)]
    max_mass_err = max_inertia_err = 0.0
    rows = []
    for ln, L in links.items():
        assert ln in body_names, ln
        bi = mujoco.mj_name2id(floating, mujoco.mjtObj.mjOBJ_BODY, ln)
        m = float(floating.body_mass[bi])
        ev_m = np.sort(np.array(floating.body_inertia[bi], float))   # MuJoCo sorts descending
        ev_u = np.sort(np.linalg.eigvalsh(L["T"]))
        max_mass_err = max(max_mass_err, abs(m - L["mass"]))
        max_inertia_err = max(max_inertia_err, float(np.abs(ev_m - ev_u).max() / ev_u.max()))
        rows.append({"body": ln, "mass_model": m, "mass_urdf": L["mass"],
                     "principal_inertia_model": ev_m.tolist(), "principal_inertia_urdf": ev_u.tolist()})
        assert (ev_m > 0).all(), ln
    result["inertia"] = rows
    result["max_mass_error_kg"] = max_mass_err
    result["max_principal_inertia_relative_error"] = max_inertia_err
    assert max_mass_err < 1e-6, max_mass_err
    assert max_inertia_err < 1e-3, max_inertia_err

    rng = np.random.default_rng(7)
    lo, hi = floating.jnt_range[1:, 0], floating.jnt_range[1:, 1]     # skip the floating joint
    mm = []
    for k in range(11):
        q = np.zeros(floating.nq)
        q[3] = 1.0                                                   # identity quaternion
        if k:
            q[7:] = np.clip(lo + (hi - lo) * rng.random(len(lo)) * 0.95, lo + 1e-6, hi - 1e-6)
        data.qpos[:] = q
        mujoco.mj_forward(floating, data)
        M = np.zeros((floating.nv, floating.nv))
        mujoco.mj_fullM(floating, data, M)                            # MuJoCo >= 4 signature
        eig = np.linalg.eigvalsh(M)
        assert np.isfinite(M).all() and eig.min() > 0, (k, eig.min())
        mm.append({"pose": k, "min_eigen": float(eig.min()), "condition": float(eig.max() / eig.min())})
    result["mass_matrix"] = mm

    for _ in range(250):
        mujoco.mj_step(floating, data)
    assert np.isfinite(data.qpos).all()
    result["passive_steps"] = {"qpos_finite": True, "time": float(data.time)}
    result["status"] = "PASS"

    json.dump(result, io.open(os.path.join(ev, "validation_mujoco.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(json.dumps({k: result[k] for k in ("engine", "delivered", "floating_root", "status")}, indent=2))
    print("max mass error %.1e kg, max inertia relative error %.1e, min mass-matrix eigen %.3e"
          % (max_mass_err, max_inertia_err, min(r["min_eigen"] for r in mm)))


if __name__ == "__main__":
    main()
