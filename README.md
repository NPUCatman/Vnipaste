# Vnipaste

**F1 截图标注贴图 · F2 录制 MP4 · F3 录制 GIF。**

Vnipaste 是一个面向 Windows 的轻量级“Snipaste + 录屏表情包”工具：截图、标注、贴图、MP4、GIF 都在一个常驻托盘的小工具里完成，没有工程文件、没有导出向导、没有账号和上传。

- **F1**：框选截图 → 标注/涂改 → 复制、保存或 **贴图**
- **F2**：框选录制 → 自动保存 **H.264 MP4** → 文件进剪贴板
- **F3**：框选录制 → 自动转 **GIF**（控制宽度、帧率、颜色和目标体积）→ GIF 文件进剪贴板
- 拖拽 = 自定义区域；**单击 = 直接截/录鼠标下整个窗口**（桌面/任务栏退化为整屏）
- **常驻悬浮控制条**：右下角小条，截图 / 视频 / GIF 一键触发；托盘图标被 Windows 隐藏时也能用
- 常驻系统托盘，便携文件夹版，无网络请求

> 当前版本：`0.2.2`（Windows 10 2004+ / Windows 11，已在 Windows 11 双屏混合缩放环境实测）

## 为什么没有直接用现成的？

先调研了 GitHub 上比较接近的项目：

| 项目 | 能做到什么 | 和本需求差在哪 |
| --- | --- | --- |
| [winshotx](https://github.com/Mun1to/winshotx) | 区域截图 / GIF / MP4，剪贴板导出，Tauri + Rust，3 MB 安装包 | 录制后要进编辑器手动导出；快捷键和自动化不如“F2/F3 即录即贴”直接 |
| [ShareX](https://github.com/ShareX/ShareX) | 极全的截图 / 录屏 / 上传工作流，可配置自动复制 | 功能面很大，配置项多，启动和常驻占用偏重 |
| [ScreenToGif](https://github.com/NickeManarin/ScreenToGif) | 区域录制、逐帧编辑、GIF/视频导出 | 以 GIF 和编辑器为核心，不是“停止即粘贴”的轻工具 |
| [Captura](https://github.com/MathewSachin/Captura) | 区域录制、摄像头、音频 | 已停止维护，安装 .NET Framework 依赖 |

这些项目都很优秀，但没有一个刚好是“**F1 截图贴图 + F2 MP4 + F3 GIF 表情包**”这一套最短路径。所以这里把三件事放进同一个托盘程序里。

## 功能

### F1：截图、标注、贴图

- 冻结屏幕后框选，或单击直接截当前窗口
- 截图编辑器：**矩形、椭圆、箭头、画笔、高亮、文字、马赛克**
- 可选颜色与粗细，撤销/重做，缩放查看
- 一键 **复制图片**（Ctrl+C）、**保存 PNG**（Ctrl+S）、**贴图**（Ctrl+P）
- 贴图窗口：拖动移动、滚轮缩放、双击或 Esc 关闭、右键复制/另存
- 复制图片走 Windows 图像剪贴板，可直接粘贴到聊天窗口、文档、画图

### F2：MP4 录屏

- 区域或整窗录制，H.264 MP4
- 控制条显示计时、分辨率、停止按钮
- 停止后自动保存并复制文件
- 默认 30 fps、CRF 20；可配置

### F3：GIF 表情包录屏

- 与 F2 相同的框选/整窗体验
- 停止后自动把 MP4 转成 **循环 GIF**，删除中间 MP4（失败会保留 MP4）
- 默认 **最大宽度 480px、12 fps、128 色、目标 6 MB**
- 超过目标体积时自动逐级降低宽度、帧率、颜色数；仍超标会在通知里标注
- 复制的是 `.gif` 文件；粘贴到微信 / QQ / 飞书 / Slack 时由接收方按 GIF 文件处理
- 适合录制一段操作、动图演示、聊天表情包

### 通用

- **当前屏幕框选**：多显示器时出现在鼠标所在屏幕，按该屏 DPI 绘制
- **冻结画面选区**：按下快捷键时冻结屏幕，拖动时不会被底下的视频/动画干扰
- **单击窗口**：不想拖拽时，单击鼠标下的窗口直接整窗截图/录制
- **控制条不入镜**：HUD 使用 `WDA_EXCLUDEFROMCAPTURE` 从捕获中排除；录制边框只画在选区外
- **完成通知**：文件名、尺寸、时长、体积；点击打开所在文件夹
- **系统托盘**：截图 / MP4 / GIF、打开保存目录、编辑/重载配置、开机自启、关于、退出
- **单实例 + CLI**：重复启动唤醒已有实例；支持 `--start` / `--stop` / `--quit`
- **无音频、无摄像头、无上传**

## 快速开始

### 方式一：直接运行构建好的便携版

```powershell
.\dist\Vnipaste\Vnipaste.exe
```

也可以解压 `dist\Vnipaste-0.2.2-portable.zip`，进入解压后的 `Vnipaste` 文件夹，双击 `Vnipaste.exe`。

首次运行会弹出一个欢迎框，说明它常驻托盘，并在屏幕右下角显示悬浮控制条；之后按 **F1 / F2 / F3** 使用。

> 这是 **onedir 便携版**：`Vnipaste.exe` 必须和 `_internal` 文件夹放在一起，不能只把 exe 单独拷走。不要用旧版的单文件 exe。

### 方式二：从源码运行

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe Vnipaste.pyw
```

或者：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run.ps1
```

### 方式三：安装脚本

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
# 需要开机自启时：
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -Autostart
```

安装脚本会把 exe 放到 `%LOCALAPPDATA%\Programs\Vnipaste`，创建开始菜单与桌面快捷方式。不会请求管理员权限。

### ffmpeg 依赖

F1 截图不需要 ffmpeg；F2/F3 录制需要系统里有可用的 `ffmpeg.exe`。按以下顺序查找：

1. 配置项 `ffmpeg_path`
2. exe 同级的 `bin\ffmpeg.exe`
3. exe 同级的 `tools\ffmpeg.exe`
4. exe 同级的 `ffmpeg.exe`
5. `PATH` 中的 `ffmpeg`

推荐：

```powershell
winget install --id Gyan.FFmpeg -e
```

或把任意 full build 的 `ffmpeg.exe` 放进 `Vnipaste.exe` 旁边的 `bin\` 目录。需要 `libx264`；若没有，会自动回退到 Windows Media Foundation 的 `h264_mf`。

## 使用

### F1 截图与贴图

1. 按 **F1**
2. 拖动框选，或单击要截的窗口
3. 在编辑器中选工具、颜色、粗细，直接画在截图上
4. 选择：
   - **复制**：图片进剪贴板并关闭编辑器
   - **保存**：保存 PNG/JPG 到磁盘
   - **贴图**：把标注后的截图钉在屏幕最上层
5. 贴图后：拖动移动，滚轮缩放，双击或 Esc 关闭，右键复制/另存

编辑器快捷键：`Ctrl+C` 复制、`Ctrl+S` 保存、`Ctrl+P` 贴图、`Ctrl+Z` 撤销、`Ctrl+Shift+Z` 重做、`Esc` 关闭。

### F2 录制 MP4

1. 按 **F2**
2. 拖动框选，或单击要录的窗口
3. 再按 **F2**，或点击控制条的 **停止**
4. MP4 保存到 `%USERPROFILE%\Videos\Vnipaste\`，并已复制到剪贴板
5. 在微信 / QQ / 飞书 / Slack / 资源管理器里 **Ctrl+V**

### F3 录制 GIF

1. 按 **F3**
2. 拖动框选，或单击要录的窗口
3. 再按 **F3**，或点击控制条的 **停止**
4. Vnipaste 自动把录到的 MP4 转成循环 GIF，保存并复制 `.gif` 文件
5. 在聊天窗口里 **Ctrl+V** 发送

GIF 的体积控制是**多轮自动降级**：先按配置的最大宽度/帧率/色数编码；超过目标 MB 时，自动降低宽度、帧率和颜色数，直到达标或达到最后一档。默认目标 6 MB，配置项见下表。

取消选区：`Esc`、右键，或再按一次当前快捷键。

### 悬浮控制条

启动后屏幕右下角会显示一条深色控制条：

- **截图 F1 / 视频 F2 / GIF F3**：直接触发对应功能；录制中点击会停止并保存
- **⋯ 菜单**：快捷键状态、打开保存文件夹、编辑配置、退出
- 按住空白处可以拖动位置
- 它使用 `WDA_EXCLUDEFROMCAPTURE`，不会出现在截图或录像里
- 如果不需要，可在配置里设 `"show_floating_bar": false` 后重启

Windows 11 经常把新应用的托盘图标收进任务栏的 `^` 溢出区；悬浮条是始终可见的备用入口，两者可以同时使用。

### 托盘菜单

- **截图 (F1)**
- **录制 MP4 (F2)**
- **录制 GIF (F3)**
- **打开保存文件夹**：优先定位到上一次保存的文件
- **重新加载配置**：修改 `config.json` 后无需重启
- **编辑配置文件**
- **开机自动启动**
- **关于 / 退出**

### 命令行控制

```powershell
Vnipaste.exe --start   # 已有实例：立刻进入 F2 视频框选；未运行：启动并框选
Vnipaste.exe --stop    # 停止当前录制（会正常保存 / 转 GIF）
Vnipaste.exe --quit    # 正常退出（录制中会先保存）
```

也可以在 Stream Deck、AutoHotkey 或其他启动器里调用 `--start`。

## 配置

配置文件：`%APPDATA%\Vnipaste\config.json`。首次启动自动生成。

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `screenshot_hotkey` | `"F1"` | 截图快捷键 |
| `hotkey` | `"F2"` | MP4 录制快捷键 |
| `gif_hotkey` | `"F3"` | GIF 录制快捷键 |
| `fps` | `30` | MP4 录制帧率，10–60 |
| `crf` | `20` | x264 质量，0–51，越小越清晰、文件越大 |
| `preset` | `"veryfast"` | x264 预设；`ultrafast` 更省 CPU，`medium` 更小 |
| `save_dir` | `%USERPROFILE%\Videos\Vnipaste` | 保存目录，支持环境变量 |
| `copy_to_clipboard` | `true` | 录制停止后是否把文件放进剪贴板 |
| `open_folder_after_save` | `false` | 保存后是否自动打开文件夹 |
| `show_floating_bar` | `true` | 是否显示右下角悬浮控制条（重启生效） |
| `max_duration_seconds` | `600` | 最长录制时长，到时自动停止 |
| `gif_fps` | `12` | GIF 帧率，5–30 |
| `gif_max_width` | `480` | GIF 最大宽度，120–1280；高度按比例 |
| `gif_max_mb` | `6` | GIF 目标体积上限（MB），1–50 |
| `gif_colors` | `128` | 初始调色板颜色数，16–256；超限时会自动降低 |
| `ffmpeg_path` | `""` | 自定义 ffmpeg.exe 路径 |
| `log_level` | `"INFO"` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |

修改后从托盘选择 **重新加载配置**（或重启程序）；三个快捷键会重新注册。

### 快捷键冲突

三个快捷键都是系统级 `RegisterHotKey`：

- F1 在部分应用里是帮助键
- F2 在资源管理器里是“重命名”
- F3 在浏览器里是“查找下一个”

Vnipaste 会优先拿到这些键，因此可能影响原应用。若冲突，把配置改为其他组合，例如：

```json
{
  "screenshot_hotkey": "Ctrl+Alt+S",
  "hotkey": "Ctrl+Alt+V",
  "gif_hotkey": "Ctrl+Alt+G"
}
```

注册失败时，悬浮条标题会变成 **Vnipaste ⚠**，并弹出“快捷键状态”窗口；被占用的键会**每 3 秒自动重试**，占用解除后自动恢复。右下角悬浮条始终可用。

### 快捷键没反应 / 总觉得要重开程序

- Vnipaste 是常驻程序，正常关闭欢迎框/编辑器后**不会退出**；右下角悬浮条在就说明它还在运行。
- 再次双击 exe 不会启动第二个实例，只会唤醒已有实例（会弹“已在运行”提示）。
- 如果悬浮条标题有 **⚠**，说明对应快捷键被别的程序占用；点 `⋯ → 快捷键状态` 查看。常见冲突：Snipaste 占用 F1、资源管理器占用 F2、浏览器占用 F3。
- 退出占用程序后无需重启 Vnipaste，最多 3 秒自动恢复；也可在配置里换成 `Ctrl+Alt+S/V/G`。

## 技术实现

```text
F1 / F2 / F3
 └─ NativeService（独立 Win32 消息线程）
     ├─ RegisterHotKey ×3 + WM_HOTKEY
     └─ message-only window：单实例 / --start / --stop / --quit
         └─ Controller（Qt 主线程状态机）
             ├─ SnapshotBackdrop：冻结截图 + 压暗（静态层）
             ├─ SelectionOverlay：透明选区层（边框 / 尺寸 / 提示）
             ├─ F1 → EditorWindow（画布标注）→ 复制 / 保存 / PinWindow
             ├─ F2 → Recorder：mss → BGRA → ffmpeg → H.264 MP4
             ├─ F3 → Recorder → convert_to_gif（palettegen/paletteuse，体积降级）
             ├─ RecordingHUD + RecordingBorder
             ├─ MiniBar：右下角常驻悬浮控制条
             ├─ Clipboard：图像剪贴板 / CF_HDROP 文件
             └─ Toast + SystemTray
```

几个关键点：

- **不跨屏做单窗口**：混合 DPI 下横跨 100% + 150% 屏幕的 Qt 窗口会导致坐标/绘制异常。Vnipaste 采用“当前屏幕一个窗口”，坐标始终是该屏物理像素。
- **静态层 / 动态层分离**：冻结截图放在不重绘的 `SnapshotBackdrop`，选区边框和提示放在透明窗口里。拖动只重绘小图层，避免大面积 pixmap 在部分刷新时黑块。
- **录制不依赖 ffmpeg 抓屏**：Python 侧用 `mss` 抓物理像素，原始 BGRA 通过管道给 ffmpeg；精确控制选区，并避开 `gdigrab` 在 DPI 虚拟化下的偏移。
- **HUD 不入镜**：`SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`；录制边框只画在选区外。
- **GIF 两遍调色板**：`palettegen` + `paletteuse`，`dither=bayer`；体积超限时逐级缩放/降帧/降色。
- **onedir 启动**：ffmpeg 用 `CREATE_NO_WINDOW`，程序本身为托盘应用，不弹控制台；不使用单文件自解压，避免临时目录/杀软导致的“双击没反应”。

### 目录结构

```text
src/vnipaste/
  app.py          # 入口、状态机、F1/F2/F3 编排
  native.py       # 独立消息线程：3 个全局热键 + 单实例控制消息
  overlay.py      # 冻结背景层 + 透明选区层 + 单击窗口回退
  editor.py       # 截图编辑器（标注/马赛克/文字）+ 贴图窗口
  hud.py          # 录制控制条 + 选区边框
  bar.py          # 右下角常驻悬浮控制条
  recorder.py     # mss → ffmpeg 管道、MP4 封装
  gif.py          # MP4 → 体积受控的 GIF
  clipboard.py    # 文件剪贴板 + CF_HDROP 回退
  toast.py        # 完成/错误通知
  tray.py         # 托盘图标与菜单
  startup.py      # 开机自启快捷方式
  config.py       # 配置与多快捷键解析
  screen.py       # DPI、显示器、截屏、窗口命中测试
tests/            # pytest：配置、坐标、录制、GIF、截图编辑器、剪贴板、自启、HUD、原生消息
scripts/          # build / install / run / 图标生成
```

## 构建

要求：Windows 10/11、Python 3.10+、ffmpeg。

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

产物：

- `dist\Vnipaste\Vnipaste.exe`（便携文件夹版，含 `_internal`）
- `dist\Vnipaste-0.2.2-portable.zip`（可直接解压使用）

构建使用 PyInstaller `--onedir --windowed`。**不使用 onefile**：单文件模式需要把运行库解压到临时目录，在部分安全软件/受限临时目录下会报 `Could not create temporary directory!`，表现为双击无反应。

- 构建前会运行全部测试
- 跳过测试：`scripts\build.ps1 -SkipTests`
- 图标：`scripts\make_icon.py` 生成 `assets\vnipaste.png` / `.ico`
- 版本信息：`packaging\version_info.txt`

### exe 打不开 / 双击没反应？

1. 确认路径是 `Vnipaste.exe` **所在的文件夹**里的 exe，并且同目录有 `_internal`；不要只复制 exe。
2. 首次启动会弹欢迎框，并在右下角出现悬浮控制条；若托盘图标没显示，直接用悬浮条即可。Windows 11 的托盘图标可能在 `^` 溢出区里，可拖到任务栏固定。
3. 从 PowerShell 运行一次，观察是否有报错：

   ```powershell
   .\dist\Vnipaste\Vnipaste.exe
   ```

4. 查看日志：`%LOCALAPPDATA%\Vnipaste\logs\vnipaste.log`。
5. 若被 SmartScreen/杀软拦截，选择“仍要运行”或将安装目录加入信任；exe 未签名。
6. F2/F3 需要 ffmpeg；F1 截图不需要。

### 测试

```powershell
.\.venv\Scripts\python.exe -m pytest
```

当前覆盖：配置/快捷键、屏幕坐标、真实截屏 + ffmpeg 编码、MP4 → GIF、截图画布渲染、剪贴板文件/图片、自启快捷方式、HUD 按钮、原生消息窗口生命周期。

## 已知限制

- **截图编辑器是 Snipaste 核心子集**：有矩形/椭圆/箭头/画笔/高亮/文字/马赛克、撤销/重做、复制/保存/贴图；暂未做 OCR、取色器、滚动长截图。
- **GIF 无音频**：GIF 格式本身没有音轨；MP4 同样暂不录音。
- **GIF 是文件剪贴板**：粘贴到微信/QQ 后是否直接作为表情发送，取决于接收应用对 `.gif` 文件的处理；不是把动画塞进 `CF_DIB`。
- **没有鼠标光标**：mss 抓屏不含光标。
- **一次只拖拽框选当前屏幕**：单击窗口时若窗口跨屏，会按整个窗口录制。
- **依赖 ffmpeg**：F1 不需要；F2/F3 需要。
- **仅 Windows**：使用 Win32（RegisterHotKey、message-only window、CF_HDROP、WDA）。
- **未签名 exe**：SmartScreen 可能提示“未知发布者”；自行构建或签名。

## 隐私

Vnipaste 不联网、不登录、不上传、不写遥测。截图/视频/GIF 只写到本地保存目录；日志只写在 `%LOCALAPPDATA%\Vnipaste\logs\`。

## 同类项目

- [winshotx](https://github.com/Mun1to/winshotx) — 功能完整、安装包小，适合需要编辑器/长截图/摄像头的人
- [ShareX](https://github.com/ShareX/ShareX) — 工作流最全
- [ScreenToGif](https://github.com/NickeManarin/ScreenToGif) — GIF 与逐帧编辑最强
- [Captura](https://github.com/MathewSachin/Captura) — 经典的区域录制器（已归档）

## License

MIT. 见 [LICENSE](LICENSE)。
