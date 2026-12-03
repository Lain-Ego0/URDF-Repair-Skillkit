# Roborigo_v2 - corrected URDF

Source assembly: `C:\Users\admin\Documents\SW\Roborigo_V0.1\Roborigo.SLDASM`
Raw export: `C:\Users\admin\Documents\SW\Roborigo_URDF_v2\urdf/Roborigo_URDF_v2.urdf`
Body frame: `base_` (origin 0.01996, 0.05480, 0.42114 m in assembly coordinates, +Z up / +X forward / +Y left)
Links / joints: 22 / 21 - DOF 21
Total mass: 9.21851 kg

## Joints, limits and actuator parameters

| joint | axis (adopted) | axis (CAD) | lower rad | upper rad | effort N·m | velocity rad/s | damping | friction |
|---|---|---|---|---|---|---|---|---|
| left_thigh_pitch_joint | 0 1 0 | 0 1 0 | -1.5708 | 0.7854 | 25 | 24 | 0.0432 | 0.51 |
| left_thigh_roll_joint | 1 0 0 | -1 0 0 | -0.3491 | 0.7854 | 25 | 24 | 0.0432 | 0.51 |
| left_thigh_yaw_joint | 0 0 1 | 0 0 -1 | -0.7854 | 0.7854 | 10 | 24 | 0.0306 | 0.146 |
| left_knee_joint | 0 1 0 | 0 1 0 | 0 | 1.2217 | 25 | 24 | 0.0432 | 0.51 |
| left_ankle_pitch_joint | 0 1 0 | 0 1 0 | -0.4363 | 0.4363 | 10 | 12 | 0.0306 | 0.146 |
| left_ankle_roll_joint | 1 0 0 | 1 0 0 | -0.4363 | 0.4363 | 10 | 12 | 0.0306 | 0.146 |
| right_thigh_pitch_joint | 0 -1 0 | 0 -1 0 | -0.7854 | 1.5708 | 25 | 24 | 0.0432 | 0.51 |
| right_thigh_roll_joint | 1 0 0 | -1 0 0 | -0.7854 | 0.3491 | 25 | 24 | 0.0432 | 0.51 |
| right_thigh_yaw_joint | 0 0 1 | 0 0 -1 | -0.7854 | 0.7854 | 10 | 24 | 0.0306 | 0.146 |
| right_knee_joint | 0 -1 0 | 0 -1 0 | -1.2217 | 0 | 25 | 24 | 0.0432 | 0.51 |
| right_ankle_pitch_joint | 0 -1 0 | 0 -1 0 | -0.4363 | 0.4363 | 10 | 12 | 0.0306 | 0.146 |
| right_ankle_roll_joint | 1 0 0 | 1 0 0 | -0.4363 | 0.4363 | 10 | 12 | 0.0306 | 0.146 |
| torso_joint | 0 0 1 | 0 0 -1 | -0.7854 | 0.7854 | 10 | 24 | 0.0306 | 0.146 |
| left_arm_pitch_joint | 0 1 0 | 0 -1 0 | -2.3562 | 0.7854 | 10 | 24 | 0.0306 | 0.146 |
| left_arm_roll_joint | 1 0 0 | -1 0 0 | 0 | 2.3562 | 10 | 24 | 0.0306 | 0.146 |
| left_arm_yaw_joint | 0 0 1 | 0 0 -1 | -0.7854 | 0.7854 | 10 | 24 | 0.0306 | 0.146 |
| left_elbow_pitch_joint | 0 -1 0 | 0 -1 0 | -1.5708 | 0.8727 | 10 | 24 | 0.0306 | 0.146 |
| right_arm_pitch_joint | 0 -1 0 | 0 1 0 | -0.7854 | 2.3562 | 10 | 24 | 0.0306 | 0.146 |
| right_arm_roll_joint | 1 0 0 | -1 0 0 | -2.3562 | 0 | 10 | 24 | 0.0306 | 0.146 |
| right_arm_yaw_joint | 0 0 1 | 0 0 0 | -0.7854 | 0.7854 | 10 | 24 | 0.0306 | 0.146 |
| right_elbow_pitch_joint | 0 1 0 | 0 1 0 | -0.8727 | 1.5708 | 10 | 24 | 0.0306 | 0.146 |

## Mass comparison against the raw export

| link | mass kg (this build) | mass kg (raw export) | delta g |
|---|---|---|---|
| base_link | 1.1107 | 0.5080 | +602.7 |
| left_ankle_pitch_link | 0.0048 | 0.0048 | +0.0 |
| left_ankle_roll_Link | 0.1650 | 0.1650 | -0.0 |
| left_arm_pitch_Link | 0.2508 | 0.1387 | +112.1 |
| left_arm_roll_joint_Link | 0.0343 | 0.0343 | -0.0 |
| left_arm_yaw_Link | 0.4053 | 0.1810 | +224.3 |
| left_elbow_pitch_Link | 0.1551 | 0.1579 | -2.9 |
| left_knee_Link | 0.8926 | 0.4231 | +469.6 |
| left_thigh_pitch_Link | 0.4112 | 0.1659 | +245.3 |
| left_thigh_roll_Link | 0.0566 | 0.0566 | -0.0 |
| left_thigh_yaw_Link | 0.3354 | 0.2232 | +112.1 |
| right_ankle_pitch_Link | 0.0048 | 0.0048 | +0.0 |
| right_ankle_roll_Link | 0.1650 | 0.1650 | -0.0 |
| right_arm_pitch_Link | 0.2541 | 0.1387 | +115.4 |
| right_arm_roll_Link | 0.0348 | 0.0343 | +0.5 |
| right_arm_yaw_Link | 0.4081 | 0.1810 | +227.1 |
| right_elbow_pitch_Link | 0.1551 | 0.1579 | -2.9 |
| right_knee_Link | 1.0170 | 0.5474 | +469.6 |
| right_thigh_pitch_Link | 0.4112 | 0.1659 | +245.3 |
| right_thigh_roll_Link | 0.0566 | 0.0566 | -0.0 |
| right_thigh_yaw_Link | 0.3354 | 0.2232 | +112.1 |
| torso_Link | 2.4713 | 1.8740 | +597.3 |
| **total** | **9.1350** | **5.6073** | **+3527.7** |

The raw exporter writes `mass = mesh volume x 1000 kg/m^3`. CAD density and mass overrides
(motor modules, batteries) are the physical values; recompute and explain every large delta.

## Meshes

| mesh | triangles | CAD triangles | simplified |
|---|---|---|---|
| base_link.STL | 119795 | 593220 | yes |
| left_thigh_pitch_Link.STL | 119933 | 184070 | yes |
| left_thigh_roll_Link.STL | 5302 | 5302 | no |
| left_thigh_yaw_Link.STL | 119926 | 240436 | yes |
| left_knee_Link.STL | 119803 | 672330 | yes |
| left_ankle_pitch_link.STL | 576 | 576 | no |
| left_ankle_roll_Link.STL | 11002 | 11002 | no |
| right_thigh_pitch_Link.STL | 119973 | 167732 | yes |
| right_thigh_roll_Link.STL | 5298 | 5298 | no |
| right_thigh_yaw_Link.STL | 119907 | 229992 | yes |
| right_knee_Link.STL | 119811 | 635008 | yes |
| right_ankle_pitch_Link.STL | 576 | 576 | no |
| right_ankle_roll_Link.STL | 10992 | 10992 | no |
| torso_Link.STL | 119822 | 534304 | yes |
| left_arm_pitch_Link.STL | 119932 | 239278 | yes |
| left_arm_roll_joint_Link.STL | 5812 | 5812 | no |
| left_arm_yaw_Link.STL | 119829 | 472472 | yes |
| left_elbow_pitch_Link.STL | 8842 | 8842 | no |
| right_arm_pitch_Link.STL | 119932 | 228716 | yes |
| right_arm_roll_Link.STL | 5754 | 5754 | no |
| right_arm_yaw_Link.STL | 119819 | 451688 | yes |
| right_elbow_pitch_Link.STL | 8854 | 8854 | no |

## Verification

- static: PASS - 22 links, 21 joints, total mass 9.21851 kg
- MuJoCo 4.1.0: delivered 22 bodies / 21 joints / 22 meshes; floating-root check 23 bodies, max mass error 0.0e+00 kg, max inertia error 1.9e-15
- local WebGL renders: 4 images, 0 errors
- third-party viewer: loaded (23 files uploaded)

## Known limitations

- Joint limits are inherited from the family contract, not measured on this structure.
- Collision meshes are the visual meshes; add simplified collision geometry for physics.
- The zero pose reproduces the CAD assembly pose.
- Mesh decimation keeps the shape within a few percent volume error but is not the raw CAD tessellation.
