"""根据使用说明内容生成排版清晰的 A4 PDF 手册。"""
from __future__ import annotations

import sys
from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
OUT = PROJECT / "C版_使用说明.pdf"

MM = 72.0 / 25.4
FONT_PATH = r"C:\Windows\Fonts\simhei.ttf"
HEI = fitz.Font(fontfile=FONT_PATH)
DARK = (0.12, 0.15, 0.20)
GRAY = (0.42, 0.46, 0.52)
BLUE = (0.15, 0.32, 0.62)
LIGHT_BLUE = (0.92, 0.95, 0.995)
LINE = (0.72, 0.76, 0.82)
ORANGE = (0.80, 0.42, 0.06)
PAGE_W, PAGE_H = 210.0, 297.0
LEFT, RIGHT = 19.0, 19.0


def text_w(text: str, size: float) -> float:
    return HEI.text_length(text, fontsize=size) / 72.0 * 25.4


def wrap(text: str, size: float, width_mm: float) -> list[str]:
    lines: list[str] = []
    no_start = "，。；：、！？）》”’,.;:!?)]}%"
    for raw in text.split("\n"):
        cur = ""
        for ch in raw:
            if text_w(cur + ch, size) <= width_mm:
                cur += ch
            else:
                if ch in no_start and cur:
                    cur += ch
                    lines.append(cur)
                    cur = ""
                else:
                    lines.append(cur.rstrip())
                    cur = ch if ch != " " else ""
        lines.append(cur.rstrip())
    return lines or [""]


class Manual:
    def __init__(self):
        self.doc = fitz.open()
        self.page = None
        self.y = 0.0
        self.page_no = 0
        self._new_page()

    def _new_page(self):
        self.page_no += 1
        self.page = self.doc.new_page(width=PAGE_W * MM, height=PAGE_H * MM)
        self.page.insert_font(fontname="hei", fontfile=FONT_PATH)
        # 页眉
        self.page.insert_text(fitz.Point(LEFT * MM, 10.5 * MM), "报销单排版助手 · 使用说明", fontname="hei", fontsize=8, color=GRAY)
        self.page.draw_line(fitz.Point(LEFT * MM, 12.5 * MM), fitz.Point((PAGE_W - RIGHT) * MM, 12.5 * MM), color=LINE, width=0.5)
        self.y = 21.0

    def _footer(self):
        for i, p in enumerate(self.doc):
            total = self.doc.page_count
            s = f"第 {i + 1} / {total} 页"
            w = text_w(s, 8)
            p.insert_text(fitz.Point(((PAGE_W - w) / 2) * MM, 288 * MM), s, fontname="hei", fontsize=8, color=GRAY)

    def ensure(self, h_mm: float):
        if self.y + h_mm > 278.0:
            self._new_page()

    def gap(self, mm=2.2):
        self.y += mm

    def h1(self, text: str):
        self.ensure(16)
        self.y += 3.0
        # 章节序号色条
        self.page.draw_rect(fitz.Rect(LEFT * MM, (self.y - 3.0) * MM, (LEFT + 1.6) * MM, (self.y + 5.6) * MM), color=None, fill=BLUE)
        self.page.insert_text(fitz.Point((LEFT + 4.5) * MM, self.y * MM + 5.6), text, fontname="hei", fontsize=14.5, color=BLUE)
        self.y += 10.0

    def h2(self, text: str):
        self.ensure(10)
        self.y += 1.2
        self.page.insert_text(fitz.Point(LEFT * MM, self.y * MM + 4.2), text, fontname="hei", fontsize=11.0, color=DARK)
        self.y += 8.2

    def para(self, text: str, size=9.8, color=DARK, indent=0.0, bold_prefix: str | None = None, line_factor=1.58):
        width = PAGE_W - LEFT - RIGHT - indent
        lines = wrap(text, size, width)
        line_h = size * 0.3528 * line_factor
        for idx, ln in enumerate(lines):
            self.ensure(line_h)
            x = LEFT + indent
            if idx == 0 and bold_prefix:
                bp_w = text_w(bold_prefix, size)
                self.page.insert_text(fitz.Point(x * MM, self.y * MM + size * 0.86), bold_prefix, fontname="hei", fontsize=size, color=BLUE)
                self.page.insert_text(fitz.Point((x + bp_w) * MM, self.y * MM + size * 0.86), ln, fontname="hei", fontsize=size, color=color)
            else:
                self.page.insert_text(fitz.Point(x * MM, self.y * MM + size * 0.86), ln, fontname="hei", fontsize=size, color=color)
            self.y += line_h

    def item(self, marker: str, text: str, size=9.8, indent=0.0, marker_color=BLUE, bold_prefix: str | None = None):
        width = PAGE_W - LEFT - RIGHT - indent - 5.2
        full = (bold_prefix or "") + text
        lines = wrap(full, size, width)
        line_h = size * 0.3528 * 1.58
        for idx, ln in enumerate(lines):
            self.ensure(line_h)
            if idx == 0:
                self.page.insert_text(fitz.Point((LEFT + indent) * MM, self.y * MM + size * 0.86), marker, fontname="hei", fontsize=size, color=marker_color)
            x = LEFT + indent + 5.2
            if idx == 0 and bold_prefix and ln.startswith(bold_prefix):
                rest = ln[len(bold_prefix):]
                bp_w = text_w(bold_prefix, size)
                self.page.insert_text(fitz.Point(x * MM, self.y * MM + size * 0.86), bold_prefix, fontname="hei", fontsize=size, color=BLUE)
                self.page.insert_text(fitz.Point((x + bp_w) * MM, self.y * MM + size * 0.86), rest, fontname="hei", fontsize=size, color=DARK)
            else:
                self.page.insert_text(fitz.Point(x * MM, self.y * MM + size * 0.86), ln, fontname="hei", fontsize=size, color=DARK)
            self.y += line_h

    def table(self, headers, rows, widths, size=8.7):
        line_h = size * 0.3528 * 1.48
        pad_x, pad_y = 1.8, 1.7

        def draw_header():
            h = 8.2
            self.ensure(h + 12)
            x = LEFT
            total = sum(widths)
            self.page.draw_rect(fitz.Rect(x * MM, self.y * MM, (x + total) * MM, (self.y + h) * MM), color=LINE, fill=LIGHT_BLUE, width=0.5)
            for w, htext in zip(widths, headers):
                self.page.insert_text(fitz.Point((x + pad_x) * MM, self.y * MM + 5.5 * MM), htext, fontname="hei", fontsize=size, color=DARK)
                x += w
            x = LEFT
            for w in widths[:-1]:
                x += w
                self.page.draw_line(fitz.Point(x * MM, self.y * MM), fitz.Point(x * MM, (self.y + h) * MM), color=LINE, width=0.45)
            self.y += h
            return h

        def draw_row(row, tint=False):
            wrapped = [wrap(cell, size, w - pad_x * 2) for cell, w in zip(row, widths)]
            n = max(len(c) for c in wrapped)
            h = n * line_h + pad_y * 2
            if self.y + h > 278.0:
                self._new_page()
                draw_header()
            total = sum(widths)
            x0 = LEFT
            if tint:
                self.page.draw_rect(fitz.Rect(x0 * MM, self.y * MM, (x0 + total) * MM, (self.y + h) * MM), color=None, fill=(0.975, 0.98, 0.988), width=0)
            self.page.draw_rect(fitz.Rect(x0 * MM, self.y * MM, (x0 + total) * MM, (self.y + h) * MM), color=LINE, width=0.45)
            x = x0
            for w, cell_lines in zip(widths, wrapped):
                ty = self.y + pad_y
                for ln in cell_lines:
                    self.page.insert_text(fitz.Point((x + pad_x) * MM, ty * MM + size * 0.86), ln, fontname="hei", fontsize=size, color=DARK)
                    ty += line_h
                x += w
            x = x0
            for w in widths[:-1]:
                x += w
                self.page.draw_line(fitz.Point(x * MM, self.y * MM), fitz.Point(x * MM, (self.y + h) * MM), color=LINE, width=0.45)
            self.y += h

        draw_header()
        for i, row in enumerate(rows):
            draw_row(row, tint=(i % 2 == 1))

    def callout(self, text):
        size = 9.2
        lines = wrap(text, size, PAGE_W - LEFT - RIGHT - 10)
        line_h = size * 0.3528 * 1.55
        h = len(lines) * line_h + 5.0
        self.ensure(h + 2)
        self.page.draw_rect(fitz.Rect(LEFT * MM, self.y * MM, (PAGE_W - RIGHT) * MM, (self.y + h) * MM), color=(0.95, 0.78, 0.52), fill=(1.0, 0.965, 0.89), width=0.6)
        ty = self.y + 2.5
        for ln in lines:
            self.page.insert_text(fitz.Point((LEFT + 4) * MM, ty * MM + size * 0.86), ln, fontname="hei", fontsize=size, color=ORANGE)
            ty += line_h
        self.y += h + 1.5


def build():
    m = Manual()
    # 封面标题区
    m.page.draw_rect(fitz.Rect(0, 0, PAGE_W * MM, 47 * MM), color=None, fill=(0.925, 0.948, 0.995))
    m.page.insert_text(fitz.Point(LEFT * MM, 23 * MM), "报销单排版助手", fontname="hei", fontsize=25, color=BLUE)
    m.page.insert_text(fitz.Point((LEFT + 86) * MM, 22.5 * MM), "使用说明", fontname="hei", fontsize=17, color=DARK)
    m.page.insert_text(fitz.Point(LEFT * MM, 31.5 * MM), "发票 PDF / PNG → 自动适配 210 × 120 mm → A4 两联 2 刀裁剪 · 直接打印", fontname="hei", fontsize=10.2, color=GRAY)
    m.page.insert_text(fitz.Point(LEFT * MM, 39.5 * MM), "版本 v1.2.0　·　适用 Windows 10 / 11（64 位）　·　单文件绿色版，无需安装", fontname="hei", fontsize=8.8, color=GRAY)
    m.y = 54.0

    m.callout("一句话用法：双击打开软件 → 导入发票 PDF / PNG（可一次多选、可拖入）→ 程序自动铺满 210 × 120 mm → 点“批量导出合并 PDF”或“直接打印” → 用 A4 纸按 100% 实际大小打印 → 沿 2 条灰色虚线裁开（上格贴纸顶、下格贴纸底，整页只需 2 刀）。")

    # 一、开始使用
    m.h1("一、开始使用")
    steps = [
        ("双击打开软件：", "双击“C版_报销单排版助手.exe”即可运行，不用安装。首次打开若出现蓝色提示“Windows 已保护你的电脑”，点“更多信息 → 仍要运行”。软件全程在本机处理，不联网、不上传文件。"),
        ("导入文件：", "点右上角“导入文件”可一次多选；点“导入文件夹”可整批加入；也可以把文件或文件夹直接拖进窗口。支持 PDF、PNG、JPG/JPEG、BMP、WebP、TIF/TIFF。"),
        ("自动排版：", "横版票据保持正向；竖版票据和竖图自动顺时针旋转 90°，保持原始宽高比，最大化放入 210 × 120 mm。默认每页上下 2 份：上格贴住 A4 纸顶、下格贴住 A4 纸底，上下边距都是 0，中间留 57 mm 裁剪区。多页 PDF 按页拆成多个条目，同一文件不会重复加入。"),
        ("核对预览：", "中间是 A4 打印预览，默认上格 0–120 mm 贴纸顶、下格 177–297 mm 贴纸底；中间 120–177 mm 是裁剪区，页眉和页码印在这里，裁掉时一起丢弃。灰色虚线就是裁剪线，整页共 2 条。左侧逐条核对文件名和顺序，右侧查看当前项的页码和格子。"),
        ("导出：", "底部有四个按钮：“导出当前单个”“分别导出”“直接打印”“批量导出合并 PDF”。平时批量打印点“批量导出合并 PDF”或“直接打印”。"),
        ("打印：", "方式一：点底部“直接打印”（Ctrl+P），在系统打印对话框里选已安装的打印机，确认后直接按 A4 纵向、实际大小发送。方式二：打开导出的 PDF，选 A4、纵向、实际大小 100% 打印。两联沿 2 条横向灰虚线（距顶 120 / 177 mm）剪开，上格顶边与下格底边就是纸边，不用裁顶边和底边，整页只需 2 刀。"),
    ]
    for i, (bp, tx) in enumerate(steps, 1):
        m.item(f"{i}.", tx, bold_prefix=bp)
        m.gap(0.7)

    # 二、界面说明
    m.h1("二、界面说明")
    m.table(
        ["区域", "作用"],
        [
            ["左侧\n待排版文件", "显示已导入的每一份内容。点击选中；卡片右上角 × 移除；底部可上移、下移、删除、清空。这里的顺序就是合并 PDF 中的先后顺序。"],
            ["中间\nA4 打印预览", "显示 A4 纸的实际排版效果，当前选中项用蓝框标出。顶部“每页”可切换“2 份（默认）”或“1 份”；页眉和页码（“第 x / y 页”）两联时印在中间 57 mm 裁剪区。两联时上格贴纸顶、下格贴纸底，整页 2 条裁剪线。"],
            ["右侧\n当前项目", "顶部显示“自动最佳 / 已手动调整”状态；可调整旋转、缩放和位置。下方“打印版面”显示当前项在第几页、上格（贴纸顶）还是下格（贴纸底），以及同页另一格是哪一份。"],
            ["底部\n导出与打印栏", "左侧显示“共 N 份 · 每页 M 份 · 预计 P 页 A4”；右侧是“导出当前单个”“分别导出”“直接打印”“批量导出合并 PDF”四个按钮。"],
        ],
        widths=[34, 138],
    )
    m.gap(1.6)

    # 三、导出方式
    m.ensure(96)
    m.h1("三、导出方式")
    m.table(
        ["按钮", "输出结果", "适用场景"],
        [
            ["导出当前单个", "只把当前选中的 1 份居中放在 1 页 A4 上，上下各留 88.5 mm，带 2 条裁剪线。", "临时补打一张发票。"],
            ["分别导出", "队列里每一项各生成一个独立的 A4 PDF（每份居中，带裁剪线）；重名自动加“_2”“_3”。", "每份单独打印或分别发给不同项目。"],
            ["直接打印", "弹出系统打印对话框，选择已安装的打印机（也可选系统自带的 PDF 打印机）；确认后把当前全部内容按 A4 纵向、实际大小逐页发送到打印机，不用先存文件。", "电脑已连打印机，想一步直接打印。"],
            ["批量导出合并 PDF", "按左侧顺序合并为一个 A4 PDF，默认每页上下 2 份；上格贴纸顶、下格贴纸底，中间 57 mm 裁剪区印页眉页码，整页 2 条横向裁剪线。总数为奇数时，最后一份只放上格，下半页留白不画线。", "存档、发他人打印或一次打印全部报销单（最常用）。"],
        ],
        widths=[33, 88, 51],
    )
    m.gap(1.6)
    m.item("●", "默认保存位置是“文档 \\ 报销单排版导出”（第一次导出时自动创建）。每次导出会弹出保存窗口，可另选桌面或其他文件夹。导出完成后可以直接点“打开 PDF”或“打开文件夹”。", size=9.4)
    m.item("●", "快捷键：Ctrl+O 导入文件；Ctrl+E 批量导出合并 PDF；Ctrl+P 直接打印。Delete 键没有绑定，避免误删。", size=9.4)

    # 四、自动适配规则
    m.h1("四、自动适配规则")
    rules = [
        ("尺寸：", "报销单区域 210 × 120 mm；A4 纸 210 × 297 mm 竖版。槽位宽度与 A4 纸同宽，左右两侧就是纸边；两联时上下边距均为 0：上格紧贴 A4 纸顶，下格紧贴 A4 纸底，中间留 57 mm 裁剪区放页眉与页码。"),
        ("两联位置：", "上格 0–120 mm（贴纸顶）；下格 177–297 mm（贴纸底）；中间空白带 120–177 mm 是裁剪区。横向裁剪线只有 2 条：120、177 mm；顶边和底边就是 A4 纸边、不画线也不用裁，所以整页只需 2 刀。单份 / 每页 1 份模式时槽位居中，位于 88.5–208.5 mm，上下共 2 条裁剪线。"),
        ("自动旋转：", "横版保持 0°；竖版自动顺时针旋转 90°，让长边沿 210 mm 方向展开，票面更大。"),
        ("自动缩放：", "保持宽高比不拉伸，按 min(210 ÷ 宽, 120 ÷ 高) 缩放；100% 表示正好铺满其中一条边，已经是当前方向下的最大尺寸。"),
        ("超出裁切：", "手动放大或移动后超出 210 × 120 mm 的部分自动裁掉，只保留槽位内内容，不会压到另一格。"),
        ("裁剪线与页眉：", "未贴纸边的边界画横贯 A4 的灰色虚线，四角有短竖线；上格贴住纸顶、下格贴住纸底，这两条外边不画线；空位不画线。两联时页眉与页码印在中间 120–177 mm 裁剪区（会被裁掉），左侧写“报销单粘贴页 · 210 × 120 mm”，右侧写“第 x / y 页”；单份时页眉保留在顶部空白区。"),
        ("文件保护：", "PDF 保持矢量嵌入，不转成图片，打印清晰；PNG 透明底自动铺白；手机照片按 EXIF 方向转正；加密或损坏的 PDF 跳过并提示，不影响其他文件。"),
    ]
    for bp, tx in rules:
        m.item("●", tx, bold_prefix=bp)
        m.gap(0.6)

    # 五、手动调整
    m.h1("五、手动调整")
    m.para("先在左侧或预览里选中要调整的那一份，再在右侧操作：", size=9.6)
    m.y += 1.0
    manual = [
        ("旋转方向：", "0° / 90° / 180° / 270° 四个按钮任选；点“自动适配”可恢复自动旋转。"),
        ("缩放比例：", "拖动滑条或直接输入数字（40%–250%）；也可以在预览蓝框内按住 Ctrl + 鼠标滚轮缩放。"),
        ("水平 X：", "左右移动，范围 -150 ~ +150 mm。"),
        ("垂直 Y：", "上下移动，范围 -100 ~ +100 mm。"),
        ("拖动预览：", "在预览蓝框内按住鼠标拖动，直接微调位置。"),
        ("居中：", "双击预览，或点“居中”，清除偏移并重新居中。"),
        ("自动适配：", "一键恢复最佳旋转、100% 缩放、零偏移。"),
    ]
    for bp, tx in manual:
        m.item("●", tx, bold_prefix=bp)
        m.gap(0.5)
    m.gap(1.0)
    m.callout("手动调整后，右侧顶部状态会从绿色“自动最佳”变成橙色“已手动调整”。若内容超出 210 × 120 mm，会显示橙色提示“实际尺寸 ××× × ××× mm · ×××% · 超出部分裁掉”。手动调整只影响当前选中的一份。")

    # 六、打印设置
    m.h1("六、打印设置（重要）")
    prints = [
        "软件内直接打印：点底部“直接打印”（Ctrl+P），在系统打印对话框里选已安装的打印机，确认即可。软件固定 A4 纵向、满页 100% 输出，按 300 DPI 逐页发送，不会把 210 × 120 mm 缩小。",
        "导出的 PDF 再打印：纸张选择 A4，方向选择“纵向 / 竖版”，缩放必须选“实际大小 / 100%”，不要选“适合页面”或“缩小到可打印区域”。",
        "页边距选“默认”或“无”都可以：槽位宽度与 A4 同宽，左右两侧没有留白；两联时上格贴纸顶、下格贴纸底，中间留 57 mm 空白裁剪带（页眉与页码印在这里）。",
        "部分打印机上下都有 3–5 mm 不可打印边距：请在打印机属性的“高级 / 页面设置”里选“无边距 / 满版”，避免上格最顶边或下格最底边被裁掉。",
        "打印完成后沿 2 条横向灰色虚线（距纸顶 120 / 177 mm）剪开：去掉中间 57 mm 裁剪区（页眉与页码所在），得到 2 张 210 × 120 mm；上格顶边和下格底边就是纸边，不用再裁，整页只需 2 刀。单份模式（每页 1 份居中）沿 88.5 / 208.5 mm 两条虚线剪开，也是 2 刀。",
        "单面、双面打印都支持；双面打印时注意按奇偶页顺序整理。",
    ]
    for i, tx in enumerate(prints, 1):
        m.item(f"{i}.", tx)
        m.gap(0.6)

    # 七、常见问题
    m.ensure(66)
    m.h1("七、常见问题")
    faqs = [
        ("为什么整页只要裁 2 刀？", "默认两联版式把上格贴到 A4 纸顶（0–120 mm）、下格贴到 A4 纸底（177–297 mm），上下两条外边本身就是纸边，不用画线也不用裁；页眉和页码挪到了中间 120–177 mm 的裁剪区，不占票据位置。只需沿 120、177 mm 两条横向虚线剪开，去掉中间 57 mm 裁剪区即可。"),
        ("点“直接打印”提示找不到打印机？", "先在 Windows 的“设置 → 蓝牙和其他设备 → 打印机和扫描仪”里添加打印机，并确认能正常打印；软件打印对话框会列出系统里已安装的打印机，选中后确认即可。"),
        ("直接打印会缩放尺寸吗？", "不会。软件固定 A4 纵向、满页 100% 输出并锁定纸张方向；如果打印机驱动里设置了“适合页面”，请在驱动属性里改回实际大小 100%。"),
        ("两联上下贴纸边，顶边和底边会被打印机裁掉吗？", "部分打印机上下都有 3–5 mm 不可打印边距；请把打印机属性设为“无边距 / 满版”，或打印后检查上格顶边和下格底边内容是否完整。"),
        ("竖版发票导出来是横着的，正常吗？", "正常。竖版 A4 发票会自动顺时针旋转 90°，让长边沿 210 mm 展开，票面更大、字更清楚。若想竖着放，把旋转改成 0° 即可，内容会按比例缩小到 120 mm 高度以内。"),
        ("一张 A4 只想放一份怎么设置？", "在中间预览区右上角把“每页”从“2 份（默认）”改成“1 份”，当前项会上下居中显示（88.5–208.5 mm），导出或直接打印时每页 1 份、2 条裁剪线。"),
        ("透明底的 PNG 会变黑吗？", "不会，透明部分会自动铺成白底。"),
        ("手机拍的照片方向不对怎么办？", "照片会按 EXIF 方向自动转正；仍不对的，选中后手动点旋转 90° / 180° / 270°。"),
        ("加密或损坏的 PDF 怎么处理？", "程序会跳过这一份并提示原因，不影响其他文件继续导入和导出。"),
        ("软件需要联网吗？会上传文件吗？", "不需要联网，全部在本机处理，文件不会上传。"),
    ]
    for q, a in faqs:
        m.ensure(24)
        m.item("问", q, size=9.5, marker_color=BLUE)
        m.item("答", a, size=9.5, marker_color=GRAY)
        m.gap(0.8)

    # 八、示例、验证与源码
    m.ensure(42)
    m.h1("八、示例文件、验证与源码")
    m.item("●", "5 个文件、共 6 份演示内容（横版电子发票 PDF、竖版电子发票 PDF、两页差旅审批单 PDF（2 份）、竖版出租车票 PNG、透明底餐饮小票 PNG），全部标有“演示样票”，不是真实票据。", bold_prefix="示例文件：", size=9.3)
    m.item("●", "批量合并每页 2 份（3 页 A4）、批量合并每页 1 份（6 页 A4）、单个导出居中（1 页 A4）。", bold_prefix="示例输出：", size=9.3)
    m.item("●", "C版_报销单排版助手.exe --self-test D:\\check，会生成自检报告和样例 PDF（含 2 条裁剪线与页眉位置校验，一般使用不需要）。", bold_prefix="自检命令：", size=9.3)
    m.item("●", "源码在“源代码”文件夹，入口 main.py；Python 3.12 安装依赖后可直接运行或重新打包：", bold_prefix="源码与重打包：", size=9.3)
    m.y += 0.5
    for cmd in ["pip install -r 源代码\\requirements.txt", "python 源代码\\main.py", "python -m unittest discover -s 源代码\\tests -v", "pwsh -File 源代码\\build_exe.ps1"]:
        m.item("→", cmd, size=8.8, marker_color=GRAY)
    m.gap(2.0)
    m.para("说明：本软件只负责按 210 × 120 mm 版式排版和生成 A4 打印 PDF，不改变票据本身的真实性与法律效力；示例文件均为虚构演示内容。", size=8.6, color=GRAY)

    m._footer()
    m.doc.subset_fonts()
    m.doc.set_metadata({"title": "报销单排版助手 使用说明", "author": "报销单排版助手", "subject": "210×120mm 报销单 A4 两联排版工具"})
    m.doc.save(OUT, garbage=4, deflate=True)
    m.doc.close()
    print("manual written:", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    build()