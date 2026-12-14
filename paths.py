"""路径解析：兼容源码运行与 PyInstaller 打包后的单文件运行"""
import os
import sys

FROZEN = bool(getattr(sys, "frozen", False))
RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if FROZEN else os.path.dirname(os.path.abspath(__file__))


def resource(*parts):
    """只读资源（web/、*.ps1）：打包后在临时解压目录"""
    return os.path.join(RESOURCE_DIR, *parts)


def data_dir(*parts):
    """可写数据（icons/、logs/、backups/）：固定在 %LOCALAPPDATA%\\StorageMonitor"""
    base = os.path.join(os.environ.get("LOCALAPPDATA") or APP_DIR, "StorageMonitor")
    path = os.path.join(base, *parts) if parts else base
    os.makedirs(path, exist_ok=True)
    return path
