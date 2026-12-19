"""直接打印模块测试：QPrinter PDF 输出、A4 满页、逐页发送。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf as fitz
from PySide6.QtGui import QPageLayout, QPageSize
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QApplication

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from receipt_layout import engine, printing  # noqa: E402
from receipt_layout.engine import MM_TO_PT  # noqa: E402


class PrintingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _make_two_page_layout_pdf(self) -> Path:
        src = self.dir / "layout_src.pdf"
        doc = fitz.open()
        for i in range(3):
            pg = doc.new_page(width=350, height=200)
            pg.draw_rect(pg.rect, fill=(0.9, 0.95, 1.0))
            pg.insert_text((30, 80), f"PRINT TEST PAGE {i + 1}", fontsize=22)
        doc.save(src)
        doc.close()
        items = engine.load_items_from_paths([src]).items
        self.assertEqual(len(items), 3)
        out = self.dir / "two_up_3.pdf"
        engine.export_items(items, out, per_page=2)
        return out

    def test_prepare_printer_forces_a4_portrait_full_page(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printing.prepare_printer(printer)
        self.assertEqual(printer.pageLayout().pageSize().id(), QPageSize.PageSizeId.A4)
        self.assertEqual(printer.pageLayout().orientation(), QPageLayout.Orientation.Portrait)
        self.assertTrue(printer.fullPage())

    def test_paint_pdf_to_pdf_printer_keeps_pages_and_a4(self):
        src_pdf = self._make_two_page_layout_pdf()
        out_pdf = self.dir / "printed.pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(out_pdf))
        printing.prepare_printer(printer)
        seen: list[tuple[int, int]] = []

        def cb(done: int, total: int, _text: str) -> None:
            seen.append((done, total))

        pages = printing.paint_pdf_to_printer(src_pdf, printer, progress_cb=cb, dpi=100)
        self.assertEqual(pages, 2)
        self.assertEqual(seen, [(1, 2), (2, 2)])
        self.assertTrue(out_pdf.exists() and out_pdf.stat().st_size > 1000)

        doc = fitz.open(out_pdf)
        try:
            self.assertEqual(doc.page_count, 2)
            for page in doc:
                w_mm = page.rect.width / MM_TO_PT
                h_mm = page.rect.height / MM_TO_PT
                self.assertAlmostEqual(w_mm, 210.0, delta=0.5)
                self.assertAlmostEqual(h_mm, 297.0, delta=0.5)
                # 每页应为整页位图，非空白
                pix = page.get_pixmap(dpi=36, alpha=False)
                samples = pix.samples
                self.assertGreater(max(samples) - min(samples), 50)
        finally:
            doc.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)