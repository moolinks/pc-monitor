"""程序内自绘图标模块（PIL 矢量质感图标，无需外部资源文件）。

说明：相比从网上下载 SVG/PNG 图标（FontAwesome / Tabler Icons 等），
程序自绘有以下优势：
- 无需转换工具与额外依赖，单文件 exe 依然可靠；
- 全部图标风格统一（圆角 + 主色调），视觉一致；
- 可同时输出不同尺寸：悬浮窗行图标 / 托盘图标 / exe 图标。

导出：
    ROW_ICON_TYPES : 各行指标 -> 图标类型映射
    make_row_icon(name, color, size)  : 悬浮窗行内小图标
    make_tray_icon(size)              : 托盘图标（同 app 图标）
    make_app_icon(size)               : 应用图标（桌面 exe / 托盘）
    运行 python -m ui.icons 生成 app.ico 及预览图
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

# 所有图标先在 256 逻辑画布上绘制，再缩放，保证小尺寸下依然清晰
_C = 256

# ------------------------------------------------------------------ 工具


def _new_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (_C, _C), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _fit(img: Image.Image, size: int) -> Image.Image:
    return img.resize((size, size), Image.LANCZOS)


def _r(d: ImageDraw.ImageDraw, xy, r, **kw) -> None:
    d.rounded_rectangle(xy, radius=r, **kw)


def _soft(color: tuple[int, int, int]) -> tuple[int, int, int, int]:
    """主色的半透明版，用作底/阴影。"""
    return (color[0], color[1], color[2], 46)


def _dim(color: tuple[int, int, int]) -> tuple[int, int, int, int]:
    """主色的暗色版，用作内阴影。"""
    return (color[0], color[1], color[2], 120)


# ------------------------------------------------------------------ 行内图标

def _icon_cpu(color):
    img, d = _new_canvas()
    # 四边引脚
    for i in range(4):
        x = 82 + i * 30
        d.rounded_rectangle([x, 40, x + 16, 62], radius=6, fill=color)
        d.rounded_rectangle([x, 194, x + 16, 216], radius=6, fill=color)
        d.rounded_rectangle([40, x, 62, x + 16], radius=6, fill=color)
        d.rounded_rectangle([194, x, 216, x + 16], radius=6, fill=color)
    # 芯片主体
    _r(d, [58, 58, 198, 198], 40, fill=color)
    # 内部晶片纹路
    d.rectangle([108, 108, 148, 148], fill=(255, 255, 255, 168))
    d.rectangle([116, 116, 140, 140], fill=(20, 22, 28, 60))
    return img


def _icon_mem(color):
    img, d = _new_canvas()
    # 内存条主体（竖直）
    _r(d, [96, 42, 160, 214], 20, fill=color)
    # 颗粒
    _r(d, [104, 74, 152, 106], 10, fill=(255, 255, 255, 176))
    _r(d, [104, 116, 152, 148], 10, fill=(255, 255, 255, 176))
    # 金手指（底部缺口）
    d.rectangle([100, 168, 156, 192], fill=(20, 22, 28, 90))
    for i in range(5):
        x = 104 + i * 11
        d.rectangle([x, 168, x + 6, 190], fill=(255, 208, 64, 235))
    return img


def _icon_gpu(color):
    img, d = _new_canvas()
    # 散热鳍片
    for i in range(4):
        x = 44 + i * 18
        d.rounded_rectangle([x, 96, x + 10, 162], radius=5, fill=_dim(color))
    # 显卡主体
    _r(d, [34, 88, 222, 168], 22, fill=color)
    # 风扇
    d.ellipse([158, 106, 208, 156], fill=(255, 255, 255, 178))
    d.ellipse([174, 122, 192, 140], fill=(30, 34, 42, 110))
    # 挡板
    d.rounded_rectangle([30, 88, 44, 168], radius=6, fill=(200, 206, 216, 140))
    # 金手指
    for i in range(5):
        x = 66 + i * 14
        d.rectangle([x, 168, x + 8, 182], fill=(255, 208, 64, 235))
    return img


def _icon_vram(color):
    img, d = _new_canvas()
    # 板卡
    _r(d, [48, 48, 208, 208], 26, fill=_soft(color))
    # 显存芯片阵列（两排）
    for y in (70, 134):
        for x in (70, 102, 134, 166):
            _r(d, [x, y, x + 24, y + 22], 8, fill=color)
            d.rectangle([x + 6, y + 6, x + 18, y + 16], fill=(255, 255, 255, 150))
    # 中间走线
    d.rectangle([112, 112, 144, 144], fill=(255, 255, 255, 90))
    return img


def _icon_tmp(color):
    img, d = _new_canvas()
    # 玻璃管
    _r(d, [110, 44, 146, 166], 18, fill=color)
    d.rectangle([112, 60, 144, 150], fill=(255, 255, 255, 60))
    # 刻度
    for i in range(4):
        x = 96 + i * 22
        d.rectangle([x, 118, x + 8, 122], fill=(255, 255, 255, 120))
    # 水银球
    d.ellipse([84, 156, 172, 208], fill=color)
    d.ellipse([100, 172, 132, 200], fill=(255, 255, 255, 150))
    return img


def _icon_fps(color):
    img, d = _new_canvas()
    # 取景框（帧）
    _r(d, [52, 52, 204, 204], 24, fill=None, outline=color, width=16)
    # 对角强调线（fps 闪烁感）
    d.line([96, 204, 204, 96], fill=color, width=14)
    d.rounded_rectangle([132, 132, 156, 156], radius=10, fill=color)
    return img


def _icon_net(color):
    img, d = _new_canvas()
    # 上传（绿）：右上
    up = (200, 120, 255, 160)
    d.line([up[0], up[1], up[0], up[1] + 56], fill=color, width=16)
    d.polygon([(up[0] - 26, up[1] + 30), (up[0] + 26, up[1] + 30), (up[0], up[1] - 14)],
              fill=color)
    # 下载（蓝）：左下
    d.line([56, 136, 56, 192], fill=(121, 192, 255, 255), width=16)
    d.polygon([(30, 132), (82, 132), (56, 180)], fill=(121, 192, 255, 255))
    return img


def _icon_disk(color):
    img, d = _new_canvas()
    # 盘体
    _r(d, [40, 60, 216, 196], 30, fill=_soft(color))
    _r(d, [52, 72, 204, 184], 24, outline=color, width=12)
    # 盘片
    d.ellipse([92, 92, 164, 164], fill=color)
    # 中心轴
    d.ellipse([120, 120, 136, 136], fill=(255, 255, 255, 230))
    return img


_ROW_DRAWERS = {
    "cpu": _icon_cpu,
    "mem": _icon_mem,
    "gpu": _icon_gpu,
    "vram": _icon_vram,
    "tmp": _icon_tmp,
    "fps": _icon_fps,
    "net": _icon_net,
    "disk": _icon_disk,
}

ROW_ICON_TYPES = {
    "cpu": "cpu",
    "mem": "mem",
    "gpu": "gpu",
    "vram": "vram",
    "tmp": "tmp",
    "fps": "fps",
    "net": "net",
    "disk": "disk",
}


def make_row_icon(icon_type: str, color: tuple[int, int, int], size: int = 20) -> Image.Image:
    """生成行内小图标。color 为该行主题色 (r,g,b)。"""
    drawer = _ROW_DRAWERS.get(icon_type, _icon_cpu)
    return _fit(drawer(color), size)


# ------------------------------------------------------------------ 应用图标

def make_app_icon(size: int = 64) -> Image.Image:
    """应用图标：深色渐变圆角卡 + 四色柱状仪表。托盘与 exe 共用。"""
    img = Image.new("RGBA", (_C, _C), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 渐变背景（深色玻璃感）
    for y in range(_C):
        t = y / _C
        r = int(30 + (16 - 30) * t)
        g = int(36 + (18 - 36) * t)
        b = int(46 + (24 - 46) * t)
        d.line([(0, y), (_C, y)], fill=(r, g, b, 255))

    # 圆角裁剪
    mask = Image.new("L", (_C, _C), 0)
    ImageDraw.Draw(mask).rounded_rectangle([2, 2, _C - 2, _C - 2], radius=56, fill=255)
    img.putalpha(mask)

    # 外发光描边
    _r(d, [6, 6, 250, 250], 54, outline=(88, 166, 255, 255), width=5)

    # 底部弧线刻度
    d.arc([40, 150, 216, 230], start=200, end=340, fill=(110, 120, 134, 160), width=5)

    # 四色圆角柱
    bars = [
        ((56, 92, 96, 196), (126, 231, 135)),   # CPU 绿
        ((104, 62, 144, 196), (121, 192, 255)),  # 内存 蓝
        ((152, 44, 192, 196), (255, 166, 87)),   # GPU 橙
        ((200, 78, 240, 196), (210, 168, 255)),  # FPS 紫
    ]
    for (x0, y0, x1, y1), c in bars:
        d.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=c)
    # 柱顶高光
    for (x0, y0, x1, y1), c in bars:
        d.rounded_rectangle([x0, y0, x1, y0 + 14], radius=7, fill=(255, 255, 255, 90))

    return _fit(img, size)


def make_tray_icon(size: int = 64) -> Image.Image:
    """托盘图标：当前应用的紧凑版。"""
    return make_app_icon(size)


# ------------------------------------------------------------------ 导出


def save_ico(path: str) -> None:
    """生成多尺寸 .ico（PyInstaller --icon 使用）。"""
    icon = make_app_icon(256)
    icon.save(path, sizes=[(16, 16), (24, 24), (32, 32),
                           (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    import os
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    save_ico(os.path.join(base, "ui", "app.ico"))
    # 预览：生成一张拼图便于人工检查
    preview = Image.new("RGBA", (8 * 60, 60), (24, 26, 32, 255))
    colors = [(126, 231, 135), (121, 192, 255), (255, 166, 87), (247, 120, 186),
              (255, 123, 114), (210, 168, 255), (165, 214, 255), (227, 179, 65)]
    for i, (name, col) in enumerate(zip(
            ["cpu", "mem", "gpu", "vram", "tmp", "fps", "net", "disk"], colors)):
        preview.paste(make_row_icon(name, col, 56), (i * 60 + 2, 2), make_row_icon(name, col, 56))
    preview.save(os.path.join(base, "ui", "icons_preview.png"))
    print("已生成 ui/app.ico 与 ui/icons_preview.png")
