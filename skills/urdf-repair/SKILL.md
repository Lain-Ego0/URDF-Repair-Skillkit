---
name: urdf-repair
description: Repair a CAD-exported robot description (SolidWorks sw2urdf / URDF) so that it actually renders and moves - diagnose "model does not show up / blank viewer", re-tessellate encrypted or over-dense meshes, rebuild the kinematic tree in a body frame, assign joint limits and motor parameters, then verify in a web viewer and in MuJoCo. Use when a URDF shows no geometry, has zero joint limits, zero effort/velocity, a joint exported as fixed, a tilted or rotated root frame, missing parts, or wrong masses. Load before touching meshes, joint limits or actuator parameters.
---

# URDF repair: from "it does not show" to a verified, actuated model

This skill encodes a pipeline that has been run end-to-end on SolidWorks humanoid exports
(22 links / 21 joints, differential ankle, mirrored sub-assemblies). Follow the order; every
step has a hard gate. Do not rewrite the source export - work in a new package directory.

Tooling used (adjust to the host, but keep the capabilities):

- SolidWorks (COM, e.g. `SldWorks.Application.33`) + its interop DLL for CAD truth.
- Python with `numpy`, `Pillow`, `fast_simplification` (decimation) and `mujoco` (engine checks).
  Call `load_workspace_dependencies` and use the bundled interpreter.
- Node.js + Google Chrome for headless WebGL renders and for driving a third-party web viewer.
- Optional: `viewer.robotsfan.com` (drag-and-drop URDF viewer) as the independent consumer test.

Scripts live in `scripts/`, judgement rules and reference tables in `references/`.
Copy `references/config.example.json`, fill it in, and drive everything from that one file.

---

## Quick start (this exact chain was run end to end on a 22-link humanoid)

```bash
SK=~/.dsh/skills/urdf-repair
CFG=$SK/references/config.example.json      # copy, then edit robot/assembly/paths/joints

python  $SK/scripts/inspect_meshes.py <export>/meshes --json <work>/mesh_inspect.json
powershell -File $SK/scripts/probe_solidworks.ps1 -Config $CFG
python  $SK/scripts/make_groups.py -c $CFG          # then copy the REAL PARTs into config.extras
powershell -File $SK/scripts/extract_cad.ps1 -Config $CFG
python  $SK/scripts/build_urdf.py -c $CFG
python  $SK/scripts/validate_urdf.py -c $CFG
python  $SK/scripts/validate_mujoco.py -c $CFG
node    $SK/scripts/render_web.js -c $CFG
node    $SK/scripts/check_web_viewer.js -c $CFG     # third-party viewer, needs internet
python  $SK/scripts/report.py -c $CFG
```

Requirements: SolidWorks plus its interop DLL (paths in `config.solidworks`); Python with `numpy`,
`Pillow`, `fast_simplification`, `mujoco`; Node.js and Google Chrome. `assets/preview.html`
pulls three.js from a CDN, so the render step needs network access.

Expected artefacts: `<work>/probe.json`, `groups.json`, `extras.json`, `meshes/`, `evidence/sw_extract.json`;
`<output>/urdf/<robot>.urdf`, `meshes/`, `joint_mapping.csv`, `manifest.json`, `REPORT.md`,
`URDF_preview.png`, `evidence/validation_static.json`, `evidence/validation_mujoco.json`,
`evidence/render_*.png`, `evidence/viewer_robotsfan.png`.

---

## 0. Symptom triage (do this first, it decides everything)

| Symptom | Most likely cause | Go to |
|---|---|---|
| Viewer stays empty / "no model loaded", URDF parses fine | mesh files are unreadable to non-CAD processes (transparent document encryption) or paths do not resolve | step 1 |
| Model appears lying on its side / rotated 90 deg, "pitch" axis is vertical | root link uses the CAD `Origin_global` frame instead of a body frame | step 5 |
| Joints do not move, sliders pinned at 0, τ=0, ν=0 | exporter wrote `lower=upper=0 effort=0 velocity=0` | step 5 |
| One arm/leg has fewer DOF | a mirrored joint was exported as `type="fixed"` | step 5 |
| Robot too light / weird dynamics | exporter used volume x 1000 kg/m^3, ignoring CAD density and mass overrides | step 4 |
| MuJoCo refuses a mesh | STL has more than 200 000 faces (hard limit) | step 5 |
| Parts missing in the render | exporter silently drops components hidden at export time | step 3 |

Never trust the URDF for geometry, mass or limits. The CAD assembly is the truth; the exporter
output is only a naming/grouping hint.

---

## 1. Diagnose the meshes (gate: know whether they are usable)

Run `scripts/inspect_meshes.py` on the exported `meshes/` directory. It reports, per file:

- first 16 bytes and byte entropy (plaintext binary STL: header text, entropy < 7.0),
- whether `length == 84 + 50 * triangles` (the only valid binary STL layout),
- whether the size is a multiple of 4096 (block padding: a strong encryption signal),
- triangle count and whether it exceeds 200 000.

Interpretation:

- Magic `%TSD-Header-###%`, entropy > 7.3, sizes padded to 4096, `84+50n` failing on every file
  => the files are **ciphertext written by a document-encryption client**. Only the CAD process can
  decrypt them. Browsers, three.js, python and MuJoCo all read garbage. Do not try to "fix" the STL:
  re-tessellate from CAD in step 4. Prove it by comparing with a known-good package on the same disk
  (the same machine usually keeps `.urdf`/`.csv` plaintext while `.STL/.SLDPRT/.SLDASM/.STEP` are encrypted).
- Valid `84+50n` but > 200 000 triangles => usable in browsers, rejected by MuJoCo: decimate in step 5.
- Missing files / `package://` paths => step 5 (relative paths).

Gate: every mesh classified as plaintext-and-loadable, or you have a plan to re-export.

## 2. Enumerate the CAD truth (gate: component and coordinate-system inventory)

Run `scripts/probe_solidworks.ps1 -Config config.json`. It opens the assembly
read-only and silently, and records every component (`Name2`, part path, hidden/suppressed state,
configuration) plus every assembly-level coordinate system with its 4x4 transform.

Notes that matter:

- Open with `LightWeight=false`, `UseSpeedPak=false`, `UseLightWeightDefault=false`, `ReadOnly=true`,
  `Silent=true`. Lightweight components give wrong mass properties.
- `GetComponents(false)` returns nested components with `parent^asm-1/child-1` names; `true` returns
  top level only.
- Keep the SolidWorks window visible (`sw.Visible = true`); some APIs (coordinate-system lookup)
  return null on an invisible document.
- Hidden components are frequently zero-position calibration jigs and marking plates: they must NOT
  end up in the model, but hidden *real* parts must be added back (step 3).

Gate: probe.json has one entry per assembly component and >= as many coordinate systems as links.

## 3. Rebuild the link -> component grouping (gate: coverage report)

`scripts/make_groups.py -c config.json` reads the exporter CSV (`SW Components`, `Coordinate System`,
`Mass` per link) and the probe, then writes `<work>/groups.json` and `<work>/extras.json` and prints:

- components referenced by the exporter that do not exist in the assembly (renamed instances,
  re-exported sub-assemblies) - if any, match by part path + parent instead of exact name;
- assembly components that no link uses. Classify each one:
  - calibration jigs / marking plates (names like `零位校准件`, `标记板`, `calibration`) -> ignore;
  - obsolete leftovers of parts that were replaced in CAD -> ignore;
  - **real parts that belong to a link** -> add them to `config.extras` with their target link.

Geometry decides ownership: transform the part into the candidate link frames and pick the link whose
mesh bounding box contains / is nearest to it. Physical reasoning decides the rest (a motor fixing
plate that is coaxial with a joint usually belongs to the link that carries the motor).

Gate: `extras.json` contains only real parts, each with a justified target link.

## 4. Extract meshes and mass properties from CAD (gate: numbers match)

`scripts/extract_cad.ps1 -c config.json` produces, for every link:

- a plaintext binary STL in the link's own coordinate system (`transform = component.Transform2 *
  coordinateSystem^-1`), one mesh per link, winding corrected when `det(transform) < 0`
  (mirrored sub-assembly instances) so normals stay outward;
- mass, volume, centre of mass and the full inertia matrix (`IMassProperty2`, selection based:
  `Select4` every component, then `CreateMassProperty2`, then `SetCoordinateSystem`).

Pitfalls that cost hours:

- `IMassProperty2.SelectedItems` can throw `RPC_E_SERVERFAULT`; select in the model tree instead
  (`IComponent2.Select4(true, null, false)`) and let the mass property use the selection.
- `GetMomentOfInertia(0)` returns a 3x3 row-major matrix whose off-diagonals are **products of
  inertia** (`+∫xy dm`). URDF wants `Ixy = -∫xy dm`: negate the off-diagonals.
- STL vertices are unindexed (three vertices per triangle). Weld by rounding before any decimation,
  otherwise quadric simplification mangles the shape.
- Keep the CAD tessellation counts: they are needed to justify decimation later.

Gate: mesh volume vs CAD volume < 5e-3 per link; inertia of single-density links reproduced by
independent mesh integration within 1e-3 (a good convention check).

## 5. Build the corrected package (gate: config-driven, reproducible)

`scripts/build_urdf.py -c config.json` writes `<output>/urdf/<robot>.urdf`, `meshes/`,
`joint_mapping.csv`, `manifest.json` and `evidence/`. It performs:

1. **Body frame.** Prefer an explicit body coordinate system from CAD (e.g. `base_`, axis aligned with
   the assembly, origin at the pelvis/root). Convert the root link's mesh, centre of mass and inertia
   into it; express every child joint origin in it. Only fall back to `Origin_global` if no body frame
   exists, and say so in the report - it is usually rotated 90 deg about X, which makes the model lie
   down and turns pitch joints into yaw joints.
2. **Joint origins** from coordinate-system positions (`p_child - p_parent` in the parent frame,
   `rpy` from `R_parent^T R_child`); assert the relative rotation is < 1e-6 rad or you have a frame bug.
3. **DOF.** Every joint that moves must be `revolute`; repair any `type="fixed"` that was exported by
   mistake. Count DOF and compare with the CAD joint count.
4. **Limits and actuator parameters** from `config.joints` (name, axis, lower, upper, effort,
   velocity, damping, friction). Never leave zeros. If the robot has no verified contract, inherit the
   values from a comparable verified package and document the inheritance - do not invent numbers.
   Axis sign convention: keep one convention across a family of robots (e.g. pitch = ±Y, roll = ±X,
   yaw = ±Z, left/right mirrored) so controllers transfer; record the CAD axis next to the adopted one.
5. **Extras.** Merge the extra parts into their links: rotate mesh vertices and inertia into the link
   frame, then combine mass / COM / inertia with the parallel-axis theorem.
6. **Decimation** to `config.max_faces` (<= 120 000) per link; assert the signed volume changes < 3%
   and that the sign is preserved (a flipped shell means broken winding).
7. **Packaging.** Relative mesh paths (`../meshes/x.STL`), named materials with distinct colours,
   robot name without dots, no `package://`.

Gate: 22 links / 21 joints for a 21-DOF humanoid (adjust), all limits `lower < upper`, `effort > 0`,
`velocity > 0`, unit axes, inertia positive definite and satisfying the triangle inequality.

## 6. Verify (gate: three independent checks)

1. `scripts/validate_urdf.py -c config.json` - structure, inertia, mesh sanity, forward kinematics of
   the zero pose (feet lowest, head highest, +Z up), a handful of limit poses, plus PNG renders.
   Assertion messages name the offending link/joint; do not proceed until they pass.
2. `scripts/validate_mujoco.py -c config.json` - engine load. MuJoCo welds the URDF root to the world
   and **drops its inertia**, so run two loads: the URDF as delivered (21 bodies + world) and a
   temporary copy whose root is attached through a floating joint (23 bodies) to prove all inertias
   survive. Check total mass, per-body mass, principal inertias, the mass matrix at ~10 admissible
   poses, and 250 passive steps for numerical health. API notes for MuJoCo 4.x: dense matrix in
   `data.M` is sparse-packed, use `mj_fullM(model, data, dst)`; `body_inertia` is sorted descending
   while `numpy.linalg.eigvalsh` sorts ascending - sort both before comparing.
3. `scripts/render_web.js -c config.json` and `scripts/check_web_viewer.js -c config.json` - headless
   Chrome renders of the package, then a drag-and-drop load into `viewer.robotsfan.com` with a
   screenshot. This is the only check that proves a *third-party* consumer sees the model; capture the
   joint panel (limits, τ, ν) in the screenshot as evidence.

Gate: all three pass, screenshots archived under `evidence/`.

## 7. Report

Deliver a package plus a short README that states: why the original could not be viewed (with the
measured evidence), what changed (table), the joint/limit/motor table, the mass comparison with the
reason for each large delta, and the known limitations (limits inherited not measured, collision =
visual mesh, zero pose = CAD pose, any material anomalies found in CAD).

`scripts/report.py -c config.json` writes the data-driven tables; write the prose yourself.

---

## Hard-won rules (read before you start)

1. A blank web viewer is a mesh problem 9 times out of 10, not a URDF problem. Check the STL bytes first.
2. The exporter's masses are `volume x 1000`; CAD density overrides (motor modules, batteries) are real
   and can change total mass by > 50%. Recompute and explain the delta.
3. `Origin_global` is a construction frame, not a body frame.
4. Mirrored sub-assemblies produce negative-determinant transforms: flip triangle winding or the mesh
   renders inside-out and physics engines see inverted normals.
5. Keep the joint axis convention of the robot family, and record the CAD axis you deviated from.
6. Decimate to <= 120 000 faces per link: MuJoCo rejects > 200 000 and multi-million-triangle collision
   meshes are unusable anyway.
7. Never write into the exporter's output directory; always produce a new `*_fixed` package.
8. Every number in the README must come from a JSON artefact in `evidence/`.

## Reference material

- `references/diagnosis.md` - symptom -> root cause table with the measurements to take.
- `references/conventions.md` - frame, axis, limit and motor-parameter conventions (25 Nm / 10 Nm
  module example, elbow ROM example).
- `references/checklist.md` - acceptance checklist to paste into the final report.
- `references/config.example.json` - complete config with comments.
