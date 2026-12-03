# URDF-Repair-Skillkit

**Repair CAD-exported robot URDFs until they actually render and move** — two agent skills (English + 中文),
the scripts that implement them, the documentation, the acceptance gates and the known limitations.

**把 CAD 导出的机器人 URDF 修到“能看、能动、可验证”** —— 中英两个 agent skill、实现脚本、完整文档、
验收门槛与已知限制。

| | |
|---|---|
| Version | 1.0.0 (2026-12-02) |
| Provenance | Extracted from two real repairs of a 22-link / 21-DOF SolidWorks humanoid (`Roborigo` v1 and v2) |
| Skills | `skills/urdf-repair` (English), `skills/urdf-repair-zh` (中文) |
| Scripts | 10 scripts per skill, identical copies, config-driven |
| Verified | end-to-end on the real export: 22 links / 21 joints / 9.21851 kg, MuJoCo inertia error 1.9e-15, third-party viewer loaded |
| License | internal use, see `INSTALL.md` |

---

## What it solves / 它解决什么问题

A SolidWorks→URDF export usually looks fine and is unusable. The skill encodes the diagnosis order and
the fixes that were proven to work:

| Symptom you see / 你会看到的现象 | Real cause / 真正的原因 |
|---|---|
| Viewer stays blank, "no model loaded" | the `.STL` files on disk are **ciphertext** of a transparent document-encryption client — only the CAD process can read them |
| Model lies on its side, "pitch" axis is vertical | the root link uses the CAD `Origin_global` construction frame instead of a body frame |
| Sliders pinned at 0, τ=0, ν=0 | the exporter wrote `lower=upper=0 effort=0 velocity=0` |
| One arm/leg has one DOF less | a mirrored joint was exported as `type="fixed"` |
| Robot far too light | the exporter wrote `mass = volume × 1000 kg/m³`, ignoring CAD density and mass overrides |
| MuJoCo refuses a mesh | CAD tessellation exceeds 200 000 faces per mesh |
| Parts missing in the render | components hidden at export time are silently dropped |

## Repository layout / 目录结构

```
URDF-Repair-Skillkit/
├── README.md                this file / 本文件（总览）
├── README.zh.md             完整中文说明（安装、配置、流程、FAQ）
├── README.en.md             full English manual
├── LIMITATIONS.md           robot-shape limitations, cost to lift each one / 机器人限制与改造成本
├── INSTALL.md               install, multi-machine, offline, uninstall
├── CHANGELOG.md             version history
├── VERIFICATION.md          self-check results of this delivery
├── skills/
│   ├── urdf-repair/         English skill  (SKILL.md + scripts/ + references/ + assets/)
│   └── urdf-repair-zh/      中文 skill     （结构完全一致）
├── docs/
│   ├── workflow.md          the 7-step pipeline, gates, exact commands
│   ├── architecture.md      data flow, who writes what, why config-driven
│   ├── api-reference.md     every script: arguments, inputs, outputs, exit codes
│   ├── case-roborigo.md     the real case: numbers, deltas, what broke and why
│   ├── troubleshooting.md   symptom → cause → measurement (mirrored from the skill)
│   ├── conventions.md       frames, axes, limits, motor parameters (mirrored)
│   └── checklist.md         acceptance checklist (mirrored)
├── examples/
│   ├── config.roborigo_v2.json   the real, runnable configuration
│   └── REPORT.sample.md          a generated report
└── verify/
    └── verify_install.ps1        consistency + dependency self-check
```

## 60-second quick start / 60 秒上手

```powershell
# 1. install both skills into the user skill directory
Copy-Item .\skills\urdf-repair, .\skills\urdf-repair-zh -Destination $HOME\.dsh\skills -Recurse

# 2. verify the installation
powershell -File .\verify\verify_install.ps1

# 3. drive one robot
$CFG = ".\examples\config.roborigo_v2.json"        # copy it, edit paths + joint table
python  .\skills\urdf-repair\scripts\inspect_meshes.py <export>\meshes
powershell -File .\skills\urdf-repair\scripts\probe_solidworks.ps1 -Config $CFG
python  .\skills\urdf-repair\scripts\make_groups.py  -c $CFG   # then fill config.extras
powershell -File .\skills\urdf-repair\scripts\extract_cad.ps1 -Config $CFG
python  .\skills\urdf-repair\scripts\build_urdf.py   -c $CFG
python  .\skills\urdf-repair\scripts\validate_urdf.py -c $CFG
python  .\skills\urdf-repair\scripts\validate_mujoco.py -c $CFG
node    .\skills\urdf-repair\scripts\render_web.js   -c $CFG
node    .\skills\urdf-repair\scripts\check_web_viewer.js -c $CFG
python  .\skills\urdf-repair\scripts\report.py       -c $CFG
```

## The 8 rules worth memorising / 值得背下来的 8 条

1. A blank viewer is a mesh problem 9 times out of 10 — look at the STL bytes first.
   查看器空白，九成是网格问题，先看 STL 字节。
2. The exporter's mass is `volume × 1000`; CAD density/mass overrides are the truth (differences > 50% happen).
   导出器质量是 `体积×1000`；CAD 密度/质量覆盖才是真值，差 50% 以上很常见。
3. `Origin_global` is a construction frame, not a body frame. / `Origin_global` 是建模基准，不是机身基准。
4. Mirrored sub-assemblies have negative determinant transforms — flip the winding.
   镜像子装配是负行列式，必须翻转绕向。
5. Keep one axis convention per robot family, and record the CAD axis you deviated from.
   一个机器人族只用一个轴向约定，并把偏离的 CAD 轴向记下来。
6. Decimate to ≤120 000 faces per link (MuJoCo hard limit is 200 000).
   每件简化到 ≤12 万面（MuJoCo 上限 20 万）。
7. Never write into the exporter's output directory — always produce a new `*_fixed` package.
   永不写导出器原目录，一律新建 `*_fixed` 包。
8. Every number in the report must come from a JSON artefact in `evidence/`.
   报告里每个数字都要来自 `evidence/` 的 JSON。

## Where to read next / 接着读什么

- Chinese manual: [`README.zh.md`](README.zh.md)
- English manual: [`README.en.md`](README.en.md)
- What the skill cannot do (and how much it costs to fix): [`LIMITATIONS.md`](LIMITATIONS.md)
- The pipeline in detail: [`docs/workflow.md`](docs/workflow.md)
- The real case with all numbers: [`docs/case-roborigo.md`](docs/case-roborigo.md)
