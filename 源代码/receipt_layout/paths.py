"""资源路径定位：兼容源码运行与 PyInstaller 单文件打包。"""
from __future__ import annotations

import sys
from pathlib import Path


def resource_path(relative: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(getattr(sys, "_MEIPASS"))
    else:
        base = Path(__file__).resolve().parents[1]
    return base / relative


def app_icon_path() -> Path:
    ico = resource_path("assets/app.ico")
    if ico.exists():
        return ico
    return resource_path("assets/app_icon.png")