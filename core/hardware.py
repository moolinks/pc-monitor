"""系统与 GPU 硬件信息采集模块

- CPU / 内存 / 磁盘 / 网络：psutil
- GPU 使用率 / 显存 / 温度 / 功耗：nvidia-ml-py (pynvml)

所有接口均做容错处理，单个指标失败不影响整体。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field

import psutil

try:
    import pynvml

    _NVML_OK = True
except Exception:  # pragma: no cover
    pynvml = None
    _NVML_OK = False


def _nvml_str(v) -> str:
    """兼容新版 nvml 返回 str / 旧版返回 bytes 的情况。"""
    if isinstance(v, bytes):
        return v.decode("utf-8", "ignore")
    return str(v)


# ---------------------------------------------------------------------------
# GPU (NVIDIA, via NVML)
# ---------------------------------------------------------------------------

@dataclass
class GpuInfo:
    present: bool = False
    name: str = ""
    util: float = 0.0          # 使用率 %
    mem_used_mb: float = 0.0   # 显存已用 MB
    mem_total_mb: float = 0.0  # 显存总量 MB
    temp_c: float = 0.0        # 温度 ℃
    power_w: float = 0.0       # 功耗 W
    power_max_w: float = 0.0   # 最大功耗 W
    clock_mhz: float = 0.0     # 核心频率 MHz
    error: str = ""


class NvidiaMonitor:
    """通过 NVML 读取 NVIDIA 显卡信息。"""

    def __init__(self) -> None:
        self._handle = None
        self._initialized = False
        self._error = ""
        self._init()

    def _init(self) -> None:
        if not _NVML_OK:
            self._error = "pynvml 未安装"
            return
        try:
            pynvml.nvmlInit()
            if pynvml.nvmlDeviceGetCount() == 0:
                self._error = "未检测到 NVIDIA 显卡"
                return
            self._handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            self._initialized = True
            # 预热一次，确保后续读取稳定
            try:
                pynvml.nvmlDeviceGetUtilizationRates(self._handle)
            except Exception:
                pass
        except Exception as exc:  # pragma: no cover
            self._error = str(exc)

    @property
    def ready(self) -> bool:
        return self._initialized and self._handle is not None

    def get(self) -> GpuInfo:
        info = GpuInfo()
        if not self.ready:
            info.error = self._error
            return info
        try:
            info.present = True
            info.name = _nvml_str(pynvml.nvmlDeviceGetName(self._handle))
            util = pynvml.nvmlDeviceGetUtilizationRates(self._handle)
            info.util = float(util.gpu)
            mem = pynvml.nvmlDeviceGetMemoryInfo(self._handle)
            info.mem_used_mb = mem.used / 1024**2
            info.mem_total_mb = mem.total / 1024**2
            try:
                info.temp_c = float(pynvml.nvmlDeviceGetTemperature(
                    self._handle, pynvml.NVML_TEMPERATURE_GPU))
            except Exception:
                pass
            try:
                info.power_w = pynvml.nvmlDeviceGetPowerUsage(self._handle) / 1000.0
            except Exception:
                pass
            try:
                info.power_max_w = pynvml.nvmlDeviceGetEnforcedPowerLimit(self._handle) / 1000.0
            except Exception:
                pass
            try:
                info.clock_mhz = float(pynvml.nvmlDeviceGetClockInfo(
                    self._handle, pynvml.NVML_CLOCK_GRAPHICS))
            except Exception:
                pass
        except Exception as exc:  # pragma: no cover
            info.error = str(exc)
        return info


class AmdGpuProbe:
    """AMD 显卡轻量探测（通过 wmic，仅返回基础使用率/显存，尽力而为）。"""

    @staticmethod
    def get() -> GpuInfo:
        info = GpuInfo()
        try:
            out = subprocess.run(
                ["wmic", "path", "win32_VideoController",
                 "get", "name,AdapterRAM,CurrentHorizontalResolution",
                 "/format:list"],
                capture_output=True, text=True, timeout=5, creationflags=0x08000000,
            ).stdout
            for line in out.splitlines():
                if "=" in line:
                    key, _, val = line.partition("=")
                    val = val.strip()
                    if key.strip() == "Name" and val:
                        info.name = val
                        info.present = "AMD" in val or "Radeon" in val
        except Exception:
            pass
        return info


# ---------------------------------------------------------------------------
# 系统整体快照
# ---------------------------------------------------------------------------

@dataclass
class Snapshot:
    ts: float = 0.0
    cpu_percent: float = 0.0
    cpu_per_core: list[float] = field(default_factory=list)
    cpu_freq_mhz: float = 0.0
    mem_percent: float = 0.0
    mem_used_gb: float = 0.0
    mem_total_gb: float = 0.0
    gpu: GpuInfo = field(default_factory=GpuInfo)
    net_up_kbps: float = 0.0
    net_down_kbps: float = 0.0
    disk_percent: float = 0.0
    proc_count: int = 0
    uptime_h: float = 0.0

    def to_dict(self) -> dict:
        return {
            "cpu_percent": self.cpu_percent,
            "cpu_per_core": self.cpu_per_core,
            "cpu_freq_mhz": self.cpu_freq_mhz,
            "mem_percent": self.mem_percent,
            "mem_used_gb": self.mem_used_gb,
            "mem_total_gb": self.mem_total_gb,
            "gpu": {
                "present": self.gpu.present,
                "name": self.gpu.name,
                "util": self.gpu.util,
                "mem_used_mb": self.gpu.mem_used_mb,
                "mem_total_mb": self.gpu.mem_total_mb,
                "temp_c": self.gpu.temp_c,
                "power_w": self.gpu.power_w,
                "power_max_w": self.gpu.power_max_w,
                "clock_mhz": self.gpu.clock_mhz,
            },
            "net_up_kbps": self.net_up_kbps,
            "net_down_kbps": self.net_down_kbps,
            "disk_percent": self.disk_percent,
            "proc_count": self.proc_count,
            "uptime_h": self.uptime_h,
        }


class SystemMonitor:
    """周期性采集系统硬件指标。线程安全：get_snapshot() 可随时调用。"""

    def __init__(self, interval: float = 1.0) -> None:
        self.interval = interval
        self.gpu = NvidiaMonitor() if _NVML_OK else NvidiaMonitor()
        # AMD 回退探测
        self._amd = AmdGpuProbe().get() if not self.gpu.ready else GpuInfo()
        self._snapshot = Snapshot(ts=time.time())
        self._net_last = (time.time(), psutil.net_io_counters())
        self._running = False

    # ---- 后台循环 ---------------------------------------------------------
    def start(self) -> None:
        if self._running:
            return
        self._running = True
        import threading
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self._running:
            self._snapshot = self._collect()
            time.sleep(self.interval)

    def stop(self) -> None:
        self._running = False

    # ---- 采集 -------------------------------------------------------------
    def _collect(self) -> Snapshot:
        snap = Snapshot(ts=time.time())
        try:
            snap.cpu_percent = psutil.cpu_percent(interval=None)
            snap.cpu_per_core = psutil.cpu_percent(interval=None, percpu=True)
            try:
                freq = psutil.cpu_freq()
                snap.cpu_freq_mhz = freq.current if freq else 0.0
            except Exception:
                pass
            mem = psutil.virtual_memory()
            snap.mem_percent = mem.percent
            snap.mem_used_gb = (mem.total - mem.available) / 1024**3
            snap.mem_total_gb = mem.total / 1024**3
            try:
                snap.disk_percent = psutil.disk_usage("C:\\").percent
            except Exception:
                pass
            snap.proc_count = len(psutil.pids())
            snap.uptime_h = (time.time() - psutil.boot_time()) / 3600.0
        except Exception:
            pass

        # 网络速率
        try:
            now = time.time()
            net = psutil.net_io_counters()
            dt = now - self._net_last[0]
            if dt > 0:
                snap.net_down_kbps = (net.bytes_recv - self._net_last[1].bytes_recv) / dt / 1024
                snap.net_up_kbps = (net.bytes_sent - self._net_last[1].bytes_sent) / dt / 1024
            self._net_last = (now, net)
        except Exception:
            pass

        # GPU
        snap.gpu = self.gpu.get() if self.gpu.ready else self._amd
        return snap

    # ---- 对外接口 ---------------------------------------------------------
    def get_snapshot(self) -> Snapshot:
        return self._snapshot


def human_bytes(n: float) -> str:
    """字节转可读字符串。"""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"
