"""直接打印：把排版好的 A4 PDF 通过系统打印对话框发送到已安装的打印机。

实现要点：
- 使用 QtPrintSupport（PySide6-Essentials 自带），弹系统打印对话框选择打印机；
- 固定 A4 纵向、满页（FullPage，无边距缩放），按 300 DPI 逐页绘制到打印机；
- 先渲染/出一页、发一页，内存占用只有一页 A4 位图。
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import pymupdf as fitz
from PySide6.QtCore import QCoreApplication, QRectF
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo

PRINT_DPI = 300
ProgressCallback = Callable[[int, int, str], None]


class PrintJobError(RuntimeError):
    """打印任务发送失败。"""


def prepare_printer(printer: QPrinter) -> None:
    """把打印机锁定为 A4 纵向满页输出，保证版面按 100% 尺寸落到纸上。"""
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    printer.setPageOrientation(QPageLayout.Orientation.Portrait)
    printer.setFullPage(True)


def available_printer_names() -> list[str]:
    return [p.printerName() for p in QPrinterInfo.availablePrinters()]


def _pdf_page_to_qimage(page: fitz.Page, dpi: int = PRINT_DPI) -> QImage:
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
    return image.copy()


def paint_pdf_to_printer(
    pdf_path: str | Path,
    printer: QPrinter,
    progress_cb: ProgressCallback | None = None,
    dpi: int = PRINT_DPI,
) -> int:
    """把 PDF 的每一页按满页 A4 绘制到 printer，返回发送的页数。"""
    doc = fitz.open(str(pdf_path))
    painter = QPainter()
    try:
        page_count = doc.page_count
        if page_count <= 0:
            raise PrintJobError("打印内容为空")
        if not painter.begin(printer):
            raise PrintJobError("无法连接打印机，请检查打印机电源、网络、纸张和驱动状态")
        full = printer.pageLayout().fullRectPixels(printer.resolution())
        target = QRectF(float(full.x()), float(full.y()), float(full.width()), float(full.height()))
        for idx in range(page_count):
            if idx > 0 and not printer.newPage():
                raise PrintJobError(f"打印机在第 {idx + 1} 页时中断，请检查打印机状态")
            page = doc[idx]
            image = _pdf_page_to_qimage(page, dpi=dpi)
            if image.isNull():
                raise PrintJobError(f"第 {idx + 1} 页渲染失败")
            painter.drawImage(target, image)
            if progress_cb is not None:
                progress_cb(idx + 1, page_count, f"正在发送到打印机：第 {idx + 1} / {page_count} 页")
            app = QCoreApplication.instance()
            if app is not None:
                app.processEvents()
    finally:
        if painter.isActive():
            painter.end()
        doc.close()
    return page_count