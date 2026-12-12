# macAndroidToolBox

> macOS 上把 **ADB / Fastboot / EDL(9008)** 三套命令行工具整合到一个窗口里的图形化工具箱。

圆角设计、深色 / 浅色双主题，零第三方运行时依赖（只用 Python 自带的 Tk），可一键打包成 `.app`。

![概览](docs/overview.png)

<sub>浅色主题</sub>

![浅色主题](docs/light.png)

---

## 功能

| 模块 | 能力 |
| --- | --- |
| **概览** | 工具链就绪状态、设备概况、快捷操作入口、首次使用清单 |
| **ADB 调试** | 设备列表与目标选择；重启到系统 / Recovery / Bootloader / Fastbootd / EDL / 关机；APK 批量安装、卸载、停用、启用、清除数据、列出第三方应用；**Recovery Sideload 刷入**（识别 `sideload` 状态、失败原因归类）；文件推送与拉取、截图、录屏；无线调试（`tcpip 5555`、`connect`、`pair`）；Shell 命令与常用命令快捷按钮；实时 `logcat` |
| **Fastboot 刷写** | 设备检测；分区刷写（支持 `--slot a/b/all`）、临时启动 `boot`、镜像头校验；目录批量刷写（按文件名自动匹配分区，执行前列出计划）；擦除分区、`-w` 清数据；`flashing unlock/lock`；槽位读取与切换、`getvar all` |
| **EDL 深度刷写** | 9008 端口自动扫描（`system_profiler`）、Firehose loader 选择、存储类型；**持久会话**（常驻 `edl server` 复用同一条 Firehose 连接，连接后自动读 GPT，读/写/擦/重置不再重复握手）；`printgpt`、读分区、写分区、擦分区、`reset`；自定义 `edl` 参数 |
| **设置** | **界面主题（暗色 / 亮色，即时切换并记忆）**、adb / fastboot / edl 路径指定与自动探测、设备刷新间隔、危险操作二次确认开关、诊断信息复制、配置与日志目录 |
| **控制台** | 所有命令原样回显、按结果着色（绿=成功 / 红=失败 / 黄=警告）、可复制 / 保存 / 清空 / 终止进程；默认折叠，执行命令时自动展开 |

<table>
<tr><td><img src="docs/adb.png" width="420"/></td><td><img src="docs/fastboot.png" width="420"/></td></tr>
<tr><td><img src="docs/edl.png" width="420"/></td><td><img src="docs/settings.png" width="420"/></td></tr>
</table>

<sub>关于页：macAndroidToolBox by冻肉</sub>

<img src="docs/about.png" width="620"/>

---

## Recovery Sideload

系统起不来、只能进 Recovery 时，用它把 OTA 整包或官方固件推送到设备并立即安装。

<img src="docs/sideload.png" width="720"/>

1. 手机关机，按住 **电源 + 音量加** 进入 Recovery（部分机型是 电源 + 音量减）；
2. 选择 **Apply update from ADB**（Android 9 以后在 `Apply update → Apply from ADB`）；
3. 屏幕出现 `Now send the package you want to apply…` 后，在 ADB 页点「选择 ZIP 并刷入…」；
4. 传输期间不要拔线、不要锁屏，完成后设备自动重启。

实现细节：

- 设备处于 sideload 时，`adb devices` 的状态是 `sideload`；表格会显示该状态（不标红），Sideload 卡片同步提示「已就绪」；
- 优先把命令发给 `sideload` 状态的设备，避免与同时在线的普通设备冲突；
- 失败时按输出归类原因（签名校验失败 / 设备已退出 sideload / 连接中断），同时在 toast 与控制台提示。

## 界面与主题

- 所有卡片、按钮、胶囊、输入框与下拉框都是 Canvas 自绘圆角，macOS 上不会被 Aqua 原生外观覆盖；
- 「设置 → 界面」可在 **暗色 / 亮色** 之间切换，立即生效并写入配置；重启后保持上次选择；
- 切换主题会重建界面（保留当前页面与控制台日志）。如果 EDL 持久会话正在运行，会被自动断开，避免会话对象随旧控件一起销毁；
- 亮色配色针对白底重新调过对比度：主色 `#0b9d63`、正文 `#161a20`、危险操作 `#d0342c`。

## EDL 持久会话

EDL 每次握手（Sahara → 加载 loader → Firehose）要 1–3 秒，连续读分区时反复握手既慢又容易出错。v1.1 起提供「持久会话」：

1. 在 EDL 页选择 Firehose loader（可选存储类型）；
2. 点「建立会话」——后台启动 `edl server --tcpport=<端口>`，由它完成一次握手并持有连接；
3. 连接成功后自动执行一次 `printgpt`，分区表输出到控制台；
4. 之后的「读取 GPT / 读分区 / 写分区 / 擦除 / 重置」都直接复用这条连接。

实现细节与边界：

- 端口在 `1340–1359` 之间自动避让，只监听 `127.0.0.1`；
- 协议为 `命令:参数`（如 `r:boot,boot.img`），服务端回 `<ACK>` / `<NAK>`；
- 设备返回 NAK、响应超时或 server 进程退出时，程序会**主动关闭会话**，避免状态不同步后继续发命令；
- 「重置」执行后设备重启，会话自动结束；
- 会话独占设备：此时自定义 `edl` 命令会提示先断开会话；关闭 App 也会自动断开；
- 不想用会话时什么都不用做，所有操作照旧是一条命令一个进程。

---

## 环境要求

- macOS 11 (Big Sur) 及以上，Intel / Apple Silicon 均可
- Python 3.9+，且带 `tkinter`
- 需要自己安装 `adb` / `fastboot` / `edl`（本工具不内置任何二进制，只做图形前端）

```bash
# Android 平台工具（adb + fastboot）
brew install android-platform-tools

# 如果 Homebrew 的 Python 缺少 Tk
brew install python-tk
```

EDL 功能另需（**注意**：PyPI 上的 `edl` 是另一个同名库——一个 EDL 文本阅读器，装错会导致 `edl` 命令存在但不能刷机）：

```bash
brew install libusb                    # macOS 上访问 9008 端口
git clone https://github.com/bkerler/edl.git ~/.edl
cd ~/.edl && git submodule update --init --recursive
python3 -m venv ~/.edl-venv            # Homebrew Python 禁止全局 pip
~/.edl-venv/bin/pip install -r ~/.edl/requirements.txt
~/.edl-venv/bin/pip install ~/.edl
~/.edl-venv/bin/edl --help             # 验证
```

装好后在「设置 → 工具路径」把 `edl` 指向 `~/.edl-venv/bin/edl`。EDL 页面也会显示检测到的路径与版本；如果指向了错误的同名包，会在工具链行给出警告而不是显示「就绪」。

---

## 快速开始

### 方式一：双击启动（免安装）

```bash
./run.command
```

首次可能需要在「系统设置 → 隐私与安全性」里允许，或右键 → 打开。

### 方式二：命令行

```bash
python3 macAndroidToolBox.py
```

### 方式三：打包成独立 App

```bash
./build/build_app.sh          # 生成 dist/macAndroidToolBox.app
./build/build_app.sh --dmg    # 顺便生成 dist/macAndroidToolBox-1.2.3.dmg
open dist/macAndroidToolBox.app
```

打包脚本会自动用 `sips` + `iconutil` 生成 `.icns`、调用 PyInstaller、再做 ad-hoc 签名。
如果拷到别的 Mac 上被 Gatekeeper 拦截：

```bash
xattr -dr com.apple.quarantine /Applications/macAndroidToolBox.app
```

### 命令行自检（无界面）

```bash
python3 macAndroidToolBox.py --check
```

会打印工具路径、版本，以及当前连接的 ADB / Fastboot / 9008 设备，便于排错。

---

## 工具链是怎么找到的

按以下顺序查找，命中即用：

1. 「设置」中手动指定的路径（可以是可执行文件，也可以填目录）
2. 应用包内的 `tools/` 目录（想随包分发二进制时放这里）
3. `PATH`
4. 常见安装位置：`/opt/homebrew/bin`、`/usr/local/bin`、`~/Library/Android/sdk/platform-tools`、`~/Android/sdk/platform-tools`

> `edl` 也支持通过 `python3 -m edl` 调用：若机器上装了 `edl` 这个 pip 包但没有命令行入口，会自动识别。

---

## 快捷键

| 快捷键 | 作用 |
| --- | --- |
| `⌘1` ~ `⌘5` | 切换 概览 / ADB / Fastboot / EDL / 设置 |
| `⌘R` | 立即刷新设备 |
| `⌘Q` | 退出 |

---

## 项目结构

```
macAndroidToolBox/
├── macAndroidToolBox.py      # 入口（GUI / --check / --version）
├── matb/
│   ├── app.py                # 主窗口、侧边栏、页头、设备轮询
│   ├── theme.py              # 深/浅双调色板、字体、ttk 样式
│   ├── brand.py              # 品牌标识（侧边栏 / 关于页 / 图标同款）
│   ├── widgets.py            # 自绘卡片/按钮/表单/表格/控制台/确认框
│   ├── tools.py              # 工具链定位、命令执行器（支持取消与后台任务）
│   ├── device.py             # adb / fastboot / Qualcomm 9008 设备探测
│   ├── config.py             # 配置持久化（~/Library/Application Support）
│   └── pages/                # 概览 / ADB / Fastboot / EDL / 设置
├── assets/
│   ├── icon.png              # 应用图标（1024×1024）
│   └── make_icon.py          # 图标生成脚本（Pillow）
├── build/
│   ├── build_app.sh          # 一键打包 .app / .dmg
│   └── macAndroidToolBox.spec
├── docs/                     # 截图
└── run.command               # 双击启动
```

配置文件位置：`~/Library/Application Support/macAndroidToolBox/config.json`

---

## 版本控制

仓库使用 Git 管理，主分支 `main`，每个发布版本打一个 `vX.Y.Z` 标签，标签与 `matb/config.py` 里的 `VERSION` 保持一致。

```bash
git log --oneline          # 提交历史
git tag -l                 # 已发布版本
git switch -c feat/xxx     # 新功能开分支
```

`.gitignore` 只放过源码与文档：`__pycache__/`、`dist/`、`*.dmg`、`*.zip`、`build/work/`、`build/icon.icns` 等构建产物不入库；`build/` 下的 `.spec` 与 `build_app.sh` 是构建脚本，需要保留。

发布新版本时同步三处：`matb/config.py` 的 `VERSION`、`build/macAndroidToolBox.spec`、`build/build_app.sh`，然后：

```bash
git commit -am "release: v1.2.3"
git tag -a v1.2.3 -m "macAndroidToolBox 1.2.3"
```


---

## 安全说明

- 刷写、擦除、解锁、EDL 写入默认都会弹出二次确认，并在控制台打印**完整命令**，执行前可核对。
- 解锁 Bootloader、`fastboot -w`、EDL 写分区都可能造成**不可恢复的数据丢失**，请先备份。
- EDL 的 Firehose loader 必须与芯片型号严格匹配；写错分区有一定概率变砖。
- 本工具只调用系统上已有的 `adb` / `fastboot` / `edl`，不修改设备、不上传任何数据。

## 常见问题

**设备显示「未授权」？** 解锁手机，在「允许 USB 调试」弹窗中点允许并勾选「始终允许」；必要时 `adb kill-server` 后重插数据线。

**Fastboot 页面看不到设备？** Fastboot 与 ADB 是两个互斥模式。先在 ADB 页点「重启到 Bootloader」，或在关机状态下按厂商组合键进入。

**持久会话建立失败？** 先确认 `edl` 能单独跑通（`edl --version`），再检查 loader 是否与芯片匹配；如果提示端口占用，程序会自动换到 1340–1359 内的下一个端口，仍失败说明本机有其它 `edl server` 在运行。

**EDL 扫描不到 9008？** macOS 上 `system_profiler` 约需 1 秒；若始终为空，确认设备确实处于 9008（`ioreg -p IOUSB -l | grep -i qualcomm`），并检查线材是否支持数据传输。

**控制台里的中文/输出乱码？** 已统一按 UTF-8 解码；个别机型 `fastboot getvar all` 输出含控制字符，属正常现象。

---

## License

MIT
