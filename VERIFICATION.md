# 交付自检结果 / Verification of this delivery

日期：2026-12-02 · 版本 1.0.0 · 自检脚本 `verify/verify_install.ps1`

## 1. 自检结果

```
=== 1. skills present ===          [ OK ] urdf-repair, urdf-repair-zh
=== 2. frontmatter ===             [ OK ] name/description 均合法
=== 3. script parity ===           [ OK ] 两个 skill 各 11 个脚本，逐字节相同
=== 4. config validity ===         [ OK ] 两份 config.example.json（各 21 关节）
=== 5. python packages ===         [ OK ] numpy / PIL / fast_simplification / mujoco
=== 6. node + chrome ===           [ OK ] node v24.21.0, Chrome 已安装
=== 7. SolidWorks interop ===      [ OK ] SolidWorks.Interop.sldworks.dll 存在
=== 8. SHA256 manifest ===         [ -- ] verify/sha256.txt（49 个文件）
RESULT: PASS
```

复现方式：

```powershell
$env:DSH_PYTHON = "<python>"
$env:DSH_NODE   = "<node>"
powershell -File verify\verify_install.ps1
```

## 2. 脚本清单（两 skill 各 11 个，逐字节一致）

| 脚本 | 行数级别 | 作用 |
|---|---|---|
| `inspect_meshes.py` | ~90 | STL 明文/密文/过密判定 |
| `probe_solidworks.ps1` | ~90 | 组件清单 + 坐标系变换 |
| `make_groups.py` | ~90 | CSV → link 分组 + 漏件分类 |
| `extract_cad.ps1` | ~260 | 质量属性 + 明文 STL（镜像绕向修正） |
| `build_urdf.py` | ~330 | 机身系重建、关节表、补件、简化、打包 |
| `validate_urdf.py` | ~250 | 结构/惯量/网格/运动学 + 渲染 |
| `validate_mujoco.py` | ~130 | 引擎双载入校验 |
| `render_web.js` | ~80 | headless Chrome 渲染 |
| `check_web_viewer.js` | ~90 | 第三方查看器拖拽验证 |
| `report.py` | ~150 | 数据驱动报告 |
| `cdp.js` | ~120 | CDP 驱动（无第三方依赖） |

## 3. 端到端实测（Roborigo v2，用 skill 脚本重跑）

| 步骤 | 结果 |
|---|---|
| `inspect_meshes.py` | 22/22 判为密文（熵 7.33–8.00，4096 对齐，`84+50n` 0/22 通过） |
| `probe_solidworks.ps1` | 105 组件 / 23 坐标系 |
| `make_groups.py` | 86 个引用全部命中；5 个未使用件被分类（3 REAL PART + 2 旧前臂） |
| `extract_cad.ps1` | 22 link + 3 补件，`FAILURES: 0` |
| `build_urdf.py` | 22 link / 21 joint / 9.21851 kg / 1,501,490 面 / 75.1 MB |
| `validate_urdf.py` | PASS |
| `validate_mujoco.py` | 交付 22 body、浮动根 23 body；质量误差 0；惯量相对误差 1.9e-15；质量矩阵最小特征值 6.84e-05 |
| `render_web.js` | 4 张渲染，0 错误 |
| `check_web_viewer.js` | robotsfan 加载 23 个文件成功 |
| `report.py` | `REPORT.md` 生成 |

数值与手工交付包 `Roborigo_URDF_v2_fixed` 完全一致（9.21851 kg），说明流程可复现。

## 4. 与仓库内副本的一致性

`skills/urdf-repair` 与 `$HOME\.dsh\skills\urdf-repair` 内容相同（本套件即安装源）；
`skills/urdf-repair-zh` 同理。`verify/sha256.txt` 是本仓库全部文件的哈希清单，
用于确认交付后未被改动：

```powershell
# 校验
Get-Content verify\sha256.txt | ForEach-Object {
    $h, $f = $_ -split '  ', 2
    $now = (Get-FileHash -LiteralPath (Join-Path . $f) -Algorithm SHA256).Hash
    if ($now -ne $h) { "CHANGED: $f" }
}
```

## 5. 未覆盖的验证（如实说明）

- 机械行程、电机正方向：来自配置/继承，未在本结构实测。
- 站立与接触稳定性：只做了 250 步被动仿真（无地面）。
- 自碰撞/穿透：未扫描。
- 视觉质量：点云渲染目检，未检查法线/材质/纹理。
- 多机器人泛化：仅在 22 link 人形上端到端验证；四足/工业臂/移动底盘需按 `LIMITATIONS.md` 改造。
