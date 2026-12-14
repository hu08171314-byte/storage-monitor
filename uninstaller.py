"""批量卸载 + 残留清理执行器

安全策略：
- 只删 apps.scan_residue 扫出来的路径，且必须是"目录/文件真实存在"
- 关键系统目录、盘符根目录、用户目录根、Program Files 根一律拒绝
- 注册表删除前先 reg export 备份到 backups/，所有动作写进 logs/ 审计日志
"""
import json
import os
import shutil
import subprocess
import threading
import time
import uuid
import winreg

import psutil

import apps as apps_mod
import paths

BACKUP_DIR = paths.data_dir("backups")
LOG_DIR = paths.data_dir("logs")

PROTECTED = {
    os.path.abspath(p).lower().rstrip("\\")
    for p in filter(None, [
        os.environ.get("SystemRoot", r"C:\Windows"),
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("ProgramData", r"C:\ProgramData"),
        os.environ.get("LOCALAPPDATA", ""),
        os.environ.get("APPDATA", ""),
        os.environ.get("USERPROFILE", ""),
        os.environ.get("PUBLIC", r"C:\Users\Public"),
    ])
}
_UP = os.path.abspath(os.environ.get("USERPROFILE", "")).lower()
PROTECTED_PREFIX = tuple(p for p in (
    os.path.abspath(os.environ.get("SystemRoot", r"C:\Windows")).lower() + "\\",
    (_UP + "\\appdata\\local\\microsoft\\windows\\") if _UP else "",
    (_UP + "\\appdata\\roaming\\microsoft\\windows\\") if _UP else "",
) if p)

_batches = {}
_lock = threading.Lock()


def _log(job, msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    with _lock:
        job["steps"].append(line)


def _unsafe(path):
    p = os.path.abspath(path).lower().rstrip("\\")
    if p in PROTECTED:
        return True
    if any(p.startswith(pre) for pre in PROTECTED_PREFIX):
        return True
    parts = [x for x in p.split("\\") if x]
    if len(parts) <= 2:            # C:\, C:\xxx 一律不动
        return True
    return False


def _quiet_command(app):
    quiet = app.get("quietUninstallString") or ""
    raw = app.get("uninstallString") or ""
    cmd = quiet or raw
    if not cmd:
        return None, "无卸载命令"

    low = cmd.lower()
    if "msiexec" in low:
        if "/x" in low or "/i" in low:
            flag = "/x" if "/x" in low else "/i"
            guid = cmd.split(flag)[-1].strip().strip('"').split()[0].strip('{}')
            return f'msiexec.exe {flag} {{{guid}}} /qn /norestart', "MSI 静默"
        return cmd, "MSI 原始命令"
    if quiet:
        return cmd, "自带静默参数"

    exe = cmd.split('"')[1] if cmd.startswith('"') else cmd.split(" ")[0]
    exe_low = exe.lower()
    if exe_low.endswith("unins000.exe") or "unins" in exe_low:
        return f'"{exe}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART', "Inno Setup 静默"
    if "uninstall" in exe_low or "uninst" in exe_low:
        return cmd + " /S", "NSIS 静默"
    return cmd, "可能需要手动确认"


def _kill_processes(job, install_location):
    if not install_location or not os.path.isdir(install_location):
        return
    root = os.path.abspath(install_location).lower()
    killed = 0
    for p in psutil.process_iter(["pid", "exe"]):
        try:
            exe = p.info.get("exe") or ""
            if exe and exe.lower().startswith(root):
                p.terminate()
                killed += 1
        except (psutil.Error, OSError):
            pass
    if killed:
        time.sleep(1.5)
        _log(job, f"结束占用进程 {killed} 个")


def _backup_reg(app):
    tag, subkey = app["regKey"].split("|", 1)
    hive = {"HKLM": "HKLM", "HKLM32": "HKLM", "HKCU": "HKCU"}[tag]
    target = f"{hive}\\{subkey}"
    out = os.path.join(BACKUP_DIR, f"{time.strftime('%Y%m%d-%H%M%S')}-{app['id'].replace('|', '_').replace(chr(92), '_')[:60]}.reg")
    try:
        subprocess.run(["reg", "export", target, out, "/y"], capture_output=True, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return out if os.path.exists(out) else None
    except Exception:
        return None


def _delete_reg(app):
    tag, subkey = app["regKey"].split("|", 1)
    hive = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKLM32": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}[tag]
    view = winreg.KEY_WOW64_32KEY if tag == "HKLM32" else winreg.KEY_WOW64_64KEY

    def rec_open(path):
        return winreg.OpenKey(hive, path, 0, winreg.KEY_ALL_ACCESS | view)

    def delete_tree(path):
        try:
            key = rec_open(path)
        except OSError:
            return False
        subs = []
        i = 0
        while True:
            try:
                subs.append(winreg.EnumKey(key, i))
                i += 1
            except OSError:
                break
        key.Close()
        for s in subs:
            delete_tree(f"{path}\\{s}")
        try:
            winreg.DeleteKey(hive, path)
            return True
        except OSError:
            return False

    try:
        return delete_tree(subkey)
    except OSError:
        return False


def _remove_path(job, path):
    if _unsafe(path) or not os.path.exists(path):
        return False, "已跳过（不存在或受保护）"
    try:
        if os.path.isdir(path):
            shutil.rmtree(path, onerror=lambda f, p, e: os.chmod(p, 0o777) or shutil.rmtree(p, ignore_errors=True))
        else:
            os.remove(path)
        return True, "已删除"
    except Exception as exc:
        return False, f"失败：{exc}"


def _run_uninstall(job, app):
    cmd, mode = _quiet_command(app)
    if not cmd:
        _log(job, "未找到卸载命令，跳过")
        return False
    _log(job, f"执行卸载（{mode}）")
    try:
        proc = subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            code = proc.wait(timeout=600)
        except subprocess.TimeoutExpired:
            proc.kill()
            _log(job, "卸载程序超时，已终止")
            return False
        _log(job, f"卸载进程退出码 {code}")
        return True
    except Exception as exc:
        _log(job, f"卸载命令失败：{exc}")
        return False


def run_batch(batch, app_ids, do_clean):
    for app_id in app_ids:
        app = _APPS_CACHE.get(app_id)
        if not app:
            continue
        job = {"id": f"{batch['id']}-{len(batch['items']) + 1}", "appId": app_id, "name": app["name"],
               "status": "running", "steps": [], "started": time.time(), "ended": None, "freed": 0}
        with _lock:
            batch["items"].append(job)
            batch["current"] = job["id"]

        _log(job, f"开始处理 {app['name']}")
        _kill_processes(job, app.get("installLocation"))
        _run_uninstall(job, app)
        time.sleep(2.5)

        residue = apps_mod.scan_residue(app)
        _log(job, f"扫描残留：{len(residue['dirs'])} 个目录 / {len(residue['shortcuts'])} 个快捷方式")

        freed = 0
        if do_clean:
            backup = _backup_reg(app)
            _log(job, f"注册表已备份：{os.path.basename(backup)}" if backup else "注册表备份失败（继续清理）")

            for item in residue["dirs"] + residue["shortcuts"]:
                ok, msg = _remove_path(job, item["path"])
                if ok:
                    freed += item.get("size", 0)
                _log(job, f"{item['path']} → {msg}")

            if _delete_reg(app):
                _log(job, "卸载注册表项已删除")
            else:
                _log(job, "卸载注册表项未删除（可能已被卸载程序移除）")

        job["freed"] = freed
        job["status"] = "done"
        job["ended"] = time.time()
        _log(job, f"完成，释放 {freed / 1048576:.1f} MB")
        _write_report(job)

    batch["status"] = "done"
    batch["ended"] = time.time()


def _write_report(job):
    path = os.path.join(LOG_DIR, f"{time.strftime('%Y%m%d-%H%M%S')}-{job['appId'].replace('|', '_').replace(chr(92), '_')[:40]}.log")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"应用：{job['name']}\nID：{job['appId']}\n释放空间：{job['freed'] / 1048576:.1f} MB\n\n")
            f.write("\n".join(job["steps"]))
    except Exception:
        pass


_APPS_CACHE = {}


def refresh_cache():
    global _APPS_CACHE
    _APPS_CACHE = {a["id"]: a for a in apps_mod.list_apps()}
    return _APPS_CACHE


def submit(app_ids, do_clean=True):
    refresh_cache()
    batch = {"id": uuid.uuid4().hex[:10], "status": "running", "items": [], "current": None,
             "total": len(app_ids), "started": time.time(), "ended": None}
    with _lock:
        _batches[batch["id"]] = batch
    threading.Thread(target=run_batch, args=(batch, list(app_ids), do_clean), daemon=True).start()
    return batch["id"]


def get_batch(batch_id):
    with _lock:
        return _batches.get(batch_id)
