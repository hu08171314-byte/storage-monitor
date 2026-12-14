"""已安装应用枚举 + 残留扫描（只读，不做任何删除）"""
import os
import re
import time
import winreg

import icons

UNINSTALL_ROOTS = [
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "HKLM"),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall", "HKLM32"),
    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "HKCU"),
]

HIVE_MAP = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKLM32": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}

SKIP_NAMES = {"lhkeyoimj9", "kb", "update", "hotfix"}

SYSTEM_PATTERNS = [
    (r"visual c\+\+|vc redist|redistributable", "运行库"),
    (r"\.net (framework|runtime|host|core)|asp\.net", "运行库"),
    (r"windows driver package|directx|windows sdk|wdk", "驱动/开发包"),
    (r"^update for |security update|hotfix|service pack|kb\d{6,}", "系统更新"),
    (r"microsoft edge$|microsoft edge update|webview2", "系统组件"),
    (r"microsoft update health|windows app runtime|visual studio installer", "系统组件"),
]


def classify_system(name):
    low = name.lower()
    for pattern, reason in SYSTEM_PATTERNS:
        if re.search(pattern, low):
            return reason
    return None

_env = os.environ
LOCALAPPDATA = _env.get("LOCALAPPDATA", "")
APPDATA = _env.get("APPDATA", "")
PROGRAMDATA = _env.get("ProgramData", r"C:\ProgramData")
PROGRAMFILES = _env.get("ProgramFiles", r"C:\Program Files")
PROGRAMFILES_X86 = _env.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
USERPROFILE = _env.get("USERPROFILE", "")


def _read_values(key):
    out = {}
    i = 0
    while True:
        try:
            name, value, _ = winreg.EnumValue(key, i)
        except OSError:
            break
        out[name] = value
        i += 1
    return out


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def name_token(display_name):
    """从显示名提取用于匹配残留目录的关键词：去掉括号、尾部版本号、架构标记"""
    s = re.sub(r"[\(（][^\)）]*[\)）]", " ", display_name).strip()
    s = re.sub(r"\b(x64|x86|64-bit|32-bit|64 位|32 位|amd64)\b", " ", s, flags=re.I).strip()
    # 循环剥离尾部版本号 / 年份，保留 "7-Zip" 这类名字里的数字
    while True:
        new = re.sub(r"[\s\-_]+v?\d+(\.\d+)*$", "", s, flags=re.I).strip()
        if new == s:
            break
        s = new
    s = re.sub(r"[^\w\u4e00-\u9fa5 \-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -_")
    return s or display_name.strip()


def shorten_token(token):
    """短关键词，仅用于宽松匹配"""
    words = [w for w in token.split() if len(w) >= 3]
    return words[-1] if words else token


def _clean_icon_path(raw):
    if not raw:
        return None
    p = raw.strip().strip('"')
    if "," in p:
        p = p.rsplit(",", 1)[0].strip().strip('"')
    try:
        p = os.path.expandvars(p)
    except Exception:
        return None
    return p if os.path.isfile(p) else None


def _exe_from_cmd(cmd):
    cmd = (cmd or "").strip()
    if not cmd:
        return None
    exe = cmd.split('"')[1] if cmd.startswith('"') else cmd.split(" ")[0]
    exe = os.path.expandvars(exe)
    return exe if os.path.isfile(exe) else None


def _main_exe(install_dir, token):
    """安装目录里挑一个最有代表性的 exe（优先名字匹配，其次体积最大）"""
    if not install_dir or not os.path.isdir(install_dir):
        return None
    best = None
    try:
        for f in os.listdir(install_dir):
            if not f.lower().endswith(".exe"):
                continue
            full = os.path.join(install_dir, f)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            score = size + (10 ** 9 if token and token.lower().replace(" ", "") in f.lower().replace(" ", "") else 0)
            if best is None or score > best[0]:
                best = (score, full)
    except OSError:
        return None
    return best[1] if best else None


def resolve_icon_source(app):
    for candidate in (
        _clean_icon_path(app.get("displayIcon")),
        _exe_from_cmd(app.get("quietUninstallString")),
        _exe_from_cmd(app.get("uninstallString")),
        _main_exe(app.get("installLocation"), name_token(app["name"]).replace(" ", "")),
    ):
        if candidate:
            return candidate
    return None


def list_apps():
    apps = []
    seen = set()
    for hive, path, tag in UNINSTALL_ROOTS:
        try:
            root = winreg.OpenKey(hive, path)
        except OSError:
            continue
        sub_count = winreg.QueryInfoKey(root)[0]
        for i in range(sub_count):
            try:
                sub_name = winreg.EnumKey(root, i)
                sub = winreg.OpenKey(root, sub_name)
            except OSError:
                continue
            try:
                v = _read_values(sub)
            finally:
                sub.Close()

            display = (v.get("DisplayName") or "").strip()
            if not display:
                continue
            if _int(v.get("SystemComponent")) == 1 or v.get("ParentKeyName"):
                continue
            if (v.get("ReleaseType") or "").lower() in ("update", "hotfix", "security update"):
                continue

            app_id = f"{tag}|{sub_name}"
            if app_id in seen:
                continue
            seen.add(app_id)

            apps.append({
                "id": app_id,
                "name": display,
                "version": v.get("DisplayVersion") or "",
                "publisher": v.get("Publisher") or "",
                "size": _int(v.get("EstimatedSize")) * 1024,
                "installLocation": (v.get("InstallLocation") or "").strip().strip('"'),
                "uninstallString": v.get("UninstallString") or "",
                "quietUninstallString": v.get("QuietUninstallString") or "",
                "isMsi": _int(v.get("WindowsInstaller")) == 1,
                "regKey": f"{tag}|{path}\\{sub_name}",
                "system": classify_system(display),
                "displayIcon": (v.get("DisplayIcon") or "").strip(),
            })

    apps.sort(key=lambda a: a["name"].lower())

    for a in apps:
        a["iconSource"] = resolve_icon_source(a)
        a["icon"] = icons.url_for(a["iconSource"])

    return apps


def _existing(path):
    return bool(path) and os.path.isdir(path) and os.path.exists(path)


def _dir_size(path, limit_files=8000, deadline=None):
    """统计目录体积；文件过多或超时提前收手，避免扫描一个大目录卡几十秒"""
    total = 0
    count = 0
    truncated = False
    for root, _dirs, files in os.walk(path, onerror=lambda e: None):
        for f in files:
            count += 1
            if count > limit_files:
                return total, count, True
            if deadline and count % 200 == 0 and time.time() > deadline:
                return total, count, True
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total, count, truncated


def _candidate_dirs(app):
    token = name_token(app["name"])
    names = {token} if len(token) >= 3 else set()

    install = (app["installLocation"] or "").rstrip("\\")
    dirs = []
    if _existing(install):
        dirs.append(("安装目录", install))

    for base, label in ((LOCALAPPDATA, "用户缓存"), (APPDATA, "用户数据"),
                        (PROGRAMDATA, "公共数据"), (LOCALAPPDATA + r"\Programs", "用户程序目录"),
                        (PROGRAMFILES, "Program Files"), (PROGRAMFILES_X86, "Program Files (x86)")):
        if not base:
            continue
        for n in names:
            p = os.path.join(base, n)
            if _existing(p) and p.lower() != install.lower():
                dirs.append((label, p))

    uniq, seen = [], set()
    for label, p in dirs:
        k = p.lower().rstrip("\\")
        if k in seen:
            continue
        seen.add(k)
        uniq.append((label, p))
    return uniq


def _candidate_shortcuts(app):
    """只在开始菜单（两层内）和桌面（一层）找快捷方式，避免全盘遍历"""
    token = name_token(app["name"]).lower()
    keys = {token} if len(token) >= 3 else set()
    found = []
    roots = [
        (os.path.join(APPDATA, r"Microsoft\Windows\Start Menu\Programs"), 2),
        (os.path.join(PROGRAMDATA, r"Microsoft\Windows\Start Menu\Programs"), 2),
        (os.path.join(USERPROFILE, "Desktop"), 1),
    ]
    budget = 4000
    for root, max_depth in roots:
        if not os.path.isdir(root):
            continue
        base_depth = root.rstrip("\\").count("\\")
        try:
            for cur, dirs, files in os.walk(root):
                if cur.count("\\") - base_depth >= max_depth:
                    dirs[:] = []
                budget -= len(dirs) + len(files)
                if budget <= 0:
                    return found
                for f in files:
                    if not f.lower().endswith(".lnk"):
                        continue
                    name = f[:-4].lower()
                    if any(k in name for k in keys):
                        found.append(os.path.join(cur, f))
        except OSError:
            continue
    return found


def scan_residue(app):
    """只读扫描：返回卸载后应当清理的目录、快捷方式，以及卸载注册表键"""
    deadline = time.time() + 8
    dirs = []
    for label, path in _candidate_dirs(app):
        size, files, truncated = _dir_size(path, deadline=deadline)
        dirs.append({"kind": "dir", "label": label, "path": path, "size": size,
                     "files": files, "partial": truncated})

    shortcuts = [{"kind": "file", "label": "快捷方式", "path": p, "size": 0, "files": 1}
                 for p in _candidate_shortcuts(app)]

    regs = []
    if app.get("regKey"):
        regs.append({"kind": "reg", "label": "卸载项", "path": app["regKey"]})

    total = sum(d["size"] for d in dirs) + sum(s["size"] for s in shortcuts)
    return {"dirs": dirs, "shortcuts": shortcuts, "registry": regs, "totalSize": total}
