# 限制清单 / Limitation register

版本 1.0.0 · 适用 `skills/urdf-repair` 与 `skills/urdf-repair-zh`（脚本完全相同）

这份文件回答一个问题：**这套 skill 对“什么样的机器人”不适用，以及改起来要多少钱。**
每一条都标了触发它的代码位置，便于核对与改造。

> 结论先说：**link 数量、DOF 数量、尺寸、关节顺序、左右命名、限位与电机参数都不受限**（全数据驱动）。
> 受限的是**拓扑形态、关节类型、坐标系朝向、网格格式、CAD 来源**这五类。

---

## A. 会直接断言失败的限制（硬约束）

| # | 假设 | 代码位置 | 什么机器人会挂 | 改造成本 |
|---|---|---|---|---|
| A1 | 根 link 必须叫 `base_link` | `build_urdf.py:162,174,258`；`validate_urdf.py:153`；`validate_mujoco.py:31` | 根叫 `pelvis` / `trunk` / `base` / `world` 的（工业臂、四足、人形都常见） | **便宜**：`config.root_link` 一个字段，4 处替换 |
| A2 | 所有关节都是 `revolute` | `build_urdf.py:293` 硬写；`validate_urdf.py:155` 断言 | 升降/丝杠（prismatic）、轮子（continuous）、固定连接件（fixed）、浮动基 | **便宜**：关节类型从 `config.joints[].type` 读，断言改成按类型分支 |
| A3 | 关节 `rpy` 必须为 0（相对旋转 > 1e-4° 直接退出） | `build_urdf.py:221` | 6/7 轴工业臂、SCARA、任何关节坐标系不同向的机构 | **便宜**：把 `R_rel` 转成 rpy 写进 `<origin rpy>`，删掉断言 |
| A4 | 单根开链树（`links == joints + 1`） | `validate_urdf.py:153-154` | Delta、四连杆腿、平行夹爪、真实双电机差分踝等**闭链/并联**机构 | **结构性**：URDF 无法表达闭链，需转 MJCF 用 equality 约束 |
| A5 | link 的组件必须是零件（`IPartDoc`） | `extract_cad.ps1:74` | link 里直接挂子装配的装配体 | **中等**：递归展开 `IAssemblyDoc`，逐子件取网格/质量 |
| A6 | 交付 URDF 的根会被 MuJoCo 焊到 world（`nbody == links`） | `validate_mujoco.py:78` | URDF 自带 `<joint type="floating">` 的（移动底盘、四足浮动基） | **便宜**：先探测是否已有 free joint，再决定断言 |

---

## B. 会静默做错 / 表达不了的（软约束）

| # | 假设 | 影响 | 改造成本 |
|---|---|---|---|
| B1 | 只吃、只出 **STL** | DAE/OBJ/glTF（带颜色纹理）、带 `<mesh scale>` 的导出不支持 | **便宜**：`build_urdf` 按扩展名分派 + `preview.html` 换 loader |
| B2 | 一 link 一合并网格，视觉=碰撞，`origin` 全 0 | 不能多视觉件、不能独立碰撞体（凸包/球/胶囊）、不能局部偏移缩放 | **中等**：配置加 `collision_mesh` / `visual_parts` 覆盖 |
| B3 | 不支持 `<mimic>` | 手爪、耦合指、四连杆、差分踝只能用等效关节近似 | **中等**：配置给 mimic 表，`build_urdf` 写 `<mimic>` |
| B4 | 网格单位假定米（SW API 返回米） | 其它 CAD 导出的 mm STL 会得到 1000 倍模型 | **便宜**：配置加 `mesh_scale` |
| B5 | 简化无条件执行（超过 `max_faces` 就简化） | 足底平面、齿轮齿等需要精确接触面的零件会失真 | **中等**：配置加 `no_decimate: [link...]` |
| B6 | 零位 = CAD 装配姿态 | CAD 是随手摆姿时，q=0 就是那个姿势 | **便宜**：配置加 `zero_offsets`，写进 `<origin>` 或运行时补偿 |
| B7 | link 划分完全来自导出器分组 | 一个零件跨两个 link、或一 link 含多个独立刚体时无法自动分割 | **结构性**：需要几何分割/人工标注 |
| B8 | CAD 材质/密度照抄 | 材质缺失（默认 1000）或密度离谱（实例中右侧长连杆 11899 kg/m³）只会被 report 对比出来 | **便宜**：配置加密度覆盖表；或加“异常密度告警” |

---

## C. 来源绑定

| # | 绑定 | 说明 | 改造成本 |
|---|---|---|---|
| C1 | SolidWorks COM + `SolidWorks.Interop.sldworks.dll` | 网格/质量属性/坐标系只能从 CAD 拿 | **结构性**（换 CAD 就换 `probe` + `extract`） |
| C2 | sw2urdf 的 CSV 列名（`Link Name` / `Coordinate System` / `SW Components` / `Mass`）与 `父^asm-1/子-1` 命名 | Fusion/Onshape/FreeCAD/Creo 的导出没有这份 CSV | **中等**：只需替换 `make_groups.py`（唯一适配点） |
| C3 | CAD 里存在与装配轴对齐的机身坐标系（如 `base_`） | 没有就退回 `Origin_global`，模型可能躺倒 | **中等**：可让脚本自己从几何推机身系（用脚底/髋轴/腰轴交叉定位，参照 edu3 的恢复方法） |
| C4 | 第三方验证要联网（robotsfan + three.js CDN） | 纯离线环境不可用 | **便宜**：本地 three.js 副本 + 自建页面（`render_web.js` 已自带静态服务器） |

---

## D. 验证覆盖不到的东西

| 项 | 现状 | 补齐需要 |
|---|---|---|
| 机械行程 | 限位来自配置（继承/人工），脚本只验证数值合法 | 实测，或做 CAD 碰撞扫描 |
| 电机正方向 | 只按“族约定”给符号，不识别真实转向 | 实测编码器方向 |
| 站立/接触稳定性 | 250 步被动仿真不加地面，只验证数值健康 | 场景 + 地面 + 接触参数 |
| 自碰撞/穿透 | 未检查 | 碰撞矩阵 + 采样位姿扫描 |
| 视觉质量 | PIL 点云泼溅目检，不检查法向/材质/纹理 | 真实渲染器 + 材质导出 |
| 足底接触面精度 | 简化后可能失真 | 不简化关键 link（B5） |

---

## E. 明确**不**受限的部分

- link / joint / DOF 数量（22/21 只是测试样本）
- 机器人尺寸、质量量级
- link 与 joint 命名（根节点名除外，见 A1）
- 关节顺序、左右镜像命名约定
- 关节限位数值、effort/velocity/damping/friction（全部来自配置）
- 网格文件数量上限（只受内存限制）

---

## F. 如果你的机器人是……

| 形态 | 能否直接用 | 需要先做 |
|---|---|---|
| 人形/双足，全转动关节，开链 | ✅ 可以 | 无 |
| 四足（闭链腿、四连杆） | ⚠️ 部分 | A4（结构性）+ 可能需要 B3 |
| 6/7 轴工业臂 | ⚠️ 部分 | A1 + A3 + 可能的 B1 |
| SCARA / Delta | ❌ 不行 | A4（结构性） |
| 移动底盘 + 机械臂 | ⚠️ 部分 | A6（floating base）+ A2 |
| 带升降/丝杠的机器人 | ⚠️ 部分 | A2 |
| 带平行夹爪/耦合手指 | ⚠️ 部分 | B3 |
| 非 SolidWorks 源（Fusion/Onshape/Creo） | ❌ 不行 | C1 + C2 |

---

## G. 建议的改造顺序（投入产出比）

1. **A1 + A2 + A3 + A6 + B4**（半天）：覆盖“工业臂 + 四足 + 移动底盘”三类最常见的失败点。
2. **C2 + C3**（1 天）：解除 CAD 来源绑定，让同一套流程能吃别家导出。
3. **B2 + B3 + B5**（1 天）：独立碰撞体、mimic、简化白名单，进入“能用于真实训练”的级别。
4. **A4**（不建议塞进本 skill）：闭链机构请直接走 MJCF 路线。
