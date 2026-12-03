# 工作流详解 / The 7-step pipeline

每一步都有**输入 → 动作 → 输出 → 门槛**。门槛不过就不要进入下一步：后面的步骤会把错误放大。

---

## Step 1 · 诊断网格 `inspect_meshes.py`

```powershell
python scripts/inspect_meshes.py "<export>\meshes" --json "<work>\mesh_inspect.json"
```

**看什么**：每个 STL 的头部 16 字节、字节熵、`长度 == 84 + 50×面数` 是否成立、是否 4096 对齐、面数。

| 观测组合 | 判定 |
|---|---|
| `%TSD-Header-###%` + 熵 > 7.3 + 4096 对齐 + `84+50n` 全不成立 | 密文，必须回 CAD 重新细分 |
| `84+50n` 成立 + 面数 > 200000 | 明文但过密，第 5 步简化 |
| `84+50n` 成立 + 面数正常 | 可直接用，可跳过第 4 步的网格部分（但质量属性仍要从 CAD 拿） |

**门槛**：全部网格要么明文可加载，要么你已有重新导出方案。退出码 1 表示存在不可用网格。

---

## Step 2 · 采集 CAD 真值 `probe_solidworks.ps1`

```powershell
powershell -File scripts/probe_solidworks.ps1 -Config my_robot.json
```

**动作**：只读、静默、全解析打开装配；记录全部组件（`Name2`、零件路径、隐藏/压缩、引用配置）
与装配级全部坐标系（4×4 变换）。

**关键参数**：`LightWeight=false`、`UseSpeedPak=false`、`UseLightWeightDefault=false`、
`ReadOnly=true`、`Silent=true`、`sw.Visible=true`（不可见文档上坐标系查询会返回 null）。

**输出**：`<work>/probe.json`

**门槛**：组件数量与装配一致；坐标系数量 ≥ link 数；确认 `config.frames.body` 在列表里（否则先解决坐标系问题）。

---

## Step 3 · 重建分组 `make_groups.py`

```powershell
python scripts/make_groups.py -c my_robot.json
```

**动作**：用导出器 CSV 建立 `link → 组件列表`；与 probe 做双向 diff。

**输出**：`<work>/groups.json`、`<work>/extras.json`；屏幕报告三类问题：
1. 导出引用了但装配里没有的组件（实例改名/子装配重导）——出现就要改匹配策略；
2. 装配里有但没被任何 link 使用的组件——逐个分类；
3. 分类结果：`REAL PART`（要补）/ `skip (jig / sub-assembly / obsolete)`。

**人工判断点（唯一一个）**：`REAL PART` 里混着“被替换掉的旧件”（例如新设计换了前臂，旧前臂还留在装配里）。
判断依据：该件是否与当前几何重叠/冲突、是否与新件同位置、导出器为何没用它。

**门槛**：`config.extras` 只包含真正漏掉的结构件，且每个都有物理上说得通的归属。

---

## Step 4 · 从 CAD 提取 `extract_cad.ps1`

```powershell
powershell -File scripts/extract_cad.ps1 -Config my_robot.json
```

**动作**：对每个 link
- 取所有组件的三角面，按 `变换 = 组件.Transform2 × 坐标系⁻¹` 变换到 link 系；
  `det < 0`（镜像实例）时翻转绕向；
- 合并写成一个明文二进制 STL；
- 用 `Select4` + `CreateMassProperty2` + `SetCoordinateSystem` 取质量、体积、质心、完整惯量；
- 对 `config.extras` 里的零件单独导出（装配系），供第 5 步合并。

**输出**：`<work>/meshes/<link>.STL`、`<work>/evidence/extra_*.STL`、`<work>/evidence/sw_extract.json`

**已知坑**：
- `IMassProperty2.SelectedItems` 可能抛 `RPC_E_SERVERFAULT` → 改用模型树选择；
- `GetMomentOfInertia(0)` 的非对角元是 `+∫xy dm`（惯性积），URDF 要取负；
- 组件必须是零件（子装配会抛异常，见 `LIMITATIONS.md` A5）。

**门槛**：网格体积与 CAD 体积相对误差 < 5e-3（脚本内 `validate` 会再查一次）；`sw_extract.json` 无 `Errors`。

---

## Step 5 · 生成修正包 `build_urdf.py`

```powershell
python scripts/build_urdf.py -c my_robot.json
```

**动作**（顺序固定）：

1. 选机身坐标系；把根 link 的网格/质心/惯量转进去（导出根通常是 `Origin_global`，绕 X 转 90°）；
2. 由坐标系位置算每个关节原点，`rpy` 由 `R_parentᵀ R_child` 得到并断言 ≈ 0；
3. 关节类型统一为 `revolute`（把误标 `fixed` 的修回来）；
4. 从 `config.joints` 写轴、限位、effort/velocity/damping/friction；
5. 合并 `extras`（旋转网格与惯量，平行轴定理合成）；
6. 简化到 `max_faces`（焊接顶点 → 二次误差简化 → 有向体积校验）；
7. 打包（相对路径、具名材质、机器人名不含点）。

**输出**：`<output>/urdf/<robot>.urdf`、`meshes/`、`joint_mapping.csv`、`manifest.json`、`evidence/`

**门槛**：`links == joints + 1`、`lower < upper`、`effort > 0`、`velocity > 0`、轴向单位化、
惯量正定且满足三角不等式、每件面数 ≤ `max_faces`、简化体积误差 ≤ 3%。

---

## Step 6 · 三重验证

```powershell
python scripts/validate_urdf.py   -c my_robot.json
python scripts/validate_mujoco.py -c my_robot.json
node   scripts/render_web.js      -c my_robot.json
node   scripts/check_web_viewer.js -c my_robot.json
```

### 6.1 静态 `validate_urdf.py`
结构、惯量、网格、零位正向运动学（脚最低/头最高/上轴正确）、20 组随机可行姿态有限性，
输出 `URDF_preview.png` 与 `evidence/render_flex.png`。

### 6.2 引擎 `validate_mujoco.py`
MuJoCo 会把 URDF 根焊到 world 并**丢掉根惯量**，所以加载两次：
交付文件（`nbody == links`）与浮动根副本（`nbody == links + 1`）。
比对总质量、逐 body 质量、主惯量（注意 `body_inertia` 降序 vs `eigvalsh` 升序），
在 11 组可行姿态检查质量矩阵正定，跑 250 步被动仿真。

### 6.3 网页
`render_web.js` 起本地静态服务器 + headless Chrome（WebGL/SwiftShader）渲染 `zero`/`flex` 四个视角；
`check_web_viewer.js` 把包**拍平**成一层（拖拽无法保留目录结构），用 CDP `Input.dispatchDragEvent`
发**受信任的拖拽事件**丢进 `viewer.robotsfan.com`，等模型加载后截图。
注意：页面自己 `dispatchEvent(new DragEvent(...))` 的合成事件会被该查看器忽略，必须走 CDP。

**门槛**：三项全过；截图归档到 `evidence/`，且关节面板能看到限位与 τ/ν。

---

## Step 7 · 报告 `report.py` + 人工叙述

```powershell
python scripts/report.py -c my_robot.json
```

生成数据驱动表格：关节/限位/电机参数表、质量对照表（本版 vs 原导出）、网格简化表、核验摘要。

**你要自己写的部分**（`report.py` 不生成）：
- 原模型为什么打不开（引用 Step 1 的实测数据）；
- 每个大质量差异的原因（密度覆盖、补件）；
- 已知限制（继承限位、碰撞=视觉、零位=CAD 姿态、CAD 材质异常、简化比例）；
- 交付与使用说明。

---

## 失败处理速查

| 现象 | 处理 |
|---|---|
| Step 2 坐标系数量不足 | 检查是否以不可见方式打开；确认坐标系是装配级特征 |
| Step 3 出现 MISSING 组件 | 实例号变了或子装配重导：改用“零件路径 + 父级”匹配 |
| Step 4 `not a resolved part` | 该组件是子装配或轻化，见 `LIMITATIONS.md` A5 |
| Step 4 `missing coordinate system` | CSV 里的坐标系名在装配中不存在（改名/删除） |
| Step 5 `link frames differ by N deg` | 选错机身系，或该 link 坐标系确实不同向（见 A3） |
| Step 5 简化体积误差 > 3% | 网格有薄壁/开口，调小 `max_faces` 或把该 link 加入免简化名单 |
| Step 6 MuJoCo `faces between 1 and 200000` | 有网格未简化，检查 `max_faces` |
| Step 6 惯量误差大 | 忘记对惯性积取负，或比较前没排序 |
| Step 6.3 模型不出现 | 看 `evidence/viewer_robotsfan.json` 的 console；多为路径或网格解析失败 |
