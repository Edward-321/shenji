#!/usr/bin/env python3
"""
Ghost iOS 里程碑 1：最小 PySide6 入口。

目的：验证"CPython 3.15 iOS + 自建 PySide6 6.12.1 iOS wheel(minOS17) + Xcode 工程
+ ldid 签名 + 真机启动"这条管线端到端可用，再逐步替换为 Ghost 真实源码。

不做任何功能导入（wreq/libtorrent 等原生依赖另立阶段）。
"""

import sys

from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import __version__ as QT_VERSION, QT_VERSION_STR
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

APP_TITLE = "Ghost iOS"


def build_window() -> QMainWindow:
    """构造主窗口：标题 + 版本信息 + 一个可点击按钮（验证事件循环）。"""
    window = QMainWindow()
    window.setWindowTitle(APP_TITLE)
    window.resize(360, 240)

    layout = QVBoxLayout()
    layout.setContentsMargins(16, 16, 16, 16)

    for line in (
        APP_TITLE,
        f"PySide6 {PYSIDE_VERSION}",
        f"Qt {QT_VERSION_STR}",
    ):
        label = QLabel(line)
        layout.addWidget(label)

    button = QPushButton("Hello from iPhoneOS")
    button.clicked.connect(lambda: window.setWindowTitle(APP_TITLE + " · clicked"))
    layout.addWidget(button)

    container = QWidget()
    container.setLayout(layout)
    window.setCentralWidget(container)
    return window


def main() -> int:
    app = QApplication(sys.argv)
    window = build_window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())