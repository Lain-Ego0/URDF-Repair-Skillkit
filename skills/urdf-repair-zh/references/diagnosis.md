# 故障对照表：先测量，再修复

每一行给出“观察到的现象 → 根因 → 该做的测量”。

## 1. “查看器里什么都没有” / 模型一直不出现

| 现象 | 根因 | 测量方法 |
|---|---|---|
| 每个 `meshes/*.STL` 都以 `%TSD-Header-###%` 开头，熵 > 7.3 bit/byte，体积是 4096 整数倍，`长度 ≠ 84 + 50n` | 文档透明加密：只有 CAD 进程能解密，其它进程读到的都是密文 | `scripts/inspect_meshes.py`；再拿同机上一个能正常显示的包对比（它的 STL 头是可读文本且严格满足 `84+50n`） |
| `.urdf/.csv/launch` 是明文，而 `.STL/.SLDPRT/.SLDASM/.STEP` 不是 | 加密策略按扩展名生效 | 同上 |
| 路径写成 `package://<包名>/meshes/...`，机器人名带点 | 网页查看器无法解析包路径 | grep URDF |
| 网格没问题但模型仍不显示 | 缺 `<visual>`、网格缩放为 0、或三角面总量超出查看器内存 | 查文件大小与面数 |

不要尝试解密。回到 CAD 重新细分（skill 第 4 步）。

## 2. “模型躺倒 / 转了个角度 / 关节看起来装反了”

| 现象 | 根因 | 测量方法 |
|---|---|---|
| 根坐标系是 `Origin_global`，子关节 `rpy` 里带 90° | `Origin_global` 是建模基准，不是机身基准 | 比较每个 link 坐标系相对装配坐标轴的旋转：机身系是 0°，`Origin_global` 通常绕 X 转 90° |
| 髋“pitch”轴指向世界 Z | 上一条的后果 | 零位正向运动学：pitch 应为左右向（Y），roll 为前后向（X），yaw 为竖直（Z） |
| 模型上下颠倒 | 机身系的 Y 朝下 | 脚部 link 在“上方向”坐标上必须最小 |

修法：改用 CAD 的机身坐标系（如 `base_`），用坐标系变换重算全部关节原点与 `rpy`，并把根 link 的
网格、质心、惯量转进该系。

## 3. “关节不动 / τ = 0 / ν = 0”

| 现象 | 根因 |
|---|---|
| 每个关节 `lower="0" upper="0" effort="0" velocity="0"` | 导出器从自己的 UI 取限位，而 UI 是空的 |
| 某关节 `type="fixed"`，而它的镜像关节是 `revolute` | 导出时漏勾了（镜像手臂上很常见） |
| DOF 数少于 CAD 关节数 | 同上 |

修法：在配置里写关节表（name/axis/lower/upper/effort/velocity/damping/friction），并断言
`lower < upper`、`effort > 0`、`velocity > 0`，最后数一遍 DOF。

## 4. “质量/动力学不对”

| 现象 | 根因 | 测量方法 |
|---|---|---|
| 每个 link 的 `mass == 网格体积 × 1000` | 导出器对所有零件都套用默认 1000 kg/m³ | 用导出质量与 `体积×1000` 对比；再读 CAD 质量属性：关节模组、电池带密度或质量覆盖 |
| 总质量与 CAD 差 20% 以上 | 同上 | CAD 逐 link 质量之和 vs URDF 质量之和 |
| 设计对称但左右质量不同 | CAD 材质异常（某个零件密度离谱），或某一侧漏件 | 逐零件审计：质量、体积、等效密度、材质名 |

必须在报告里给出差异表与原因，不能默默保留任一约定。

## 5. “MuJoCo 拒绝加载”

| 报错 | 根因 | 处理 |
|---|---|---|
| `number of faces should be between 1 and 200000` | CAD 细分过密 | 每件简化到 ≤120 000 面（先焊接顶点） |
| `Error opening file '../meshes/x.STL'` | 把 URDF 复制到别处后相对路径失效 | 保持包结构；临时变体文件写在 `urdf/` 目录内 |
| 导入后根 link 质量不见了 | MuJoCo 把 URDF 根焊到 world 并丢掉其惯量 | 用 floating 根副本（23 body）复核，并在文档里说明固定基座不计根质量 |
| `'MjData' object has no attribute 'qM'` | MuJoCo ≥ 4 的 API 变化 | 改用 `mj_fullM(model, data, dst)` |
| 惯量对比对不上 | `body_inertia` 降序，`eigvalsh` 升序 | 两边都排序 |

## 6. “渲染里缺零件”

导出器会丢弃导出时处于隐藏状态的组件。用 `make_groups.py` 把 CSV 组件清单与实时装配做 diff，
再逐个归类：零位校准件、标记板留在外面；真零件（电机固定盘、腰部板块、手球）补回对应 link，
并合并网格与惯量。
