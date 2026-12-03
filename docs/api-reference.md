# 脚本参数手册 / API reference

所有脚本都在 `skills/urdf-repair/scripts/`（`urdf-repair-zh/scripts/` 是逐字节相同的副本）。
除 `inspect_meshes.py` 外，全部只接受一个参数：`-c` / `--config <config.json>`（`probe`/`extract` 用 `-Config`）。

---

## inspect_meshes.py

```
python inspect_meshes.py <meshes-dir> [--max-faces 200000] [--json out.json]
```

| 项 | 说明 |
|---|---|
| 输入 | 一个装满 `*.STL` 的目录 |
| 输出 | 屏幕表格（文件、大小、熵、`84+50n`、4KiB 对齐、判定）；`--json` 时写 JSON |
| 判定值 | `ok` / `too_dense` / `unreadable_ciphertext_or_not_binary_stl` |
| 退出码 | 0 = 全部可用；1 = 存在不可用文件 |

---

## probe_solidworks.ps1

```
powershell -File probe_solidworks.ps1 -Config config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `assembly`、`solidworks.progid`、`solidworks.interop`、`work_dir` |
| 输出 | `<work_dir>/probe.json`：`{Revision, Path, Configuration, Components[], Frames[]}` |
| 副作用 | 只读打开装配；结束时 `CloseDoc` + `ExitApp` |
| 退出码 | 0 成功；异常时非 0（PowerShell 抛错） |
| 注意 | 必须 `sw.Visible = true`，否则坐标系查询返回 null |

---

## make_groups.py

```
python make_groups.py -c config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `export_dir`、`export_csv`、`work_dir` |
| 读文件 | `<work>/probe.json`、导出器 CSV（列：`Link Name`、`Coordinate System`、`SW Components`、`Mass`） |
| 输出 | `<work>/groups.json`（`[{link, cs, names, mass_exported}]`）、`<work>/extras.json`（未被使用的、非夹具零件名） |
| 屏幕 | 覆盖统计、MISSING 组件、未使用组件分类（`REAL PART` / `skip`） |
| 退出码 | 0 正常；1 存在导出引用了但装配里没有的组件 |

---

## extract_cad.ps1

```
powershell -File extract_cad.ps1 -Config config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `assembly`、`work_dir`、`extras`、`solidworks.*` |
| 读文件 | `<work>/groups.json`、`<work>/extras.json`（只取 `config.extras` 里出现过的） |
| 输出 | `<work>/meshes/<link>.STL`、`<work>/evidence/extra_<part>.STL`、`<work>/evidence/sw_extract.json` |
| `sw_extract.json` | `{Open, AllNames, Links[{Link,CoordinateSystem,MassKg,VolumeM3,COM,Inertia,Components[]}], Meshes[...], Extras[...], ExtraMeshes[...], Frames[{Name,Array}], Errors[]}` |
| 退出码 | 0 全部成功；1 有任一 link/extra 失败（失败项在 `Errors`） |
| 性能 | 22 link / 470 万三角面约 3–5 分钟（含 SolidWorks 启动与装配打开） |

---

## build_urdf.py

```
python build_urdf.py -c config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `robot`、`output_dir`、`export_dir`、`export_urdf`、`work_dir`、`frames`、`max_faces`、`extras`、`joints[]` |
| 读文件 | `<work>/evidence/sw_extract.json`、`<work>/meshes/*.STL`、原始导出 URDF |
| 输出 | `<output>/urdf/<robot>.urdf`、`<output>/meshes/*.STL`、`joint_mapping.csv`、`manifest.json`、`evidence/{link_mass_properties,decimation}.json` |
| 断言 | 每个关节在 `config.joints` 里都有条目；关节相对旋转 ≈ 0；简化体积误差 ≤ 3% 且符号不变 |
| 退出码 | 0 成功；`SystemExit` 带原因（缺配置项、缺坐标系、帧旋转异常、壳体被破坏） |
| 依赖 | `fast_simplification`（仅在需要简化时） |

---

## validate_urdf.py

```
python validate_urdf.py -c config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `robot`、`output_dir`、`max_faces`、`kinematics_checks` |
| 断言 | 单根 `base_link`、`links == joints+1`、全 `revolute`、`lower<upper`、`effort>0`、`velocity>0`、轴向单位化、关节 `rpy`≈0、惯量正定 + 三角不等式、网格有限且 ≤ `max_faces`、脚最低/头最高 |
| 输出 | `<output>/URDF_preview.png`、`<output>/evidence/render_flex.png`、`evidence/validation_static.json` |
| 退出码 | 0 PASS；断言失败非 0（消息指名 link/joint） |

---

## validate_mujoco.py

```
python validate_mujoco.py -c config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `robot`、`output_dir` |
| 动作 | 加载交付 URDF；再生成一个临时浮动根副本（写到 `urdf/_floating_check.urdf`，用完删除）加载一次 |
| 断言 | `delivered.nbody == links`、`floating.nbody == links+1`、`nmesh == links`、逐 body 质量误差 < 1e-6、主惯量相对误差 < 1e-3、11 组姿态质量矩阵正定、250 步被动仿真有限 |
| 输出 | `evidence/validation_mujoco.json` |
| 退出码 | 0 PASS；否则非 0 |
| 依赖 | `mujoco`（4.x；`mj_fullM(model, data, dst)` 签名） |

---

## render_web.js

```
node render_web.js -c config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `robot`、`output_dir` |
| 动作 | 在 `output_dir` 上起临时静态服务器（随机端口），用 headless Chrome 打开 `assets/preview.html` 的 4 个组合（`zero|flex` × `iso|front|side`），等 `window.__ready` 后截图 |
| 输出 | `evidence/render_<pose>_<view>.png`、`evidence/render_report.json` |
| 退出码 | 0 全部成功；1 有失败（错误写入 report） |
| 依赖 | Node 22+、Chrome、网络（three.js CDN） |

---

## check_web_viewer.js

```
node check_web_viewer.js -c config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `robot`、`output_dir` |
| 动作 | 把包拍平到临时目录（`../meshes/` → 裸文件名），用 CDP `Input.dispatchDragEvent` 把文件拖进 `viewer.robotsfan.com`，轮询页面文字判断是否加载 |
| 输出 | `evidence/viewer_robotsfan.png`、`evidence/viewer_robotsfan.json`（含 `ok`、`files`、页面文本、console） |
| 退出码 | 0 加载成功；1 未加载 |
| 依赖 | 网络；受信任拖拽事件（合成 DragEvent 会被忽略） |

---

## report.py

```
python report.py -c config.json
```

| 项 | 说明 |
|---|---|
| 读配置 | `robot`、`output_dir`、`export_dir`、`export_urdf` |
| 读文件 | `manifest.json`、`joint_mapping.csv`、`evidence/*.json`、原始导出 URDF（取质量做对照） |
| 输出 | `<output>/REPORT.md`：关节表、质量对照表、网格表、核验摘要、已知限制模板 |
| 退出码 | 0 |

---

## 公共约定

- **退出码**：0 = 成功/通过；非 0 = 失败。可以放心串进 `&&` 链或 CI。
- **编码**：所有文本输出 UTF-8（CSV 带 BOM，方便 Excel 直接打开中文）。
- **幂等**：`probe`/`groups`/`extract` 可重复跑（覆盖中间产物）；`build` 可重复跑（覆盖交付包）；
  `validate`/`render` 只往 `evidence/` 写文件。
- **不碰源文件**：装配只读打开；导出目录只读；唯一写入点是 `work_dir` 与 `output_dir`。
