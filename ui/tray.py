"""系统托盘图标（pystray 实现），提供后台常驻入口。"""

from __future__ import annotations

import threading

import pystray
from PIL import Image

from ui.icons import make_tray_icon


class TrayIcon:
    """托盘图标。回调均在 pystray 线程中触发。"""

    def __init__(self, on_show=None, on_hide=None, on_exit=None, on_fix_perms=None) -> None:
        self.icon = pystray.Icon(
            "pc-monitor",
            make_tray_icon(64),
            "PC-Monitor 性能悬浮窗",
        )
        self._on_show = on_show
        self._on_hide = on_hide
        self._on_exit = on_exit
        self._on_fix_perms = on_fix_perms
        self._last_menu_key: tuple[str, ...] | None = None

    def _build_menu(self, fps_status: str = "", gpu_ok: bool = False) -> pystray.Menu:
        items: list[pystray.MenuItem] = [
            pystray.MenuItem("显示 / 隐藏悬浮窗", self._on_show, default=True),
            pystray.MenuItem("--", None, enabled=False),
            pystray.MenuItem(
                f"FPS 采集: {fps_status}" if fps_status else "FPS 采集: 初始化中",
                None, enabled=False),
            pystray.MenuItem("修复 FPS 权限（需管理员）", self._on_fix_perms),
            pystray.MenuItem("--", None, enabled=False),
            pystray.MenuItem("退出", self._on_exit),
        ]
        return pystray.Menu(*items)

    def start(self) -> None:
        self.icon.menu = self._build_menu()
        self.icon.run_detached()

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:
            pass

    def update(self, fps_status: str = "", gpu_ok: bool = False) -> None:
        """刷新菜单文本（仅在状态变化时重建菜单，避免频繁重建）。"""
        key = (fps_status, gpu_ok)
        if key == self._last_menu_key:
            return
        self._last_menu_key = key
        try:
            self.icon.menu = self._build_menu(fps_status, gpu_ok)
        except Exception:
            pass
