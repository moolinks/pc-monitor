# PC-Monitor

轻量级 Windows 性能监控悬浮窗小工具 —— 实时显示 **CPU、内存、GPU 使用率、显存、温度、功耗、FPS、网速、磁盘**，透明置顶、后台常驻，带系统托盘图标。

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![GPU](https://img.shields.io/badge/GPU-NVIDIA%20(NVML)-76B900)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

---

## ✨ 特性

- **CPU**：总使用率、每核心使用率、当前主频
- **内存**：使用量 / 总量 / 百分比
- **GPU（NVIDIA）**：使用率、显存占用、温度、功耗、核心频率 —— 基于 **NVML**
- **FPS**：实时帧率，基于 Intel **PresentMon**（业界标准帧时间采集工具，CapFrameX 同源），自动跟随前台窗口进程，无需手动指定游戏
- **网络**：上行 / 下行实时速率
- **磁盘**：系统盘使用率
- **深色主题 UI**：每项指标带自绘矢量图标（CPU 芯片 / 内存条 / 显卡 / 温度计 / FPS 取景框等），分组卡片 + 圆角进度条，占用 ≥75% 黄色预警、≥90% 红色预警
- **半透明无边框悬浮窗**：左键拖动、右键菜单（置顶 / 透明度 / 隐藏 / 退出）
- **系统托盘图标**：显示 / 隐藏悬浮窗、查看 FPS 状态、一键修复 FPS 权限、退出
- **自动 UAC 提权**：首次运行自动以管理员身份重启，解决 FPS（ETW）权限问题；不想提权可加 `--no-admin`
- **优雅降级**：任意一项采集失败（如无 NVIDIA 显卡、FPS 权限不足）不影响其他功能
- **单文件 exe**：PyInstaller 打包，无 Python 依赖，`bin\PresentMon.exe` 自动随包携带

## 📷 界面预览

图标集（程序内自绘，无外部资源）：

![icons](ui/icons_preview.png)

悬浮窗布局：标题栏（App 图标 + 状态指示点）+ 分组卡片（处理器 / 显卡 / 帧率 / 系统）+ 底部状态行。

## 🚀 快速开始

### 方式一：直接使用 exe（推荐）

1. 从 [Releases](../../releases) 下载 `PC-Monitor.exe`
2. 双击运行，首次会弹出 **UAC 提权确认框**（FPS 采集需要 ETW 权限），点"是"即可
3. 悬浮窗默认停靠在屏幕右上角，开始实时显示各项指标

> 不想提权？命令行运行 `PC-Monitor.exe --no-admin`（此时 FPS 显示 `--`，其余功能正常）。

### 方式二：源码运行

```powershell
# 1. 安装依赖
pip install -r requirements.txt

# 2. 环境自检（验证 psutil / NVML / PresentMon）
python main.py --selftest

# 3. 启动
python main.py
```

## 🖱️ 操作说明

| 操作 | 功能 |
|---|---|
| 左键拖动 | 移动悬浮窗 |
| 右键单击 | 菜单：置顶切换、透明度（60%~100%）、隐藏、退出 |
| 托盘图标左键 | 显示 / 隐藏悬浮窗 |
| 托盘图标右键 | 查看 FPS 状态、修复 FPS 权限、退出 |

### 状态行说明

- **FPS OK**：帧率采集正常
- **FPS 权限不足**：未获得 ETW 权限（见下文）
- **FPS --**：当前前台进程无图形渲染（如记事本），不采集
- **GPU N/A**：未检测到 NVIDIA 显卡

## 🔧 FPS 权限说明

PresentMon 通过 Windows **ETW**（Event Tracing for Windows）采集帧时间，需要管理员权限或 `Performance Log Users` 组成员身份。

本工具已内置三种解决路径（按优先级）：

1. **自动提权**：首次运行自动通过 UAC 以管理员身份重启自身（默认行为）
2. **托盘一键修复**：右键托盘 → "修复 FPS 权限"（将当前用户加入 `Performance Log Users` 组，需管理员）
3. **手动修复**：
   ```powershell
   net localgroup "Performance Log Users" %USERNAME% /add
   ```
   然后注销 / 重新登录一次，或右键 exe "以管理员身份运行"

FPS 不可用时，CPU / 内存 / GPU 等其余功能完全不受影响。

## 📦 打包成 exe

依赖：conda 环境 `llm`（Python 3.12）或任意含 PyInstaller 的 Python 环境。

```powershell
.\build.bat
# 产物: dist\PC-Monitor.exe（单文件，自动携带 bin\PresentMon.exe）
```

## 🗂️ 项目结构

```
pc-monitor/
├── main.py               # 入口：自检 / UAC 提权 / 主刷新循环
├── core/
│   ├── hardware.py       # psutil + NVML 硬件采集（CPU/内存/GPU/网络/磁盘）
│   └── fps.py            # PresentMon 封装：FPS 采集 + 前台进程过滤
├── ui/
│   ├── overlay.py        # tkinter 半透明悬浮窗（深色主题 + 图标 + 进度条）
│   ├── tray.py           # pystray 系统托盘
│   └── icons.py          # PIL 自绘矢量图标（运行 `python -m ui.icons` 重新生成）
├── bin/
│   └── PresentMon.exe    # Intel PresentMon 2.5.1（MIT 开源）
├── build.bat             # PyInstaller 一键打包
├── requirements.txt
└── README.md
```

## 🧰 技术栈

| 组件 | 用途 |
|---|---|
| [psutil](https://github.com/giampaolo/psutil) | CPU / 内存 / 磁盘 / 网络 / 进程采集 |
| [nvidia-ml-py](https://github.com/nicolargo/nvidia-ml-py) | NVIDIA 显卡指标（NVML） |
| [PresentMon](https://github.com/GameTechDev/PresentMon) | 帧时间 / FPS 采集（ETW） |
| tkinter（标准库） | 悬浮窗 UI |
| [pystray](https://github.com/moses-palmer/pystray) | 系统托盘 |
| Pillow | 自绘图标（无外部资源） |
| PyInstaller | 单文件 exe 打包 |

## 🐛 常见问题（FAQ）

**Q：FPS 显示"权限不足"？**
见上方 [FPS 权限说明](#fps-权限说明)。

**Q：没有 NVIDIA 显卡，GPU 显示 N/A？**
本工具 GPU 监控基于 NVML，仅支持 NVIDIA。AMD / Intel 核显暂不支持 GPU 指标，但 CPU / 内存 / FPS 等功能正常。

**Q：FPS 显示 `--`？**
当前前台进程没有图形渲染（例如正在用记事本），这是正常现象。切换到游戏 / 全屏应用后即显示帧率。

**Q：如何开机自启？**
本工具**不提供、也未配置**任何开机自启。如需自启，可自行将 exe 快捷方式放入 `shell:startup` 文件夹。

**Q：会占用多少资源？**
后台采集循环约 1 秒一次，内存占用 < 40MB，CPU 占用 < 1%，对游戏性能影响可忽略。

## 📄 License

本项目基于 **MIT License** 开源，详见 [LICENSE](LICENSE)。

第三方组件与各自的许可证：
- Intel PresentMon：MIT
- psutil / nvidia-ml-py / pystray / Pillow：BSD / MIT

## 🙏 致谢

- [PresentMon](https://github.com/GameTechDev/PresentMon) —— Intel 开源帧时间采集工具
- [psutil](https://github.com/giampaolo/psutil)、[nvidia-ml-py](https://github.com/nicolargo/nvidia-ml-py)、[pystray](https://github.com/moses-palmer/pystray) 等优秀开源库
