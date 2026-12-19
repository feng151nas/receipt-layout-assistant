"""无界面自检：用于打包后的 EXE 与开发环境冒烟验证。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageDraw

from . import engine
from .engine import APP_NAME, APP_VERSION, MM_TO_PT


def _make_inputs(base: Path) -> Path:
    inputs = base / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)

    # 横版 PDF 发票（矢量）
    doc = fitz.open()
    p = doc.new_page(width=620, height=340)
    p.draw_rect(fitz.Rect(6, 6, 614, 334), color=(0.15, 0.2, 0.3), width=1.6)
    p.draw_rect(fitz.Rect(6, 6, 614, 58), fill=(0.90, 0.94, 1.0))
    p.insert_text((24, 38), "SELF TEST E-INVOICE (LANDSCAPE PDF)", fontsize=17, color=(0.12, 0.25, 0.55))
    for i in range(4):
        y = 88 + i * 42
        p.draw_line(fitz.Point(24, y + 24), fitz.Point(596, y + 24), color=(0.82, 0.85, 0.9), width=0.8)
        p.insert_text((30, y + 16), f"ITEM {i + 1}   QTY {i + 2}   AMOUNT {120.5 + i * 66.8:.2f}", fontsize=12, color=(0.2, 0.2, 0.2))
    p.draw_rect(fitz.Rect(500, 262, 568, 318), color=(0.82, 0.12, 0.12), width=2.2)
    p.insert_text((512, 294), "SEAL", fontsize=11, color=(0.82, 0.12, 0.12))
    doc.save(inputs / "selftest_landscape.pdf")
    doc.close()

    # 两页竖版 PDF：第二页带自转 90°
    doc = fitz.open()
    for i in range(2):
        pg = doc.new_page(width=420, height=680)
        pg.draw_rect(fitz.Rect(5, 5, 415, 675), color=(0.15, 0.25, 0.35), width=1.5)
        pg.draw_rect(fitz.Rect(5, 5, 415, 80), fill=(0.12, 0.45, 0.75) if i == 0 else (0.15, 0.55, 0.35))
        pg.insert_text((24, 50), f"PORTRAIT PDF PAGE {i + 1}", fontsize=20, color=(1, 1, 1))
        for r in range(6):
            y = 120 + r * 78
            pg.draw_rect(fitz.Rect(26, y, 394, y + 48), color=(0.82, 0.85, 0.9), fill=(0.97, 0.98, 1.0))
            pg.insert_text((38, y + 30), f"ROW {r + 1}  DATA 0123456789", fontsize=12, color=(0.25, 0.25, 0.25))
        if i == 1:
            pg.set_rotation(90)
    doc.save(inputs / "selftest_multipage.pdf")
    doc.close()

    # 透明底竖版 PNG
    img = Image.new("RGBA", (520, 900), (255, 255, 255, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((24, 24, 496, 876), radius=24, fill=(255, 255, 255, 255), outline=(30, 70, 180, 255), width=6)
    d.rectangle((50, 50, 470, 156), fill=(255, 236, 205, 255))
    d.text((70, 84), "PORTRAIT PNG (TRANSPARENT BG)", fill=(70, 40, 10, 255))
    for r in range(5):
        yy = 200 + r * 104
        d.rectangle((54, yy, 466, yy + 62), fill=(242, 246, 252, 255), outline=(180, 195, 220, 255), width=2)
        d.text((72, yy + 20), f"LINE {r + 1}  123.45", fill=(30, 40, 60, 255))
    img.save(inputs / "selftest_portrait.png")
    return inputs


def _horizontal_crop_lines(page: fitz.Page) -> list[float]:
    """横向裁剪虚线 y 坐标（mm）。"""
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
    """包含指定文字的行包围盒（mm，按页面自上而下）。"""
    boxes = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line["spans"])
            if needle in text:
                x0, y0, x1, y1 = line["bbox"]
                boxes.append((x0 / MM_TO_PT, y0 / MM_TO_PT, x1 / MM_TO_PT, y1 / MM_TO_PT))
    return boxes


def run_self_test(out_dir: str | os.PathLike[str] | None = None) -> tuple[bool, dict]:
    if out_dir is None:
        out_root = Path(tempfile.mkdtemp(prefix="receipt_layout_selftest_"))
    else:
        out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    report: dict = {"app": APP_NAME, "version": APP_VERSION, "ok": False, "checks": [], "error": None}

    def check(name: str, cond: bool, detail: str = "") -> None:
        report["checks"].append({"name": name, "ok": bool(cond), "detail": detail})
        if not cond:
            raise AssertionError(f"自检失败：{name} {detail}")

    try:
        t0 = time.time()
        inputs = _make_inputs(out_root)
        imp = engine.load_items_from_paths([inputs])
        check("导入 4 份（1 页横版 PDF + 2 页竖版 PDF + 1 张 PNG）", len(imp.items) == 4, f"items={len(imp.items)}, errors={imp.errors}")
        check("无导入错误", not imp.errors, "; ".join(imp.errors))

        pdf_landscape, pdf_p1, pdf_p2, png = imp.items
        check("横版 PDF 不旋转", pdf_landscape.auto_rotation == 0)
        check("竖版 PDF 自动旋转 90°", pdf_p1.auto_rotation == 90)
        check("PDF 自带 /Rotate 90° 的页面按视觉方向识别", pdf_p2.intrinsic_rotation == 90 and pdf_p2.auto_rotation == 0)
        check("竖版 PNG 自动旋转 90°", png.auto_rotation == 90)
        fw, fh = png.fit_size_mm()
        check("竖图旋转后最大化铺满 210×120", abs(fh - 120.0) < 0.01 and 119.0 < fw <= 210.0, f"fit={fw:.2f}x{fh:.2f}mm")

        # 批量合并：每页 2 份 → 2 页；每页 1 份 → 4 页
        merged2 = out_root / "selftest_merged_2up.pdf"
        r2 = engine.export_items(imp.items, merged2, per_page=2)
        check("合并导出（每页 2 份）2 页", r2.page_count == 2 and r2.item_count == 4)
        merged1 = out_root / "selftest_merged_1up.pdf"
        r1 = engine.export_items(imp.items, merged1, per_page=1)
        check("合并导出（每页 1 份）4 页", r1.page_count == 4)

        single = out_root / "selftest_single.pdf"
        rs = engine.export_items([pdf_p1], single, per_page=1)
        check("单个导出 1 页", rs.page_count == 1)
        indiv_dir = out_root / "selftest_individual"
        ri = engine.export_individual(imp.items, indiv_dir)
        check("分别导出 4 个 PDF", len(ri) == 4 and all(p.output_path.exists() for p in ri))

        # 版式核验：两联上下贴纸边（上格 0–120、下格 177–297），每页 2 条横向裁剪线（120 / 177 mm）
        check(
            "两联上格贴纸顶（0–120 mm）",
            abs(engine.TWO_UP_TOPS_MM[0]) < 1e-6,
            f"top={engine.TWO_UP_TOPS_MM[0]:.1f}mm, bottom={engine.TWO_UP_TOPS_MM[0] + engine.SLOT_H_MM:.1f}mm",
        )
        check(
            "两联下格贴纸底（177–297 mm）",
            abs(engine.TWO_UP_TOPS_MM[1] + engine.SLOT_H_MM - engine.A4_H_MM) < 1e-6,
            f"top={engine.TWO_UP_TOPS_MM[1]:.1f}mm, bottom={engine.TWO_UP_TOPS_MM[1] + engine.SLOT_H_MM:.1f}mm",
        )
        doc_m2 = fitz.open(merged2)
        try:
            for i in range(doc_m2.page_count):
                lines_mm = _horizontal_crop_lines(doc_m2[i])
                check(
                    f"两联合并第 {i + 1} 页 2 条横向裁剪线（120/177 mm）",
                    lines_mm == [120.0, 177.0],
                    f"lines={lines_mm}",
                )
                boxes: list[tuple[float, float, float, float]] = []
                for needle in ("报销单粘贴页", f"第 {i + 1} / 2 页"):
                    boxes.extend(_text_line_boxes_mm(doc_m2[i], needle))
                header_ok = bool(boxes) and all(b[1] >= 120.0 and b[3] <= 177.0 for b in boxes)
                check(
                    f"两联合并第 {i + 1} 页页眉页码位于中间裁剪区（120–177 mm）",
                    header_ok,
                    f"boxes={[tuple(round(v, 1) for v in b) for b in boxes]}",
                )
        finally:
            doc_m2.close()

        # 直接打印链路：用 QPrinter 输出 PDF，验证打包内含 QtPrintSupport 且 A4 满页正常
        from PySide6.QtPrintSupport import QPrinter
        from PySide6.QtWidgets import QApplication

        from . import printing

        app = QApplication.instance()
        if app is None:
            if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
                os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            app = QApplication([])
        print_pdf = out_root / "selftest_print_output.pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(print_pdf))
        printing.prepare_printer(printer)
        sent_pages = printing.paint_pdf_to_printer(merged2, printer, dpi=100)
        check("直接打印模块可用（QPrinter 输出 2 页 PDF）", sent_pages == 2 and print_pdf.exists() and print_pdf.stat().st_size > 1000)
        pd = fitz.open(print_pdf)
        try:
            sizes_ok = all(
                abs(pg.rect.width / MM_TO_PT - 210.0) < 0.6 and abs(pg.rect.height / MM_TO_PT - 297.0) < 0.6
                for pg in pd
            )
            check("打印输出 2 页 A4 尺寸", pd.page_count == 2 and sizes_ok)
        finally:
            pd.close()

        # 校验 A4 页面尺寸与页眉文字
        for path, expected_pages in [(merged2, 2), (merged1, 4), (single, 1)]:
            doc = fitz.open(path)
            check(f"{path.name} 页数正确", doc.page_count == expected_pages, f"pages={doc.page_count}")
            for i, page in enumerate(doc):
                wmm = page.rect.width / MM_TO_PT
                hmm = page.rect.height / MM_TO_PT
                check(f"{path.name} 第 {i + 1} 页为 A4", abs(wmm - 210) < 0.02 and abs(hmm - 297) < 0.02, f"{wmm:.2f}x{hmm:.2f}mm")
            text = doc[0].get_text()
            check(f"{path.name} 含页码文字", "页" in text and "210" in text)
            doc.close()

        # 输出预览图，便于查看
        doc = fitz.open(merged2)
        for i, page in enumerate(doc):
            page.get_pixmap(dpi=110).save(out_root / f"selftest_merged_2up_p{i + 1}.png")
        doc.close()
        doc = fitz.open(single)
        doc[0].get_pixmap(dpi=110).save(out_root / "selftest_single.png")
        doc.close()

        # 手动缩放/偏移/旋转不报错
        pdf_landscape.set_zoom(1.25)
        pdf_landscape.set_offsets(8.0, -3.5)
        manual = out_root / "selftest_manual_overflow.pdf"
        engine.export_items([pdf_landscape], manual, per_page=1)
        check("手动缩放/偏移导出成功", manual.exists() and manual.stat().st_size > 1000)
        pdf_landscape.reset_auto()
        check("自动适配复位", pdf_landscape.is_auto)

        report["ok"] = True
        report["elapsed_sec"] = round(time.time() - t0, 2)
        report["out_dir"] = str(out_root)
        report["files"] = [str(p) for p in [merged2, merged1, single, manual]]
    except Exception as exc:  # noqa: BLE001
        report["ok"] = False
        report["error"] = f"{exc.__class__.__name__}: {exc}"

    (out_root / "selftest_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"{APP_NAME} v{APP_VERSION} 自检：{'通过' if report['ok'] else '失败'}"]
    for c in report.get("checks", []):
        lines.append(("  [通过] " if c["ok"] else "  [失败] ") + c["name"] + (f"（{c['detail']}）" if c["detail"] else ""))
    if report.get("error"):
        lines.append("错误：" + str(report["error"]))
    lines.append(f"输出目录：{out_root}")
    (out_root / "自检结果.txt").write_text("\n".join(lines), encoding="utf-8")
    return bool(report["ok"]), report


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else None
    ok, _ = run_self_test(target)
    print("SELFTEST", "OK" if ok else "FAIL")
    raise SystemExit(0 if ok else 1)