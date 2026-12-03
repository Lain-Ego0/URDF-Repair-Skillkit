---
name: urdf-repair-zh
description: 修复 CAD 导出的机器人 URDF（SolidWorks sw2urdf 等），让它真正能显示、能动：诊断“模型打不开/查看器空白”，重新导出加密或过密的网格，用机身坐标系重建运动学树，赋值关节限位与电机参数，最后用网页查看器和 MuJoCo 双重验证。适用于 URDF 没有几何、限位全 0、effort/velocity 为 0、某关节被导成 fixed、根坐标系躺倒、缺件、质量不对等情况。动手改网格/限位/电机参数之前先加载本 skill。
---

# URDF 修复：从“打不开”到“可显示、可动、可验证”

本 skill 固化了一套已在 SolidWorks 人形机器人导出包上完整跑通的流程（22 link / 21 关节、差分踝、
镜像子装配）。按顺序执行，每一步都有硬性验收门槛。**永远不要改动导出器的原始目录**，一律新建
`*_fixed` 包。

所需工具（可按本机情况替换，但能力要齐）：

- SolidWorks（COM，如 `SldWorks.Application.33`）+ 其 interop DLL，作为 CAD 真值来源。
- Python：`numpy`、`Pillow`、`fast_simplification`（网格简化）、`mujoco`（引擎核验）。
  先调 `load_workspace_dependencies` 拿到捆绑解释器路径。
- Node.js + Google Chrome：headless WebGL 渲染，以及驱动第三方网页查看器。
- 可选：`viewer.robotsfan.com`（拖拽式 URDF 查看器），作为“独立第三方消费者”的验收。

脚本在 `scripts/`，判定规则与参数表在 `references/`。把 `references/config.example.json` 复制一份改好，
之后所有脚本都只读这一个配置文件。

---

## 快速开始（这条链路已在一台 22 link 的人形机器人上端到端跑通）

```bash
SK=~/.dsh/skills/urdf-repair-zh
CFG=$SK/references/config.example.json      # 复制后改：机器人名、装配路径、导出路径、关节表

python  $SK/scripts/inspect_meshes.py <导出目录>/meshes --json <work>/mesh_inspect.json
powershell -File $SK/scripts/probe_solidworks.ps1 -Config $CFG
python  $SK/scripts/make_groups.py -c $CFG          # 然后把打印出的 REAL PART 填进 config.extras
powershell -File $SK/scripts/extract_cad.ps1 -Config $CFG
python  $SK/scripts/build_urdf.py -c $CFG
python  $SK/scripts/validate_urdf.py -c $CFG
python  $SK/scripts/validate_mujoco.py -c $CFG
node    $SK/scripts/render_web.js -c $CFG
node    $SK/scripts/check_web_viewer.js -c $CFG     # 第三方查看器，需要联网
python  $SK/scripts/report.py -c $CFG
```

依赖：SolidWorks + interop DLL（路径写在 `config.solidworks`）；Python 的 `numpy`、`Pillow`、
`fast_simplification`、`mujoco`；Node.js 与 Chrome。`assets/preview.html` 从 CDN 取 three.js，
所以渲染那一步需要网络。

预期产物：`<work>/probe.json`、`groups.json`、`extras.json`、`meshes/`、`evidence/sw_extract.json`；
`<output>/urdf/<robot>.urdf`、`meshes/`、`joint_mapping.csv`、`manifest.json`、`REPORT.md`、
`URDF_preview.png`、`evidence/validation_static.json`、`evidence/validation_mujoco.json`、
`evidence/render_*.png`、`evidence/viewer_robotsfan.png`。

---

## 0. 症状分诊（先做这一步，它决定后面怎么修）

| 现象 | 最可能的原因 | 去第几步 |
|---|---|---|
| 查看器空白 / “未加载模型”，但 URDF 能解析 | 网格对非 CAD 进程不可读（文档透明加密），或路径解析不到 | 1 |
| 模型躺倒 / 转了 90°，“pitch”轴变成竖直轴 | 根 link 用了 CAD 的 `Origin_global`，而不是机身坐标系 | 5 |
| 关节不动、滑块钉在 0、τ=0、ν=0 | 导出器写了 `lower=upper=0 effort=0 velocity=0` | 5 |
| 某条手臂/腿少一个自由度 | 镜像关节被导成了 `type="fixed"` | 5 |
| 机器人偏轻 / 动力学异常 | 导出器按 `体积×1000 kg/m³` 算质量，忽略了 CAD 密度与质量覆盖 | 4 |
| MuJoCo 拒绝网格 | STL 三角面 > 200 000（硬上限） | 5 |
| 渲染里缺零件 | 导出时被隐藏的组件被静默丢弃 | 3 |

不要相信 URDF 里的几何、质量、限位——**CAD 装配才是真值**，导出结果只是命名/分组线索。

---

## 1. 诊断网格（门槛：确认网格能不能用）

`scripts/inspect_meshes.py` 对每个 STL 报告：前 16 字节、字节熵、是否满足 `长度 = 84 + 50×面数`
（二进制 STL 唯一合法布局）、是否 4096 对齐（加密强信号）、三角面数、是否超过 20 万面。

判读：

- 魔数 `%TSD-Header-###%`、熵 > 7.3、体积 4096 对齐、`84+50n` 全部不成立
  ⇒ 文件是**文档加密客户端写的密文**，只有 CAD 进程能解密。浏览器、three.js、Python、MuJoCo 读到的都是乱码。
  不要去“修”STL，回到第 4 步从 CAD 重新细分。佐证方法：找同机上另一个能看的包对比
  （通常 `.urdf/.csv` 是明文，而 `.STL/.SLDPRT/.SLDASM/.STEP` 被加密，说明策略按扩展名生效）。
- `84+50n` 成立但面数 > 200 000 ⇒ 网页能看、MuJoCo 拒绝，第 5 步做简化。
- 缺文件 / `package://` 路径 ⇒ 第 5 步改成相对路径。

门槛：每个网格都被判定为“明文可加载”，或你已有重新导出的方案。

## 2. 采集 CAD 真值（门槛：组件与坐标系清单齐全）

`scripts/probe_solidworks.ps1 -Config config.json`：只读、静默打开装配，记录每个组件的
`Name2`、零件路径、隐藏/压缩状态、引用配置，以及装配级全部坐标系的 4×4 变换。

必须注意：

- 打开参数用 `LightWeight=false`、`UseSpeedPak=false`、`UseLightWeightDefault=false`、`ReadOnly=true`、`Silent=true`；
  轻化组件的质量属性是错的。
- `GetComponents(false)` 返回嵌套组件（`父^asm-1/子-1`），传 `true` 只返回顶层。
- 保持窗口可见（`sw.Visible = true`）；不可见文档上部分 API（坐标系查询）会返回 null。
- 隐藏组件里常混着零位校准件、标记板——这些**不能**进模型；但隐藏的**真零件**必须补回来（第 3 步）。

门槛：`probe.json` 覆盖装配全部组件，坐标系数量不少于 link 数。

## 3. 重建 link → 组件分组（门槛：覆盖报告）

`scripts/make_groups.py -c config.json` 读导出器 CSV（`SW Components`、`Coordinate System`、`Mass`）与 probe，
写出 `<work>/groups.json`、`<work>/extras.json`，并打印：

- 被导出器引用、但装配里找不到的组件（实例改名、子装配重导）——若出现，改用“零件路径 + 父级”匹配；
- 没有任何 link 使用的组件，逐个归类：
  - 零位校准件 / 标记板 / calibration / jig / fixture ⇒ 忽略；
  - 被新设计替换后残留的旧件 ⇒ 忽略；
  - **属于某个 link 的真零件** ⇒ 写进 `config.extras`，并指定目标 link。

归属用几何判断：把零件变换到候选 link 坐标系，取包围盒包含或距离最近的那个；再用物理常识复核
（与某关节同轴的电机固定盘，通常归承载该电机的那一节）。

门槛：`extras.json` 里只留真零件，每个都有说得通的归属。

## 4. 从 CAD 提取网格与质量属性（门槛：数值对得上）

`scripts/extract_cad.ps1 -Config config.json` 为每个 link 产出：

- 位于**该 link 自身坐标系**的明文二进制 STL（`变换 = 组件.Transform2 × 坐标系⁻¹`）；
  当 `det(变换) < 0`（镜像子装配实例）时翻转三角形绕向，保证法向朝外；
- 质量、体积、质心、完整惯量矩阵（`IMassProperty2`，基于选择：逐个 `Select4`，再 `CreateMassProperty2`，
  再 `SetCoordinateSystem`）。

踩过的坑：

- `IMassProperty2.SelectedItems` 在部分 SolidWorks 版本上抛 `RPC_E_SERVERFAULT`；改为在模型树里
  `IComponent2.Select4(true, null, false)` 选择，让质量属性走当前选择。
- `GetMomentOfInertia(0)` 返回 3×3 行主序矩阵，非对角元是**惯性积**（`+∫xy dm`）；URDF 要
  `Ixy = -∫xy dm`，必须取负（在 `build_urdf.py` 里统一处理）。
- STL 顶点不共享（每三角形 3 个独立顶点）。任何简化之前先按坐标四舍五入焊接，否则二次误差简化会把形状搞坏。
- 保留 CAD 原始三角面数，后面解释简化比例要用。

门槛：网格体积与 CAD 体积相对误差 < 5e-3；单一密度 link 的惯量与独立网格积分误差 < 1e-3（这是符号约定的好检查）。

## 5. 生成修正包（门槛：配置驱动、可复现）

`scripts/build_urdf.py -c config.json` 写出 `<output>/urdf/<robot>.urdf`、`meshes/`、`joint_mapping.csv`、
`manifest.json` 和 `evidence/`。它做这些事：

1. **机身坐标系**：优先用 CAD 里显式的机身坐标系（如 `base_`，与装配坐标轴对齐、原点在骨盆/根部位）；
   把根 link 的网格、质心、惯量转到该系，并把每个子关节原点也表达到该系。只有在没有机身系时才退回
   `Origin_global`，且必须在报告里写明——它通常绕 X 转了 90°，会让模型躺倒、把 pitch 轴变成 yaw 轴。
2. **关节原点**：由坐标系位置求（父系下的 `p_child − p_parent`，`rpy` 由 `R_parentᵀ R_child` 得到）；
   断言相对旋转 < 1e-6 rad，否则就是坐标系用错了。
3. **自由度**：所有可动关节必须是 `revolute`；把误导出的 `type="fixed"` 修回来；数一遍 DOF 与 CAD 关节数比对。
4. **限位与电机参数**：来自 `config.joints`（name/axis/lower/upper/effort/velocity/damping/friction），
   绝不允许留 0。若该机器人没有已验证的契约，就从同类已验证包继承并**在报告里声明是继承值**，不要凭空编数字。
   轴向符号：同一机器人族统一一套约定（pitch=±Y、roll=±X、yaw=±Z、左右镜像），方便控制器迁移；
   同时把 CAD 轴向记录在 `joint_mapping.csv` 里。
5. **补件**：把额外零件并入目标 link——网格顶点与惯量先转到该 link 坐标系，再用平行轴定理合成质量/质心/惯量。
6. **简化**：每件简化到 `config.max_faces`（≤120 000）；断言有向体积变化 < 3% 且符号不变
   （符号翻转说明壳体绕向坏了）。
7. **打包**：相对网格路径（`../meshes/x.STL`）、具名材质、机器人名不含点、不用 `package://`。

门槛：21 自由度人形应为 22 link / 21 joint（按实际调整）；所有 `lower < upper`、`effort > 0`、`velocity > 0`、
轴向单位化、惯量正定且满足三角不等式。

## 6. 三重验证（门槛：三项全过）

1. `scripts/validate_urdf.py -c config.json`：结构、惯量、网格合法性、零位正向运动学（脚最低、头最高、+Z 朝上）、
   若干极限姿态，外加 PNG 渲染。断言失败会指名 link/joint，没过就别往下走。
2. `scripts/validate_mujoco.py -c config.json`：引擎加载。MuJoCo 会把 URDF 根节点焊到 world 并**丢掉它的惯量**，
   所以要跑两遍——交付文件本身一遍（根被焊），再临时插一个 floating 关节的副本一遍（所有 link 都成为实体），
   证明 22 个惯量全部保留。检查总质量、逐 body 质量、主惯量、约 10 组可行姿态的质量矩阵、250 步被动仿真数值健康。
   MuJoCo 4.x 的 API 注意：`data.M` 是稀疏打包的一维数组，要用 `mj_fullM(model, data, dst)`；
   `body_inertia` 是**降序**，`eigvalsh` 是升序，比较前两边都排序。
3. `scripts/render_web.js -c config.json` + `scripts/check_web_viewer.js -c config.json`：
   headless Chrome 渲染整个包，再用**受信任的拖拽事件**把文件丢进 `viewer.robotsfan.com` 并截图。
   这是唯一能证明“第三方消费者真的能看见模型”的检查；截图里要能读到关节面板的限位与 τ/ν。

门槛：三项全过，截图归档到 `evidence/`。

## 7. 出报告

交付包 + 一份简短说明：原模型为什么打不开（带实测证据）、改了什么（表格）、关节/限位/电机参数表、
质量对照表与每个大差异的原因、已知限制（限位是继承不是实测、碰撞网格=视觉网格、零位=CAD 姿态、发现的 CAD 材质异常）。

`scripts/report.py -c config.json` 只负责数据驱动的那几张表；叙述部分自己写。

---

## 硬经验（动手前先读）

1. 网页查看器空白，九成是网格问题，不是 URDF 问题。先看 STL 字节。
2. 导出器的质量是 `体积×1000`；CAD 的密度/质量覆盖（关节模组、电池）才是真实值，总质量可能差 50% 以上。
   必须重算，并解释每个大差异。
3. `Origin_global` 是建模基准，不是机身基准。
4. 镜像子装配是负行列式变换：不翻转绕向，网格会内外翻转、物理引擎看到反法向。
5. 保持机器人族的轴向约定，并把偏离的 CAD 轴向记录下来。
6. 每件简化到 ≤120 000 面：MuJoCo 上限 20 万，百万级三角面的碰撞网格本来也没法用。
7. 永远不写导出器原目录，一律产出新的 `*_fixed` 包。
8. 报告里的每个数字都必须来自 `evidence/` 里的 JSON。

## 参考资料

- `references/diagnosis.md` —— 现象 → 根因 → 该测什么。
- `references/conventions.md` —— 机身系、轴向、限位、电机参数约定（25Nm/10Nm 模组、140° 肘示例）。
- `references/checklist.md` —— 验收清单，可直接贴进报告。
- `references/config.example.json` —— 完整可运行的配置示例（就是 Roborigo v2 的真实配置）。
