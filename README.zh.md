# URDF 修复 Skillkit —— 完整中文说明

> 版本 1.0.0 · 2026-12-02 · 源自两次真实修复（22 link / 21 DOF SolidWorks 人形机器人 Roborigo v1、v2）

本套件把“把 CAD 导出的 URDF 修到能看、能动、可验证”这件事，固化成了**两个 agent skill**
（英文 `urdf-repair`、中文 `urdf-repair-zh`）+ 10 个实现脚本 + 文档 + 验收清单 + 限制说明。

---

## 1. 它解决什么问题

SolidWorks 的 sw2urdf 导出，表面看一切正常，实际往往“打不开、动不了、数据不对”。本套件按
**实测证据**给出诊断顺序与修法：

| 现象 | 真正原因 | 处理 |
|---|---|---|
| 查看器空白 / “未加载模型” | 磁盘上的 `.STL` 是**文档透明加密的密文**（`%TSD-Header-###%` 头、熵 >7.3、4096 对齐），只有 CAD 进程能解密 | 从 CAD 重新细分，写成明文 STL |
| 模型躺倒 / 转 90°，“pitch”轴竖直 | 根节点用了 CAD 的 `Origin_global` 建模基准，而不是机身坐标系 | 改用机身坐标系（如 `base_`），重算全部关节原点 |
| 关节不动、滑块钉在 0、τ=0、ν=0 | 导出器写了 `lower=upper=0 effort=0 velocity=0` | 配置里给完整关节表（限位 + 电机参数） |
| 某条手臂少一个自由度 | 镜像关节被导成 `type="fixed"` | 改回 `revolute` |
| 机器人偏轻、动力学怪 | 导出器按 `体积×1000 kg/m³` 算质量，忽略 CAD 密度/质量覆盖 | 从 CAD 重算质量/质心/惯量 |
| MuJoCo 拒绝网格 | CAD 细分超过 200 000 面/件 | 焊接顶点后简化到 ≤12 万面 |
| 渲染缺件 | 导出时隐藏的组件被静默丢弃 | diff 组件清单，把真零件补回对应 link |

---

## 2. 安装

### 2.1 用户级（推荐，任何工作区都能用）

```powershell
Copy-Item .\skills\urdf-repair, .\skills\urdf-repair-zh -Destination $HOME\.dsh\skills -Recurse
```

### 2.2 项目级（只在本项目生效，优先级更高）

```powershell
Copy-Item .\skills\urdf-repair, .\skills\urdf-repair-zh -Destination <项目根>\.dsh\skills -Recurse
```

### 2.3 自检

```powershell
powershell -File .\verify\verify_install.ps1
```

它会检查：两份 skill 的 `SKILL.md` frontmatter、脚本数量与内容是否一致、配置 JSON 是否合法、
依赖（python 包 / node / Chrome / SolidWorks interop）是否可用，并输出 SHA256 清单。

### 2.4 依赖

| 依赖 | 用途 | 备注 |
|---|---|---|
| SolidWorks 2021/2025 + `SolidWorks.Interop.sldworks.dll` | 读 CAD 真值（网格、质量属性、坐标系） | 路径写进配置 `config.solidworks` |
| Python + `numpy` `Pillow` `fast_simplification` `mujoco` | 构建、校验、引擎测试 | 用 `load_workspace_dependencies` 拿捆绑解释器 |
| Node.js 22+ | 驱动 headless Chrome | 需全局 `WebSocket`（Node 21+ 自带） |
| Google Chrome | WebGL 渲染 + 第三方查看器验证 | headless 模式，`--enable-unsafe-swiftshader` |
| 网络（仅渲染/查看器两步） | three.js CDN、viewer.robotsfan.com | 离线环境见 `INSTALL.md` |

---

## 3. 使用：一条命令链

先复制 `examples\config.roborigo_v2.json` 改成你的机器人（改 4 处：机器人名、装配路径、导出目录、关节表），
然后：

```powershell
$SK  = ".\skills\urdf-repair"          # 中文场景可用 .\skills\urdf-repair-zh，脚本完全相同
$CFG = ".\my_robot.json"
$PY  = <python 解释器>
$NODE= <node 可执行文件>

& $PY  "$SK\scripts\inspect_meshes.py" "<导出目录>\meshes" --json "<work>\mesh_inspect.json"
powershell -File "$SK\scripts\probe_solidworks.ps1" -Config $CFG
& $PY  "$SK\scripts\make_groups.py"     -c $CFG     # 打印 REAL PART，填进 config.extras
powershell -File "$SK\scripts\extract_cad.ps1"      -Config $CFG
& $PY  "$SK\scripts\build_urdf.py"      -c $CFG
& $PY  "$SK\scripts\validate_urdf.py"   -c $CFG
& $PY  "$SK\scripts\validate_mujoco.py" -c $CFG
& $NODE "$SK\scripts\render_web.js"     -c $CFG
& $NODE "$SK\scripts\check_web_viewer.js" -c $CFG
& $PY  "$SK\scripts\report.py"          -c $CFG
```

### 3.1 配置文件字段

| 字段 | 含义 |
|---|---|
| `robot` | 输出 URDF 文件名与 `<robot name>`，**不能带点** |
| `assembly` | 源 SolidWorks 装配（绝对路径） |
| `export_dir` / `export_urdf` / `export_csv` | sw2urdf 导出目录及其中的 URDF、CSV |
| `work_dir` | 中间产物（probe/groups/extras/meshes/evidence） |
| `output_dir` | 交付包目录（URDF + meshes + joint_mapping.csv + manifest.json + evidence） |
| `solidworks.progid` / `.interop` | COM ProgID（`SldWorks.Application.33` = 2025）与 interop DLL |
| `frames.body` / `.export_root` | 机身坐标系名（如 `base_`）与导出器用的根坐标系（`Origin_global`） |
| `max_faces` | 每 link 简化上限，建议 120000 |
| `kinematics_checks` | 零位自检：`up_axis`、`lowest_links`、`highest_link` |
| `extras` | `{CAD 零件名: 目标 link}`，补回导出器漏掉的真零件 |
| `joints[]` | **驱动契约**：`name/axis/lower/upper/effort/velocity/damping/friction`，绝不允许留 0 |

---

## 4. 七步流水线与验收门槛

| 步 | 脚本 | 门槛（不过就别往下走） |
|---|---|---|
| 1 诊断网格 | `inspect_meshes.py` | 每个网格被判为“明文可加载”，或已确定要重导 |
| 2 采集 CAD 真值 | `probe_solidworks.ps1` | 组件清单完整、坐标系数 ≥ link 数 |
| 3 重建分组 | `make_groups.py` | 导出引用全部命中；未使用件逐个分类（夹具/旧件/真件） |
| 4 提取 | `extract_cad.ps1` | 网格体积 vs CAD 体积相对误差 < 5e-3 |
| 5 生成 | `build_urdf.py` | 22 link/21 joint、`lower<upper`、`effort>0`、`velocity>0`、轴向单位化、惯量正定+三角不等式 |
| 6 三重验证 | `validate_urdf.py` / `validate_mujoco.py` / `render_web.js` + `check_web_viewer.js` | 静态 PASS、MuJoCo 质量/惯量误差 <1e-6 / <1e-3、第三方查看器加载成功 |
| 7 出报告 | `report.py` + 人工叙述 | 每个数字都能在 `evidence/*.json` 里找到 |

详细命令、参数、失败处理见 `docs/workflow.md`；每个脚本的输入输出见 `docs/api-reference.md`。

---

## 5. 交付物长什么样

```
<output_dir>/
├── urdf/<robot>.urdf          22 link / 21 joint，相对网格路径，关节 rpy=0
├── meshes/*.STL               明文二进制，每件 ≤12 万面
├── joint_mapping.csv          CAD 轴向 vs 采用轴向、限位、电机参数
├── manifest.json              源文件/URDF/网格 SHA256、简化记录、补件清单
├── REPORT.md                  关节表、质量对照表、核验摘要
├── URDF_preview.png           零位渲染
└── evidence/
    ├── sw_extract.json        SolidWorks 逐 link 质量属性与网格元数据
    ├── link_mass_properties.json
    ├── decimation.json        简化前后面数与体积误差
    ├── validation_static.json
    ├── validation_mujoco.json
    ├── render_*.png           本地 WebGL 渲染
    └── viewer_robotsfan.png   第三方查看器截图（关节面板可见 τ/ν）
```

---

## 6. 实测数据（Roborigo v2）

| 指标 | 结果 |
|---|---|
| 结构 | 22 link / 21 joint（修复前 `right_arm_yaw` 是 fixed，只有 20 DOF） |
| 网格 | 22 件，CAD 原始 471 万面 → 简化后 150 万面 / 75 MB，体积误差 ≤3% |
| 质量 | 原导出 5.607 kg（体积×1000）→ 修复后 **9.21851 kg**（CAD 真实密度） |
| MuJoCo | 交付文件 22 body / 21 joint / 22 mesh；浮动根 23 body；质量误差 0、惯量相对误差 **1.9e-15**；11 组姿态质量矩阵正定；250 步被动仿真正常 |
| 第三方查看器 | robotsfan 加载 23 个文件成功，关节面板显示 25/24、10/24、10/12 与限位一致 |
| 补件 | 髋电机固定盘 ×2、腰部板块（共 83.5 g） |

完整过程与每个数字的来源见 `docs/case-roborigo.md`。

---

## 7. 已知限制（摘要）

**会直接失败的**：根节点必须叫 `base_link`；关节必须全是 `revolute`；关节 `rpy` 必须为 0；
单根开链（不支持闭链/并联）；link 组件必须是零件（不支持子装配）；交付 URDF 不能自带 floating joint。

**会静默做错或表达不了的**：只支持 STL；视觉=碰撞、单网格；不支持 `<mimic>`；假定米制；
简化无条件执行；零位=CAD 姿态；link 划分完全依赖导出器分组；CAD 材质异常照抄。

**来源绑定**：强绑 SolidWorks + sw2urdf CSV 列名；依赖 CAD 有与装配对齐的机身坐标系。

完整 14 条清单、影响范围、改造成本（便宜/中等/结构性）见 `LIMITATIONS.md`。

---

## 8. FAQ

**Q：能不能不装 SolidWorks？**
A：不能。网格、质量属性、坐标系都必须从 CAD 拿。若只有导出包且网格是明文，可以跳过 2/4 步，
手工准备 `groups.json` 与 `sw_extract.json` 后从第 5 步开始。

**Q：能不能用于四足 / 工业臂 / 移动底盘？**
A：开链、全转动关节、有明确机身系的机器人基本可用；四足的闭链腿、工业臂的任意关节帧、底盘的
floating base 需要先按 `LIMITATIONS.md` 第 5 节改造（其中 5 条是 10–30 分钟的改动）。

**Q：限位和电机参数从哪来？**
A：从配置来。本套件不会从 CAD 推机械行程——那需要实测或碰撞分析。没有已验证契约时，从同类
已验证包继承，并在报告里写明“继承值，未在本结构实测”。

**Q：为什么强制简化网格？**
A：MuJoCo 单网格硬上限 20 万面，且百万级三角面的碰撞网格在物理引擎里没法用。简化前必须焊接顶点
（STL 是每三角形独立顶点），否则二次误差简化会把形状搞坏。

**Q：会不会改我的原始文件？**
A：不会。所有脚本对装配只读打开，输出一律写到 `work_dir` 与 `output_dir`。

---

## 9. 相关文档

- `README.md` —— 总览（中英对照）
- `README.en.md` —— English manual
- `LIMITATIONS.md` —— 机器人限制与改造成本
- `INSTALL.md` —— 安装/多机/离线/卸载
- `docs/workflow.md` —— 七步流程与门槛
- `docs/architecture.md` —— 数据流与设计取舍
- `docs/api-reference.md` —— 脚本参数手册
- `docs/case-roborigo.md` —— 实战案例
- `docs/troubleshooting.md` / `conventions.md` / `checklist.md` —— 故障表 / 约定 / 验收清单
