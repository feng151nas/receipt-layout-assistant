"""生成应用图标：蓝色圆角底 + 两张 210×120 报销单 + 橙色裁剪线。"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SIZE = 512
SS = 4  # 超采样倍数
W = SIZE * SS


def rounded_mask(size: int, box: tuple[int, int, int, int], radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle(box, radius=radius, fill=255)
    return mask


def make_icon() -> Image.Image:
    # 渐变底
    y = np.linspace(0, 1, W)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    t = np.clip(0.55 * y + 0.45 * x, 0, 1)
    c1 = np.array([37, 99, 235], dtype=float)   # #2563EB
    c2 = np.array([29, 78, 216], dtype=float)   # #1D4ED8
    c3 = np.array([14, 116, 144], dtype=float)  # 右下一点青色过渡
    arr = np.zeros((W, W, 3), dtype=np.uint8)
    t2 = np.clip((x + y) / 2.0, 0, 1)
    for ch in range(3):
        base = c1[ch] * (1 - t) + c2[ch] * t
        arr[:, :, ch] = np.clip(base * (1 - 0.18 * t2) + c3[ch] * 0.18 * t2, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").convert("RGBA")
    mask = rounded_mask(W, (20 * SS, 20 * SS, 492 * SS, 492 * SS), 112 * SS)
    img.putalpha(mask)

    # 顶部柔光
    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-120 * SS, -260 * SS, 620 * SS, 300 * SS), fill=(255, 255, 255, 30))
    img = Image.alpha_composite(img, Image.composite(glow, Image.new("RGBA", (W, W), (0, 0, 0, 0)), mask))

    # 阴影层
    shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for (box, rad) in [((103 * SS - 2 * SS, 86 * SS, 409 * SS - 2 * SS, 256 * SS + 8 * SS), 20 * SS),
                       ((103 * SS - 2 * SS, 277 * SS, 409 * SS - 2 * SS, 447 * SS + 8 * SS), 20 * SS)]:
        sd.rounded_rectangle(box, radius=rad, fill=(8, 25, 80, 86))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14 * SS))
    img = Image.alpha_composite(img, shadow)

    d = ImageDraw.Draw(img)

    def draw_ticket(y0: int, y1: int, accent: tuple[int, int, int], seed: int) -> None:
        x0, x1 = 103 * SS, 409 * SS
        # 白纸
        d.rounded_rectangle((x0, y0, x1, y1), radius=20 * SS, fill=(255, 255, 255, 255))
        # 左侧色条
        d.rounded_rectangle((x0, y0, x0 + 24 * SS, y1), radius=20 * SS, fill=accent + (255,))
        d.rectangle((x0 + 12 * SS, y0, x0 + 24 * SS, y1), fill=accent + (255,))
        # 标题条
        d.rounded_rectangle((x0 + 48 * SS, y0 + 28 * SS, x0 + 190 * SS, y0 + 47 * SS), radius=9 * SS, fill=(30, 58, 138, 255))
        # 正文线
        line_color = (203, 213, 225, 255)
        widths = [230, 188, 214] if seed == 0 else [212, 236, 168]
        for i, w in enumerate(widths):
            yy = y0 + (70 + i * 31) * SS
            d.rounded_rectangle((x0 + 48 * SS, yy, x0 + (48 + w) * SS, yy + 11 * SS), radius=5 * SS, fill=line_color)
        # 右下角印章
        cx, cy, r = x1 - 58 * SS, y1 - 48 * SS, 24 * SS
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(225, 64, 58, 230), width=6 * SS)
        d.ellipse((cx - 8 * SS, cy - 8 * SS, cx + 8 * SS, cy + 8 * SS), fill=(225, 64, 58, 210))

    draw_ticket(78 * SS, 248 * SS, (37, 99, 235), 0)
    draw_ticket(269 * SS, 439 * SS, (13, 148, 136), 1)

    # 橙色裁剪线：顶部、两票之间、底部（虚线），四角短竖线
    orange = (251, 146, 60, 255)

    def dashed_h(y: int, x0: int, x1: int, dash: int = 26, gap: int = 16, width: int = 7) -> None:
        x = x0
        while x < x1:
            d.line((x, y, min(x + dash, x1), y), fill=orange, width=width)
            x += dash + gap

    dashed_h(58 * SS, 70 * SS, 442 * SS)
    dashed_h(258 * SS, 70 * SS, 442 * SS)
    dashed_h(458 * SS, 70 * SS, 442 * SS)

    # 中间两条裁剪线用实线带短齿？保持简洁：裁剪线加角标
    for yy in (58 * SS, 458 * SS):
        pass
    return img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    icon = make_icon()
    icon.save(assets / "app_icon.png")
    icon.save(assets / "app.ico", format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("saved", assets / "app_icon.png", assets / "app.ico")