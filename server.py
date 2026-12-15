"""存储监控台 · 本地服务

采集策略：
- 快数据（2s）：psutil 直接读 CPU / 内存 / 磁盘吞吐 / 分区 / 进程，全部原生调用，毫秒级；
- 慢数据（5min）：PowerShell 读物理磁盘型号、健康、温度、磨损，后台线程更新，绝不阻塞接口。

访问 http://127.0.0.1:8770/ 即可看到面板。
"""
import ctypes
import json
import os
import platform
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import psutil

import apps as apps_mod
import icons as icons_mod
import paths
import uninstaller

BASE = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = paths.resource("web")
SLOW_PS = paths.resource("collector_slow.ps1")
PORT = 8770
INTERVAL = 2.0
SLOW_INTERVAL = 300.0

POWERSHELL = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32\WindowsPowerShell\v1.0\powershell.exe"

_store = {
    "snapshot": None,      # 快照
    "snapshot_ts": 0.0,
    "disk": None,          # 物理磁盘慢数据
    "disk_ts": 0.0,
    "disk_error": None,
}
_lock = threading.Lock()

_last_io = None
_last_io_ts = None


def _volume_label(root):
    try:
        name = ctypes.create_unicode_buffer(261)
        fs = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(root), name, 261, None, None, None, fs, 261
        )
        return name.value if ok else ""
    except Exception:
        return ""


def _read_disk_slow():
    try:
        out = subprocess.run(
            [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", SLOW_PS],
            capture_output=True, timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        text = out.stdout.decode("utf-8", errors="replace").strip()
        if not text:
            raise RuntimeError((out.stderr.decode("utf-8", errors="replace") or "空输出")[:300])
        payload = json.loads(text[text.index("{"): text.rindex("}") + 1])
        with _lock:
            _store["disk"] = payload.get("disk")
            _store["disk_ts"] = time.time()
            _store["disk_error"] = None
    except Exception as exc:
        with _lock:
            _store["disk_error"] = str(exc)[:300]


def _slow_loop():
    _read_disk_slow()
    while True:
        time.sleep(SLOW_INTERVAL)
        _read_disk_slow()


def _fast_snapshot():
    global _last_io, _last_io_ts

    now = time.time()
    io = psutil.disk_io_counters()
    if io and _last_io and _last_io_ts:
        dt = max(now - _last_io_ts, 0.05)
        read_bps = max((io.read_bytes - _last_io.read_bytes) / dt, 0)
        write_bps = max((io.write_bytes - _last_io.write_bytes) / dt, 0)
    else:
        read_bps = write_bps = 0.0
    if io:
        _last_io, _last_io_ts = io, now

    mem = psutil.virtual_memory()

    volumes = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        volumes.append({
            "letter": part.device.rstrip("\\"),
            "label": _volume_label(part.mountpoint),
            "fs": part.fstype,
            "total": float(usage.total),
            "free": float(usage.free),
        })

    procs = []
    merged = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        info = p.info.get("memory_info")
        name = (p.info.get("name") or "?").replace(".exe", "")
        if info:
            merged[name] = merged.get(name, 0) + info.rss
    for name, rss in sorted(merged.items(), key=lambda kv: kv[1], reverse=True)[:6]:
        procs.append({"name": name, "mem": float(rss)})

    cpu_name = platform.processor() or "CPU"
    try:
        cpu_name = subprocess.run(
            ["wmic", "cpu", "get", "name"], capture_output=True, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.decode("utf-8", "replace").split("\n")[1].strip() or cpu_name
    except Exception:
        pass

    return {
        "ts": int(now * 1000),
        "host": socket.gethostname(),
        "os": f"{platform.system()} {platform.release()}",
        "cpuName": cpu_name,
        "cpuCores": psutil.cpu_count(logical=False) or psutil.cpu_count(),
        "cpuLoad": round(psutil.cpu_percent(interval=None), 1),
        "memTotal": float(mem.total),
        "memFree": float(mem.available),
        "readBps": read_bps,
        "writeBps": write_bps,
        "uptime": float(now - psutil.boot_time()),
        "volumes": volumes,
        "procs": procs,
    }


def _fast_loop():
    psutil.cpu_percent(interval=None)  # 预热，第一次调用会返回 0
    time.sleep(0.3)
    while True:
        snap = _fast_snapshot()
        with _lock:
            _store["snapshot"] = snap
            _store["snapshot_ts"] = time.time()
        time.sleep(INTERVAL)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _is_local(self):
        """只有 127.0.0.1 / ::1 的请求算本机；局域网过来的手机端一律只读"""
        host = (self.client_address[0] or "").split("%")[0]
        return host in ("127.0.0.1", "::1", "localhost")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/snapshot":
            with _lock:
                snap = _store["snapshot"]
                age = round(time.time() - _store["snapshot_ts"], 2) if _store["snapshot_ts"] else None
                disk = _store["disk"]
                disk_age = round(time.time() - _store["disk_ts"]) if _store["disk_ts"] else None
                disk_error = _store["disk_error"]
            if snap is not None and disk:
                snap = dict(snap, disk=dict(disk, age=disk_age))
            self._json({"data": snap, "age": age, "diskError": disk_error})
            return
        if path == "/api/apps":
            try:
                apps_list = apps_mod.list_apps()
                icons_mod.ensure(apps_list)
                self._json({"apps": apps_list})
            except Exception as exc:
                self._json({"apps": [], "error": str(exc)[:300]}, 500)
            return
        if path.startswith("/icons/"):
            name = os.path.basename(path)
            target = os.path.join(icons_mod.ICON_DIR, name)
            if os.path.isfile(target):
                with open(target, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "max-age=86400")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_response(404)
            self.end_headers()
            return
        if path.startswith("/api/batch/"):
            batch = uninstaller.get_batch(path.rsplit("/", 1)[-1])
            self._json({"batch": batch})
            return
        super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self._is_local():
            self._json({"error": "远程访问为只读：卸载与扫描只能在电脑本机操作"}, 403)
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}") if length else {}
        except Exception:
            body = {}

        if path == "/api/scan":
            app = next((a for a in apps_mod.list_apps() if a["id"] == body.get("id")), None)
            if not app:
                self._json({"error": "应用不存在"}, 404)
                return
            self._json({"app": app, "residue": apps_mod.scan_residue(app)})
            return

        if path == "/api/uninstall":
            ids = body.get("ids") or []
            if not ids:
                self._json({"error": "未选择应用"}, 400)
                return
            batch_id = uninstaller.submit(ids, bool(body.get("clean", True)))
            self._json({"batchId": batch_id})
            return

        self._json({"error": "not found"}, 404)

    def log_message(self, fmt, *args):
        pass


def start(port=PORT, wait_ready=True):
    """启动采集线程与 HTTP 服务，返回 (server, url)。供桌面程序直接调用。"""
    threading.Thread(target=_slow_loop, daemon=True).start()
    threading.Thread(target=_fast_loop, daemon=True).start()

    # 后台预热应用图标，首屏不至于一片字母
    def _warm_icons():
        try:
            icons_mod.ensure(apps_mod.list_apps())
        except Exception:
            pass

    threading.Thread(target=_warm_icons, daemon=True).start()

    if wait_ready:
        for _ in range(60):
            with _lock:
                if _store["snapshot"]:
                    break
            time.sleep(0.2)

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{port}/"


def main():
    server, url = start()
    print(f"存储监控台已启动: {url}")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
