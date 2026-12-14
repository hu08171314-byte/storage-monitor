"""存储监控台 · 桌面程序入口

双击后：拉起本地服务 → 打开原生窗口（pywebview，失败则退回 Edge 应用窗口）。
文档见 README.md
"""
import os
import subprocess
import sys
import time
import urllib.request

import paths

PORT = 8770
URL = f"http://127.0.0.1:{PORT}/"
PROBE = URL + "api/snapshot"


def server_alive(timeout=1.2):
    try:
        with urllib.request.urlopen(PROBE, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def wait_alive(seconds=25):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if server_alive(0.8):
            return True
        time.sleep(0.3)
    return False


def edge_path():
    candidates = [
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     r"Microsoft\Edge\Application\msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                     r"Microsoft\Edge\Application\msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                     r"Google\Chrome\Application\chrome.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     r"Google\Chrome\Application\chrome.exe"),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def run_window():
    """优先原生窗口，退回浏览器应用模式"""
    start_url = URL + "uninstall.html" if "--uninstall" in sys.argv else URL
    try:
        import webview
        win = webview.create_window(
            "存储监控台", start_url, width=1600, height=1000,
            min_size=(1024, 640), background_color="#070b10",
            text_select=False,
        )
        # 启动后直接最大化：不同屏幕缩放比例下都不至于把面板挤变形
        webview.start(win.maximize)
        return
    except Exception:
        pass

    exe = edge_path()
    if not exe:
        import webbrowser
        webbrowser.open(URL)
        # 没有可用浏览器时保持进程存活，避免服务立刻退出
        while True:
            time.sleep(3600)

    profile = paths.data_dir("browser-profile")
    proc = subprocess.Popen([
        exe, f"--app={start_url}", f"--user-data-dir={profile}",
        "--window-size=1600,1000", "--start-maximized", "--no-first-run",
        "--no-default-browser-check", "--disable-features=Translate",
    ])
    proc.wait()


def main():
    if "--no-window" in sys.argv:
        import server
        server.start()
        while True:
            time.sleep(3600)

    if not server_alive():
        try:
            import server
            server.start()
        except OSError:
            pass  # 端口被占用时，直接连已有服务
        wait_alive()

    run_window()


if __name__ == "__main__":
    main()
