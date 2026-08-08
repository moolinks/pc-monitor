"""FPS 帧率采集模块（基于 Intel PresentMon 2.x）

设计说明：
- PresentMon 是业界标准的帧时间采集工具（CapFrameX 等均基于其底层）。
- 采用 --v1_metrics 输出格式（含 Fps 列）或 v2 格式（MsBetweenPresents 换算），
  使用 --output_stdout 实时输出 CSV，并保留每行 ProcessID 用于前台进程过滤。
- 后台启动一次 PresentMon（不限定进程 = 捕获所有），维护 {pid: fps} 映射，
  按当前前台窗口 PID 取值。前台切换无需重启子进程，更稳定。
- 权限不足（ETW 被拒）时优雅降级：FPS 显示 "--"，其他功能不受影响。
"""

from __future__ import annotations

import ctypes
import csv
import io
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


def get_foreground_pid() -> int:
    """获取当前前台窗口所属进程 PID（无窗口环境返回 0）。"""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return 0
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def find_presentmon() -> str:
    """定位 PresentMon.exe：优先 exe 同目录，其次 bin/ 子目录，最后 PATH。"""
    candidates: list[str] = []
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
        candidates.extend([
            base / "PresentMon.exe",
            base / "bin" / "PresentMon.exe",
        ])
    else:
        here = Path(__file__).resolve().parent.parent
        candidates.extend([
            here / "bin" / "PresentMon.exe",
            here / "PresentMon.exe",
        ])
    for c in candidates:
        if c.is_file():
            return str(c)
    found = shutil.which("PresentMon")
    return found or ""


class FpsMonitor:
    """PresentMon 封装：后台采集所有进程帧率，按前台 PID 过滤。"""

    def __init__(self, presentmon_path: str = "", interval: float = 1.0,
                 log_callback=None) -> None:
        self.exe = presentmon_path or find_presentmon()
        self.interval = interval
        self.log_cb = log_callback
        self._proc: subprocess.Popen | None = None
        self._fps_map: dict[int, float] = {}   # pid -> fps
        self._fps: float | None = None         # 当前前台进程 fps
        self._col_idx = {"pid": None, "fps": None, "app": None}
        self._error: str = ""
        self._lock = threading.Lock()
        self._running = False
        self._status = "off"  # off / starting / running / denied / missing

    @property
    def fps(self) -> float | None:
        with self._lock:
            return self._fps

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    @property
    def error(self) -> str:
        with self._lock:
            return self._error

    # ---- 生命周期 ---------------------------------------------------------
    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._start_proc()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        self._stop_proc()

    def _loop(self) -> None:
        while self._running:
            try:
                pid = get_foreground_pid()
                if pid:
                    fps = self._fps_map.get(pid)
                    if fps is not None:
                        with self._lock:
                            self._fps = fps
                    # 进程结束后清理其映射
                    for key in [k for k in self._fps_map if k != pid]:
                        if not self._pid_alive(key):
                            self._fps_map.pop(key, None)
            except Exception:
                pass
            time.sleep(self.interval)

    @staticmethod
    def _pid_alive(pid: int) -> bool:
        try:
            import psutil
            return psutil.pid_exists(pid)
        except Exception:
            return True

    # ---- PresentMon 子进程 ------------------------------------------------
    def _start_proc(self) -> None:
        self._stop_proc()
        if not self.exe or not os.path.isfile(self.exe):
            self._set_state("missing")
            self._log(f"PresentMon 未找到: {self.exe}")
            return
        self._set_state("starting")
        self._log(f"启动 PresentMon: {os.path.basename(self.exe)}")
        try:
            args = [
                self.exe,
                "--v1_metrics",          # 输出含 Fps 列
                "--output_stdout",       # 实时 CSV 到 stdout
                "--no_console_stats",    # 纯净 CSV，不带控制台统计
                "--session_name", "pcmon",
                "--stop_existing_session",
            ]
            self._proc = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
            )
            threading.Thread(target=self._read_stdout, daemon=True).start()
            threading.Thread(target=self._read_stderr, daemon=True).start()
        except Exception as exc:
            self._set_state("error", str(exc))
            self._log(f"PresentMon 启动异常: {exc}")

    def _stop_proc(self) -> None:
        if self._proc:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
        with self._lock:
            self._fps_map.clear()
            self._fps = None
            self._col_idx = {"pid": None, "fps": None, "app": None}

    # ---- CSV 解析 ---------------------------------------------------------
    def _read_stdout(self) -> None:
        proc = self._proc
        if not proc or not proc.stdout:
            return
        buf = ""
        try:
            for raw in proc.stdout:
                buf += raw.decode("utf-8", "ignore")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if line:
                        self._parse_line(line)
        except Exception:
            pass

    def _parse_line(self, line: str) -> None:
        # 表头：定位列
        low = line.lower()
        if "processid" in low or "application" in low and "swapchain" not in low:
            if self._col_idx["pid"] is None:
                try:
                    reader = csv.reader([line])
                    header = next(reader)
                    hmap = {h.strip().lower(): i for i, h in enumerate(header)}
                    self._col_idx["pid"] = hmap.get("processid")
                    self._col_idx["fps"] = hmap.get("fps") or hmap.get("fps")
                    self._col_idx["app"] = hmap.get("application")
                    # 若 v2 格式（无 Fps 列），记录 MsBetweenPresents 列
                    self._col_idx["ms_present"] = hmap.get("msbetweenpresents")
                    self._set_state("running")
                    self._log(f"CSV 表头: {', '.join(header[:12])}...")
                except Exception:
                    pass
            return

        if self._col_idx["pid"] is None:
            return

        try:
            fields = next(csv.reader([line]))
            pid = int(fields[self._col_idx["pid"]]) if self._col_idx["pid"] is not None and len(fields) > self._col_idx["pid"] else None
            if pid is None:
                return
            fps = None
            if self._col_idx["fps"] is not None and len(fields) > self._col_idx["fps"]:
                try:
                    fps = float(fields[self._col_idx["fps"]])
                except (ValueError, IndexError):
                    pass
            if fps is None and self._col_idx.get("ms_present") is not None and len(fields) > self._col_idx["ms_present"]:
                try:
                    ms = float(fields[self._col_idx["ms_present"]])
                    if ms > 0:
                        fps = 1000.0 / ms
                except (ValueError, IndexError):
                    pass
            if fps is not None and fps > 0:
                with self._lock:
                    self._fps_map[pid] = fps
        except Exception:
            pass

    def _read_stderr(self) -> None:
        proc = self._proc
        if not proc or not proc.stderr:
            return
        try:
            for raw in proc.stderr:
                text = raw.decode("utf-8", "ignore")
                low = text.lower()
                if "access denied" in low or "performance log users" in low or "administrative" in low:
                    self._set_state("denied", text.strip().splitlines()[-1] if text.strip() else "permission")
                    self._log(f"权限不足: {text.strip()[:120]}")
        except Exception:
            pass

    # ---- 状态 -------------------------------------------------------------
    def _set_state(self, state: str, err: str = "") -> None:
        with self._lock:
            old = self._status
            self._status = state
            if err:
                self._error = err
        if state != old:
            self._log(f"FPS 状态: {state}" + (f" ({err})" if err else ""))

    def _log(self, msg: str) -> None:
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass


def enable_performance_log_users_group() -> bool:
    """将当前用户加入 Performance Log Users 组（需管理员，会弹 UAC）。"""
    try:
        user = os.environ.get("USERNAME", "")
        if not user:
            return False
        r = subprocess.run(
            ["net", "localgroup", "Performance Log Users", user, "/add"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        return r.returncode == 0
    except Exception:
        return False


def is_in_performance_log_users() -> bool:
    """检查当前用户是否在 Performance Log Users 组中。"""
    try:
        r = subprocess.run(
            ["net", "localgroup", "Performance Log Users"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        user = os.environ.get("USERNAME", "").lower()
        return user in r.stdout.lower()
    except Exception:
        return False
