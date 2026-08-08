"""PC-Monitor —— Windows 性能监控悬浮窗小工具

功能：实时显示 CPU / 内存 / GPU / 显存 / 温度 / 功耗 / FPS / 网速 / 磁盘
形态：透明置顶悬浮窗 + 系统托盘图标，后台常驻运行

用法：
    python main.py            # 正常启动
    python main.py --selftest # 运行自检（采集一次数据并打印，用于验证环境）
"""

from __future__ import annotations

import sys
import threading
import time


def _get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        import os
        return os.path.dirname(sys.executable)
    return "."


def _selftest() -> None:
    """自检：验证依赖与硬件读取是否正常。"""
    print("=== PC-Monitor 自检 ===")
    try:
        import psutil
        print(f"[OK] psutil {psutil.__version__}")
    except ImportError as e:
        print(f"[X] psutil 缺失: {e}")
    try:
        import pynvml
        pynvml.nvmlInit()
        n = pynvml.nvmlDeviceGetCount()
        print(f"[OK] pynvml / NVML，检测到 {n} 块 NVIDIA 显卡")
        if n:
            h = pynvml.nvmlDeviceGetHandleByIndex(0)
            name = pynvml.nvmlDeviceGetName(h)
            if isinstance(name, bytes):
                name = name.decode("utf-8", "ignore")
            print(f"     显卡: {name}")
    except ImportError:
        print("[X] pynvml 缺失")
    except Exception as e:
        print(f"[!] NVML 初始化失败（不影响 CPU/内存显示）: {e}")

    from core.fps import find_presentmon
    pm = find_presentmon()
    print(f"{'[OK]' if pm else '[X]'} PresentMon: {pm or '未找到'}")

    from core.hardware import SystemMonitor
    m = SystemMonitor()
    s = m._collect()
    print("\n--- 一次采样 ---")
    print(f"CPU  {s.cpu_percent:.1f}%  {s.cpu_freq_mhz:.0f}MHz")
    print(f"MEM  {s.mem_percent:.1f}%  {s.mem_used_gb:.1f}/{s.mem_total_gb:.1f}G")
    g = s.gpu
    if g.present:
        print(f"GPU  {g.name}")
        print(f"     使用率 {g.util:.0f}% | 显存 {g.mem_used_mb/1024:.1f}/{g.mem_total_mb/1024:.1f}G | "
              f"温度 {g.temp_c:.0f}°C | 功耗 {g.power_w:.0f}W | 频率 {g.clock_mhz:.0f}MHz")
    else:
        print(f"GPU  {g.error or '未检测到 NVIDIA 显卡'}")
    print("\n自检完成。")


def _ensure_admin() -> None:
    """FPS 采集（ETW）需要 Performance Log Users 组成员或管理员权限。

    若当前不是管理员：先静默尝试把当前用户加入 Performance Log Users 组；
    然后通过 UAC 以管理员身份重启自身（首次运行时弹一次确认框）。
    传 --no-admin 可跳过（FPS 不可用，其余功能正常）。
    """
    import ctypes
    import os
    import subprocess

    if "--no-admin" in sys.argv or "--elevated" in sys.argv:
        return  # --no-admin 跳过；--elevated 为提权后的实例

    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return
    if is_admin:
        return

    # 静默加入组（不弹 UAC；新权限需下次登录生效，但管理员重启后本会话可用）
    try:
        subprocess.run(
            ["net", "localgroup", "Performance Log Users",
             os.environ.get("USERNAME", ""), "/add"],
            capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
    except Exception:
        pass

    # 以管理员身份重启（打包后 exe 直接重启自身；源码运行时重启 python + main.py）
    try:
        if getattr(sys, "frozen", False):
            exe, params = sys.executable, "--elevated"
        else:
            exe = sys.executable
            params = f'"{os.path.abspath(__file__)}" --elevated'
        ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
    except Exception:
        return
    sys.exit(0)


def main() -> None:
    if "--selftest" in sys.argv:
        _selftest()
        return

    _ensure_admin()

    from core.hardware import SystemMonitor
    from core.fps import FpsMonitor, enable_performance_log_users_group
    from ui.overlay import OverlayWindow
    from ui.tray import TrayIcon

    import os, traceback
    _log_path = os.path.join(_get_base_dir(), "pc-monitor.log")
    def _log(msg: str) -> None:
        try:
            with open(_log_path, "a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        except Exception:
            pass

    _log("=== 启动 ===")
    monitor = SystemMonitor(interval=1.0)
    monitor.start()
    _log("monitor started")

    fps = FpsMonitor(interval=1.5, log_callback=_log)
    fps.start()
    _log("fps started")

    # ---- 悬浮窗与托盘回调（由 tkinter / pystray 线程调用） ----------------
    app_state = {"visible": True, "quitting": False}

    def on_show_hide() -> None:
        if app_state["visible"]:
            overlay._hide()
        else:
            overlay.show()
        app_state["visible"] = not app_state["visible"]

    def on_fix_perms() -> None:
        def _run() -> None:
            ok = enable_performance_log_users_group()
            print("权限修复结果:", "成功" if ok else "失败（需以管理员身份运行本工具）")
        threading.Thread(target=_run, daemon=True).start()

    def on_exit() -> None:
        app_state["quitting"] = True
        try:
            tray.stop()
        except Exception:
            pass
        try:
            monitor.stop()
            fps.stop()
        except Exception:
            pass
        try:
            overlay.root.quit()
        except Exception:
            pass
        sys.exit(0)

    overlay = OverlayWindow(on_exit=on_exit, on_hide=lambda: None)
    _log("overlay created")
    tray = TrayIcon(on_show=on_show_hide, on_hide=on_show_hide,
                    on_exit=on_exit, on_fix_perms=on_fix_perms)
    tray.start()
    _log("tray started")

    # ---- 主刷新循环（tkinter 定时器） -------------------------------------
    def tick() -> None:
        if app_state["quitting"]:
            return
        try:
            snap = monitor.get_snapshot()
            snap.fps = fps.fps
            # 状态行文案
            status_parts = []
            gpu_ok = snap.gpu.present
            fs = fps.status
            fps_txt = {"running": "OK", "starting": "启动中", "denied": "权限不足",
                       "missing": "未找到工具", "off": "--"}.get(fs, fs)
            status_parts.append(f"FPS {fps_txt}")
            if not gpu_ok:
                status_parts.append("GPU N/A")
            status_parts.append(f"进程 {snap.proc_count}")
            status_parts.append(f"运行 {snap.uptime_h:.1f}h")
            snap.status_txt = " | ".join(status_parts)

            overlay.refresh(snap.to_dict())
            # 托盘菜单状态
            tray_fps_status = {"denied": "权限不足（点下方修复）",
                               "missing": "未找到 PresentMon",
                               "running": "运行中",
                               "starting": "启动中"}.get(fs, fs)
            tray.update(fps_status=tray_fps_status, gpu_ok=gpu_ok)
        except Exception:
            _log("tick error:\n" + traceback.format_exc())

        overlay.root.after(500, tick)

    overlay.root.after(200, tick)
    _log("entering mainloop")
    try:
        overlay.run()
    except KeyboardInterrupt:
        on_exit()
    _log("mainloop exited")


if __name__ == "__main__":
    main()
