# 让 AI 配置 PCB 图像工坊

把下面整个文本框复制给一个能操作 Windows 终端和桌面的 AI 助手，例如 Codex。安装过程中如果系统要求登录、管理员确认或接受许可，请在对应窗口操作。

~~~~text
请在这台 Windows 电脑上帮我安装并验证 PCB 图像工坊。我是新手，电脑可能还没有 Git、PowerShell 7、Python 或嘉立创 EDA 专业版。请直接使用你的终端和桌面工具完成能自动完成的步骤。遇到登录、许可、管理员确认或你没有权限操作的界面时，告诉我当前只需要点哪里，等我操作后继续。

目标仓库 https://github.com/choicecheck198-cmd/pcb-art-plugin
官方 EDA 专业版下载 https://lceda.cn/page/download
官方 CLI 指南 https://github.com/easyeda/easyeda-cli-skill

1. 检查 Windows 版本、可用空间和已安装的软件。在 PowerShell 中检查 Git、PowerShell 7、Python、嘉立创 EDA 专业版和 lceda-pro 命令的实际路径。优先复用现有安装。确实缺少时，用 winget 查询并安装官方发布的 Git、PowerShell 7 和 Python 3.13。winget 不可用时，使用对应官网的安装包。EDA 专业版和 CLI 以嘉立创的下载页与官方指南为准。安装后刷新终端环境，重新确认命令可用。进入 EDA 桌面端半离线模式后，用 lceda-pro session list 确认 CLI 能读到会话。
2. 把仓库克隆到当前工作目录下的 pcb-art-plugin。已有副本时先核对远端地址和本地改动，保留已有文件。进入工程目录读 README.md、requirements.txt 和 docs/acceptance.md。用兼容版本的 Python 创建项目专用 .venv，在虚拟环境安装 requirements.txt。首次复现优先用验收记录中的 Python 3.13 系列。后续 Python 命令通过 .venv/Scripts/python.exe 执行。
3. 在工程目录用虚拟环境执行 python -m pcb_art.anime，下载并校验 IS-Net。StyleAnime 权重从 README 链接的作者页面获取，文件名为 models/pretrained_anime_parsing.pth。用仓库自己的加载流程验证权重。如果新版 PyTorch 拒绝旧格式，报告具体报错，保留原文件并核对来源，优先使用可信且兼容的权重或官方兼容说明。保留 weights_only=True 的安全加载设置。可先关闭 StyleAnime，继续验证普通色卡匹配和人物去背景，再单独收尾面部案例。
4. 用 PowerShell 7 在工程目录运行 ./start.ps1，检查 http://127.0.0.1:8765/ 返回 PCB 图像工坊首页。这个地址由项目本机 Python 服务提供。在嘉立创 EDA 专业版的「高级 → 扩展管理器 → 导入」安装仓库里的 dist/pcb-art-workshop_v0.1.0.eext。打开 PCB 页后检查「PCB 图像工坊」菜单能进入同一个本机工作台。安装包和脚本的作用以实际验证结果为准。
5. 使用仓库根目录的 catten.jpg，按 README 的「示例与复现」执行三个案例。检查矩形案例使用紫色 V6 并导出三层图元，人物外形案例的 PNG 有透明区域且 outlineMm 首尾闭合，面部案例的 face_parsing.status 为 active 并记录鼻尖和嘴线。把写板验证放在新建的空白 PCB，核对目标工程和板名后再导入，确认 EDA 保存结果。保留输出文件路径、运行命令和验证结果。
6. 最后用中文列出已配置的工具及版本、仓库目录、本机工作台地址、三个案例的验证结果和可打开的输出路径。任何需要我手动完成的环节，请给出精确界面和操作。保留原有项目、配置和账号信息，不把密钥、模型权重或运行产物提交到 GitHub。

如果你只能聊天、无法操作我的电脑，请把确实需要我执行的动作按顺序列出，并使用适合新手的命令和指引。
~~~~
