# 变更记录 / Changelog

## 1.0.0 — 2026-12-02

首个正式版本，从两次真实修复（Roborigo v1 / v2，22 link / 21 DOF SolidWorks 人形机器人）中提炼。

### 新增

- **两个 agent skill**
  - `skills/urdf-repair`（英文）：`SKILL.md` + `scripts/` + `references/` + `assets/`
  - `skills/urdf-repair-zh`（中文）：结构与脚本完全一致，`SKILL.md` 与 `references/` 全中文
- **11 个配置驱动脚本**：`inspect_meshes.py`、`probe_solidworks.ps1`、`make_groups.py`、
  `extract_cad.ps1`、`build_urdf.py`、`validate_urdf.py`、`validate_mujoco.py`、
  `render_web.js`、`check_web_viewer.js`、`report.py`、`cdp.js`
- **文档**：`README.md`（总览）、`README.zh.md`、`README.en.md`、`LIMITATIONS.md`、`INSTALL.md`、
  `docs/workflow.md`、`docs/architecture.md`、`docs/api-reference.md`、`docs/case-roborigo.md`、
  `docs/troubleshooting.md`、`docs/conventions.md`、`docs/checklist.md`
- **示例**：`examples/config.roborigo_v2.json`（真实可运行配置）、`examples/REPORT.sample.md`
- **自检**：`verify/verify_install.ps1`（frontmatter、脚本一致性、配置合法性、依赖、SHA256 清单）

### 关键修复（本版本固化的经验）

1. 识别透明加密网格：`%TSD-Header-###%` + 熵 > 7.3 + 4096 对齐 + `84+50n` 不成立。
2. 用 SolidWorks COM 在内存取三角面，由外部进程写明文 STL（绕开加密）。
3. 镜像子装配负行列式 → 翻转绕向。
4. 根坐标系由 `Origin_global` 改为 CAD 机身系（`base_`），关节 `rpy` 全 0。
5. 关节误标 `fixed` 的修复与 DOF 计数。
6. 质量按 CAD 密度/质量覆盖重算（示例中 +64%）。
7. 简化前必须焊接顶点（否则体积误差 22%–96%）。
8. MuJoCo 200k 面上限、根惯量丢失（浮动根复核）、`mj_fullM(model, data, dst)`、惯量排序。
9. PowerShell 5.1 的 `@(ConvertFrom-Json)` 数组嵌套陷阱。
10. robotsfan 只接受受信任拖拽事件（CDP `Input.dispatchDragEvent`），且上传前需拍平目录结构。

### 已知限制

见 `LIMITATIONS.md`（14 条，含代码位置与改造成本）。

### 后续计划（未实现）

- 配置化根节点名、关节类型（prismatic / continuous / fixed）、真实关节 `rpy`（放开 A1–A3）。
- 子装配递归展开（A5）、独立碰撞体与多视觉件（B2）、`<mimic>` 支持（B3）。
- 非 SolidWorks 来源的分组适配器（C2）、自动机身系推断（C3）。
