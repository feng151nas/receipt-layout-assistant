"""排版引擎自动化测试：尺寸、方向、裁切、裁剪线、导入与导出。"""
from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageDraw

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from receipt_layout import engine  # noqa: E402
from receipt_layout.engine import (  # noqa: E402
    A4_H_MM,
    A4_W_MM,
    MM_TO_PT,
    SLOT_H_MM,
    SLOT_W_MM,
    LayoutItem,
    export_individual,
    export_items,
    load_items_from_paths,
    pick_auto_rotation,
)

DPI = 150
PX_PER_MM = DPI / 25.4


def _render_page(page: fitz.Page, dpi: int = DPI) -> Image.Image:
    pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _page_img(pdf_path: Path, page_no: int = 0) -> Image.Image:
    doc = fitz.open(pdf_path)
    try:
        return _render_page(doc[page_no])
    finally:
        doc.close()


def _px(img: Image.Image, x_mm: float, y_mm: float) -> tuple[int, int, int]:
    x = min(img.width - 1, max(0, int(round(x_mm * PX_PER_MM))))
    y = min(img.height - 1, max(0, int(round(y_mm * PX_PER_MM))))
    return img.getpixel((x, y))


def _is_white(rgb: tuple[int, int, int], tol: int = 12) -> bool:
    return all(c >= 255 - tol for c in rgb)


def _classify(rgb: tuple[int, int, int]) -> str:
    palette = {
        "red": (255, 0, 0),
        "green": (0, 178, 0),
        "blue": (0, 0, 255),
        "orange": (255, 153, 0),
    }
    best = min(palette, key=lambda k: sum((rgb[i] - palette[k][i]) ** 2 for i in range(3)))
    dist = math.sqrt(sum((rgb[i] - palette[best][i]) ** 2 for i in range(3)))
    if dist > 110:
        raise AssertionError(f"颜色 {rgb} 无法归类（最近 {best} 距离 {dist:.1f}）")
    return best


def _horizontal_crop_lines(page: fitz.Page) -> list[float]:
    """返回裁剪线中横贯 A4 的横向虚线 y 坐标（mm，按页面自上而下）。"""
    ys = []
    for d in page.get_drawings():
        col = d.get("color")
        if not col:
            continue
        if (
            abs(col[0] - engine.CROP_LINE_COLOR[0]) < 0.02
            and abs(col[1] - engine.CROP_LINE_COLOR[1]) < 0.02
            and abs(col[2] - engine.CROP_LINE_COLOR[2]) < 0.02
            and abs(d.get("width", 0) - 0.45) < 0.02
        ):
            for item in d["items"]:
                if item[0] == "l":
                    p1, p2 = item[1], item[2]
                    if abs(p1.y - p2.y) < 1e-3 and abs(p2.x - p1.x) > 500:
                        ys.append(round(p1.y / MM_TO_PT, 2))
    return sorted(set(ys))


def _text_line_boxes_mm(page: fitz.Page, needle: str) -> list[tuple[float, float, float, float]]:
    """返回包含指定文字的行包围盒（mm，按页面自上而下）。"""
    boxes = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line["spans"])
            if needle in text:
                x0, y0, x1, y1 = line["bbox"]
                boxes.append((x0 / MM_TO_PT, y0 / MM_TO_PT, x1 / MM_TO_PT, y1 / MM_TO_PT))
    return boxes


def _make_corner_pdf(path: Path, width: float = 300, height: float = 500, rotate: int = 0) -> None:
    """TL 红、TR 绿、BL 蓝、BR 橙。"""
    doc = fitz.open()
    p = doc.new_page(width=width, height=height)
    p.draw_rect(fitz.Rect(0, 0, width, height), fill=(1, 1, 1))
    p.draw_rect(fitz.Rect(0, 0, 80, 80), fill=(1, 0, 0))
    p.draw_rect(fitz.Rect(width - 80, 0, width, 80), fill=(0, 0.7, 0))
    p.draw_rect(fitz.Rect(0, height - 80, 80, height), fill=(0, 0, 1))
    p.draw_rect(fitz.Rect(width - 80, height - 80, width, height), fill=(1, 0.6, 0))
    if rotate:
        p.set_rotation(rotate)
    doc.save(path)
    doc.close()


def _make_solid_png(path: Path, w: int, h: int, color=(255, 0, 0), mode="RGB", alpha_bg=False) -> None:
    if mode == "RGBA":
        img = Image.new("RGBA", (w, h), (255, 255, 255, 0) if alpha_bg else color + (255,))
        d = ImageDraw.Draw(img)
        d.rectangle((w // 4, h // 4, w * 3 // 4, h * 3 // 4), fill=color + (255,))
    else:
        img = Image.new("RGB", (w, h), color)
    img.save(path)


class GeometryTests(unittest.TestCase):
    def test_auto_rotation(self):
        self.assertEqual(pick_auto_rotation(600, 300), 0)
        self.assertEqual(pick_auto_rotation(300, 600), 90)
        self.assertEqual(pick_auto_rotation(100, 100), 0)

    def test_fit_sizes(self):
        # 2:1 横图 → 宽度顶满 210，高 105
        it = LayoutItem(Path("x.png"), "image", 0, 1, "x.png", 300, 150)
        it.reset_auto()
        self.assertEqual(it.rotation, 0)
        self.assertAlmostEqual(it.fit_size_mm()[0], 210.0, places=5)
        self.assertAlmostEqual(it.fit_size_mm()[1], 105.0, places=5)
        self.assertFalse(it.overflows())

        # 竖版 A4 PDF 自动旋转 90° → 高 120，宽 120*297/210
        it = LayoutItem(Path("a.pdf"), "pdf", 0, 1, "a.pdf", 595.2756, 841.8898)
        it.reset_auto()
        self.assertEqual(it.rotation, 90)
        fw, fh = it.fit_size_mm()
        self.assertAlmostEqual(fh, 120.0, places=5)
        self.assertAlmostEqual(fw, 120.0 * 841.8898 / 595.2756, places=4)

        # 手动转回 0° → 高 120，宽 84.85
        it.set_rotation(0)
        fw, fh = it.fit_size_mm()
        self.assertAlmostEqual(fh, 120.0, places=5)
        self.assertAlmostEqual(fw, 120.0 * 595.2756 / 841.8898, places=4)
        self.assertFalse(it.is_auto)

        # 方图 → 120×120 居中
        it = LayoutItem(Path("s.png"), "image", 0, 1, "s.png", 100, 100)
        it.reset_auto()
        self.assertEqual(it.fit_size_mm(), (120.0, 120.0))
        self.assertEqual(it.content_rect_mm(), (45.0, 0.0, 165.0, 120.0))

    def test_zoom_offsets_and_reset(self):
        it = LayoutItem(Path("x.png"), "image", 0, 1, "x.png", 300, 150)
        it.reset_auto()
        it.set_zoom(1.25)
        it.set_offsets(10, -4)
        self.assertAlmostEqual(it.display_size_mm()[0], 262.5, places=5)
        self.assertTrue(it.overflows())
        self.assertFalse(it.is_auto)
        it.set_zoom(99)
        self.assertAlmostEqual(it.zoom, engine.MAX_ZOOM)
        it.set_zoom(0.01)
        self.assertAlmostEqual(it.zoom, engine.MIN_ZOOM)
        it.reset_auto()
        self.assertTrue(it.is_auto)
        self.assertFalse(it.overflows())


class ExportGeometryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_two_up_layout_dimensions_and_crop_lines(self):
        # 1.75 比例图片，自动适配后正好铺满 210×120
        img = self.dir / "fill.png"
        _make_solid_png(img, 350, 200, (255, 0, 0))
        res = load_items_from_paths([img])
        item = res.items[0]
        self.assertAlmostEqual(item.fit_size_mm()[0], 210.0, places=5)
        self.assertAlmostEqual(item.fit_size_mm()[1], 120.0, places=5)

        out = self.dir / "two_up.pdf"
        items = [item, item, item]  # 3 份 → 2 页，第二页只有上格
        # 同一对象不能同时代表多项？导出只读取属性，可复用；为真实起见复制 id 副本
        import copy

        clones = []
        for _ in range(3):
            c = copy.copy(item)
            c.id = f"id-{len(clones)}"
            clones.append(c)
        r = export_items(clones, out, per_page=2)
        self.assertEqual(r.page_count, 2)
        self.assertEqual(r.item_count, 3)
        doc = fitz.open(out)
        try:
            self.assertEqual(doc.page_count, 2)
            for page in doc:
                self.assertAlmostEqual(page.rect.width / MM_TO_PT, 210.0, places=2)
                self.assertAlmostEqual(page.rect.height / MM_TO_PT, 297.0, places=2)
            # 第 1 页：上格贴纸顶（0–120 mm）、下格贴纸底（177–297 mm），横向裁剪线共 2 条
            self.assertEqual(_horizontal_crop_lines(doc[0]), [120.0, 177.0])
            # 第 2 页：只有上格有内容，仅 1 条裁剪线（120 mm）
            self.assertEqual(_horizontal_crop_lines(doc[1]), [120.0])
            # 页眉页码存在，且两联时位于中间 57 mm 裁剪区（120–177 mm）
            for pg_idx, page in enumerate(doc):
                page_no_text = f"第 {pg_idx + 1} / 2 页"
                self.assertIn(page_no_text, page.get_text())
                for needle in ("报销单粘贴页", page_no_text):
                    boxes = _text_line_boxes_mm(page, needle)
                    self.assertTrue(boxes, f"第 {pg_idx + 1} 页找不到页眉文字：{needle}")
                    for box in boxes:
                        self.assertGreaterEqual(box[1], 120.0, f"{needle} 超出中间裁剪区上沿：{box}")
                        self.assertLessEqual(box[3], 177.0, f"{needle} 超出中间裁剪区下沿：{box}")

            p1 = _render_page(doc[0])
            # 上格 0–120 mm，贴住纸顶；下格 177–297 mm，贴住纸底
            for y in (1.0, 30.0, 70.0, 110.0, 119.0):
                self.assertEqual(_classify(_px(p1, 100, y)), "red")
            for y in (187.0, 230.0, 290.0, 295.5):
                self.assertEqual(_classify(_px(p1, 100, y)), "red")
            # 中间裁剪带 120–177 mm 为白色（页眉文字在左右两端，不在 x=100）
            for y in (125.0, 135.0, 160.0, 172.0):
                self.assertTrue(_is_white(_px(p1, 100, y)), (y, _px(p1, 100, y)))

            p2 = _render_page(doc[1])
            self.assertEqual(_classify(_px(p2, 100, 80)), "red")
            for y in (125.0, 160.0, 220.0, 290.0):
                self.assertTrue(_is_white(_px(p2, 100, y)), (y, _px(p2, 100, y)))
        finally:
            doc.close()

    def test_single_export_centered_and_crop_lines(self):
        img = self.dir / "fill.png"
        _make_solid_png(img, 350, 200, (0, 0, 255))
        item = load_items_from_paths([img]).items[0]
        out = self.dir / "single.pdf"
        r = export_items([item], out, per_page=1)
        self.assertEqual(r.page_count, 1)
        doc = fitz.open(out)
        try:
            # 单份居中：88.5 ~ 208.5 mm
            self.assertEqual(_horizontal_crop_lines(doc[0]), [88.5, 208.5])
            self.assertIn("第 1 / 1 页", doc[0].get_text())
            p = _render_page(doc[0])
            self.assertTrue(_is_white(_px(p, 100, 60)))
            self.assertEqual(_classify(_px(p, 100, 150)), "blue")
            self.assertTrue(_is_white(_px(p, 100, 240)))
        finally:
            doc.close()

    def test_pdf_rotation_matches_clockwise_rules(self):
        # 未旋转源：TL红 TR绿 BL蓝 BR橙；顺时针 90° 后应为 TL蓝 TR红 BL橙 BR绿
        src = self.dir / "corners.pdf"
        _make_corner_pdf(src)
        item = load_items_from_paths([src]).items[0]
        # 横竖：300×500 竖版 → 自动 90°
        self.assertEqual(item.auto_rotation, 90)
        self.assertEqual(item.rotation, 90)
        # 自动 90°：旋转后 500×300，适配 200×120，居中
        fw, fh = item.fit_size_mm()
        self.assertAlmostEqual(fh, 120.0, places=5)
        self.assertAlmostEqual(fw, 200.0, places=5)
        out = self.dir / "rot90.pdf"
        export_items([item], out, per_page=1)
        p = _render_page(fitz.open(out)[0])
        x0, y0, x1, y1 = item.content_rect_mm()
        top = 88.5
        # content_rect 相对槽位；槽位 x=0
        def at(px_mm, py_mm):
            return _classify(_px(p, px_mm, top + py_mm))

        self.assertEqual(at(x0 + 10, y0 + 8), "blue")       # TL ← 原 BL
        self.assertEqual(at(x1 - 10, y0 + 8), "red")        # TR ← 原 TL
        self.assertEqual(at(x0 + 10, y1 - 8), "orange")     # BL ← 原 BR
        self.assertEqual(at(x1 - 10, y1 - 8), "green")      # BR ← 原 TR

    def test_intrinsic_rotate_pdf_with_extra_rotation(self):
        # 源页面底层 300×500，/Rotate 90 → 视觉 500×300：TL蓝 TR红 BL橙 BR绿
        src = self.dir / "intrinsic.pdf"
        _make_corner_pdf(src, rotate=90)
        item = load_items_from_paths([src]).items[0]
        self.assertEqual(item.intrinsic_rotation, 90)
        self.assertEqual(item.auto_rotation, 0)
        self.assertEqual(item.rotation, 0)

        out0 = self.dir / "intrinsic_auto.pdf"
        export_items([item], out0, per_page=1)
        p = _render_page(fitz.open(out0)[0])
        x0, y0, x1, y1 = item.content_rect_mm()
        top = 88.5

        def at(page_img, item_obj, px_mm, py_mm):
            return _classify(_px(page_img, px_mm, top + py_mm))

        # 自动：保持视觉方向 500×300 → 200×120
        self.assertAlmostEqual(item.fit_size_mm()[0], 200.0, places=5)
        self.assertAlmostEqual(item.fit_size_mm()[1], 120.0, places=5)
        self.assertEqual(at(p, item, x0 + 10, y0 + 8), "blue")
        self.assertEqual(at(p, item, x1 - 10, y0 + 8), "red")
        self.assertEqual(at(p, item, x0 + 10, y1 - 8), "orange")
        self.assertEqual(at(p, item, x1 - 10, y1 - 8), "green")

        # 额外手动顺时针 90°：视觉再顺时针转 90° → TL橙 TR蓝 BL绿 BR红；尺寸 72×120
        item.set_rotation(90)
        self.assertAlmostEqual(item.fit_size_mm()[0], 72.0, places=4)
        self.assertAlmostEqual(item.fit_size_mm()[1], 120.0, places=5)
        out1 = self.dir / "intrinsic_extra90.pdf"
        export_items([item], out1, per_page=1)
        p1 = _render_page(fitz.open(out1)[0])
        x0, y0, x1, y1 = item.content_rect_mm()
        self.assertEqual(at(p1, item, x0 + 8, y0 + 8), "orange")
        self.assertEqual(at(p1, item, x1 - 8, y0 + 8), "blue")
        self.assertEqual(at(p1, item, x0 + 8, y1 - 8), "green")
        self.assertEqual(at(p1, item, x1 - 8, y1 - 8), "red")

    def test_clipping_zoom_offset_and_white_outside(self):
        img = self.dir / "fill.png"
        _make_solid_png(img, 350, 200, (255, 0, 0))
        item = load_items_from_paths([img]).items[0]
        item.set_zoom(1.5)
        item.set_offsets(35.0, -25.0)
        self.assertTrue(item.overflows())
        out = self.dir / "overflow.pdf"
        export_items([item], out, per_page=1)
        doc = fitz.open(out)
        p = _render_page(doc[0])
        # 槽位 88.5..208.5mm：内容溢出也不能越界
        self.assertTrue(_is_white(_px(p, 100, 88.0)), _px(p, 100, 88.0))
        self.assertTrue(_is_white(_px(p, 100, 209.0)), _px(p, 100, 209.0))
        self.assertTrue(_is_white(_px(p, 2, 75.0)), _px(p, 2, 75.0))
        # 槽内应为红色（裁剪线附近除外）
        for x, y in [(6, 92), (100, 100), (200, 150), (205, 205), (100, 205)]:
            self.assertEqual(_classify(_px(p, x, y)), "red", (x, y, _px(p, x, y)))
        self.assertEqual(_horizontal_crop_lines(doc[0]), [88.5, 208.5])
        doc.close()

    def test_vector_pdf_stays_vector(self):
        src = self.dir / "vec.pdf"
        doc = fitz.open()
        pg = doc.new_page(width=600, height=300)
        pg.draw_rect(fitz.Rect(0, 0, 600, 300), color=(0.1, 0.2, 0.4), fill=(0.95, 0.97, 1.0))
        pg.insert_text((30, 80), "VECTOR PDF", fontsize=28)
        doc.save(src)
        doc.close()
        item = load_items_from_paths([src]).items[0]
        out = self.dir / "vec_out.pdf"
        export_items([item], out, per_page=1)
        od = fitz.open(out)
        try:
            # 输入是纯矢量 PDF，输出中不应出现整页位图
            self.assertEqual(len(od[0].get_images(full=True)), 0)
            self.assertIn("VECTOR PDF", od[0].get_text())
        finally:
            od.close()

    def test_transparent_png_flattens_to_white(self):
        img = self.dir / "alpha.png"
        _make_solid_png(img, 350, 200, (255, 0, 0), mode="RGBA", alpha_bg=True)
        item = load_items_from_paths([img]).items[0]
        out = self.dir / "alpha.pdf"
        export_items([item], out, per_page=1)
        p = _render_page(fitz.open(out)[0])
        # 透明区域应显示白底，中间 50% 区域为红块
        self.assertTrue(_is_white(_px(p, 10, 95)), _px(p, 10, 95))
        self.assertEqual(_classify(_px(p, 105, 148)), "red")

    def test_jpeg_exif_orientation(self):
        raw = Image.new("RGB", (200, 100), (255, 0, 0))  # 存储 200×100
        d = ImageDraw.Draw(raw)
        d.rectangle((0, 0, 60, 40), fill=(0, 0, 255))
        exif = raw.getexif()
        exif[0x0112] = 6  # 显示时顺时针旋转 90° → 100×200 竖图
        path = self.dir / "exif.jpg"
        raw.save(path, exif=exif, quality=95)
        item = load_items_from_paths([path]).items[0]
        self.assertEqual((item.source_w, item.source_h), (100.0, 200.0))
        self.assertEqual(item.auto_rotation, 90)
        out = self.dir / "exif.pdf"
        export_items([item], out, per_page=1)
        # 显示方向 100×200，再自动旋转 90° → 200×100 内容，居中于槽位；左上角附近应为存储左上角对应的颜色
        p = _render_page(fitz.open(out)[0])
        x0, y0, x1, y1 = item.content_rect_mm()
        top = 88.5
        # 存储左上蓝块经 EXIF 顺时针 90° 到右上；再自动顺时针 90° 到右下
        self.assertEqual(_classify(_px(p, x1 - 6, top + y1 - 6)), "blue", (x1, y1, _px(p, x1 - 6, top + y1 - 6)))


class ImportExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_multipage_pdf_and_duplicate_skip(self):
        pdf = self.dir / "multi.pdf"
        doc = fitz.open()
        for i in range(3):
            p = doc.new_page(width=420, height=680)
            p.insert_text((40, 80), f"PAGE {i + 1}", fontsize=24)
        doc.save(pdf)
        doc.close()

        res = load_items_from_paths([pdf])
        self.assertEqual(len(res.items), 3)
        self.assertEqual([i.page_index for i in res.items], [0, 1, 2])
        self.assertTrue(all(i.page_count == 3 for i in res.items))
        self.assertEqual(res.items[1].display_name, "multi.pdf（第 2 页）")
        self.assertTrue(all(i.auto_rotation == 90 for i in res.items))
        self.assertEqual(res.items[1].export_stem(), "multi_第2页")

        again = load_items_from_paths([pdf], [i.key for i in res.items])
        self.assertEqual(len(again.items), 0)
        self.assertEqual(again.skipped_duplicates, 3)
        self.assertFalse(again.errors)

    def test_folder_expand_and_unsupported(self):
        folder = self.dir / "batch"
        sub = folder / "sub"
        sub.mkdir(parents=True)
        Image.new("RGB", (350, 200), "red").save(folder / "01.png")
        Image.new("RGB", (350, 200), "blue").save(sub / "02.png")
        (folder / "note.txt").write_text("not supported", encoding="utf-8")
        res = load_items_from_paths([folder])
        self.assertEqual(len(res.items), 2)
        self.assertEqual(res.unsupported, 1)
        self.assertEqual([i.display_name for i in res.items], ["01.png", "02.png"])

    def test_export_individual_unique_names_and_errors(self):
        pdf = self.dir / "multi.pdf"
        doc = fitz.open()
        for i in range(2):
            p = doc.new_page(width=500, height=300)
            p.draw_rect(p.rect, fill=(0.9, 0.9, 1))
            p.insert_text((30, 60), f"P{i}", fontsize=20)
        doc.save(pdf)
        doc.close()
        # 两份同名不同页 + 一份不同目录同名，保证不互相覆盖
        d2 = self.dir / "other"
        d2.mkdir()
        same = d2 / "multi.pdf"
        doc = fitz.open()
        p = doc.new_page(width=500, height=300)
        p.insert_text((30, 60), "X", fontsize=20)
        doc.save(same)
        doc.close()
        res = load_items_from_paths([pdf, same])
        self.assertEqual(len(res.items), 3)
        out_dir = self.dir / "individual"
        results = export_individual(res.items, out_dir)
        names = [r.output_path.name for r in results]
        self.assertEqual(len(set(n.lower() for n in names)), 3)
        self.assertTrue(all(r.page_count == 1 for r in results))
        self.assertTrue(all((out_dir / n).exists() for n in names))

        # 坏文件与加密 PDF 给出错误但不崩溃
        bad = self.dir / "bad.pdf"
        bad.write_bytes(b"not a pdf at all")
        enc = self.dir / "enc.pdf"
        doc = fitz.open()
        pg = doc.new_page(width=300, height=300)
        pg.insert_text((30, 60), "secret", fontsize=16)
        doc.save(enc, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
        doc.close()
        bad_res = load_items_from_paths([bad, enc, self.dir / "missing.png"])
        self.assertEqual(len(bad_res.items), 0)
        self.assertGreaterEqual(len(bad_res.errors), 2)
        self.assertTrue(any("加密" in e for e in bad_res.errors))

    def test_output_overwrite_and_parent_creation(self):
        img = self.dir / "x.png"
        _make_solid_png(img, 350, 200)
        item = load_items_from_paths([img]).items[0]
        out = self.dir / "nested" / "dir" / "out.pdf"
        export_items([item], out, per_page=1)
        self.assertTrue(out.exists())
        first_size = out.stat().st_size
        export_items([item], out, per_page=1)
        self.assertTrue(out.exists())
        self.assertGreater(out.stat().st_size, 1000)
        self.assertGreater(first_size, 1000)
        # 目录里不残留临时文件
        self.assertEqual([p.name for p in out.parent.iterdir()], ["out.pdf"])


if __name__ == "__main__":
    unittest.main(verbosity=2)