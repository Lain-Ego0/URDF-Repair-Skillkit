# 安装与部署 / Install

## 1. 安装位置（skill 发现顺序）

| 优先级 | 来源 | 路径 |
|---|---|---|
| 100 | project-dsh | `<项目根>/.dsh/skills`（项目根 = 最近含 `.git` 的祖先，否则当前目录） |
| 200 | project-agents | `<项目根>/.agents/skills` |
| 300 | custom | DSH 配置 `customSkillDirs` |
| 400 | user-dsh | `$HOME/.dsh/skills` |

推荐装到 **用户级**（`$HOME\.dsh\skills`），任何工作区都能用；某个项目要固定版本时装到项目级。

```powershell
# 用户级
Copy-Item .\skills\urdf-repair, .\skills\urdf-repair-zh -Destination $HOME\.dsh\skills -Recurse

# 项目级
Copy-Item .\skills\urdf-repair, .\skills\urdf-repair-zh -Destination <项目根>\.dsh\skills -Recurse
```

装好后新开会话（或重载 skill 目录）即可在 skill 列表看到 `urdf-repair` / `urdf-repair-zh`。

## 2. 依赖安装

### Python
```powershell
<python> -m pip install numpy Pillow fast_simplification mujoco
```
`numpy` / `Pillow` 通常已随运行环境提供；`fast_simplification` 用于网格简化（缺失时 `build_urdf.py` 会在
需要简化时报错）；`mujoco` 仅 `validate_mujoco.py` 需要。

### SolidWorks
- 2021 或 2025 均可，ProgID 分别是 `SldWorks.Application.29` / `.33`。
- interop DLL 路径示例：
  `D:\SW2025\SolidWorks2025\SOLIDWORKS\api\redist\SolidWorks.Interop.sldworks.dll`
- 写进配置 `solidworks.progid` 与 `solidworks.interop`。
- 脚本以 `ReadOnly=true, Silent=true, LightWeight=false` 打开装配，不会修改源文件。

### Node.js + Chrome
- Node 22+（需要全局 `WebSocket`，Node 21 起自带）。
- Chrome 路径在 `scripts/cdp.js` 的 `CHROME` 常量里，按机器改。
- headless WebGL 依赖 `--enable-unsafe-swiftshader --use-gl=angle --use-angle=swiftshader`（脚本已带）。

## 3. 离线环境

只有两步需要网络：

1. `render_web.js`：`assets/preview.html` 从 CDN 取 three.js。离线时把 three.js 的
   `build/three.module.js` 与 `examples/jsm/` 下到本地，改 `importmap` 指向本地路径即可。
2. `check_web_viewer.js`：robotsfan 是公网服务。离线时改用自建的 three.js 页面做第三方验证
   （`render_web.js` 已自带静态服务器，可直接复用）。

其余脚本（诊断、提取、构建、静态校验、MuJoCo）全部离线可跑。

## 4. 自检

```powershell
powershell -File .\verify\verify_install.ps1                 # 默认检查 $HOME\.dsh\skills
powershell -File .\verify\verify_install.ps1 -SkillsDir <目录> # 指定别处
```

检查项：两份 skill 的 `SKILL.md` frontmatter 与 `name` 是否匹配、脚本数量与 SHA256 是否一致、
`config.example.json` 是否合法 JSON、python 包是否可导入、node/chrome/interop DLL 是否存在。

## 5. 升级与卸载

```powershell
# 升级：覆盖即可（脚本与文档都在 skill 目录内，无外部状态）
Copy-Item .\skills\urdf-repair, .\skills\urdf-repair-zh -Destination $HOME\.dsh\skills -Recurse -Force

# 卸载
Remove-Item -Recurse -Force $HOME\.dsh\skills\urdf-repair, $HOME\.dsh\skills\urdf-repair-zh
```

本套件不写注册表、不装服务、不改环境变量；`work_dir` / `output_dir` 由配置决定，删掉即可。

## 6. 许可

内部使用。代码可自由修改再分发；`references/conventions.md` 里的限位与电机参数表来自某个已验证的
机器人契约，用于其它产品前请自行核实。
