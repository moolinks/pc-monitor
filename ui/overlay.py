"""透明置顶悬浮窗（tkinter 实现，无需额外 GUI 依赖）

特性：
- 无边框 / 半透明 / 始终置顶 / 可拖动 / 可调透明度
- 深色主题：每行指标自带自绘图标 + 分组卡片 + 圆角进度条
- 数据通过 snapshot 字典刷新
"""

from __future__ import annotations

import re
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageTk

from ui.icons import ROW_ICON_TYPES, make_app_icon, make_row_icon

# ------------------------------------------------------------------ 主题色
BG = "#0e1217"          # 窗口底
CARD_BG = "#161d24"     # 卡片底
CARD_BORDER = "#26313b"  # 卡片描边
FG = "#e6edf3"
FG_DIM = "#6e7681"
BAR_TRACK = "#10151b"

ROW_DEFS = [  # (key, label, 主色, 图标类型)
    ("cpu",  "CPU",  "#7ee787", "cpu"),
    ("mem",  "MEM",  "#79c0ff", "mem"),
    ("gpu",  "GPU",  "#ffa657", "gpu"),
    ("vram", "VRAM", "#f778ba", "vram"),
    ("tmp",  "TMP",  "#ff7b72", "tmp"),
    ("fps",  "FPS",  "#d2a8ff", "fps"),
    ("net",  "NET",  "#a5d6ff", "net"),
    ("disk", "DSK",  "#e3b341", "disk"),
]
ROW_MAP = {d[0]: d for d in ROW_DEFS}

GROUPS = [  # 分组卡片
    ("cpu", "mem"),
    ("gpu", "vram", "tmp"),
    ("fps",),
    ("net", "disk"),
]


def _hex2rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _draw_round_rect(canvas, x0, y0, x1, y1, r, **kw):
    """用平滑多边形近似圆角矩形。"""
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
           x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
           x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return canvas.create_polygon(pts, smooth=True, splinesteps=24, **kw)


class OverlayWindow:
    """系统状态悬浮窗。"""

    FONT_FAMILY = "Consolas"

    def __init__(self, on_exit=None, on_hide=None) -> None:
        self.on_exit = on_exit
        self.on_hide = on_hide
        self.alpha = 0.92
        self.topmost = True
        self.width = 356
        self.line_h = 26
        self._drag_start = None
        self._icons: dict[str, ImageTk.PhotoImage] = {}

        self.root = tk.Tk()
        self.root.title("PC-Monitor")
        self.root.overrideredirect(True)  # 无边框
        self.root.attributes("-topmost", self.topmost)
        self.root.attributes("-alpha", self.alpha)
        self.root.configure(bg=BG)

        self._build_ui()

        # 窗口拖动 + 右键菜单
        self.root.bind("<ButtonPress-1>", self._on_press)
        self.root.bind("<B1-Motion>", self._on_drag)
        self.root.bind("<Button-3>", self._on_right_click)
        self._init_pos()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.mono = tkfont.Font(family=self.FONT_FAMILY, size=10)
        self.mono_bold = tkfont.Font(family=self.FONT_FAMILY, size=10, weight="bold")
        self.mono_small = tkfont.Font(family=self.FONT_FAMILY, size=8)
        self.head_font = tkfont.Font(family=self.FONT_FAMILY, size=9, weight="bold")

        # ---- 标题栏：logo + 名称 + 状态点 ----
        hdr = tk.Frame(self.root, bg=BG)
        hdr.pack(fill="x", padx=10, pady=(8, 4))

        self._icons["logo"] = ImageTk.PhotoImage(make_app_icon(20))
        logo = tk.Label(hdr, image=self._icons["logo"], bg=BG)
        logo.pack(side="left", padx=(0, 6))

        tk.Label(hdr, text="PC MONITOR", bg=BG, fg="#58a6ff",
                 font=self.head_font, anchor="w").pack(side="left")

        self.dot = tk.Canvas(hdr, width=12, height=12, bg=BG, highlightthickness=0)
        self.dot.pack(side="right")
        self.dot_id = self.dot.create_oval(1, 1, 11, 11, fill="#7ee787", outline="")
        self._set_dot("ok")

        # ---- 分组卡片 ----
        self._rows: dict[str, dict] = {}
        for group in GROUPS:
            card = tk.Frame(self.root, bg=CARD_BG,
                            highlightthickness=1, highlightbackground=CARD_BORDER)
            card.pack(fill="x", padx=8, pady=3)
            for key in group:
                label, color, itype = ROW_MAP[key][1], ROW_MAP[key][2], ROW_MAP[key][3]
                self._make_row(card, key, label, color, itype)

        # ---- 状态行 ----
        self.status = tk.Label(
            self.root, text="", bg=BG, fg=FG_DIM,
            font=self.mono_small, anchor="w", padx=10,
        )
        self.status.pack(fill="x", pady=(2, 6))

    def _make_row(self, parent, key: str, label: str, color_hex: str, icon_type: str) -> None:
        row = tk.Frame(parent, bg=CARD_BG)
        row.pack(fill="x", padx=8, pady=2)

        img = ImageTk.PhotoImage(
            make_row_icon(icon_type, _hex2rgb(color_hex), 18))
        self._icons[key] = img
        ic = tk.Label(row, image=img, bg=CARD_BG)
        ic.pack(side="left", padx=(0, 5))

        tk.Label(row, text=label, width=4, anchor="w",
                 bg=CARD_BG, fg=color_hex, font=self.mono_bold).pack(side="left")

        val = tk.Label(row, text="--", width=15, anchor="e",
                       bg=CARD_BG, fg=FG, font=self.mono)
        val.pack(side="left", padx=(4, 0))

        bar = tk.Canvas(row, width=104, height=12, bg=BAR_TRACK,
                        highlightthickness=0, bd=0)
        bar.pack(side="left", padx=(6, 0))
        bar._color = color_hex
        self._rows[key] = {"value": val, "bar": bar}

    def _init_pos(self) -> None:
        """默认停靠在屏幕右上角。"""
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        height = 30 + 8 + 4 + 4 * 4 + 24 * len(ROW_DEFS) + 26
        x = sw - self.width - 30
        y = 30
        self.root.geometry(f"{self.width}x{height}+{x}+{y}")

    # ---------------------------------------------------------------- 事件
    def _on_press(self, event) -> None:
        self._drag_start = (event.x_root - self.root.winfo_x(),
                            event.y_root - self.root.winfo_y())

    def _on_drag(self, event) -> None:
        if self._drag_start:
            x = event.x_root - self._drag_start[0]
            y = event.y_root - self._drag_start[1]
            self.root.geometry(f"+{x}+{y}")

    def _on_right_click(self, event) -> None:
        menu = tk.Menu(self.root, tearoff=0, bg="#161b22", fg="#e6edf3",
                       activebackground="#1f6feb", activeforeground="#ffffff")
        menu.add_command(label="置顶" + (" ✓" if self.topmost else ""),
                         command=self._toggle_topmost)
        sub = tk.Menu(menu, tearoff=0, bg="#161b22", fg="#e6edf3")
        for v in (1.0, 0.9, 0.8, 0.7, 0.6):
            sub.add_command(label=f"{int(v * 100)}%",
                            command=lambda x=v: self.set_alpha(x))
        menu.add_cascade(label="透明度", menu=sub)
        menu.add_separator()
        menu.add_command(label="隐藏悬浮窗", command=lambda: self._hide())
        menu.add_command(label="退出", command=lambda: self._quit())
        menu.tk_popup(event.x_root, event.y_root)

    def _toggle_topmost(self) -> None:
        self.topmost = not self.topmost
        self.root.attributes("-topmost", self.topmost)

    def _hide(self) -> None:
        self.root.withdraw()
        if self.on_hide:
            self.on_hide()

    def _quit(self) -> None:
        if self.on_exit:
            self.on_exit()

    # --------------------------------------------------------------- 对外
    def set_alpha(self, value: float) -> None:
        self.alpha = max(0.3, min(1.0, value))
        self.root.attributes("-alpha", self.alpha)

    def show(self) -> None:
        self.root.deiconify()

    def is_visible(self) -> bool:
        try:
            return self.root.state() == "normal"
        except Exception:
            return True

    def _set_dot(self, state: str) -> None:
        """标题栏状态点：ok=绿 / warn=黄 / off=灰"""
        color = {"ok": "#7ee787", "warn": "#e3b341", "off": "#57606a"}.get(state, "#7ee787")
        self.dot.itemconfig(self.dot_id, fill=color)

    def refresh(self, snap: dict) -> None:
        """用数据快照刷新显示。snap 为 Snapshot.to_dict() 的结果。"""
        gpu = snap.get("gpu", {})
        gpu_ok = gpu.get("present")

        cpu = snap.get("cpu_percent", 0.0)
        self._set_row("cpu", f"{cpu:5.1f}%", cpu)

        mem = snap.get("mem_percent", 0.0)
        mem_txt = f"{snap.get('mem_used_gb', 0):.1f}/{snap.get('mem_total_gb', 0):.1f}G"
        self._set_row("mem", f"{mem:5.1f}% {mem_txt}", mem)

        if gpu_ok:
            gu = gpu.get("util", 0.0)
            self._set_row("gpu", f"{gu:5.1f}%", gu)
        else:
            self._set_row("gpu", "  N/A", 0)

        if gpu_ok:
            mu = gpu.get("mem_used_mb", 0.0)
            mt = gpu.get("mem_total_mb", 1)
            pct = (mu / mt * 100) if mt else 0
            self._set_row("vram", f"{mu/1024:.1f}/{mt/1024:.1f}G", pct)
        else:
            self._set_row("vram", "  N/A", 0)

        if gpu_ok and gpu.get("temp_c"):
            tmp = gpu.get("temp_c", 0)
            pwr = gpu.get("power_w", 0)
            pmax = gpu.get("power_max_w", 0)
            pct = (pwr / pmax * 100) if pmax else 0
            self._set_row("tmp", f"{tmp:4.0f}°C {pwr:5.0f}W", pct)
        else:
            self._set_row("tmp", "  N/A", 0)

        fps = snap.get("fps")
        fps_val = "--" if fps is None else f"{fps:6.1f}"
        fps_pct = min(100, fps / 2.4) if fps else 0  # 240fps 满格
        self._set_row("fps", f" {fps_val}", fps_pct)

        net = snap.get("net_down_kbps", 0.0) + snap.get("net_up_kbps", 0.0)
        net_txt = f"↓{snap.get('net_down_kbps',0)/1024:.1f} ↑{snap.get('net_up_kbps',0)/1024:.1f}M"
        self._set_row("net", net_txt, min(100, net / 10240 * 100))

        disk = snap.get("disk_percent", 0.0)
        self._set_row("disk", f"{disk:5.1f}%", disk)

        status = snap.get("status_txt", "")
        self.status.configure(text=status)

        # 状态点：根据 FPS 采集状态变色
        m = re.search(r"FPS (\S+)", status)
        st = m.group(1) if m else ""
        if st in ("OK",):
            self._set_dot("ok")
        elif st in ("权限不足", "未找到工具"):
            self._set_dot("warn")
        else:
            self._set_dot("off")

    def _set_row(self, key: str, text: str, pct: float) -> None:
        row = self._rows.get(key)
        if not row:
            return
        row["value"].configure(text=text)
        bar = row["bar"]
        bar.delete("all")
        w = 104
        h = 12
        r = 6
        fill = max(0, min(1.0, pct / 100.0))
        # 轨道（透明背景由窗口底色承担，这里画填充即可）
        if fill > 0:
            _draw_round_rect(bar, 0, 0, int(w * fill), h, r,
                             fill=bar._color, outline="")
        # 高占用提示描边
        if pct >= 90:
            _draw_round_rect(bar, 0, 0, w, h, r, outline="#ff7b72", width=1)
        elif pct >= 75:
            _draw_round_rect(bar, 0, 0, w, h, r, outline="#e3b341", width=1)

    def run(self) -> None:
        self.root.mainloop()
