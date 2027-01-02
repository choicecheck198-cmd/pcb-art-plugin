# PCB 图像工坊

#嘉立创EDA AI生态热身赛

导入图片后自动生成颜色与明度分区图、色卡匹配图和 EDA 图层数据。每次转换只使用一张阻焊色卡，默认选紫色。界面由本机 Python 服务提供，图片在内存中处理。

## 运行

首次配置可把 [AI 安装与复现提示词](docs/ai-setup-prompt.md) 发给能操作 Windows 终端的 AI，让它检查环境、安装所需工具并验证样例。

在本工程目录打开 PowerShell 7。当前工作区可直接运行下方的启动脚本。拷贝到另一台机器时，先安装 Python 3.11 或更新版本，再建立项目环境。

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r requirements.txt
& ./.venv/Scripts/python.exe -m pcb_art.anime
./start.ps1
```

**默认手动启动。** 在工程目录运行 `./start.ps1`，脚本会在后台启动 Python 服务，确认首页可访问后退出。打开或登录嘉立创 EDA 与启动本机工作台是独立操作。

**按需启用自动启动。** 在工程目录运行一次 `./start.ps1 -KeepAlive`。它会为当前 Windows 用户注册任务 `PCB Art Workshop - EasyEDA`，每分钟通过已安装的嘉立创 EDA CLI 检查桌面会话。只有检测到 EDA 账号已登录，任务才会启动或恢复 Python 服务。

**恢复手动启动。**

1. 如果启用过自动启动，在 Windows「任务计划程序 → 任务计划程序库」中找到 `PCB Art Workshop - EasyEDA`，右键选择「禁用」，即可停止后续检查。
2. 如果工作台仍在运行，等写板和保存操作完成后，打开「任务管理器 → 详细信息」。右键单击表头，选择「选择列」，勾选「命令行」。找到命令行中含本工程路径和 `-m pcb_art.server` 的 Python 进程，结束该进程。
3. 下次使用工作台时，在工程目录手动运行 `./start.ps1`。这些操作仅涉及本机定时任务和工作台进程。

请求记录和错误见 `runs/server.err.log`，上次启动的记录见 `runs/server.previous.log`，进程启动和退出记录见 `runs/server.lifecycle.log`。

1. 启动嘉立创 EDA 专业版桌面端的半离线模式，确认 PowerShell 7 的 `pwsh` 和 `lceda-pro` 在 PATH 中。打开 [本地工作台](http://127.0.0.1:8765/)，先选一张阻焊色卡再导入图片。
   上传图片或切换色卡只更新预览。打开目标 PCB 编辑页，核对网页中显示的工程和板名。多个窗口同时打开时，请在下拉框中选择目标。切换 PCB 后点击「刷新目标」。
2. 确认效果后点击「一键导入当前 PCB」。每份预览可写入一次，直接追加图案并保存当前 PCB。空板自动加 100 mm × 100 mm 板框。已有单个矩形板框时，图案居中，要求宽高均至少 100 mm。导入前请确认图案区有足够空间，已有图元会保留。
   导入失败时，按钮下方会显示原因和修正步骤。按提示处理后点击「刷新目标」即可重试。写入成功后同一预览锁定。网页刷新会恢复当前服务中缓存的预览和写入状态，服务重启后需要重新选图。
   写板记录位于 `runs/<任务编号>/`。CLI 使用短脚本读取本地 `geometry.json`，避免大图超过单次代码长度限制。可下载匹配图、匹配记录或 EDA 图层数据。更新代码后请重启 Python 服务并刷新网页。
3. 安装菜单入口时，在嘉立创 EDA 专业版的 **高级 → 扩展管理器 → 导入** 中导入 [扩展包](dist/pcb-art-workshop_v0.1.0.eext)。打开 PCB 图页后，从 **PCB 图像工坊 → 打开图像分区与色卡匹配** 进入本地工作台。菜单与浏览器直接访问共用同一个 Python 服务。[嘉立创扩展安装说明](https://prodocs.easyeda.com/cn/api/guide/how-to-install.html)

## StyleAnime 面部部件分割

从 [StyleAnime 作者的解析权重](https://drive.google.com/file/d/1NhvfYmr9grvHw5lFCfNukurB-Sft-Jvo/view?usp=share_link) 下载 `pretrained_anime_parsing.pth`，放在工程的 `models/` 目录。工作台每次分析时自动检查该文件，放入后重新选择图片即可。

所有图片都经过 `pcb_art/styleanime.py` 的部件解析入口。使用作者的 BiSeNet 权重时，眼睛、眉毛、嘴唇等不同部件的边界会限制 SLIC 分区和 Lab 合并。匹配记录中的 `face_parsing` 字段记录模型状态，各区域的 `part` 字段记录部件类别。若权重缺失，页面会提示并沿用普通分区，以便继续使用已有功能。[StyleAnime 分类表](https://github.com/zsl2018/StyleAnime#danbooru-parsing-dataset) · [BiSeNet 网络](https://github.com/zllrunning/face-parsing.PyTorch)

## 去背景与人物外形

打开「去背景」后，IS-Net 在本机识别人物，OpenCV 提取最大外轮廓并简化。背景不参与颜色匹配，下载的匹配图保留透明通道。网页右图叠加板框线，图层文件的 `outlineMm` 保存以毫米为单位的闭合坐标。人物贴图边缘时沿画面边界闭合。点阵距轮廓内缩约 0.2 mm。

空白 PCB 直接生成外形。已有单个矩形板框时，需勾选「替换现有矩形板框」再导入，原有图元会保留。关闭开关恢复普通矩形板流程。命令行可用 `--remove-background`。模型下载后缓存在 `models/`，原始图片仅在本机处理。[IS-Net 动漫权重与预处理](https://github.com/danielgatis/rembg/blob/main/rembg/sessions/dis_anime.py)

## 示例与复现

[功能验证说明](docs/acceptance.md) · [实测数据](docs/acceptance-results.json)

三个案例使用仓库根目录的同一张动漫人物图，分别验证矩形 PCB、人物外形和面部细节。克隆仓库后可直接使用下方命令。 [查看样例 catten.jpg](catten.jpg)

先按上面的步骤安装依赖、准备 IS-Net 和 StyleAnime 权重，再启动工作台。以下 PowerShell 命令从本机工作台生成并保存匹配图、匹配记录和图层数据。

```powershell
$image = (Resolve-Path -LiteralPath './catten.jpg').Path
$endpoint = 'http://127.0.0.1:8765/analyze'

function Invoke-Example {
    param([string]$Name, [int]$Background, [int]$StyleAnime)

    $uri = "${endpoint}?mask=purple&background=$Background&styleanime=$StyleAnime"
    $result = Invoke-RestMethod -Uri $uri -Method Post -InFile $image -ContentType 'application/octet-stream'
    $output = Join-Path 'runs' $Name
    New-Item -ItemType Directory -Path $output -Force | Out-Null
    $result.report | ConvertTo-Json -Depth 20 | Set-Content "$output/results.json" -Encoding utf8
    $result.geometry | ConvertTo-Json -Depth 20 -Compress | Set-Content "$output/geometry.json" -Encoding utf8
    $png = [Convert]::FromBase64String(($result.matched -split ',', 2)[1])
    [IO.File]::WriteAllBytes((Join-Path (Resolve-Path $output) 'matched.png'), $png)
}

Invoke-Example -Name 'rectangular' -Background 0 -StyleAnime 0
Invoke-Example -Name 'silhouette'  -Background 1 -StyleAnime 0
Invoke-Example -Name 'face'        -Background 0 -StyleAnime 1
```

| 案例 | 预期结果和核对方式 |
|---|---|
| 矩形 PCB | `runs/rectangular/` 生成紫色 V6 匹配图和点阵图层。在网页关闭「去背景」后运行同一输入，导入空白 PCB，确认新增 100 mm × 100 mm 矩形板框并保存图案。 |
| 人物外形 | `runs/silhouette/matched.png` 保留透明背景，图层数据的 `outlineMm` 首尾相同。在网页开启「去背景」后运行同一输入，导入另一张空白 PCB 并核对闭合人物外轮廓。 |
| 面部细节 | `runs/face/results.json` 的 `face_parsing.status` 为 `active`。将匹配图与矩形案例放在同一倍率下对比，检查鼻尖、嘴线和护目镜边缘。 |

EDA 写板使用桌面端半离线模式。查看 3D 预览时，把右侧「板子颜色」切换为紫色。使用当前 PCB 的矩形和人物外形案例时，分别选择空白目标页。

## 代码地图

| 文件 | 功能 |
|---|---|
| [pipeline.py](pcb_art/pipeline.py) | `analyze()` 处理导入图片、读取 EXIF 方向、转换 Lab、调用 SLIC，再编排分区合并和匹配。透明区域以白色作为输入背景。 |
| [segmentation.py](pcb_art/segmentation.py) | `merge_regions()` 从上下左右接触的超像素构建邻接关系，按 CIEDE2000 色差从小到大合并，并在每次合并后更新区域 Lab 均值。 |
| [palette.py](pcb_art/palette.py) | `match_palette()` 计算每个区域的 Lab 均值与所选色卡所有样块的 ΔE₀₀，取色差最小的样块编号。输出匹配色、样块编号和逐像素 ΔE₀₀ 汇总。 |
| [palettes/](palettes/) | 七份独立渲染色卡。紫色采用 V6，其余六种采用 V2。记录样块编号、原始渲染 RGB / Lab / HEX、对应图层配方及源渲染 SHA-256。 |
| [geometry.py](pcb_art/geometry.py) | `build_geometry()` 将匹配编号转换成铜、阻焊开窗与单色丝印位图，再归并成 EDA 矢量矩形。紫色 V6 使用 0.32 mm 点阵，DE 内部的露铜与丝印共边。工厂 CAM 可能裁切共边处的丝印。V2 色卡使用 0.48 mm 点阵，DE 为 1.8 mm，并保留丝印避让。 |
| [server.py](pcb_art/server.py)、[web/app.js](web/app.js) | 本机图片导入、三图预览和 JSON 下载。导入时自动完成当前色卡的处理。 |
| [eda.py](pcb_art/eda.py)、[current.js](eda/current.js)、[draw.js](eda/draw.js) | 网页导入时通过 CLI 读取当前 PCB，核对目标后写入图元并保存。独立命令行示例使用 [new-board.ps1](eda/new-board.ps1) 创建新工程。 |
| [capture.js](eda/capture.js) | EDA 3D 画布导出脚本模板。CLI 注入 `identity`、`outputPath` 后执行，采集前在预览右侧设置板色。 |
| [extension/index.js](extension/index.js) | EDA 的 PCB 菜单入口。菜单打开工作台，算法由 Python 服务执行。 |

示例使用紫色 V6 色卡。分区图用区域 Lab 均值填色，匹配图用色卡里的实际渲染 RGB 填色。通过样块编号生成的点阵仍会在 EDA 3D 中清晰可见。结构验证覆盖图层与 3D 预览，生产尺寸与间距仍需按制造要求验证。

## 路线图

后续计划接入大语言模型或 AI Agent，用自然语言选择阻焊色卡、设置图像处理选项和定位目标 PCB，并在用户确认后调用现有的图层生成与导入流程。目前的图像处理使用本地 IS-Net 前景模型、StyleAnime 面部分割模型和传统图像处理算法。

## 扩展位置

分区策略可在 `pipeline.analyze()` 中替换，合并策略在 `segmentation.merge_regions()` 中迭代。实物测量完成后，用同一配方编号接入另一版色卡数据即可对比颜色。修改工艺点阵、有效画幅或层映射时，从 `geometry.build_geometry()` 入手；板尺寸约束同时由 `eda/new-board.ps1` 校验。

运行 `python extension/build.py` 可重新打包菜单入口。工程采用官方 SDK 使用的扩展清单、入口全局对象和 ZIP 容器结构。[嘉立创扩展配置文档](https://prodocs.easyeda.com/cn/api/guide/extension-json.html)
