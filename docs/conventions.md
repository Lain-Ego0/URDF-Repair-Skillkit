# Conventions: frames, axes, limits, actuator parameters

## Body frame

- `+Z` up, `+X` forward, `+Y` left (right-handed). Origin at the root link's CAD datum
  (pelvis / base / body coordinate system).
- Every joint `rpy` should be `0 0 0` when all link coordinate systems share the body orientation.
  If the CAD has them rotated, either the coordinate systems are not body-aligned or you picked
  `Origin_global` by mistake.
- Sanity check after forward kinematics at zero pose: feet links lowest, torso/head highest, body
  bounding box roughly `height > width > depth` for a standing humanoid.

## Axis convention (keep it across a robot family)

| Joint | Axis (body frame) | Notes |
|---|---|---|
| thigh pitch | `0 1 0` left / `0 -1 0` right | negative = hip flexion (leg forward) with this convention |
| thigh roll | `1 0 0` both sides | mirrored limits give the mirrored motion |
| thigh yaw | `0 0 1` both sides | |
| knee | `0 1 0` left / `0 -1 0` right | positive = knee flexion |
| ankle pitch | `0 1 0` left / `0 -1 0` right | |
| ankle roll | `1 0 0` both sides | |
| torso yaw | `0 0 1` | |
| arm pitch | `0 1 0` left / `0 -1 0` right | |
| arm roll | `1 0 0` both sides | |
| arm yaw | `0 0 1` | |
| elbow pitch | `0 -1 0` left / `0 1 0` right | positive = flexion with this convention |

Flipping an axis and swapping/negating its limits leaves the reachable set unchanged; it only changes
the sign convention. Prefer the family convention (so one controller drives all robots) and record the
CAD axis next to the adopted one in `joint_mapping.csv`.

Verify a sign numerically instead of guessing: rotate the joint by +0.15 rad and measure the child
end-point displacement along the body axes. Example used to set a 140 deg elbow:
`+q` moved the forearm tip `+Z` on the left arm and `-Z` on the right arm, so "up 50 deg / down 90 deg"
became `[-90, +50]` on the left and `[-50, +90]` on the right.

## Limit table (inherited contract example)

Values inherited from a verified sibling robot (same actuator modules), degrees:

| Joint | ROM | | Joint | ROM |
|---|---|---|---|---|
| thigh pitch | -90 / +45 (L), -45 / +90 (R) | | torso yaw | -45 / +45 |
| thigh roll | -20 / +45 (L), -45 / +20 (R) | | arm pitch | -135 / +45 (L), -45 / +135 (R) |
| thigh yaw | -45 / +45 | | arm roll | 0 / +135 (L), -135 / 0 (R) |
| knee | 0 / +70 (L), -70 / 0 (R) | | arm yaw | -45 / +45 |
| ankle pitch | -25 / +25 | | elbow pitch | -90 / +50 (L), -50 / +90 (R) |
| ankle roll | -25 / +25 | | | |

State explicitly in the report that inherited limits are not measured on the new structure.

## Actuator parameters (example: 25 Nm / 10 Nm joint modules)

| Module | effort N·m | velocity rad/s | damping | friction |
|---|---|---|---|---|
| 25 Nm module (hip pitch/roll, knee) | 25 | 24 | 0.0432 | 0.51 |
| 10 Nm module (hip yaw, torso, arms) | 10 | 24 | 0.0306 | 0.146 |
| differential ankle (2 x 10 Nm) | 10 | 12 | 0.0306 | 0.146 |

Identify the module from the CAD part names (e.g. `25Nm关节模组`, `10Nm关节模组`) before assigning.
Keep `effort` at the physical rating; do not paste training-time scaling factors.

## Mass and inertia

- URDF `inertia` off-diagonals are `Ixy = -∫xy dm`; SolidWorks returns `+∫xy dm` - negate.
- `inertial/origin` is the centre of mass in the link frame; `rpy` stays `0 0 0`.
- Validate with mesh volume integration: `mass_mesh = density * volume`; compare the inertia tensor
  of single-density links against the CAD value (expect < 1e-3 relative).
