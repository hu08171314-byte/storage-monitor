# 存储监控台（Storage Monitor）

本机运行的存储 / 设备状态可视化面板 + 应用批量卸载清理工具，**双击 exe 就是一个独立窗口程序**。数据全部在本地采集，不上传、不联网。

## 下载

Windows x64 单文件程序：`StorageMonitor.exe`
安卓端：`StorageMonitor-apk.apk`（同一 Wi-Fi 下连电脑看面板）

两者都在 [Releases](https://github.com/hu08171314-byte/storage-monitor/releases/latest) 里。两页截图见仓库根目录 `程序运行.png`、`程序卸载页.png`。

## 安卓端

装好 APK 打开就是「本机」模式，管的是这台手机自己：

- 顶部：运行内存占用、存储占用（点开就是整机 KPI，和电脑端同一套口径）
- 列表：所有有启动入口的应用，按占用从大到小排，显示图标、名称、包名、占用大小
- 各应用占用需要开一次「使用情况访问」（设置 → 应用 → 特殊权限 → 使用情况访问），不授权也能卸载，只是大小显示 `—`
- 勾选后点「卸载」：免 root，系统会对每个应用弹一次确认框，一个个点确定即可，处理完自动刷新列表
- 页脚「连电脑看面板」：填电脑 IP 或自动发现，看同一 Wi-Fi 下电脑上的面板（只读）

限制说清楚：**单个应用的运行内存（RAM）在免 root 下拿不到**，安卓从 7.0 起就不允许第三方读别的进程内存；能给的是整机内存占用 + 每个应用的存储占用。要逐 App 的 RAM 只能 root 或走 ADB。

服务端在电脑上默认监听 `0.0.0.0:8770`，同网段设备都能打开 `http://电脑IP:8770/`；写操作（卸载、扫描）只允许电脑本机发起，远程一律 403。

两个页面：

- `/` 存储概览
- `/uninstall.html` 应用卸载（连续卸载 + 残留清理）

## 直接使用（推荐）

双击 `存储监控台.exe`（桌面已建同名快捷方式）：

- 会弹一次 UAC 管理员确认 → 允许后自动拉起本地服务并打开程序窗口（最大化）。
- 窗口关闭 = 程序退出，后台不留进程。
- 再双击一次不会开第二个服务，会直接连上已在运行的那个。
- 只有 exe 一个文件，可以拷到任何 Windows 10/11 机器用（无需装 Python）。

启动参数（可选）：

```powershell
存储监控台.exe              # 打开概览页
存储监控台.exe --uninstall  # 直接打开应用卸载页
```

数据写在 `%LOCALAPPDATA%\StorageMonitor\`：

| 目录 | 内容 |
| --- | --- |
| `icons\` | 应用图标缓存（PNG） |
| `logs\` | 卸载审计日志 |
| `backups\` | 删除前的注册表备份（`.reg`） |

## 源码方式启动（开发用）

```powershell
pip install psutil pywebview
python app.py               # 桌面窗口（同 exe 行为）
python server.py            # 纯网页模式，自动开浏览器
python app.py --no-window   # 只跑服务不开窗口
```

重建 exe：

```powershell
pip install psutil pywebview pyinstaller pillow
python make_ico.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name StorageMonitor `
  --manifest dpi.manifest --icon app.ico `
  --add-data "web;web" --add-data "collector_slow.ps1;." --add-data "extract_icons.ps1;." `
  --collect-all webview app.py
```

- `dpi.manifest`：声明 Per-Monitor V2 DPI 感知 + 管理员权限。**不能省**，否则在 150% 缩放的屏幕上整个窗口会被系统位图拉伸，字糊且右侧内容被切掉。
- 打包后 `web/`、`*.ps1` 从 `sys._MEIPASS` 读取，`icons/logs/backups` 落到 `%LOCALAPPDATA%`（见 `paths.py`），所以程序目录只读也能正常跑。


## 应用卸载（连续卸载 + 残留清理）

打开 `/uninstall.html`：

1. 搜索或浏览已安装应用（读注册表三个 Uninstall 分支，共 95+ 条）。
2. 点「预览残留」可以看到这个应用卸载后会被清掉的目录、快捷方式和注册表项（**只读，不会删任何东西**）。
3. 勾选多个应用 → 「连续卸载 N 个」→ 弹窗确认 → 逐个执行。

每个应用的执行顺序：

```
结束占用进程 → 静默卸载 → 等待 2.5s → 扫描残留 → 备份注册表 → 删除剩余目录/快捷方式 → 删除卸载注册表项 → 写审计日志
```

- **真实图标**：从注册表 `DisplayIcon` / 卸载程序 exe / 安装目录主程序提取图标，缓存成 `icons/*.png` 由本地服务提供；取不到时退化成首字母圆标。95 个应用里 76 个能拿到真实图标。
- **系统组件识别**：VC++ 运行库、.NET、驱动包、Windows 更新等会打上「运行库 / 驱动 / 更新」标记，默认折叠不显示，避免误勾；对已勾选的应用，确认弹窗会额外警告。
- **静默参数自动推导**：MSI 用 `msiexec /x {GUID} /qn`，Inno Setup 用 `/VERYSILENT`，NSIS 用 `/S`，识别不了就退回原命令（可能弹窗需要手动点下一步）。
- **残留匹配规则**：注册表 InstallLocation + `%LOCALAPPDATA%` / `%APPDATA%` / `%ProgramData%` / `Program Files` 下的同名目录 + 开始菜单两层内的同名快捷方式 + 桌面快捷方式。名字经过清洗（去括号、去尾部版本号、去 x64 标记），例如 `7-Zip 26.02 (x64)` → `7-Zip`。
- **安全阀**：盘符根、`C:\Windows*`、`Program Files` 根、用户目录根、`AppData\Local|Roaming\Microsoft\Windows*` 一律拒删；目录层级 ≤2 直接跳过。扫描单目录有 8 秒 / 8000 文件上限，避免卡死在巨型目录。
- **可回滚**：注册表项删除前用 `reg export` 备份到 `backups/`，双击 `.reg` 即可恢复；每次操作写入 `logs/` 审计日志。

> 注意：卸载本身不可撤销，程序文件删掉就没了。面板里做了二次确认弹窗，但仍请只卸载你确实不要的应用。

## 面板内容

| 区域 | 说明 |
| --- | --- |
| 告警条 | 分区剩余 <5% / <15%、SSD 温度 ≥75°C、内存可用 <10% 时自动置顶提示 |
| CPU / 内存 | 实时占用、可用量、核心数与型号 |
| 磁盘读写 | 实时吞吐（MB/s）、3 分钟内峰值、趋势曲线 |
| 存储卷 | 每个分区的环形占用图、剩余空间、合计占用条 |
| 物理磁盘健康 | 型号、类型（SSD/HDD）、接口、容量、健康状态、温度表盘、磨损度、通电时长 |
| 内存占用 Top 6 | 按进程名合并后的工作集排名 |

## 技术实现

- `server.py`：Python 标准库 HTTP 服务 + `psutil` 秒级采样（CPU、内存、磁盘吞吐、分区、进程），零第三方框架。
- `collector_slow.ps1`：PowerShell 读物理磁盘的型号 / 健康 / 温度 / 磨损，**5 分钟一次**后台更新，不阻塞面板。
- `web/`：纯 HTML/CSS/Canvas 前端，2 秒轮询 `/api/snapshot`，无 CDN 依赖，可离线打开。

> 为什么不统一用 PowerShell：`Get-Counter` 在无控制台的隐藏进程中会挂死，`Get-PhysicalDisk` 单次耗时数秒。因此快数据走 psutil 原生调用，慢数据才交给 PowerShell。

## 接口

`GET /api/snapshot` 返回当前快照：

```json
{
  "data": {
    "ts": 1797242657545, "host": "YOUR-PC", "os": "Windows 10",
    "cpuName": "11th Gen Intel Core i5-1155G7", "cpuCores": 4, "cpuLoad": 95.2,
    "memTotal": 16952647680, "memFree": 283455488,
    "readBps": 18598437.4, "writeBps": 15249415.5, "uptime": 38383.4,
    "volumes": [{ "letter": "C:", "label": "系统", "fs": "NTFS", "total": 161062318080, "free": 246398976 }],
    "procs": [{ "name": "Doubao", "mem": 653930496 }],
    "disk": { "model": "SAMSUNG MZVLB512HBJQ-000L2", "mediaType": "SSD", "busType": "NVMe",
              "health": "Healthy", "temperature": 57, "wear": 0, "powerOnHours": null }
  },
  "age": 0.4, "diskError": null
}
```

## 可调参数

`server.py` 顶部：

- `PORT`：默认 8770
- `INTERVAL`：快数据采样间隔，默认 2 秒
- `SLOW_INTERVAL`：磁盘健康刷新间隔，默认 300 秒

## 依赖

- Python 3.9+，`pip install psutil`
- Windows 10/11（磁盘健康读取依赖 PowerShell 的 Storage 模块，需管理员权限才能拿到温度和磨损）
