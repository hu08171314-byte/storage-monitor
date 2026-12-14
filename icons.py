"""应用图标提取与缓存：把 exe/ico 里的图标导出为 PNG，供页面直接引用"""
import hashlib
import json
import os
import subprocess
import threading
import time
import uuid

import paths

ICON_DIR = paths.data_dir("icons")
SCRIPT = paths.resource("extract_icons.ps1")
POWERSHELL = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32\WindowsPowerShell\v1.0\powershell.exe"

_lock = threading.Lock()
_running = False


def key_for(source):
    return hashlib.sha1(source.lower().encode("utf-8", "ignore")).hexdigest()[:16]


def url_for(source):
    if not source:
        return None
    name = key_for(source) + ".png"
    if os.path.exists(os.path.join(ICON_DIR, name)):
        return "/icons/" + name
    return None


def _batch(items):
    """items: [(key, source)]"""
    if not items:
        return
    payload = [{"id": k, "src": s} for k, s in items]
    tmp = os.path.join(ICON_DIR, f"_todo_{os.getpid()}_{uuid.uuid4().hex[:6]}.json")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    try:
        subprocess.run(
            [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", SCRIPT, "-Manifest", tmp, "-OutDir", ICON_DIR],
            capture_output=True, timeout=600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def ensure(apps):
    """后台补全缺失图标；同一时间只跑一个批次"""
    global _running
    with _lock:
        if _running:
            return
        missing = []
        for a in apps:
            src = (a.get("iconSource") or "").strip()
            if not src:
                continue
            k = key_for(src)
            if not os.path.exists(os.path.join(ICON_DIR, k + ".png")):
                missing.append((k, src))
        if not missing:
            return
        _running = True

    def worker():
        global _running
        try:
            # 单批过大时分段执行，避免单次进程跑太久
            for i in range(0, len(missing), 40):
                _batch(missing[i:i + 40])
        finally:
            with _lock:
                _running = False

    threading.Thread(target=worker, daemon=True).start()
