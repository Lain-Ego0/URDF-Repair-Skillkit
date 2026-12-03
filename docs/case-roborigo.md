# 实战案例：Roborigo v1 / v2

这台机器人是本套件的来源。两个版本各修一次，第二次完全用 skill 脚本复现。

## 1. 对象

| 项 | v1 | v2 |
|---|---|---|
| 源装配 | `Roborigo\Roborigo.SLDASM`（旧，67 组件）→ 实际用 `Roborigo_V0.1\Roborigo.SLDASM` | 同路径，用户改了前臂几何（105 组件） |
| 导出 | `Roborigo.SLDASM\urdf\Roborigo.SLDASM.urdf` | `Roborigo_URDF_v2\urdf\Roborigo_URDF_v2.urdf` |
| 结构 | 22 link / 21 joint（其中 1 个被导成 fixed） | 同上 |
| 交付 | `Roborigo_URDF_v1` | `Roborigo_URDF_v2_fixed` |

## 2. 第一步就发现问题：网格是密文

`inspect_meshes.py` 对 v1/v2 的判定完全一致：

```
22 files, 0 usable, 22 unusable
All meshes unreadable: re-tessellate from CAD (skill step 4).
```

| 指标 | 导出器产物 | 参照包（同机、能正常显示） |
|---|---|---|
| 头部 16 字节 | `%TSD-Header-###%` | `CAD tessellation in ...` |
| 字节熵 | 7.33 – 8.00 bit/byte | ≤ 6.88 |
| 长度 = 84+50n | 0 / 22 | 100% |
| 4096 对齐 | 22 / 22 | 否 |

结论：文档加密客户端按扩展名加密（`.STL/.SLDPRT/.SLDASM/.STEP` 加密，`.urdf/.csv` 明文），
只有 SolidWorks 进程能透明解密。这解释了“URDF 能解析但查看器空白”。

## 3. 其余六个缺陷

| 缺陷 | 实测 |
|---|---|
| 21 个关节 `lower=upper=0 effort=0 velocity=0` | 全部为 0，模型不可动 |
| `right_arm_yaw_joint` 为 `fixed` | 只有 20 DOF；左侧同位置是 `revolute` |
| 根坐标系 `Origin_global` | 相对机身绕 X 转 90°：髋 pitch 轴落在世界 Z 轴上 |
| 漏件 | v1：4 个（髋电机固定盘 ×2、腰部板块、右手球）；v2：3 个（右手球已被用户补上） |
| 质量 | 每个 link 都等于 `网格体积×1000`，总质量 5.61 kg |
| 材质/路径 | 材质名为空、部分 link `alpha=0.25`、`package://Roborigo.SLDASM/...` |

## 4. 修复动作与数字

### 4.1 网格
CAD 原始 4,712,192 三角面；焊接顶点后简化到每件 ≤120 000 面 → 1,501,490 面 / 75.1 MB；
简化有向体积误差 ≤ 2.9%（最大出现在 torso）。

### 4.2 质量（v2）

| link | 原导出 | 本版 | 变化 |
|---|---|---|---|
| base_link | 0.5080 | 1.1364 | +628.4 g |
| left/right_thigh_pitch_Link | 0.1659 | 0.4112 | +245.3 g |
| left/right_knee_Link | 0.4231 / 0.5474 | 0.8926 / 1.0170 | +469.6 g |
| torso_Link | 1.8740 | 2.5291 | +655.1 g |
| left/right_arm_yaw_Link | 0.1810 | 0.4053 / 0.4081 | +224.3 / +227.1 g |
| left/right_elbow_pitch_Link | 0.1579 | 0.1551 | −2.9 g |
| **总计** | **5.6073** | **9.2185** | **+64.4%** |

原因（逐件核对 `evidence/mass_overrides.json`）：

| 零件 | 质量 | 体积 | 等效密度 |
|---|---|---|---|
| 25 Nm 关节模组（每件） | 350 g | 104.7 cm³ | 3342 kg/m³ |
| 10 Nm 关节模组（每件） | 170 g | 57.9 cm³ | 2939 kg/m³ |
| 电池 | 1000 g | 588.5 cm³ | 1699 kg/m³ |

导出器一律按 1000 kg/m³，把 350 g 的模组算成 104.7 g。这不是“模型变重”，是原导出漏掉了真实密度。

### 4.3 自由度与参数

21 个关节全部 `revolute`；限位与电机参数按 25 Nm / 10 Nm 模组赋值：
25 Nm（髋 pitch/roll、膝）effort 25、velocity 24、damping 0.0432、friction 0.51；
10 Nm（髋 yaw、腰、臂）10/24/0.0306/0.146；踝（双电机差分）10/12。

肘关节按用户要求改为 **140° 行程（+Z 上 50°、−Z 下 90°）**，并用数值验证符号：

```
left_elbow_pitch_joint   q=+0.15  dTIP_z=+0.0294   → +q 向上
right_elbow_pitch_joint  q=+0.15  dTIP_z=-0.0295   → +q 向下
```

于是左 `[-90°, +50°]`、右 `[-50°, +90°]`，两侧物理行程一致。

## 5. 验证结果（v2，skill 脚本重跑）

| 检查 | 结果 |
|---|---|
| `validate_urdf.py` | PASS：22 link / 21 joint、惯量全部正定 + 三角不等式、网格合法 |
| `validate_mujoco.py` | 交付 22 body / 21 joint / 22 mesh；浮动根 23 body；总质量 9.21851 kg；质量误差 0；惯量相对误差 **1.9e-15**；11 组姿态质量矩阵正定（最小特征值 6.8e-05）；250 步被动仿真有限 |
| `render_web.js` | 4 张渲染 0 错误 |
| `check_web_viewer.js` | robotsfan 加载 23 个文件成功，关节面板显示 25/24、10/24、10/12 |

## 6. 这次踩到、已经写进 skill 的坑

1. 先用**旧装配**（67 组件）跑提取 → 33 个组件名对不上；正确源是 22:33 保存的 `Roborigo_V0.1`。
   教训：`probe` 先比对组件数量与名称，再动手。
2. `GetComponents(true)` 只给顶层 → 必须 `false` 才能拿到嵌套组件。
3. `sw.Visible=false` 时 `GetCoordinateSystemTransformByName` 全部返回 null。
4. `IMassProperty2.SelectedItems` 抛 `RPC_E_SERVERFAULT` → 改用 `Select4` + 当前选择。
5. PowerShell 5.1 里 `@(Get-Content -Raw | ConvertFrom-Json)` 会把 JSON 数组**再套一层**，
   导致 `extras` 过滤恒为空；必须 `foreach` 展平。
6. STL 每三角形独立顶点 → 不焊接直接简化，体积误差 22%–96%；焊接后 ≤2.9%。
7. MuJoCo 4.x：`data.M` 是稀疏打包一维数组（`mj_fullM(model, data, dst)`）；
   `body_inertia` 降序 vs `eigvalsh` 升序，比较前都要排序。
8. MuJoCo 会把 URDF 根焊到 world 并丢掉其惯量 → 必须用浮动根副本才能验证 22 个惯量。
9. robotsfan 忽略页面里合成的 `DragEvent` → 必须用 CDP `Input.dispatchDragEvent`。
10. 拖拽上传无法保留目录结构 → 先把包拍平（`../meshes/` → 裸文件名）再上传。

## 7. CAD 数据本身的两个异常（保留原样，只在报告里提示）

| 异常 | 影响 |
|---|---|
| 右侧 `edu_长连杆A` / `edu_短连杆B` 材质密度 11899 / 14475 kg/m³，镜像件是默认 1000 | 右膝比左膝重 124 g；若确认为铝件（2700），右膝应减约 110 g |
| CAD 里左右手臂零位姿态不对称 | q=0 复现的是 CAD 姿态，不是“双臂自然下垂”的对称零位 |
