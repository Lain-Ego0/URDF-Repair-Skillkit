# Diagnosis reference

Measure first, then fix. Each row gives the observation, the cause, and the measurement that proves it.

## 1. "The viewer shows nothing" / model never appears

| Observation | Cause | Measurement |
|---|---|---|
| Every `meshes/*.STL` starts with `%TSD-Header-###%`, entropy > 7.3 bit/byte, size a multiple of 4096, `length != 84 + 50*n` | Transparent document encryption: the CAD process decrypts, everyone else reads ciphertext | `scripts/inspect_meshes.py`; compare with a known-good package on the same machine (its STL header is readable text and `84+50n` holds exactly) |
| URDF/CVS/launch files are plaintext while `.STL/.SLDPRT/.SLDASM/.STEP` are not | the encryption policy is file-extension based | same |
| `package://<pkg>/meshes/...` paths, robot name contains a dot | viewers cannot resolve the package URL | grep the URDF |
| Meshes fine, model still absent | `<visual>` missing, mesh scale 0, or all meshes > viewer memory | check file sizes and triangle counts |

Do not attempt to decode ciphertext. Re-tessellate from the CAD assembly (step 4 of the skill).

## 2. "The model is lying down / rotated / joints look swapped"

| Observation | Cause | Measurement |
|---|---|---|
| Root frame is `Origin_global`, child joint `rpy` has a 90 deg term | `Origin_global` is a construction frame, not a body frame | compare the rotation of every link coordinate system against the assembly axes: a body frame is axis aligned (0 deg), `Origin_global` is typically 90 deg about X |
| Hip "pitch" axis points along world Z | consequence of the above | forward kinematics at zero pose: world axis of each joint should be lateral (Y) for pitch, forward (X) for roll, vertical (Z) for yaw |
| Model upside down | body frame has Y down | feet links must have the lowest coordinate along the up axis |

Fix: use the CAD body coordinate system (e.g. `base_`), recompute every joint origin and `rpy` from
coordinate-system transforms, and rotate the root link's mesh, COM and inertia into it.

## 3. "Joints do not move / τ = 0 / ν = 0"

| Observation | Cause |
|---|---|
| `lower="0" upper="0" effort="0" velocity="0"` on every joint | the exporter writes limits from its own UI, which was left empty |
| one joint `type="fixed"` while its mirror is `revolute` | a joint was unchecked in the exporter UI (a classic on mirrored arms) |
| DOF count lower than CAD joint count | same |

Fix: build the joint table in the config (name, axis, lower, upper, effort, velocity, damping,
friction), assert `lower < upper`, `effort > 0`, `velocity > 0`, and count DOF.

## 4. "Mass/dynamics look wrong"

| Observation | Cause | Measurement |
|---|---|---|
| `mass == mesh volume * 1000` for every link | exporter used a default 1000 kg/m^3 for all parts | compare the exporter's per-link mass with `volume x 1000`; then read CAD mass properties: motor modules, batteries carry density or mass overrides |
| total mass differs from CAD by > 20% | same | sum of CAD link masses vs sum of URDF masses |
| left/right links differ when the design is symmetric | CAD material anomaly (absurd density on one part) or a part missing from one side | per-part audit: mass, volume, effective density, material name |

Report the delta table and its cause; do not silently keep either convention.

## 5. "MuJoCo refuses the model"

| Error | Cause | Fix |
|---|---|---|
| `number of faces should be between 1 and 200000` | CAD tessellation too dense | decimate to <= 120 000 faces/link (weld vertices first) |
| `Error opening file '../meshes/x.STL'` | relative paths break when the URDF is copied elsewhere | keep the package layout; for checks, write temporary variants inside `urdf/` |
| root link mass missing after import | MuJoCo welds the URDF root to the world and drops its inertia | verify with a floating-root copy (23 bodies), and document that a fixed base ignores the root mass |
| `'MjData' object has no attribute 'qM'` | MuJoCo >= 4 API change | use `mj_fullM(model, data, dst)` |
| inertia mismatch in comparison | `body_inertia` is sorted descending, `eigvalsh` ascending | sort both |

## 6. "Parts are missing in the render"

The exporter drops components that were hidden in the assembly at export time. Diff the CSV component
list against the live assembly (`make_groups.py`) and classify the leftovers: calibration jigs and
marking plates stay out; real parts (motor fixing plates, waist plates, hand balls) go back into their
link, with mesh and inertia merged.
