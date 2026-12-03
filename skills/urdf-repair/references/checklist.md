# Acceptance checklist

Copy this into the final report and tick every line. A single failed gate means the package is not
deliverable.

## Meshes
- [ ] Every `meshes/*.STL` is plaintext binary STL: `length == 84 + 50 * triangles`, finite coordinates.
- [ ] No mesh exceeds `max_faces` (120 000 recommended; MuJoCo hard limit 200 000).
- [ ] Decimation changed the signed volume by < 3% and did not flip its sign.
- [ ] Link meshes are expressed in their link frame (`visual/collision origin` = `0 0 0`).
- [ ] Mirrored components had their winding corrected (negative determinant transforms).

## Structure
- [ ] `links == joints + 1`, single root, no cycle, no orphan.
- [ ] Every movable joint is `revolute`; the count equals the CAD joint count.
- [ ] All axes are unit vectors; `lower < upper`; `effort > 0`; `velocity > 0`.
- [ ] Robot name has no dots; mesh paths are relative (`../meshes/...`); materials are named.

## Inertia and mass
- [ ] Every inertia tensor is positive definite and satisfies the triangle inequality.
- [ ] Masses and inertias come from CAD (density overrides honoured), not from `volume * 1000`.
- [ ] Per-link mass delta versus the original export is tabulated with its cause.
- [ ] Total mass matches the sum of CAD link masses to < 1e-5 kg.

## Kinematics
- [ ] Zero pose reproduces the CAD assembly pose.
- [ ] Body frame: +Z up, +X forward, +Y left; feet lowest, torso/head highest.
- [ ] Joint sign convention documented; CAD axis recorded next to the adopted axis.
- [ ] Random admissible poses produce finite forward kinematics and positive-definite mass matrices.

## Engine
- [ ] MuJoCo loads the delivered URDF: body/joint/mesh counts as expected.
- [ ] Floating-root variant proves every link inertia survives import.
- [ ] Total mass, per-body mass and principal inertias match the URDF.
- [ ] 250 passive steps stay finite.

## Third-party viewer
- [ ] `viewer.robotsfan.com` (or another independent viewer) loads the package: file list complete,
      model visible, joint panel shows the limits and τ/ν from the URDF.
- [ ] Screenshot archived under `evidence/`.

## Documentation
- [ ] README states the measured reason the original could not be viewed.
- [ ] README contains the joint/limit/actuator table and the mass comparison table.
- [ ] Known limitations listed: inherited limits, collision = visual mesh, zero pose = CAD pose,
      CAD material anomalies, decimation ratio.
- [ ] `joint_mapping.csv` and `manifest.json` (with SHA256 of URDF and meshes) present.
- [ ] Source export and source CAD untouched.
