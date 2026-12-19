"""生成演示用示例票据与示例输出（全部为虚构演示内容，不是真实发票）。"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from receipt_layout import engine  # noqa: E402

MM = 72.0 / 25.4
FONT_HEI_PATH = r"C:\Windows\Fonts\simhei.ttf"
FONT_YH_PATH = r"C:\Windows\Fonts\msyh.ttc"
FONT_YHB_PATH = r"C:\Windows\Fonts\msyhbd.ttc"
HEI = fitz.Font(fontfile=FONT_HEI_PATH)

DARK = (0.12, 0.15, 0.20)
BLUE = (0.15, 0.32, 0.62)
LIGHT_BLUE = (0.92, 0.95, 0.995)
GRAY = (0.45, 0.49, 0.55)
LIGHT_GRAY = (0.80, 0.83, 0.88)
LINE = (0.60, 0.64, 0.70)
RED = (0.82, 0.12, 0.12)
ORANGE = (0.90, 0.48, 0.08)
PALE_ORANGE = (1.0, 0.95, 0.86)
PALE_GRAY = (0.965, 0.97, 0.98)


# ===========================================================================
# PyMuPDF 画票辅助
# ===========================================================================
def new_page(doc: fitz.Document, w_mm: float, h_mm: float):
    page = doc.new_page(width=w_mm * MM, height=h_mm * MM)
    page.insert_font(fontname="hei", fontfile=FONT_HEI_PATH)
    return page


def txt(page, x_mm, y_mm, text, size=9, color=DARK, align="left", box_w=None):
    """在毫米坐标上写文字；y_mm 为基线。align: left/center/right；box_w 为对齐框宽度。"""
    w = HEI.text_length(text, fontsize=size) / MM
    x = x_mm
    if align == "center" and box_w is not None:
        x = x_mm + (box_w - w) / 2
    elif align == "right" and box_w is not None:
        x = x_mm + box_w - w
    page.insert_text(fitz.Point(x * MM, y_mm * MM), text, fontname="hei", fontsize=size, color=color)
    return w


def hline(page, x1_mm, y_mm, x2_mm, color=LINE, width=0.5, dashes=None):
    page.draw_line(
        fitz.Point(x1_mm * MM, y_mm * MM),
        fitz.Point(x2_mm * MM, y_mm * MM),
        color=color,
        width=width,
        dashes=dashes,
    )


def vline(page, x_mm, y1_mm, y2_mm, color=LINE, width=0.5):
    page.draw_line(fitz.Point(x_mm * MM, y1_mm * MM), fitz.Point(x_mm * MM, y2_mm * MM), color=color, width=width)


def rect(page, x1_mm, y1_mm, x2_mm, y2_mm, color=LINE, fill=None, width=0.6):
    page.draw_rect(
        fitz.Rect(x1_mm * MM, y1_mm * MM, x2_mm * MM, y2_mm * MM),
        color=color,
        fill=fill,
        width=width,
    )


def qr_code(page, x_mm, y_mm, size_mm=18, seed=7):
    n = 21
    cell = size_mm / n
    rnd = random.Random(seed)
    for r in range(n):
        for c in range(n):
            finder = (r < 7 and c < 7) or (r < 7 and c >= n - 7) or (r >= n - 7 and c < 7)
            if finder:
                rr, cc = r, c
                if c >= n - 7:
                    cc = c - (n - 7)
                if r >= n - 7:
                    rr = r - (n - 7)
                on = rr in (0, 6) or cc in (0, 6) or (2 <= rr <= 4 and 2 <= cc <= 4)
            else:
                on = rnd.random() < 0.46
            if on:
                page.draw_rect(
                    fitz.Rect(
                        (x_mm + c * cell) * MM,
                        (y_mm + r * cell) * MM,
                        (x_mm + (c + 1) * cell) * MM,
                        (y_mm + (r + 1) * cell) * MM,
                    ),
                    color=None,
                    fill=(0.08, 0.09, 0.11),
                )


def stamp(page, cx_mm, cy_mm, rx_mm, ry_mm, line1="发票专用章", line2="（演示）", angle=0):
    page.draw_oval(
        fitz.Rect((cx_mm - rx_mm) * MM, (cy_mm - ry_mm) * MM, (cx_mm + rx_mm) * MM, (cy_mm + ry_mm) * MM),
        color=RED,
        width=1.5,
    )
    page.draw_oval(
        fitz.Rect((cx_mm - rx_mm + 1.0) * MM, (cy_mm - ry_mm + 1.0) * MM, (cx_mm + rx_mm - 1.0) * MM, (cy_mm + ry_mm - 1.0) * MM),
        color=RED,
        width=0.6,
    )
    for i, (line, size, dy) in enumerate(((line1, 7.6, -1.5), (line2, 6.4, 6.0))):
        w = HEI.text_length(line, fontsize=size) / MM
        page.insert_text(
            fitz.Point((cx_mm - w / 2) * MM, (cy_mm + dy) * MM),
            line,
            fontname="hei",
            fontsize=size,
            color=RED,
        )


def table(page, x_mm, y_mm, col_widths, rows, row_h=8.5, header_h=9.0, font_size=8.4, header_fill=LIGHT_BLUE):
    total_w = sum(col_widths)
    # 表头
    rect(page, x_mm, y_mm, x_mm + total_w, y_mm + header_h, color=LINE, fill=header_fill, width=0.6)
    cx = x_mm
    for w, text in zip(col_widths, rows[0]):
        txt(page, cx, y_mm + header_h * 0.68, text, size=font_size, color=DARK, align="center", box_w=w)
        cx += w
    # 数据行
    y = y_mm + header_h
    for r, row in enumerate(rows[1:]):
        if r % 2 == 1:
            rect(page, x_mm, y, x_mm + total_w, y + row_h, color=None, fill=(0.985, 0.988, 0.992), width=0)
        rect(page, x_mm, y, x_mm + total_w, y + row_h, color=LINE, width=0.45)
        cx = x_mm
        for ci, (w, text) in enumerate(zip(col_widths, row)):
            align = "left" if ci == 0 else "center"
            if align == "left":
                txt(page, cx + 1.8, y + row_h * 0.68, text, size=font_size, color=DARK)
            else:
                txt(page, cx, y + row_h * 0.68, text, size=font_size, color=DARK, align="center", box_w=w)
            cx += w
        y += row_h
    # 竖线
    cx = x_mm
    for w in col_widths[:-1]:
        cx += w
        vline(page, cx, y_mm, y, color=LINE, width=0.45)
    return y


# ===========================================================================
# 1. 横版电子发票 PDF（210×140 mm）
# ===========================================================================
def make_invoice_landscape(path: Path):
    doc = fitz.open()
    page = new_page(doc, 210, 140)
    rect(page, 5, 5, 205, 135, color=BLUE, fill=(1, 1, 1), width=1.2)

    # 标题
    txt(page, 5, 13.5, "电子发票（普通发票）", size=17.5, color=BLUE, align="center", box_w=200)
    txt(page, 5, 18.6, "DEMO SAMPLE · 演示样票，非真实发票", size=7.2, color=ORANGE, align="center", box_w=200)
    hline(page, 8, 21.0, 202, color=BLUE, width=1.0)
    hline(page, 8, 21.8, 202, color=BLUE, width=0.4)

    # 发票号码 / 日期 / 二维码
    txt(page, 10, 27.0, "发票号码：DEMO202612190001", size=8.2, color=DARK)
    txt(page, 10, 32.0, "开票日期：2026年12月18日", size=8.2, color=DARK)
    qr_code(page, 180, 23.0, size_mm=18, seed=11)
    txt(page, 178, 44.0, "扫码验真（演示）", size=6.0, color=GRAY)

    # 购买方 / 销售方信息
    rect(page, 10, 49, 200, 70, color=LINE, width=0.5)
    vline(page, 106, 49, 70, color=LINE, width=0.5)
    txt(page, 12.5, 56.0, "购买方", size=8.0, color=BLUE)
    txt(page, 27, 56.0, "名称：昆明示例科技有限公司", size=8.4)
    txt(page, 27, 61.5, "统一社会信用代码：91530100DEMO00001X", size=7.6, color=GRAY)
    txt(page, 27, 66.5, "地址电话：昆明市五华区示例路 1 号 0871-00000000", size=7.2, color=GRAY)
    txt(page, 108.5, 56.0, "销售方", size=8.0, color=BLUE)
    txt(page, 123, 56.0, "名称：云南示范商贸有限公司", size=8.4)
    txt(page, 123, 61.5, "统一社会信用代码：91530100DEMO00002B", size=7.6, color=GRAY)
    txt(page, 123, 66.5, "地址电话：昆明市盘龙区演示街 8 号 0871-11111111", size=7.2, color=GRAY)

    # 明细表
    header = ["项目名称", "规格型号", "单位", "数量", "单价", "金额", "税率", "税额"]
    widths = [55, 29, 13, 14, 20, 21, 14, 19]
    rows = [
        header,
        ["*信息技术服务*办公系统维护费", "年度", "项", "1", "1,200.00", "1,200.00", "6%", "72.00"],
        ["*办公用品*复印纸 A4 70g", "500张/包", "箱", "20", "35.00", "700.00", "13%", "91.00"],
        ["", "", "", "", "", "", "", ""],
    ]
    y_after = table(page, 10, 74.0, widths, rows, row_h=7.5, header_h=8.5, font_size=7.8)

    # 合计
    txt(page, 14, y_after + 6.2, "价税合计（大写）：贰仟零陆拾叁元整", size=8.6)
    txt(page, 122, y_after + 6.2, "（小写）￥2,063.00", size=9.4, color=BLUE)
    txt(page, 14, y_after + 11.2, "备注：演示样票，仅用于展示报销单排版效果，不作为报销凭证。", size=6.8, color=GRAY)

    # 印章 + 底部说明
    stamp(page, 177, 119.5, 13.5, 9.2, "发票专用章", "（演示）")
    txt(page, 14, 130.0, "收款人：示例员    复核：复核员    开票人：开票员", size=6.8, color=GRAY)
    doc.subset_fonts()
    doc.set_metadata({"title": "演示电子发票（横版）", "author": "报销单排版助手示例"})
    doc.save(path, garbage=4, deflate=True)
    doc.close()


# ===========================================================================
# 2. 竖版电子发票 PDF（A4 210×297 mm）
# ===========================================================================
def make_invoice_portrait(path: Path):
    doc = fitz.open()
    page = new_page(doc, 210, 297)
    rect(page, 10, 10, 200, 287, color=BLUE, fill=(1, 1, 1), width=1.2)
    txt(page, 10, 25, "电子发票（普通发票）", size=20, color=BLUE, align="center", box_w=190)
    txt(page, 10, 32, "PORTRAIT A4 SAMPLE · 竖版演示样票，非真实发票", size=7.8, color=ORANGE, align="center", box_w=190)
    hline(page, 16, 36.5, 194, color=BLUE, width=1.1)
    hline(page, 16, 37.7, 194, color=BLUE, width=0.4)

    txt(page, 17, 46, "发票号码：DEMO202612190002", size=9.2)
    txt(page, 17, 52, "开票日期：2026年12月18日", size=9.2)
    qr_code(page, 162, 40, size_mm=28, seed=23)
    txt(page, 158, 71, "扫码验真（演示）", size=6.4, color=GRAY)

    # 购买方
    rect(page, 16, 78, 194, 112, color=LINE, width=0.55)
    txt(page, 20, 86, "购买方信息", size=9, color=BLUE)
    txt(page, 20, 93.5, "名称：昆明示例科技有限公司", size=9.4)
    txt(page, 20, 100, "统一社会信用代码：91530100DEMO00001X", size=8.2, color=GRAY)
    txt(page, 20, 106.5, "地址电话：昆明市五华区示例路 1 号  0871-00000000", size=7.8, color=GRAY)

    # 明细表
    header = ["项目名称", "规格型号", "单位", "数量", "单价", "金额", "税率", "税额"]
    widths = [60, 26, 12, 14, 19, 20, 12, 21]
    rows = [header]
    items = [
        ("*住宿*住宿费", "标准间", "间夜", "3", "380.00", "1,140.00", "6%", "68.40"),
        ("*餐饮*工作餐", "10人桌", "桌", "2", "680.00", "1,360.00", "6%", "81.60"),
        ("*运输*客运费", "大巴", "趟", "1", "900.00", "900.00", "9%", "81.00"),
        ("*会议*场地费", "半天", "次", "1", "1,200.00", "1,200.00", "6%", "72.00"),
        ("", "", "", "", "", "", "", ""),
        ("", "", "", "", "", "", "", ""),
    ]
    for it in items:
        rows.append(list(it))
    y_after = table(page, 16, 120, widths, rows, row_h=11.5, header_h=11.5, font_size=8.8)

    txt(page, 20, y_after + 9, "价税合计（大写）：肆仟陆佰零叁元整", size=9.8)
    txt(page, 122, y_after + 9, "（小写）￥4,603.00", size=10.8, color=BLUE)
    txt(page, 20, y_after + 17, "备注：本页为竖版 A4 演示样票。程序会自动顺时针旋转 90°，", size=7.8, color=GRAY)
    txt(page, 20, y_after + 22.5, "让 297 mm 的长边沿 210 mm 方向展开，从而获得更大的票面。", size=7.8, color=GRAY)

    # 销售方
    rect(page, 16, 244, 194, 272, color=LINE, width=0.55)
    txt(page, 20, 251.5, "销售方信息", size=9, color=BLUE)
    txt(page, 20, 259, "名称：翠湖示例酒店有限公司", size=9.4)
    txt(page, 20, 266, "统一社会信用代码：91530100DEMO00003C    地址：昆明市五华区翠湖示例路 9 号", size=8.0, color=GRAY)

    stamp(page, 174, 252, 16, 10.5, "发票专用章", "（演示）", angle=0)
    txt(page, 20, 280.5, "收款人：示例员    复核：复核员    开票人：开票员", size=7.8, color=GRAY)
    doc.subset_fonts()
    doc.set_metadata({"title": "演示电子发票（竖版 A4）", "author": "报销单排版助手示例"})
    doc.save(path, garbage=4, deflate=True)
    doc.close()


# ===========================================================================
# 3. 两页差旅审批单 PDF（A4 竖版 × 2）
# ===========================================================================
def make_travel_two_pages(path: Path):
    doc = fitz.open()
    # 第 1 页：审批单
    page = new_page(doc, 210, 297)
    rect(page, 14, 16, 196, 281, color=LINE, width=0.9, fill=(1, 1, 1))
    txt(page, 14, 32, "差旅费报销审批单", size=20, color=BLUE, align="center", box_w=182)
    txt(page, 14, 39, "TRAVEL EXPENSE APPROVAL · 演示样票", size=8, color=ORANGE, align="center", box_w=182)
    hline(page, 20, 43.5, 190, color=BLUE, width=1.0)

    # 基本信息表
    widths = [26, 38, 26, 38, 22, 32]
    rows = [
        ["出差人", "示例员工", "部门", "工程管理部", "工号", "DEMO-018"],
        ["出差事由", "项目现场验收及资料交接", "", "", "出差天数", "4 天"],
        ["出发日期", "2026-12-08", "返回日期", "2026-12-11", "地点", "昆明—景洪"],
        ["审批人", "示例经理", "陪同人员", "示例同事", "单据张数", "6 张"],
    ]
    y = 49
    header_h = 13.0
    rect(page, 20, y, 190, y + header_h, color=LINE, fill=LIGHT_BLUE, width=0.55)
    for i, title in enumerate(["出差人", "姓名", "部门", "部门名称", "工号", "编号"]):
        pass
    # 手工绘制，跨列内容用合并格
    data = [
        [("出差人", 24), ("示例员工", 36), ("部门", 24), ("工程管理部", 36), ("工号", 20), ("DEMO-018", 30)],
        [("出差事由", 24), ("项目现场验收及资料交接（演示）", 96), ("出差天数", 20), ("4 天", 30)],
        [("出发日期", 24), ("2026-12-08", 36), ("返回日期", 24), ("2026-12-11", 36), ("地点", 20), ("昆明—景洪", 30)],
        [("审批人", 24), ("示例经理", 36), ("同行人员", 24), ("示例同事", 36), ("附件", 20), ("6 张", 30)],
    ]
    y = 49
    rh = 13.0
    for row in data:
        cx = 20
        for text, w in row:
            is_label = text in ("出差人", "部门", "工号", "出差事由", "出差天数", "出发日期", "返回日期", "地点", "审批人", "同行人员", "附件")
            rect(page, cx, y, cx + w, y + rh, color=LINE, fill=LIGHT_BLUE if is_label else None, width=0.5)
            txt(page, cx + 2, y + rh * 0.66, text, size=8.6, color=DARK)
            cx += w
        y += rh

    # 费用表
    txt(page, 20, y + 11, "费用汇总", size=10, color=BLUE)
    header = ["费用项目", "计算说明", "单据张数", "金额（元）", "备注"]
    widths = [32, 58, 22, 28, 30]
    rows = [header,
            ["城市间交通费", "昆明—景洪往返高铁", "2", "486.00", "二等座"],
            ["住宿费", "3 晚 × 380.00 元", "1", "1,140.00", "标准间"],
            ["伙食补助费", "4 天 × 100.00 元", "0", "400.00", "包干"],
            ["市内交通费", "出租车及网约车", "3", "96.00", "据实报销"],
            ["其他费用", "打印、复印等", "1", "20.00", "办公用品"],
            ["合计", "人民币（大写）贰仟壹佰肆拾贰元整", "7", "2,142.00", ""],
            ]
    y2 = table(page, 20, y + 15, widths, rows, row_h=12.0, header_h=11.0, font_size=8.6)

    # 审批栏
    txt(page, 20, y2 + 13, "审批意见", size=10, color=BLUE)
    y3 = y2 + 17
    rect(page, 20, y3, 190, y3 + 34, color=LINE, width=0.55)
    vline(page, 76, y3, y3 + 34)
    vline(page, 134, y3, y3 + 34)
    txt(page, 24, y3 + 9, "部门负责人意见", size=8.4, color=GRAY)
    txt(page, 24, y3 + 25, "同意报销。 / 示例签字", size=8.6)
    txt(page, 80, y3 + 9, "财务审核意见", size=8.4, color=GRAY)
    txt(page, 80, y3 + 25, "单据齐全，同意。", size=8.6)
    txt(page, 138, y3 + 9, "分管领导意见", size=8.4, color=GRAY)
    txt(page, 138, y3 + 25, "同意。", size=8.6)

    txt(page, 20, 268, "说明：本单据为排版演示样票，全部单位、姓名与金额均为虚构。", size=7.8, color=GRAY)
    stamp(page, 172, 255, 16, 10, "审批专用章", "（演示）")
    txt(page, 170, 277, "第 1 页 / 共 2 页", size=7.4, color=GRAY)

    # 第 2 页：行程明细
    page = new_page(doc, 210, 297)
    rect(page, 14, 16, 196, 281, color=LINE, width=0.9, fill=(1, 1, 1))
    txt(page, 14, 32, "差旅费报销明细表", size=20, color=BLUE, align="center", box_w=182)
    txt(page, 14, 39, "TRAVEL EXPENSE DETAILS · 演示样票", size=8, color=ORANGE, align="center", box_w=182)
    hline(page, 20, 43.5, 190, color=BLUE, width=1.0)

    txt(page, 20, 54, "行程记录", size=10, color=BLUE)
    header = ["日期", "出发地", "到达地", "交通方式", "票据金额", "事由/备注"]
    widths = [30, 28, 28, 30, 26, 28]
    rows = [header,
            ["2026-12-08", "昆明", "景洪", "高铁", "238.00", "项目验收"],
            ["2026-12-08", "景洪站", "示例酒店", "出租车", "32.00", "入住"],
            ["2026-12-09", "示例酒店", "项目现场", "网约车", "26.00", "现场踏勘"],
            ["2026-12-10", "项目现场", "项目现场", "网约车", "18.00", "资料交接"],
            ["2026-12-10", "项目现场", "示例酒店", "出租车", "20.00", "返回"],
            ["2026-12-11", "示例酒店", "景洪站", "网约车", "25.00", "返程"],
            ["2026-12-11", "景洪", "昆明", "高铁", "248.00", "返程"],
            ["", "", "", "", "", ""],
            ]
    y2 = table(page, 20, 60, widths, rows, row_h=11.5, header_h=11.5, font_size=8.6)

    txt(page, 20, y2 + 12, "住宿与补贴明细", size=10, color=BLUE)
    header2 = ["项目", "标准", "天数/数量", "金额（元）", "说明"]
    widths2 = [38, 36, 26, 30, 40]
    rows2 = [header2,
             ["住宿费", "380.00 元/晚", "3 晚", "1,140.00", "翠湖示例酒店"],
             ["伙食补助费", "100.00 元/天", "4 天", "400.00", "按包干标准"],
             ["市内交通费", "据实报销", "6 笔", "121.00", "含往返站点"],
             ["合计", "", "", "1,661.00", "不含城市间交通费 486.00 元"],
             ]
    y3 = table(page, 20, y2 + 16, widths2, rows2, row_h=11.5, header_h=11.0, font_size=8.6)
    txt(page, 20, y3 + 12, "备注：以上行程与金额均为虚构演示数据。", size=8.2, color=GRAY)
    txt(page, 20, y3 + 20.5, "附：电子发票 2 张、出租车票 1 张、餐饮小票 1 张。", size=8.2, color=GRAY)
    stamp(page, 172, 252, 16, 10, "财务审核章", "（演示）")
    txt(page, 20, 270, "报销人：示例员工        审核人：示例财务        日期：2026-12-18", size=8.4, color=GRAY)
    txt(page, 170, 277, "第 2 页 / 共 2 页", size=7.4, color=GRAY)

    doc.subset_fonts()
    doc.set_metadata({"title": "演示差旅费报销审批单（2 页）", "author": "报销单排版助手示例"})
    doc.save(path, garbage=4, deflate=True)
    doc.close()


# ===========================================================================
# PIL 画票辅助（PNG）
# ===========================================================================
def pil_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_YHB_PATH if bold else FONT_YH_PATH
    return ImageFont.truetype(path, size=size)


def p_text(draw, x, y, text, font, fill, anchor="la"):
    draw.text((x, y), text, font=font, fill=fill, anchor=anchor)


def p_stamp(img: Image.Image, cx, cy, rx, ry, line1, line2):
    d = ImageDraw.Draw(img)
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(205, 35, 35, 230), width=7)
    d.ellipse((cx - rx + 12, cy - ry + 12, cx + rx - 12, cy + ry - 12), outline=(205, 35, 35, 210), width=3)
    f1 = pil_font(min(int(ry * 0.52), int(rx * 1.42 / max(len(line1), 1))), bold=True)
    f2 = pil_font(min(int(ry * 0.40), int(rx * 1.42 / max(len(line2), 1))), bold=True)
    d.text((cx, cy - ry * 0.14), line1, font=f1, fill=(205, 35, 35, 235), anchor="mm")
    d.text((cx, cy + ry * 0.40), line2, font=f2, fill=(205, 35, 35, 225), anchor="mm")


def p_qr(draw, x, y, size, seed=5):
    n = 21
    cell = size / n
    rnd = random.Random(seed)
    black = (28, 32, 38)
    for r in range(n):
        for c in range(n):
            finder = (r < 7 and c < 7) or (r < 7 and c >= n - 7) or (r >= n - 7 and c < 7)
            if finder:
                rr, cc = r, c
                if c >= n - 7:
                    cc = c - (n - 7)
                if r >= n - 7:
                    rr = r - (n - 7)
                on = rr in (0, 6) or cc in (0, 6) or (2 <= rr <= 4 and 2 <= cc <= 4)
            else:
                on = rnd.random() < 0.46
            if on:
                draw.rectangle((x + c * cell, y + r * cell, x + (c + 1) * cell, y + (r + 1) * cell), fill=black)


def p_watermark(img: Image.Image, text="演示样票"):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = pil_font(150, bold=True)
    temp = Image.new("RGBA", (760, 240), (0, 0, 0, 0))
    td = ImageDraw.Draw(temp)
    td.text((380, 120), text, font=f, fill=(120, 130, 145, 38), anchor="mm")
    temp = temp.rotate(32, expand=True, resample=Image.Resampling.BICUBIC)
    layer.alpha_composite(temp, (int(img.width * 0.50 - temp.width * 0.5), int(img.height * 0.55 - temp.height * 0.5)))
    img.alpha_composite(layer) if img.mode == "RGBA" else img.paste(Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB"), (0, 0))


def p_dashed_rect(draw, box, color=(170, 180, 195), width=3, dash=16, gap=10):
    x0, y0, x1, y1 = box
    for x in range(x0, x1, dash + gap):
        draw.line((x, y0, min(x + dash, x1), y0), fill=color, width=width)
        draw.line((x, y1, min(x + dash, x1), y1), fill=color, width=width)
    for y in range(y0, y1, dash + gap):
        draw.line((x0, y, x0, min(y + dash, y1)), fill=color, width=width)
        draw.line((x1, y, x1, min(y + dash, y1)), fill=color, width=width)


# ===========================================================================
# 4. 竖版出租车票 PNG（900×1500）
# ===========================================================================
def make_taxi_png(path: Path):
    W, H = 900, 1500
    img = Image.new("RGBA", (W, H), (252, 252, 250, 255))
    d = ImageDraw.Draw(img)
    # 外框
    d.rounded_rectangle((26, 26, W - 26, H - 26), radius=26, fill=(255, 255, 255, 255), outline=(46, 86, 160, 255), width=6)
    d.rounded_rectangle((44, 44, W - 44, H - 44), radius=18, outline=(180, 195, 220, 255), width=2)

    p_watermark(img)
    d = ImageDraw.Draw(img)
    blue = (30, 72, 150)
    dark = (30, 36, 46)
    gray = (100, 110, 124)
    red = (195, 40, 40)

    # 标题
    p_text(d, W // 2, 108, "昆明市出租汽车发票", pil_font(58, True), blue, "mm")
    p_text(d, W // 2, 166, "DEMO TAXI RECEIPT · 演示样票", pil_font(24), (210, 110, 20), "mm")
    d.line((70, 198, W - 70, 198), fill=blue, width=5)

    # 发票代码号码
    f24 = pil_font(28)
    f28 = pil_font(30, True)
    f32 = pil_font(34, True)
    p_text(d, 78, 234, "发票代码：DEMO 0531 0012", f24, gray)
    p_text(d, W - 78, 234, "发票号码：00987654", f24, gray, "ra")
    p_text(d, 78, 284, "车牌号：云A·DEMO1", f24, gray)
    p_text(d, W - 78, 284, "密码：1234 5678 9012", f24, gray, "ra")

    # 主要信息
    y0 = 336
    d.rounded_rectangle((70, y0, W - 70, y0 + 720), radius=18, fill=(247, 250, 255, 255), outline=(185, 200, 225, 255), width=3)
    rows = [
        ("上车时间", "2026-12-18  08:42"),
        ("下车时间", "2026-12-18  09:07"),
        ("里程", "8.6 公里"),
        ("等候时间", "00:05:20"),
        ("单价", "2.20 元/公里"),
        ("燃油附加费", "1.00 元"),
        ("候时费", "1.80 元"),
        ("预约叫车费", "0.00 元"),
    ]
    yy = y0 + 44
    for label, value in rows:
        p_text(d, 112, yy, label, pil_font(31), gray)
        p_text(d, W - 112, yy, value, pil_font(31, True), dark, "ra")
        yy += 70
        d.line((108, yy - 20, W - 108, yy - 20), fill=(222, 229, 240), width=2)

    # 金额框
    by = y0 + 594
    d.rounded_rectangle((104, by, W - 104, by + 98), radius=14, fill=(255, 247, 232, 255), outline=(230, 155, 60, 255), width=3)
    p_text(d, 128, by + 49, "实收金额（元）", pil_font(32, True), dark, "lm")
    p_text(d, W - 128, by + 49, "￥ 32.00", pil_font(60, True), red, "rm")

    # 下半部分：二维码 + 说明
    p_qr(d, 88, 1086, 200, seed=17)
    p_text(d, 188, 1310, "扫码开具电子发票（演示）", pil_font(22), gray, "mm")

    p_text(d, 330, 1080, "温馨提示", pil_font(30, True), blue)
    tips = ["1. 本票为演示样票，非真实发票。", "2. 投诉电话：0871-00000000（演示）。"]
    ty = 1126
    for tip in tips:
        p_text(d, 330, ty, tip, pil_font(23), gray)
        ty += 40

    p_stamp(img, W - 165, 1268, 112, 70, "出租汽车发票", "（演示）专用章")
    d = ImageDraw.Draw(img)
    d.line((70, 1380, W - 70, 1380), fill=(200, 208, 220), width=2)
    p_text(d, W // 2, 1428, "昆明示例出租汽车有限公司 · 演示数据", pil_font(25), gray, "mm")
    img.convert("RGB").save(path, quality=96)


# ===========================================================================
# 5. 竖版餐饮小票 PNG（800×1500，透明外背景）
# ===========================================================================
def make_restaurant_png(path: Path):
    W, H = 800, 1500
    img = Image.new("RGBA", (W, H), (255, 255, 255, 0))  # 透明底
    d = ImageDraw.Draw(img)
    # 白色小票主体（带两侧留白透明边）
    d.rounded_rectangle((34, 30, W - 34, H - 30), radius=22, fill=(255, 255, 255, 255), outline=(60, 132, 110, 255), width=5)
    d.rectangle((46, 46, W - 46, H - 46), outline=(196, 222, 212, 255), width=2)
    p_watermark(img)
    d = ImageDraw.Draw(img)

    green = (20, 115, 92)
    dark = (30, 36, 44)
    gray = (104, 114, 126)
    red = (198, 42, 42)

    p_text(d, W // 2, 112, "春城示例餐饮店", pil_font(56, True), green, "mm")
    p_text(d, W // 2, 172, "结 账 单", pil_font(40, True), dark, "mm")
    p_text(d, W // 2, 222, "DEMO RESTAURANT RECEIPT · 演示样票", pil_font(22), (210, 110, 20), "mm")
    d.line((72, 252, W - 72, 252), fill=green, width=4)
    d.line((72, 262, W - 72, 262), fill=(150, 196, 182), width=2)

    p_text(d, 74, 296, "单号：DEMO-20261218-036", pil_font(26), gray)
    p_text(d, W - 74, 296, "桌号：08 号桌", pil_font(26), gray, "ra")
    p_text(d, 74, 342, "时间：2026-12-18 12:36", pil_font(26), gray)
    p_text(d, W - 74, 342, "人数：4 人", pil_font(26), gray, "ra")

    # 表头
    y = 396
    d.rectangle((72, y, W - 72, y + 58), fill=(236, 247, 243, 255))
    f26b = pil_font(27, True)
    p_text(d, 92, y + 29, "品名", f26b, dark, "lm")
    p_text(d, 440, y + 29, "数量", f26b, dark, "mm")
    p_text(d, 600, y + 29, "单价", f26b, dark, "rm")
    p_text(d, W - 92, y + 29, "金额", f26b, dark, "rm")
    y += 58

    items = [
        ("过桥米线", "2 份", "24.00", "48.00"),
        ("汽锅鸡（小份）", "1 份", "68.00", "68.00"),
        ("小锅米线", "1 份", "22.00", "22.00"),
        ("鲜榨果汁", "3 瓶", "6.00", "18.00"),
    ]
    f28 = pil_font(30)
    f28b = pil_font(30, True)
    for name, qty, price, amount in items:
        p_text(d, 92, y + 34, name, f28, dark, "lm")
        p_text(d, 440, y + 34, qty, f28, dark, "mm")
        p_text(d, 600, y + 34, price, f28, dark, "rm")
        p_text(d, W - 92, y + 34, amount, f28, dark, "rm")
        y += 68
        d.line((88, y, W - 88, y), fill=(225, 233, 230), width=2)

    # 合计
    y += 12
    d.rounded_rectangle((72, y, W - 72, y + 118), radius=14, fill=(255, 247, 235, 255), outline=(232, 160, 70, 255), width=3)
    p_text(d, 98, y + 40, "合 计", pil_font(32, True), dark, "lm")
    p_text(d, W - 98, y + 40, "￥ 156.00", pil_font(54, True), red, "rm")
    p_text(d, 98, y + 88, "大写：壹佰伍拾陆元整    支付方式：微信（演示）", pil_font(23), gray, "lm")
    y += 146

    p_text(d, 74, y + 2, "备注：本小票为排版演示样票，非真实消费凭证。", pil_font(22), gray)
    p_text(d, 74, y + 34, "发票开具：请扫描右侧二维码自助开票（演示）。", pil_font(22), gray)
    p_qr(d, W - 262, y + 82, 180, seed=31)
    p_text(d, W - 172, y + 286, "扫码开票（演示）", pil_font(22), gray, "mm")

    p_stamp(img, 225, 1272, 116, 80, "餐饮发票", "（演示）专用章")
    d = ImageDraw.Draw(img)
    d.line((72, 1386, W - 72, 1386), fill=(200, 218, 212), width=2)
    p_text(d, W // 2, 1432, "谢谢惠顾 · 欢迎下次光临（演示）", pil_font(27), green, "mm")
    img.save(path)


def generate_samples(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = [
        out_dir / "示例1_电子发票_横版.pdf",
        out_dir / "示例2_电子发票_竖版.pdf",
        out_dir / "示例3_差旅审批单_两页.pdf",
        out_dir / "示例4_出租车票_竖版.png",
        out_dir / "示例5_餐饮小票_透明底.png",
    ]
    make_invoice_landscape(files[0])
    make_invoice_portrait(files[1])
    make_travel_two_pages(files[2])
    make_taxi_png(files[3])
    make_restaurant_png(files[4])
    return files


if __name__ == "__main__":
    out = PROJECT / "示例文件"
    files = generate_samples(out)
    print("samples:", files)
    # 生成示例输出
    out_export = PROJECT / "示例输出"
    out_export.mkdir(parents=True, exist_ok=True)
    res = engine.load_items_from_paths([out])
    print("items:", len(res.items), "errors:", res.errors)
    for it in res.items:
        print(" ", it.display_name, "rot", it.rotation, "fit", tuple(round(v, 2) for v in it.fit_size_mm()))
    engine.export_items(res.items, out_export / "示例_批量合并_每页2份.pdf", per_page=2)
    engine.export_items([res.items[0]], out_export / "示例_单个导出_居中.pdf", per_page=1)
    engine.export_items(res.items, out_export / "示例_批量合并_每页1份.pdf", per_page=1)
    print("outputs written to", out_export)