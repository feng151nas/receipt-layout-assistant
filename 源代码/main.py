"""报销单排版助手 - 程序入口。

用法：
  报销单排版助手.exe                  启动桌面界面
  报销单排版助手.exe --self-test [目录] 无界面自检（输出 selfcheck 报告与样例 PDF）
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# 源码目录加入模块搜索路径，保证从任意工作目录启动都可导入
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _run_selftest_cli(args: list[str]) -> int:
    from receipt_layout.selftest import run_self_test

    out_dir = None
    if "--self-test" in args:
        idx = args.index("--self-test")
        if idx + 1 < len(args) and not args[idx + 1].startswith("--"):
            out_dir = args[idx + 1]
    ok, report = run_self_test(out_dir)
    stream = sys.stdout
    if stream is not None:
        try:
            stream.write(("SELFTEST OK\n" if ok else f"SELFTEST FAIL: {report.get('error')}\n"))
            stream.flush()
        except Exception:
            pass
    return 0 if ok else 1


def _set_windows_app_id() -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BaoXiaoLayout.ReceiptLayout.1")
    except Exception:
        pass


def main() -> int:
    args = sys.argv[1:]
    if "--self-test" in args:
        return _run_selftest_cli(args)

    _set_windows_app_id()

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication

    from receipt_layout.engine import APP_NAME, APP_VERSION
    from receipt_layout.main_window import MainWindow
    from receipt_layout.paths import app_icon_path
    from receipt_layout.theme import APP_STYLESHEET

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("BaoXiaoLayout")
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 9))

    icon_path = app_icon_path()
    icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
    app.setWindowIcon(icon)
    app.setStyleSheet(APP_STYLESHEET)

    win = MainWindow(icon)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())