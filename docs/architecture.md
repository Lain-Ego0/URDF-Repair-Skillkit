# 架构与数据流 / Architecture

## 1. 为什么是“配置驱动 + 一条链”

一次修复涉及 4 种数据源（SolidWorks COM、sw2urdf CSV、原始 URDF、网格文件）与 4 种消费者
（URDF 本身、MuJoCo、浏览器、报告）。如果每个脚本各自读环境，任何路径变化都会让整条链失效。
所以设计成：

- **一个配置**（`config.json`）描述所有路径、坐标系名、关节契约、补件映射；
- **一个中间层**（`work_dir`）保存 CAD 抽取结果，脚本之间只通过它交接；
- **一个出口**（`output_dir`）只由 `build_urdf.py` 写入，其它脚本只读或往 `evidence/` 加文件。

好处：任何一步都能单独重跑；换机器人只改配置；出问题能定位到“哪个 JSON 不对”。

## 2. 数据流

```
                       config.json
                            │
      ┌─────────────────────┼───────────────────────────┐
      ▼                     ▼                           ▼
 probe_solidworks.ps1   inspect_meshes.py          (人工判断)
      │ probe.json          │ mesh_inspect.json         │
      ▼                     │                           │
 make_groups.py ◄───────────┘                           │
      │ groups.json / extras.json  ────────────────────► config.extras
      ▼
 extract_cad.ps1  (SolidWorks COM, read-only)
      │ meshes/<link>.STL + evidence/extra_*.STL
      │ evidence/sw_extract.json   ← 质量/质心/惯量/坐标系/网格元数据
      ▼
 build_urdf.py  ◄── export_urdf (kinematic tree + joint names)
      │
      ├─ urdf/<robot>.urdf
      ├─ meshes/*.STL              (合并 extras + 简化)
      ├─ joint_mapping.csv         (CAD 轴向 vs 采用轴向)
      ├─ manifest.json             (SHA256 / 简化记录 / 补件)
      └─ evidence/{link_mass_properties,decimation}.json
             │
             ├─► validate_urdf.py   → evidence/validation_static.json, URDF_preview.png
             ├─► validate_mujoco.py → evidence/validation_mujoco.json
             ├─► render_web.js      → evidence/render_*.png
             ├─► check_web_viewer.js→ evidence/viewer_robotsfan.png|json
             └─► report.py          → REPORT.md
```

## 3. 各层职责与不变量

| 层 | 谁写 | 不变量 |
|---|---|---|
| 源 CAD | 人 | 只读；SHA256 记录进 manifest，用于证明没被改 |
| `probe.json` | probe | 组件清单是装配的完整镜像 |
| `groups.json` | make_groups | 每个组件最多属于一个 link |
| `sw_extract.json` | extract | 每 link 一组质量属性 + 一个网格；`Errors` 为空 |
| `urdf/` + `meshes/` | build | 树连通、限位单调、惯量正定、每件 ≤ max_faces |
| `evidence/` | validate/render | 只追加，不改交付文件 |
| `REPORT.md` | report | 每个数字都能在 evidence 里找到来源 |

## 4. 关键设计取舍

**为什么从 CAD 取网格，而不是解密导出文件？**
透明加密的密文没有可用的解密接口；CAD 进程本身能透明解密，通过 COM 在内存里拿到三角面是最短路径。
代价是必须有 SolidWorks 与装配文件。

**为什么在 link 坐标系里导出网格，而不是装配系？**
URDF 的 `visual/collision origin` 因此可以全部为 0，`<inertial origin>` 直接是质心——少一层变换，
MuJoCo/浏览器读到的就是 CAD 的姿态，出错面更小。

**为什么强制简化？**
MuJoCo 单网格 20 万面硬上限；而且百万级三角面的碰撞网格在物理引擎里不可用。简化前焊接顶点是因为
STL 每三角形独立顶点，直接做二次误差简化会退化成随机收缩。

**为什么用 CDP 的 `Input.dispatchDragEvent`？**
robotsfan 只接受受信任的拖拽事件；页面 JS 里 `dispatchEvent(new DragEvent(...))` 构造的合成事件
带 `isTrusted=false`，会被忽略（实测：模型不加载且无报错）。CDP 发的是浏览器级事件，带真实文件路径。

**为什么 MuJoCo 要加载两次？**
URDF 根节点会被焊到 world 并丢掉惯量，只有加一个 floating 关节让每个 link 都成为 body，
才能逐 link 比对惯量。这是参考包 `edu3_nqj07_corrected` 里“保留固定根节点的核验模式”的等价做法。

**为什么关节 rpy 断言为 0？**
人形机器人的 link 坐标系通常与机身系同向；如果不同向，说明要么选错坐标系，要么这是一台
任意轴线的机构（工业臂）——后者需要放开该断言并写真实 rpy，见 `LIMITATIONS.md` A3。

## 5. 扩展点

| 想支持 | 只改哪里 |
|---|---|
| 新的 CAD 来源 | 换 `probe_solidworks.ps1` + `extract_cad.ps1`（其余脚本只看 `sw_extract.json` 契约） |
| 新的导出器 CSV 格式 | 只改 `make_groups.py`（唯一解析 CSV 的地方） |
| 新关节类型 / mimic / 根节点名 | `build_urdf.py` + 配置字段 + `validate_urdf.py` 断言 |
| 新网格格式 | `build_urdf.py` 的写网格部分 + `assets/preview.html` 的 loader |
| 新验证手段（Isaac/Webots） | 新增脚本，读同一份交付包，写 `evidence/` |
