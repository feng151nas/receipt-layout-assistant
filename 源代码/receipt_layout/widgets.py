"""自定义界面组件：文件卡片、A4 实时预览、提示条等。"""
from __future__ import annotations

import math
from typing import Callable

from PIL import Image
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import engine
from .engine import LayoutItem
from .theme import PRIMARY


def pil_to_qpixmap(img: Image.Image) -> QPixmap:
    rgb = img.convert("RGB")
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(qimg)


# ---------------------------------------------------------------------------
# 自动省略的标签
# ---------------------------------------------------------------------------
class ElidedLabel(QLabel):
    def __init__(self, text: str = "", mode: Qt.TextElideMode = Qt.TextElideMode.ElideMiddle, parent=None):
        super().__init__(parent)
        self._full_text = ""
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(10)
        self.set_full_text(text)

    def set_full_text(self, text: str) -> None:
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._apply_elision()

    def full_text(self) -> str:
        return self._full_text

    def _apply_elision(self) -> None:
        width = max(10, self.width())
        shown = self.fontMetrics().elidedText(self._full_text, self._mode, width)
        super().setText(shown)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_elision()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._apply_elision()


# ---------------------------------------------------------------------------
# 左侧队列卡片
# ---------------------------------------------------------------------------
class ItemCard(QFrame):
    clicked = Signal(str)
    removeRequested = Signal(str)

    def __init__(self, item: LayoutItem, index: int, parent=None):
        super().__init__(parent)
        self.item_id = item.id
        self.setObjectName("ItemCard")
        self.setProperty("selected", False)
        self.setFixedHeight(80)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        root = QHBoxLayout(self)
        root.setContentsMargins(9, 8, 7, 8)
        root.setSpacing(8)

        self.index_label = QLabel(self._fmt_index(index))
        self.index_label.setObjectName("ItemIndex")
        self.index_label.setProperty("selected", False)
        self.index_label.setFixedSize(23, 23)
        self.index_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.index_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        root.addWidget(self.index_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.thumb = QLabel()
        self.thumb.setObjectName("Thumb")
        self.thumb.setFixedSize(66, 52)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        root.addWidget(self.thumb, 0, Qt.AlignmentFlag.AlignVCenter)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(3)
        self.name_label = ElidedLabel(item.display_name, Qt.TextElideMode.ElideMiddle)
        self.name_label.setObjectName("ItemName")
        self.name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.meta_label = QLabel()
        self.meta_label.setObjectName("ItemMeta")
        self.meta_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_box.addStretch(1)
        text_box.addWidget(self.name_label)
        text_box.addWidget(self.meta_label)
        text_box.addStretch(1)
        root.addLayout(text_box, 1)

        self.remove_btn = QPushButton("×")
        self.remove_btn.setObjectName("CardRemoveButton")
        self.remove_btn.setFixedSize(22, 22)
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.setToolTip("移除这一项")
        self.remove_btn.clicked.connect(lambda: self.removeRequested.emit(self.item_id))
        root.addWidget(self.remove_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.update_item(item)
        self.set_placeholder_thumb(item)

    @staticmethod
    def _fmt_index(index: int) -> str:
        return f"{index + 1:02d}" if index < 99 else str(index + 1)

    def update_item(self, item: LayoutItem) -> None:
        self.name_label.set_full_text(item.display_name)
        parts: list[str] = [item.kind_label]
        if item.kind == "pdf" and item.page_count > 1:
            parts.append(f"第 {item.page_index + 1}/{item.page_count} 页")
        if not item.is_auto:
            parts.append("已手动调整")
        elif item.auto_rotation == 90:
            parts.append("自动旋转 90°")
        self.meta_label.setText(" · ".join(parts))
        self.meta_label.setProperty("manual", not item.is_auto)
        self._repolish(self.meta_label)

    def set_index(self, index: int) -> None:
        self.index_label.setText(self._fmt_index(index))

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", bool(selected))
        self.index_label.setProperty("selected", bool(selected))
        self._repolish(self)
        self._repolish(self.index_label)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    def set_placeholder_thumb(self, item: LayoutItem) -> None:
        if item.kind == "pdf":
            self.thumb.setText("PDF")
            self.thumb.setStyleSheet(
                "background:#FEF2F2;color:#DC2626;border:1px solid #FADCDC;border-radius:7px;"
                "font-size:10px;font-weight:700;"
            )
        else:
            self.thumb.setText(item.kind_label)
            self.thumb.setStyleSheet(
                "background:#ECFDF5;color:#059669;border:1px solid #CBEFE0;border-radius:7px;"
                "font-size:10px;font-weight:700;"
            )

    def set_thumbnail(self, pixmap: QPixmap) -> None:
        if pixmap is None or pixmap.isNull():
            return
        scaled = pixmap.scaled(
            QSize(62, 48),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.thumb.setStyleSheet("background:#FFFFFF;border:1px solid #E4E9F1;border-radius:7px;")
        self.thumb.setText("")
        self.thumb.setPixmap(scaled)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.item_id)
            event.accept()
            return
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# A4 实时预览
# ---------------------------------------------------------------------------
class A4PreviewWidget(QWidget):
    offsetsChanged = Signal(str, float, float)
    zoomStepRequested = Signal(str, float)
    centerRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[LayoutItem] = []
        self.current_index: int = -1
        self.per_page: int = 2
        self.pixmap_provider: Callable[[LayoutItem], QPixmap | None] | None = None

        self._sheet_rect = QRectF()
        self._ppm = 1.0
        self._dragging = False
        self._drag_item_id: str | None = None
        self._drag_start_pos = QPointF()
        self._drag_start_ox = 0.0
        self._drag_start_oy = 0.0

        self.setMouseTracking(True)
        self.setMinimumSize(360, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setToolTip("在蓝框内拖动可微调位置\nCtrl + 滚轮缩放\n双击蓝框居中")
        self._font_header = QFont("Microsoft YaHei UI")
        self._font_header.setPixelSize(9)
        self._font_badge = QFont("Microsoft YaHei UI")
        self._font_badge.setPixelSize(10)
        self._font_badge.setBold(True)
        self._font_hint = QFont("Microsoft YaHei UI")
        self._font_hint.setPixelSize(11)

    def set_items(self, items: list[LayoutItem], current_index: int, per_page: int) -> None:
        self.items = items
        self.current_index = current_index
        self.per_page = per_page
        self._update_geometry()
        self.updateCursorShape(QPointF(-1, -1))
        self.update()

    def refresh(self) -> None:
        self.update()

    def _current_item(self) -> LayoutItem | None:
        if 0 <= self.current_index < len(self.items):
            return self.items[self.current_index]
        return None

    def _update_geometry(self) -> None:
        w, h = float(self.width()), float(self.height())
        top_pad, bottom_pad, side_pad = 18.0, 36.0, 26.0
        avail_w = max(10.0, w - 2 * side_pad)
        avail_h = max(10.0, h - top_pad - bottom_pad)
        sheet_h = min(avail_h, avail_w * engine.A4_H_MM / engine.A4_W_MM)
        sheet_w = sheet_h * engine.A4_W_MM / engine.A4_H_MM
        x = (w - sheet_w) / 2.0
        y = top_pad + (avail_h - sheet_h) / 2.0
        self._sheet_rect = QRectF(x, y, sheet_w, sheet_h)
        self._ppm = sheet_w / engine.A4_W_MM if sheet_w > 1 else 1.0

    def _slot_rect_px(self, slot_index: int) -> QRectF:
        top_mm = engine.slot_top_mm(slot_index, self.per_page)
        return QRectF(
            self._sheet_rect.left(),
            self._sheet_rect.top() + top_mm * self._ppm,
            self._sheet_rect.width(),
            engine.SLOT_H_MM * self._ppm,
        )

    def _current_slot_rect(self) -> QRectF | None:
        if self._current_item() is None:
            return None
        slot_in_page = self.current_index % self.per_page
        return self._slot_rect_px(slot_in_page)

    # ------------------------------------------------------------------ paint
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        painter.fillRect(self.rect(), QColor("#EDF1F7"))
        self._update_geometry()
        sheet = self._sheet_rect
        if sheet.width() < 10:
            return

        # 阴影（多层模拟柔和投影）
        painter.setPen(Qt.PenStyle.NoPen)
        for spread, dy, alpha in ((9, 8, 5), (6, 7, 8), (3, 6, 12), (1, 5, 18)):
            painter.setBrush(QColor(15, 23, 42, alpha))
            painter.drawRoundedRect(
                sheet.adjusted(-spread, -spread + dy, spread, spread + dy), 4 + spread, 4 + spread
            )
        painter.setBrush(QColor("#FFFFFF"))
        painter.setPen(QPen(QColor("#DCE3ED"), 1))
        painter.drawRect(sheet)

        has_items = bool(self.items) and self._current_item() is not None
        page_idx = self.current_index // self.per_page if has_items else 0
        total_pages = math.ceil(len(self.items) / self.per_page) if self.items else 1
        page_start = page_idx * self.per_page
        page_items = self.items[page_start : page_start + self.per_page] if has_items else []

        # 页眉与页码：两联时放在中间 57 mm 裁剪区（会随空白带裁掉），单份时放顶部空白区
        painter.setFont(self._font_header)
        painter.setPen(QColor("#98A3B4"))
        if self.per_page == 2:
            header_mm = (engine.SLOT_H_MM + engine.TWO_UP_TOPS_MM[1]) / 2.0
        else:
            header_mm = 11.2
        header_y = sheet.top() + header_mm * self._ppm + 3
        painter.drawText(QPointF(sheet.left() + 6 * self._ppm, header_y), "报销单粘贴页 · 210 × 120 mm")
        right_text = f"第 {page_idx + 1 if has_items else 1} / {total_pages} 页"
        fm = QFontMetrics(self._font_header)
        tw = fm.horizontalAdvance(right_text)
        painter.drawText(QPointF(sheet.right() - 6 * self._ppm - tw, header_y), right_text)

        for slot_index in range(self.per_page):
            slot_rect = self._slot_rect_px(slot_index)
            item = page_items[slot_index] if slot_index < len(page_items) else None
            is_current = has_items and (page_start + slot_index) == self.current_index

            if item is None:
                pen = QPen(QColor("#D5DDE9"), 1.1, Qt.PenStyle.DashLine)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(slot_rect.adjusted(1, 1, -1, -1), 3, 3)
                painter.setFont(self._font_hint)
                painter.setPen(QColor("#A8B3C4"))
                painter.drawText(slot_rect, Qt.AlignmentFlag.AlignCenter, "空位 · 不输出")
                continue

            # 白底 + 内容（裁切到 210×120 槽位）
            painter.save()
            painter.setClipRect(slot_rect)
            painter.fillRect(slot_rect, QColor("#FFFFFF"))
            pix = self.pixmap_provider(item) if self.pixmap_provider is not None else None
            if pix is not None and not pix.isNull():
                x0, y0, x1, y1 = item.content_rect_mm()
                target = QRectF(
                    slot_rect.left() + x0 * self._ppm,
                    slot_rect.top() + y0 * self._ppm,
                    (x1 - x0) * self._ppm,
                    (y1 - y0) * self._ppm,
                )
                painter.drawPixmap(target, pix, QRectF(0, 0, pix.width(), pix.height()))
            else:
                painter.setFont(self._font_hint)
                painter.setPen(QColor("#A8B3C4"))
                painter.drawText(slot_rect, Qt.AlignmentFlag.AlignCenter, "正在载入预览…")
            painter.restore()

            # 裁剪线（与导出 PDF 一致：未贴纸边的边画横向虚线 + 两角短竖线；贴住纸顶/纸底不画线）
            crop_color = QColor("#6B7688")
            dash_pen = QPen(crop_color, 1.05, Qt.PenStyle.CustomDashLine)
            dash_pen.setDashPattern([4.0, 2.5])
            solid_pen = QPen(crop_color, 1.05)
            tick = 3.2 * self._ppm
            eps = 0.28 * self._ppm
            top_at_edge = abs(slot_rect.top() - sheet.top()) <= eps
            bottom_at_edge = abs(slot_rect.bottom() - sheet.bottom()) <= eps
            if not top_at_edge:
                painter.setPen(dash_pen)
                painter.drawLine(QPointF(slot_rect.left(), slot_rect.top()), QPointF(slot_rect.right(), slot_rect.top()))
                painter.setPen(solid_pen)
                for tx in (slot_rect.left() + eps, slot_rect.right() - eps):
                    painter.drawLine(QPointF(tx, slot_rect.top()), QPointF(tx, slot_rect.top() + tick))
            if not bottom_at_edge:
                painter.setPen(dash_pen)
                painter.drawLine(
                    QPointF(slot_rect.left(), slot_rect.bottom()),
                    QPointF(slot_rect.right(), slot_rect.bottom()),
                )
                painter.setPen(solid_pen)
                for tx in (slot_rect.left() + eps, slot_rect.right() - eps):
                    painter.drawLine(QPointF(tx, slot_rect.bottom() - tick), QPointF(tx, slot_rect.bottom()))

            if is_current:
                sel_pen = QPen(QColor(PRIMARY), 1.8)
                painter.setPen(sel_pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(slot_rect.adjusted(1.1, 1.1, -1.1, -1.1), 2.5, 2.5)

                # “当前编辑”角标
                badge_text = "当前编辑"
                painter.setFont(self._font_badge)
                bfm = QFontMetrics(self._font_badge)
                bw = bfm.horizontalAdvance(badge_text) + 12
                bh = 19.0
                badge = QRectF(slot_rect.left() + 7, slot_rect.top() + 7, bw, bh)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(37, 99, 235, 235))
                painter.drawRoundedRect(badge, 5, 5)
                painter.setPen(QColor("#FFFFFF"))
                painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, badge_text)

        # 空状态提示
        if not has_items:
            card = QRectF(sheet.center().x() - 148, sheet.center().y() - 44, 296, 88)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(248, 250, 253, 242))
            painter.drawRoundedRect(card, 12, 12)
            painter.setPen(QPen(QColor("#DDE5F0"), 1))
            painter.drawRoundedRect(card, 12, 12)
            title_font = QFont("Microsoft YaHei UI")
            title_font.setPixelSize(13)
            title_font.setBold(True)
            painter.setFont(title_font)
            painter.setPen(QColor("#44526A"))
            painter.drawText(card.adjusted(10, 16, -10, -46), Qt.AlignmentFlag.AlignCenter, "还没有待排版文件")
            sub_font = QFont("Microsoft YaHei UI")
            sub_font.setPixelSize(11)
            painter.setFont(sub_font)
            painter.setPen(QColor("#7E8A9D"))
            painter.drawText(card.adjusted(10, 46, -10, -12), Qt.AlignmentFlag.AlignCenter, "在右上角导入 PDF / PNG，或直接拖入窗口")

        # 底部操作提示
        painter.setFont(self._font_hint)
        painter.setPen(QColor("#8894A8"))
        hint = "在蓝框内拖动微调  ·  Ctrl + 滚轮缩放  ·  双击居中"
        hfm = QFontMetrics(self._font_hint)
        hw = hfm.horizontalAdvance(hint)
        painter.drawText(QPointF((self.width() - hw) / 2.0, self.height() - 12), hint)
        painter.end()

    # ------------------------------------------------------------------ mouse
    def _hit_current_slot(self, pos: QPointF) -> bool:
        slot = self._current_slot_rect()
        return slot is not None and slot.contains(pos)

    def updateCursorShape(self, pos: QPointF) -> None:
        if self._dragging:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self._hit_current_slot(pos):
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            item = self._current_item()
            if item is not None and self._hit_current_slot(pos):
                self._dragging = True
                self._drag_item_id = item.id
                self._drag_start_pos = QPointF(pos)
                self._drag_start_ox = item.offset_x_mm
                self._drag_start_oy = item.offset_y_mm
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        if self._dragging and self._drag_item_id is not None:
            item = self._current_item()
            if item is not None and item.id == self._drag_item_id and self._ppm > 0:
                dx = (pos.x() - self._drag_start_pos.x()) / self._ppm
                dy = (pos.y() - self._drag_start_pos.y()) / self._ppm
                nx = min(engine.OFFSET_X_LIMIT_MM, max(-engine.OFFSET_X_LIMIT_MM, self._drag_start_ox + dx))
                ny = min(engine.OFFSET_Y_LIMIT_MM, max(-engine.OFFSET_Y_LIMIT_MM, self._drag_start_oy + dy))
                self.offsetsChanged.emit(item.id, round(nx, 1), round(ny, 1))
            event.accept()
            return
        self.updateCursorShape(pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self._drag_item_id = None
            self.updateCursorShape(event.position())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._hit_current_slot(event.position()):
            item = self._current_item()
            if item is not None:
                self.centerRequested.emit(item.id)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event) -> None:
        item = self._current_item()
        if item is not None and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            steps = event.angleDelta().y() / 120.0
            if abs(steps) > 1e-6:
                self.zoomStepRequested.emit(item.id, 0.05 * steps)
                event.accept()
                return
        event.ignore()

    def leaveEvent(self, event) -> None:
        if not self._dragging:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)


# ---------------------------------------------------------------------------
# 轻量提示条
# ---------------------------------------------------------------------------
class Toast(QLabel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, duration_ms: int = 2600) -> None:
        self.setText(text)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start(duration_ms)

    def reposition(self) -> None:
        if self.parentWidget() is None:
            return
        pw = self.parentWidget().width()
        self.move(max(12, (pw - self.width()) // 2), 78)