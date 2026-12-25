# PCB 图像工坊

导入图片后自动生成颜色与明度分区图、V2 色卡匹配图和 EDA 图层数据。每次转换只使用一张阻焊色卡，默认选紫色。界面由本机 Python 服务提供，图片在内存中处理。

## 运行

在本工程目录打开 PowerShell 7。当前工作区可直接运行下方的启动脚本。拷贝到另一台机器时，先安装 Python 3.11 或更新版本，再建立项目环境。

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r requirements.txt
./start.ps1
```

1. 启动嘉立创 EDA 专业版桌面端的半离线模式，确认 PowerShell 7 的 `pwsh` 和 `lceda-pro` 在 PATH 中。打开 [本地工作台](http://127.0.0.1:8765/)，先选一张阻焊色卡再导入图片。
   默认开启「导入后自动写入 EDA」。每次导入会创建独立的 100 mm × 100 mm PCB 工程，保存并打开 3D 预览。预览板色由用户在 EDA 中手动选择。切换色卡只更新网页预览。取消勾选即可只做分析。
   写板记录位于 `runs/<任务编号>/`，包含图层数据、CLI 日志和工程信息。写板失败时仍可下载结果。更新代码后请重启 Python 服务并刷新网页。
2. 下载匹配图、匹配记录或 EDA 图层数据。单独查看分区图时也可以通过浏览器保存图片。
3. 安装菜单入口时，在嘉立创 EDA 专业版的 **高级 → 扩展管理器 → 导入** 中导入 [扩展包](dist/pcb-art-workshop_v0.1.0.eext)。打开 PCB 图页后，从 **PCB 图像工坊 → 打开图像分区与色卡匹配** 进入本地工作台。菜单与浏览器直接访问共用同一个 Python 服务。[嘉立创扩展安装说明](https://prodocs.easyeda.com/cn/api/guide/how-to-install.html)

## 命令行复现

```powershell
& ./.venv/Scripts/python.exe -m pcb_art --demo --mask purple --geometry --output ./runs/demo
& ./eda/new-board.ps1 -GeometryFile ./runs/demo/geometry.json -Name 'PCB Art Demo'
```

把 `--demo` 换成 `--image "图片路径"` 即可处理任意输入图片。CLI 支持调整 `--segments`、`--compactness` 和 `--merge-delta-e`。EDA 写板需要桌面端半离线模式和 PATH 中的 `lceda-pro`。写板会创建独立工程、保存并打开 3D 标签；在预览右侧把「板子颜色」切换到本次选择的阻焊颜色。桌面端 4.1.128 的板色设置可能随 3D 标签重开而恢复默认。

## 代码地图

| 文件 | 功能 |
|---|---|
| [pipeline.py](pcb_art/pipeline.py) | `analyze()` 处理导入图片、读取 EXIF 方向、转换 Lab、调用 SLIC，再编排分区合并和匹配。透明区域以白色作为输入背景。 |
| [segmentation.py](pcb_art/segmentation.py) | `merge_regions()` 从上下左右接触的超像素构建邻接关系，按 CIEDE2000 色差从小到大合并，并在每次合并后更新区域 Lab 均值。 |
| [palette.py](pcb_art/palette.py) | `match_palette()` 计算每个区域的 Lab 均值与所选色卡所有样块的 ΔE₀₀，取色差最小的样块编号。输出匹配色、样块编号和逐像素 ΔE₀₀ 汇总。 |
| [palettes/](palettes/) | 七份独立的 V2 渲染色卡。记录样块编号、原始渲染 RGB / Lab / HEX、对应图层配方及源渲染 SHA-256。 |
| [geometry.py](pcb_art/geometry.py) | `build_geometry()` 将匹配编号转换成铜、阻焊开窗与单色丝印位图，再归并成 EDA 矢量矩形。标准点阵为 0.48 mm，DE 配方为 1.8 mm，并按 V2 规则保留露铜周围的丝印避让。 |
| [server.py](pcb_art/server.py)、[web/app.js](web/app.js) | 本机图片导入、三图预览和 JSON 下载。导入时自动完成当前色卡的处理。 |
| [new-board.ps1](eda/new-board.ps1)、[draw.js](eda/draw.js) | 校验图层文件，通过嘉立创官方 CLI 写入新工程，在 EDA 中创建 100 mm 板框及各层图元。 |
| [capture.js](eda/capture.js) | EDA 3D 画布导出脚本模板。CLI 注入 `identity`、`outputPath` 后执行，采集前在预览右侧设置板色。 |
| [extension/index.js](extension/index.js) | EDA 的 PCB 菜单入口。菜单打开工作台，算法由 Python 服务执行。 |

人物示例从 722 个超像素合并成 194 个区域，紫色 V2 色卡命中 40 种颜色。分区图用区域 Lab 均值填色，匹配图用色卡里的实际渲染 RGB 填色。通过样块编号生成的点阵仍会在 EDA 3D 中清晰可见。结构验证覆盖图层与 3D 预览，生产尺寸与间距仍需按制造要求验证。

## 扩展位置

分区策略可在 `pipeline.analyze()` 中替换，合并策略在 `segmentation.merge_regions()` 中迭代。实物测量完成后，用同一配方编号接入另一版色卡数据即可对比颜色。修改工艺点阵、有效画幅或层映射时，从 `geometry.build_geometry()` 入手；板尺寸约束同时由 `eda/new-board.ps1` 校验。

运行 `python extension/build.py` 可重新打包菜单入口。工程采用官方 SDK 使用的扩展清单、入口全局对象和 ZIP 容器结构。[嘉立创扩展配置文档](https://prodocs.easyeda.com/cn/api/guide/extension-json.html)

人物样例来自 NASA，为 scikit-image 的公开示例图。[图片来源](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut)
