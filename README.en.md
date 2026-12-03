# URDF Repair Skillkit — full English manual

> v1.0.0 · 2026-12-02 · extracted from two real repairs of a 22-link / 21-DOF SolidWorks humanoid (Roborigo v1, v2)

This kit turns "make a CAD-exported URDF actually render and move" into **two agent skills**
(`urdf-repair` English, `urdf-repair-zh` Chinese), ten config-driven scripts, documentation,
acceptance gates and a limitation register.

---

## 1. The problem it solves

A SolidWorks sw2urdf export usually looks fine and is unusable. The kit encodes the diagnosis order
that was proven on real data:

| What you see | Real cause | Fix |
|---|---|---|
| Blank viewer, "no model loaded" | the `.STL` files are **ciphertext** of a transparent document-encryption client (`%TSD-Header-###%`, entropy > 7.3, 4 KiB padded); only the CAD process decrypts them | re-tessellate from CAD and write plaintext STL |
| Model lies on its side, "pitch" axis is vertical | the root link uses the CAD `Origin_global` construction frame | rebuild in the CAD body frame (e.g. `base_`), recompute every joint origin |
| Sliders pinned at 0, τ=0, ν=0 | the exporter wrote `lower=upper=0 effort=0 velocity=0` | supply a full joint contract in the config |
| One arm/leg has one DOF less | a mirrored joint was exported as `type="fixed"` | restore `revolute` |
| Robot far too light | the exporter wrote `mass = volume × 1000 kg/m³`, ignoring CAD density and mass overrides | recompute mass/COM/inertia from CAD |
| MuJoCo refuses a mesh | CAD tessellation exceeds 200 000 faces per mesh | weld vertices, decimate to ≤120 000 |
| Parts missing in the render | components hidden at export time are silently dropped | diff the component list, add the real parts back |

---

## 2. Install

```powershell
# user level (available in every workspace)
Copy-Item .\skills\urdf-repair, .\skills\urdf-repair-zh -Destination $HOME\.dsh\skills -Recurse

# project level (higher precedence, this project only)
Copy-Item .\skills\urdf-repair, .\skills\urdf-repair-zh -Destination <project>\.dsh\skills -Recurse

# self-check: frontmatter, script parity, config validity, dependencies, SHA256 manifest
powershell -File .\verify\verify_install.ps1
```

Dependencies: SolidWorks + `SolidWorks.Interop.sldworks.dll`; Python with `numpy`, `Pillow`,
`fast_simplification`, `mujoco`; Node.js 22+ (global `WebSocket`); Google Chrome; network access only for
the two rendering steps (three.js CDN, viewer.robotsfan.com). Offline notes in `INSTALL.md`.

---

## 3. Run the chain

Copy `examples\config.roborigo_v2.json`, edit four things (robot name, assembly path, export directory,
joint table), then:

```powershell
$SK = ".\skills\urdf-repair"; $CFG = ".\my_robot.json"
python  "$SK\scripts\inspect_meshes.py" "<export>\meshes" --json "<work>\mesh_inspect.json"
powershell -File "$SK\scripts\probe_solidworks.ps1" -Config $CFG
python  "$SK\scripts\make_groups.py"     -c $CFG     # then put REAL PARTs into config.extras
powershell -File "$SK\scripts\extract_cad.ps1"      -Config $CFG
python  "$SK\scripts\build_urdf.py"      -c $CFG
python  "$SK\scripts\validate_urdf.py"   -c $CFG
python  "$SK\scripts\validate_mujoco.py" -c $CFG
node    "$SK\scripts\render_web.js"      -c $CFG
node    "$SK\scripts\check_web_viewer.js" -c $CFG
python  "$SK\scripts\report.py"          -c $CFG
```

### Config fields

| Field | Meaning |
|---|---|
| `robot` | output URDF file name and `<robot name>`; must not contain dots |
| `assembly` | source SolidWorks assembly (absolute) |
| `export_dir` / `export_urdf` / `export_csv` | sw2urdf output directory and the URDF/CSV inside it |
| `work_dir` | intermediates (probe/groups/extras/meshes/evidence) |
| `output_dir` | delivered package |
| `solidworks.progid` / `.interop` | COM ProgID (`SldWorks.Application.33` = 2025) and interop DLL |
| `frames.body` / `.export_root` | body coordinate system (`base_`) and the exporter root (`Origin_global`) |
| `max_faces` | per-link decimation budget (120 000 recommended) |
| `kinematics_checks` | zero-pose self check: `up_axis`, `lowest_links`, `highest_link` |
| `extras` | `{CAD part name: target link}` for parts the exporter dropped |
| `joints[]` | the actuation contract: `name/axis/lower/upper/effort/velocity/damping/friction`, never zeros |

---

## 4. Seven steps and their gates

| Step | Script | Gate |
|---|---|---|
| 1 diagnose meshes | `inspect_meshes.py` | every mesh classified plaintext-and-loadable, or a re-export plan exists |
| 2 CAD truth | `probe_solidworks.ps1` | full component inventory, coordinate systems ≥ links |
| 3 grouping | `make_groups.py` | all exported components resolve; leftovers classified (jig / obsolete / real part) |
| 4 extract | `extract_cad.ps1` | mesh volume vs CAD volume < 5e-3 |
| 5 build | `build_urdf.py` | links = joints + 1, `lower<upper`, `effort>0`, `velocity>0`, unit axes, inertia PD + triangle inequality |
| 6 verify | `validate_urdf.py`, `validate_mujoco.py`, `render_web.js` + `check_web_viewer.js` | static PASS, MuJoCo mass/inertia errors < 1e-6 / 1e-3, third-party viewer loads |
| 7 report | `report.py` + prose | every number traceable to `evidence/*.json` |

Details and failure handling: `docs/workflow.md`. Per-script arguments: `docs/api-reference.md`.

---

## 5. What a delivered package looks like

```
<output_dir>/
├── urdf/<robot>.urdf          links/joints, relative mesh paths, joint rpy = 0
├── meshes/*.STL               plaintext binary, ≤120k faces each
├── joint_mapping.csv          CAD axis vs adopted axis, limits, actuator parameters
├── manifest.json              SHA256 of source/URDF/meshes, decimation, added parts
├── REPORT.md                  joint table, mass comparison, verification summary
├── URDF_preview.png           zero-pose render
└── evidence/                  sw_extract, link_mass_properties, decimation,
                               validation_static, validation_mujoco, render_*.png,
                               viewer_robotsfan.png
```

---

## 6. Measured results (Roborigo v2)

| Metric | Result |
|---|---|
| Structure | 22 links / 21 joints (before the repair `right_arm_yaw` was `fixed`, i.e. 20 DOF) |
| Meshes | 22 files, 4.71 M CAD triangles → 1.50 M / 75 MB after decimation, volume error ≤3% |
| Mass | raw export 5.607 kg (`volume × 1000`) → **9.21851 kg** with CAD densities |
| MuJoCo | delivered 22 bodies / 21 joints / 22 meshes; floating-root 23 bodies; mass error 0, inertia relative error **1.9e-15**; mass matrix PD at 11 poses; 250 passive steps finite |
| Third-party viewer | robotsfan loaded 23 files, joint panel shows 25/24, 10/24, 10/12 matching the URDF |
| Recovered parts | 2 × hip motor fixing plate, waist plate (83.5 g) |

Full narrative and provenance of every number: `docs/case-roborigo.md`.

---

## 7. Known limitations (summary)

**Hard failures**: root link must be named `base_link`; all joints must be `revolute`; every joint `rpy`
must be 0; single-root open tree only (no closed loops / parallel mechanisms); link components must be
parts (not sub-assemblies); the delivered URDF must not already contain a floating joint.

**Silent or inexpressible**: STL only; one merged mesh per link, visual = collision; no `<mimic>`;
metric units assumed; decimation is unconditional; zero pose = CAD pose; link partition comes entirely
from the exporter; CAD material anomalies are copied verbatim.

**Source binding**: SolidWorks + sw2urdf CSV column names; requires a body coordinate system aligned
with the assembly.

All 14 items, blast radius and cost to lift (cheap / medium / structural): `LIMITATIONS.md`.

---

## 8. FAQ

**Can I skip SolidWorks?** No — meshes, mass properties and frames must come from CAD. If you only have
an export with plaintext meshes you may start at step 5 by preparing `groups.json` and
`sw_extract.json` by hand.

**Does it work for quadrupeds / industrial arms / mobile bases?** Open-chain, revolute-only robots with a
defined body frame work as-is. Closed-chain legs, arbitrary joint frames (6-axis arms) and floating bases
need the extensions listed in `LIMITATIONS.md` §5 — five of them are 10–30 minute changes.

**Where do limits and actuator parameters come from?** The config. The kit does not derive mechanical
range from CAD (that needs measurement or collision analysis). Without a verified contract, inherit from
a comparable verified package and state the inheritance in the report.

**Why is decimation mandatory?** MuJoCo rejects meshes above 200 000 faces and multi-million-triangle
collision meshes are unusable anyway. Vertices must be welded first (STL stores three independent
vertices per triangle) or quadric simplification mangles the shape.

**Does it modify my source files?** No. Assemblies are opened read-only and every output goes to
`work_dir` / `output_dir`.

---

## 9. Documentation index

`README.md` (bilingual overview) · `README.zh.md` (Chinese manual) · `LIMITATIONS.md` ·
`INSTALL.md` · `docs/workflow.md` · `docs/architecture.md` · `docs/api-reference.md` ·
`docs/case-roborigo.md` · `docs/troubleshooting.md` · `docs/conventions.md` · `docs/checklist.md`
