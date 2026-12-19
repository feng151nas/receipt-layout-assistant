"""主窗口。"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
from collections import OrderedDict, deque
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QDragEnterEvent, QDragLeaveEvent, QDropEvent, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import engine, printing
from .engine import APP_NAME, APP_VERSION, LayoutItem
from .paths import app_icon_path
from .widgets import A4PreviewWidget, ElidedLabel, ItemCard, Toast, pil_to_qpixmap

PREVIEW_MAX_PX = 1800
THUMB_MAX_PX = 170
DEFAULT_FOOTER_HINT = "导出为 A4 PDF，自动绘制裁剪线；两联上下贴纸边、中间 57 mm 裁剪区放页眉，整页只需裁 2 刀"


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def _documents_dir() -> Path:
    loc = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    if loc:
        return Path(loc)
    return Path.home() / "Documents"


class MainWindow(QMainWindow):
    def __init__(self, icon: QIcon | None = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}  v{APP_VERSION}")
        if icon is not None and not icon.isNull():
            self.setWindowIcon(icon)

        self.settings = QSettings("BaoXiaoLayout", "ReceiptLayout")
        self.items: list[LayoutItem] = []
        self.current_index: int = -1
        self.per_page: int = 2

        self._cards: dict[str, ItemCard] = {}
        self._item_by_id: dict[str, LayoutItem] = {}
        self._preview_cache: OrderedDict[tuple[str, int], QPixmap] = OrderedDict()
        self._preview_failed: set[tuple[str, int]] = set()
        self._thumb_cache: OrderedDict[tuple[str, int], QPixmap] = OrderedDict()
        self._thumb_queue: deque[str] = deque()
        self._updating_controls = False

        self._last_import_dir: str = str(_documents_dir())
        self._last_export_dir: str = str(_documents_dir() / "报销单排版导出")

        self.setMinimumSize(1160, 700)
        self.setAcceptDrops(True)
        self._build_ui()
        self._load_settings()
        self._refresh_all(rebuild_cards=True)

        self._thumb_timer = QTimer(self)
        self._thumb_timer.setInterval(12)
        self._thumb_timer.timeout.connect(self._process_one_thumb)
        self._enqueue_missing_thumbs()

        self._install_shortcuts()

    # ================================================================== UI
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_v = QVBoxLayout(root)
        root_v.setContentsMargins(0, 0, 0, 0)
        root_v.setSpacing(0)

        # ---------------------------------------------------------- header
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(66)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 0, 20, 0)
        hl.setSpacing(12)

        logo = QLabel()
        logo.setFixedSize(36, 36)
        icon_path = app_icon_path()
        if icon_path.exists():
            logo.setPixmap(
                QPixmap(str(icon_path)).scaled(
                    36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
        hl.addWidget(logo)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(1)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        title_lbl = QLabel(APP_NAME)
        title_lbl.setObjectName("AppTitle")
        ver_lbl = QLabel(f"v{APP_VERSION}")
        ver_lbl.setObjectName("VersionPill")
        title_row.addWidget(title_lbl)
        title_row.addWidget(ver_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        tagline = QLabel("发票 PDF / PNG  →  自动适配 210×120 mm  →  A4 两联 2 刀裁剪 · 直接打印")
        tagline.setObjectName("AppTagline")
        title_col.addLayout(title_row)
        title_col.addWidget(tagline)
        hl.addLayout(title_col)
        hl.addStretch(1)

        self.btn_import_folder = QPushButton("导入文件夹")
        self.btn_import_folder.setObjectName("OutlineButton")
        self.btn_import_folder.setFixedHeight(38)
        self.btn_import_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_import_folder.setToolTip("把文件夹里的 PDF / 图片全部加入队列（含子文件夹）")
        self.btn_import_folder.clicked.connect(self.import_folder)
        hl.addWidget(self.btn_import_folder)

        self.btn_import_files = QPushButton("＋ 导入文件")
        self.btn_import_files.setObjectName("PrimaryButton")
        self.btn_import_files.setFixedHeight(38)
        self.btn_import_files.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_import_files.setToolTip("选择一个或多个 PDF / PNG / JPG（Ctrl+O）；也可以直接拖入窗口")
        self.btn_import_files.clicked.connect(self.import_files)
        hl.addWidget(self.btn_import_files)

        root_v.addWidget(header)

        # ---------------------------------------------------------- body
        body = QWidget()
        body_v = QHBoxLayout(body)
        body_v.setContentsMargins(16, 16, 16, 14)
        body_v.setSpacing(14)
        root_v.addWidget(body, 1)

        body_v.addWidget(self._build_queue_panel())
        body_v.addWidget(self._build_preview_panel(), 1)
        body_v.addWidget(self._build_adjust_panel())

        # ---------------------------------------------------------- footer
        footer = QFrame()
        footer.setObjectName("FooterBar")
        footer.setFixedHeight(74)
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(20, 0, 20, 0)
        fl.setSpacing(10)
        summary_col = QVBoxLayout()
        summary_col.setContentsMargins(0, 0, 0, 0)
        summary_col.setSpacing(2)
        self.summary_label = QLabel("共 0 份 · 每页 2 份 · 预计 0 页 A4")
        self.summary_label.setObjectName("SummaryLabel")
        self.footer_hint = QLabel(DEFAULT_FOOTER_HINT)
        self.footer_hint.setObjectName("HintText")
        summary_col.addWidget(self.summary_label)
        summary_col.addWidget(self.footer_hint)
        fl.addLayout(summary_col)
        fl.addStretch(1)

        self.btn_export_single = QPushButton("导出当前单个")
        self.btn_export_single.setObjectName("OutlineButton")
        self.btn_export_single.setFixedHeight(40)
        self.btn_export_single.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_single.setToolTip("只导出当前选中的 1 份，居中放在一张 A4 上（带裁剪线）")
        self.btn_export_single.clicked.connect(self.export_current_single)
        fl.addWidget(self.btn_export_single)

        self.btn_export_individual = QPushButton("分别导出")
        self.btn_export_individual.setObjectName("OutlineButton")
        self.btn_export_individual.setFixedHeight(40)
        self.btn_export_individual.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_individual.setToolTip("队列中每一项各生成一个独立的 A4 PDF（每份居中、带裁剪线）")
        self.btn_export_individual.clicked.connect(self.export_individual)
        fl.addWidget(self.btn_export_individual)

        self.btn_print = QPushButton("直接打印")
        self.btn_print.setObjectName("SoftButton")
        self.btn_print.setFixedHeight(40)
        self.btn_print.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_print.setToolTip("选择已安装的打印机，直接把当前全部内容按 A4 纵向发送打印（Ctrl+P）")
        self.btn_print.clicked.connect(self.print_direct)
        fl.addWidget(self.btn_print)

        self.btn_export_merged = QPushButton("批量导出合并 PDF")
        self.btn_export_merged.setObjectName("PrimaryButton")
        self.btn_export_merged.setFixedHeight(42)
        self.btn_export_merged.setMinimumWidth(176)
        self.btn_export_merged.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_merged.setToolTip("把队列全部内容按顺序合并导出为一个 A4 PDF（Ctrl+E）")
        self.btn_export_merged.clicked.connect(self.export_merged)
        fl.addWidget(self.btn_export_merged)

        root_v.addWidget(footer)

        # overlay + toast（覆盖在 central widget 上）
        self._overlay = QLabel(root)
        self._overlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._overlay.setStyleSheet(
            "background-color: rgba(239, 246, 255, 244);"
            "border: 2px dashed #2563EB; border-radius: 14px;"
            "color: #1D4ED8; font-size: 19px; font-weight: 700;"
        )
        self._overlay.setText("松开鼠标，导入文件\n\n支持 PDF / PNG / JPG，可拖入文件和文件夹")
        self._overlay.hide()
        self._toast = Toast(root)

    def _build_queue_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("PanelCard")
        panel.setFixedWidth(350)
        v = QVBoxLayout(panel)
        v.setContentsMargins(14, 14, 10, 12)
        v.setSpacing(9)

        head = QHBoxLayout()
        head.setContentsMargins(2, 0, 4, 0)
        head.setSpacing(8)
        title = QLabel("待排版文件")
        title.setObjectName("PanelTitle")
        self.count_pill = QLabel("0 份")
        self.count_pill.setObjectName("CountPill")
        head.addWidget(title)
        head.addWidget(self.count_pill)
        head.addStretch(1)
        v.addLayout(head)

        hint = QLabel("拖入文件即可导入 · 多页 PDF 按页拆分")
        hint.setObjectName("HintText")
        hint.setContentsMargins(2, 0, 0, 0)
        v.addWidget(hint)

        div = QFrame()
        div.setObjectName("Divider")
        v.addWidget(div)

        self.queue_stack = QStackedWidget()
        # 空状态
        empty = QWidget()
        ev = QVBoxLayout(empty)
        ev.setContentsMargins(16, 10, 16, 10)
        ev.setSpacing(10)
        ev.addStretch(1)
        plus = QLabel("＋")
        plus.setObjectName("EmptyIcon")
        plus.setFixedSize(60, 60)
        plus.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ev.addWidget(plus, 0, Qt.AlignmentFlag.AlignHCenter)
        et = QLabel("还没有文件")
        et.setObjectName("EmptyTitle")
        et.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ev.addWidget(et)
        es = QLabel("把发票 PDF 或 PNG 拖到这里，\n或点击右上角「导入文件」\n\n程序会自动旋转并铺满 210×120 mm")
        es.setObjectName("EmptySub")
        es.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        es.setWordWrap(True)
        ev.addWidget(es)
        ev.addStretch(2)
        self.queue_stack.addWidget(empty)

        # 列表
        self.queue_scroll = QScrollArea()
        self.queue_scroll.setWidgetResizable(True)
        self.queue_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.queue_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.queue_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.queue_scroll.viewport().setStyleSheet("background: transparent;")
        self.queue_content = QWidget()
        self.queue_content.setStyleSheet("background: transparent;")
        self.list_layout = QVBoxLayout(self.queue_content)
        self.list_layout.setContentsMargins(2, 2, 6, 2)
        self.list_layout.setSpacing(8)
        self.list_layout.addStretch(1)
        self.queue_scroll.setWidget(self.queue_content)
        self.queue_stack.addWidget(self.queue_scroll)
        v.addWidget(self.queue_stack, 1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 2, 4, 0)
        bottom.setSpacing(4)
        self.btn_up = QPushButton("↑ 上移")
        self.btn_down = QPushButton("↓ 下移")
        for b in (self.btn_up, self.btn_down):
            b.setObjectName("GhostButton")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(32)
            b.setToolTip("调整顺序会改变合并导出时的位置")
        self.btn_remove = QPushButton("删除")
        self.btn_remove.setObjectName("DangerGhostButton")
        self.btn_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_remove.setFixedHeight(32)
        self.btn_clear = QPushButton("清空")
        self.btn_clear.setObjectName("DangerGhostButton")
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.setFixedHeight(32)
        self.btn_up.clicked.connect(self.move_current_up)
        self.btn_down.clicked.connect(self.move_current_down)
        self.btn_remove.clicked.connect(self.remove_current)
        self.btn_clear.clicked.connect(self.clear_all)
        bottom.addWidget(self.btn_up)
        bottom.addWidget(self.btn_down)
        bottom.addWidget(self.btn_remove)
        bottom.addStretch(1)
        bottom.addWidget(self.btn_clear)
        v.addLayout(bottom)
        return panel

    def _build_preview_panel(self) -> QFrame:
        card = QFrame()
        card.setObjectName("PreviewCard")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        v = QVBoxLayout(card)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        head = QWidget()
        head.setFixedHeight(48)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(16, 0, 14, 0)
        hl.setSpacing(8)
        title = QLabel("A4 打印预览")
        title.setObjectName("PanelTitle")
        badge = QLabel("A4 · 210 × 297 mm")
        badge.setObjectName("PathBadge")
        badge.setFixedHeight(22)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(title)
        hl.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        hl.addStretch(1)
        per_lbl = QLabel("每页")
        per_lbl.setObjectName("HintText")
        hl.addWidget(per_lbl)
        self.per_page_combo = QComboBox()
        self.per_page_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.per_page_combo.addItem("2 份（默认）", 2)
        self.per_page_combo.addItem("1 份", 1)
        self.per_page_combo.setFixedHeight(30)
        self.per_page_combo.setFixedWidth(132)
        self.per_page_combo.setToolTip("每张 A4 纸放 2 份（默认）或 1 份；仅影响合并导出和预览")
        self.per_page_combo.currentIndexChanged.connect(self._on_per_page_changed)
        hl.addWidget(self.per_page_combo)
        v.addWidget(head)

        body = QFrame()
        body.setObjectName("PreviewBody")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        self.preview = A4PreviewWidget()
        self.preview.pixmap_provider = self._cached_preview_pixmap
        self.preview.offsetsChanged.connect(self._on_offsets_dragged)
        self.preview.zoomStepRequested.connect(self._on_zoom_step_requested)
        self.preview.centerRequested.connect(self._on_center_requested)
        bl.addWidget(self.preview)
        v.addWidget(body, 1)
        return card

    def _build_adjust_panel(self) -> QFrame:
        card = QFrame()
        card.setObjectName("PanelCard")
        card.setFixedWidth(368)
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        t = QLabel("当前项目")
        t.setObjectName("PanelTitle")
        self.status_badge = QLabel("自动最佳")
        self.status_badge.setObjectName("StatusAuto")
        self.status_badge.hide()
        top.addWidget(t)
        top.addStretch(1)
        top.addWidget(self.status_badge)
        v.addLayout(top)

        self.cur_name_lbl = ElidedLabel("未选择项目", Qt.TextElideMode.ElideMiddle)
        self.cur_name_lbl.setObjectName("CurrentName")
        v.addWidget(self.cur_name_lbl)

        div = QFrame()
        div.setObjectName("Divider")
        v.addWidget(div)

        self.adjust_body = QWidget()
        ab = QVBoxLayout(self.adjust_body)
        ab.setContentsMargins(0, 2, 0, 0)
        ab.setSpacing(11)

        # ---- 旋转
        sec_rot = QLabel("旋转方向")
        sec_rot.setObjectName("SectionLabel")
        ab.addWidget(sec_rot)
        rot_row = QHBoxLayout()
        rot_row.setSpacing(6)
        self.rot_group = QButtonGroup(self)
        self.rot_group.setExclusive(True)
        self.rot_buttons: dict[int, QPushButton] = {}
        for deg in (0, 90, 180, 270):
            b = QPushButton(f"{deg}°")
            b.setObjectName("RotButton")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(34)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.setToolTip(f"顺时针旋转到 {deg}°（相对于原图阅读方向）")
            self.rot_group.addButton(b, deg)
            self.rot_buttons[deg] = b
            b.clicked.connect(lambda checked=False, d=deg: self._on_rotation_clicked(d))
            rot_row.addWidget(b)
        ab.addLayout(rot_row)
        rot_hint = QLabel("竖版默认自动顺时针旋转 90°，让长边铺满 210 mm")
        rot_hint.setObjectName("HintText")
        rot_hint.setWordWrap(True)
        ab.addWidget(rot_hint)

        # ---- 缩放
        zoom_head = QHBoxLayout()
        sec_zoom = QLabel("缩放比例")
        sec_zoom.setObjectName("SectionLabel")
        zoom_head.addWidget(sec_zoom)
        zoom_head.addStretch(1)
        ab.addLayout(zoom_head)
        zoom_row = QHBoxLayout()
        zoom_row.setSpacing(9)
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(40, 250)
        self.zoom_slider.setSingleStep(5)
        self.zoom_slider.setPageStep(10)
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider_changed)
        self.zoom_spin = self._make_spin(40.0, 250.0, 5.0, 0, " %", 84)
        self.zoom_spin.valueChanged.connect(self._on_zoom_spin_changed)
        zoom_row.addWidget(self.zoom_slider, 1)
        zoom_row.addWidget(self.zoom_spin)
        ab.addLayout(zoom_row)

        self.actual_size_lbl = QLabel("实际尺寸  —")
        self.actual_size_lbl.setObjectName("ActualSize")
        ab.addWidget(self.actual_size_lbl)

        # ---- 位置
        sec_pos = QLabel("位置微调")
        sec_pos.setObjectName("SectionLabel")
        ab.addWidget(sec_pos)

        x_row = QHBoxLayout()
        x_row.setSpacing(8)
        x_lbl = QLabel("水平 X")
        x_lbl.setObjectName("MutedValue")
        x_lbl.setFixedWidth(42)
        self.x_slider = QSlider(Qt.Orientation.Horizontal)
        self.x_slider.setRange(-int(engine.OFFSET_X_LIMIT_MM), int(engine.OFFSET_X_LIMIT_MM))
        self.x_slider.setSingleStep(1)
        self.x_slider.valueChanged.connect(self._on_x_slider_changed)
        self.x_spin = self._make_spin(-engine.OFFSET_X_LIMIT_MM, engine.OFFSET_X_LIMIT_MM, 1.0, 1, " mm", 88)
        self.x_spin.valueChanged.connect(self._on_x_spin_changed)
        x_row.addWidget(x_lbl)
        x_row.addWidget(self.x_slider, 1)
        x_row.addWidget(self.x_spin)
        ab.addLayout(x_row)

        y_row = QHBoxLayout()
        y_row.setSpacing(8)
        y_lbl = QLabel("垂直 Y")
        y_lbl.setObjectName("MutedValue")
        y_lbl.setFixedWidth(42)
        self.y_slider = QSlider(Qt.Orientation.Horizontal)
        self.y_slider.setRange(-int(engine.OFFSET_Y_LIMIT_MM), int(engine.OFFSET_Y_LIMIT_MM))
        self.y_slider.setSingleStep(1)
        self.y_slider.valueChanged.connect(self._on_y_slider_changed)
        self.y_spin = self._make_spin(-engine.OFFSET_Y_LIMIT_MM, engine.OFFSET_Y_LIMIT_MM, 1.0, 1, " mm", 88)
        self.y_spin.valueChanged.connect(self._on_y_spin_changed)
        y_row.addWidget(y_lbl)
        y_row.addWidget(self.y_slider, 1)
        y_row.addWidget(self.y_spin)
        ab.addLayout(y_row)

        # ---- 快捷按钮
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_auto = QPushButton("自动适配")
        self.btn_auto.setObjectName("SoftButton")
        self.btn_auto.setFixedHeight(36)
        self.btn_auto.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_auto.setToolTip("恢复程序计算的最佳方向和最大尺寸，并清除偏移")
        self.btn_auto.clicked.connect(self._on_auto_fit)
        self.btn_center = QPushButton("居中")
        self.btn_center.setObjectName("OutlineButton")
        self.btn_center.setFixedHeight(36)
        self.btn_center.setFixedWidth(68)
        self.btn_center.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_center.setToolTip("只把偏移归零（双击预览蓝框也可以）")
        self.btn_center.clicked.connect(self._on_center_clicked)
        btn_row.addWidget(self.btn_auto, 1)
        btn_row.addWidget(self.btn_center)
        ab.addLayout(btn_row)

        v.addWidget(self.adjust_body)

        # ---- 打印版面信息
        sec_layout = QLabel("打印版面")
        sec_layout.setObjectName("SectionLabel")
        v.addWidget(sec_layout)
        info_frame = QFrame()
        info_frame.setStyleSheet(
            "QFrame { background:#F8FAFD; border:1px solid #EBF0F7; border-radius:9px; }"
        )
        info_v = QVBoxLayout(info_frame)
        info_v.setContentsMargins(11, 9, 11, 9)
        info_v.setSpacing(3)
        self.page_pos_lbl = QLabel("—")
        self.page_pos_lbl.setStyleSheet("background:transparent; border:none; color:#334155; font-size:12px; font-weight:700;")
        self.pair_info_lbl = QLabel("")
        self.pair_info_lbl.setStyleSheet("background:transparent; border:none; color:#7C889B; font-size:11.5px;")
        self.pair_info_lbl.setWordWrap(True)
        info_v.addWidget(self.page_pos_lbl)
        info_v.addWidget(self.pair_info_lbl)
        v.addWidget(info_frame)

        div2 = QFrame()
        div2.setObjectName("Divider")
        v.addWidget(div2)

        tips = QLabel(
            "· 默认自动铺满 210×120 mm，保持原比例不变形\n"
            "· 在预览蓝框内拖动可微调位置，Ctrl+滚轮缩放\n"
            "· 放大或偏移后，超出裁切框的部分会自动裁掉"
        )
        tips.setObjectName("HintText")
        tips.setWordWrap(True)
        tips.setStyleSheet(
            "background:#F7F9FC; color:#748196; border:1px solid #EDF1F7; border-radius:9px; padding:10px 11px;"
        )
        v.addStretch(1)
        v.addWidget(tips)
        return card

    @staticmethod
    def _make_spin(
        minimum: float, maximum: float, step: float, decimals: int, suffix: str, width: int
    ) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(minimum, maximum)
        sp.setSingleStep(step)
        sp.setDecimals(decimals)
        sp.setSuffix(suffix)
        sp.setFixedWidth(width)
        sp.setFixedHeight(30)
        sp.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        sp.setKeyboardTracking(False)
        return sp

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.import_files)
        QShortcut(QKeySequence("Ctrl+E"), self, activated=self.export_merged)
        QShortcut(QKeySequence("Ctrl+P"), self, activated=self.print_direct)

    # ================================================================== settings
    def _load_settings(self) -> None:
        try:
            pp = int(self.settings.value("per_page", 2))
        except Exception:
            pp = 2
        self.per_page = pp if pp in (1, 2) else 2
        self._updating_controls = True
        try:
            self.per_page_combo.setCurrentIndex(1 if self.per_page == 1 else 0)
        finally:
            self._updating_controls = False

        saved_import = self.settings.value("last_import_dir", "")
        if saved_import and Path(saved_import).exists():
            self._last_import_dir = str(saved_import)
        saved_export = self.settings.value("last_export_dir", "")
        if saved_export:
            self._last_export_dir = str(saved_export)

        geom = self.settings.value("geometry")
        if geom is not None:
            self.restoreGeometry(geom)
        else:
            screen = QApplication.primaryScreen()
            avail = screen.availableGeometry() if screen is not None else None
            w = 1400 if avail is None else min(1400, max(1100, avail.width() - 60))
            h = 900 if avail is None else min(900, max(700, avail.height() - 80))
            self.resize(w, h)
            if avail is not None:
                self.move(
                    avail.x() + max(0, (avail.width() - w) // 2),
                    avail.y() + max(0, (avail.height() - h) // 2),
                )

    def _save_settings(self) -> None:
        self.settings.setValue("last_import_dir", self._last_import_dir)
        self.settings.setValue("last_export_dir", self._last_export_dir)
        self.settings.setValue("per_page", self.per_page)
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.sync()

    def closeEvent(self, event) -> None:
        self._save_settings()
        super().closeEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._reposition_overlays()

    def _reposition_overlays(self) -> None:
        root = self.centralWidget()
        if root is None:
            return
        if self._overlay.isVisible():
            self._overlay.setGeometry(root.rect())
        self._toast.reposition()

    # ================================================================== import / drag-drop
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            self._overlay.setGeometry(self.centralWidget().rect())
            self._overlay.show()
            self._overlay.raise_()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._overlay.hide()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._overlay.hide()
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            QTimer.singleShot(0, lambda p=paths: self.import_paths(p))
        else:
            event.ignore()

    def import_files(self) -> None:
        start_dir = self._last_import_dir if Path(self._last_import_dir).exists() else str(_documents_dir())
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择发票或图片（可多选）",
            start_dir,
            "发票与图片 (*.pdf *.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff);;PDF 文件 (*.pdf);;PNG 图片 (*.png);;所有文件 (*)",
        )
        if not files:
            return
        self._last_import_dir = str(Path(files[0]).parent)
        self.import_paths(files)

    def import_folder(self) -> None:
        start_dir = self._last_import_dir if Path(self._last_import_dir).exists() else str(_documents_dir())
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹（自动导入其中的 PDF / 图片）", start_dir)
        if not folder:
            return
        self._last_import_dir = folder
        self.import_paths([folder])

    def import_paths(self, paths: list[str]) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            existing = [item.key for item in self.items]
            result = engine.load_items_from_paths(paths, existing)
        finally:
            QApplication.restoreOverrideCursor()

        if result.items:
            first_new_index = len(self.items)
            self.items.extend(result.items)
            self.current_index = first_new_index
            self._refresh_all(rebuild_cards=True)
            self._enqueue_missing_thumbs()
            self._ensure_current_page_previews()
            self.preview.refresh()

        # 提示信息
        if result.items:
            bits = [f"已导入 {len(result.items)} 份"]
            if result.skipped_duplicates:
                bits.append(f"跳过 {result.skipped_duplicates} 个重复项")
            if result.unsupported:
                bits.append(f"忽略 {result.unsupported} 个不支持的文件")
            self._toast.show_message("，".join(bits))
        elif result.skipped_duplicates and not result.errors:
            self._toast.show_message(f"所选内容已在队列中（跳过 {result.skipped_duplicates} 个重复项）")
        elif not result.errors and result.unsupported:
            self._toast.show_message("没有找到支持的 PDF 或图片文件")
        elif not result.errors and not result.items:
            self._toast.show_message("没有找到可导入的文件")

        if result.errors:
            self._show_import_errors(result.errors)

    def _show_import_errors(self, errors: list[str]) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("部分文件未导入")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(f"有 {len(errors)} 个文件或页面未能导入")
        shown = errors[:8]
        text = "\n".join(f"· {e}" for e in shown)
        if len(errors) > 8:
            text += f"\n…… 另有 {len(errors) - 8} 条"
        box.setInformativeText(text)
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.button(QMessageBox.StandardButton.Ok).setText("知道了")
        box.exec()

    # ================================================================== queue management
    def _refresh_all(self, rebuild_cards: bool = False) -> None:
        if not self.items:
            self.current_index = -1
        elif self.current_index < 0:
            self.current_index = 0
        elif self.current_index >= len(self.items):
            self.current_index = len(self.items) - 1

        self._update_summary()
        if rebuild_cards:
            self._rebuild_cards()
        self._update_selection_ui()

    def _update_summary(self) -> None:
        count = len(self.items)
        pages = math.ceil(count / self.per_page) if count else 0
        self.count_pill.setText(f"{count} 份")
        self.summary_label.setText(f"共 {count} 份 · 每页 {self.per_page} 份 · 预计 {pages} 页 A4")
        has_items = count > 0
        self.queue_stack.setCurrentIndex(1 if has_items else 0)
        self.btn_up.setEnabled(has_items and self.current_index > 0)
        self.btn_down.setEnabled(has_items and 0 <= self.current_index < count - 1)
        self.btn_remove.setEnabled(has_items)
        self.btn_clear.setEnabled(has_items)
        self.btn_export_single.setEnabled(has_items)
        self.btn_export_individual.setEnabled(has_items)
        self.btn_print.setEnabled(has_items)
        self.btn_export_merged.setEnabled(has_items)

    def _rebuild_cards(self) -> None:
        for card in list(self._cards.values()):
            self.list_layout.removeWidget(card)
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()
        self._item_by_id = {item.id: item for item in self.items}

        for idx, item in enumerate(self.items):
            card = ItemCard(item, idx)
            card.clicked.connect(self._on_card_clicked)
            card.removeRequested.connect(self._on_card_remove)
            key = (item.id, item.rotation)
            if key in self._thumb_cache:
                card.set_thumbnail(self._thumb_cache[key])
            self.list_layout.insertWidget(self.list_layout.count() - 1, card)
            self._cards[item.id] = card
            card.set_selected(idx == self.current_index)

    def _update_selection_ui(self) -> None:
        for idx, item in enumerate(self.items):
            card = self._cards.get(item.id)
            if card is not None:
                card.set_selected(idx == self.current_index)
        self._update_summary()
        self._sync_controls_from_item()
        self._update_layout_info()
        self._ensure_current_page_previews()
        self.preview.set_items(self.items, self.current_index, self.per_page)
        self.preview.refresh()
        if 0 <= self.current_index < len(self.items):
            card = self._cards.get(self.items[self.current_index].id)
            if card is not None:
                QTimer.singleShot(0, lambda c=card: self.queue_scroll.ensureWidgetVisible(c, 0, 12))

    def _select_index(self, index: int) -> None:
        if not self.items:
            self.current_index = -1
        else:
            self.current_index = max(0, min(len(self.items) - 1, index))
        self._update_selection_ui()

    def _on_card_clicked(self, item_id: str) -> None:
        for idx, item in enumerate(self.items):
            if item.id == item_id:
                if idx != self.current_index:
                    self._select_index(idx)
                return

    def _on_card_remove(self, item_id: str) -> None:
        for idx, item in enumerate(self.items):
            if item.id == item_id:
                self._remove_at(idx)
                return

    def _remove_at(self, idx: int) -> None:
        if not (0 <= idx < len(self.items)):
            return
        item = self.items.pop(idx)
        self._drop_item_caches(item)
        if not self.items:
            self.current_index = -1
        elif idx < self.current_index:
            self.current_index -= 1
        elif idx == self.current_index:
            self.current_index = min(idx, len(self.items) - 1)
        self._refresh_all(rebuild_cards=True)
        self._enqueue_missing_thumbs()
        self._toast.show_message(f"已移除：{item.display_name}")

    def _drop_item_caches(self, item: LayoutItem) -> None:
        for key in list(self._preview_cache.keys()):
            if key[0] == item.id:
                self._preview_cache.pop(key, None)
        for key in list(self._preview_failed):
            if key[0] == item.id:
                self._preview_failed.discard(key)
        for key in list(self._thumb_cache.keys()):
            if key[0] == item.id:
                self._thumb_cache.pop(key, None)

    def remove_current(self) -> None:
        if 0 <= self.current_index < len(self.items):
            self._remove_at(self.current_index)

    def clear_all(self) -> None:
        if not self.items:
            return
        n = len(self.items)
        self.items.clear()
        self.current_index = -1
        self._preview_cache.clear()
        self._preview_failed.clear()
        self._thumb_cache.clear()
        self._thumb_queue.clear()
        self._refresh_all(rebuild_cards=True)
        self._toast.show_message(f"已清空 {n} 份文件（原文件不受影响）")

    def move_current_up(self) -> None:
        self._move_current(-1)

    def move_current_down(self) -> None:
        self._move_current(1)

    def _move_current(self, delta: int) -> None:
        idx = self.current_index
        new_idx = idx + delta
        if not (0 <= idx < len(self.items)) or not (0 <= new_idx < len(self.items)):
            return
        self.items[idx], self.items[new_idx] = self.items[new_idx], self.items[idx]
        self.current_index = new_idx
        self._refresh_all(rebuild_cards=True)
        self._enqueue_missing_thumbs()
        self._toast.show_message("已调整顺序")

    # ================================================================== per page
    def _on_per_page_changed(self, combo_index: int) -> None:
        if self._updating_controls:
            return
        value = self.per_page_combo.itemData(combo_index)
        try:
            value = int(value)
        except Exception:
            value = 2
        if value not in (1, 2):
            value = 2
        self.per_page = value
        self.settings.setValue("per_page", value)
        self._update_summary()
        self._update_layout_info()
        self._ensure_current_page_previews()
        self.preview.set_items(self.items, self.current_index, self.per_page)
        self.preview.refresh()

    def _update_layout_info(self) -> None:
        item = self._current_item()
        if item is None:
            self.page_pos_lbl.setText("—")
            self.pair_info_lbl.setText("导入后显示每份内容所在的页码和格子")
            self.pair_info_lbl.setToolTip("")
            return
        total_pages = math.ceil(len(self.items) / self.per_page)
        page_idx = self.current_index // self.per_page
        slot_idx = self.current_index % self.per_page
        if self.per_page == 2:
            pos = "上格（贴纸顶）" if slot_idx == 0 else "下格（贴纸底）"
            self.page_pos_lbl.setText(f"第 {page_idx + 1} / {total_pages} 页 · {pos}（每页 2 份）")
            pair_idx = page_idx * 2 + (1 - slot_idx)
            if pair_idx < len(self.items):
                pair_text = self.items[pair_idx].display_name
            else:
                pair_text = "空位（导出时不输出、不画裁剪线）"
            self.pair_info_lbl.setText(f"同页另一格：{pair_text}")
            self.pair_info_lbl.setToolTip(pair_text)
        else:
            self.page_pos_lbl.setText(f"第 {page_idx + 1} / {total_pages} 页 · 居中（每页 1 份）")
            self.pair_info_lbl.setText("单项上下居中，各留 88.5 mm 页边")
            self.pair_info_lbl.setToolTip("")

    # ================================================================== preview cache
    def _preview_key(self, item: LayoutItem) -> tuple[str, int]:
        return (item.id, item.rotation)

    def _cached_preview_pixmap(self, item: LayoutItem) -> QPixmap | None:
        key = self._preview_key(item)
        pix = self._preview_cache.get(key)
        if pix is not None:
            self._preview_cache.move_to_end(key)
        return pix

    def _ensure_preview(self, item: LayoutItem) -> QPixmap | None:
        key = self._preview_key(item)
        if key in self._preview_cache:
            self._preview_cache.move_to_end(key)
            return self._preview_cache[key]
        if key in self._preview_failed:
            return None
        try:
            img = engine.render_source_image(item, max_px=PREVIEW_MAX_PX, rotation=item.rotation)
            pix = pil_to_qpixmap(img)
        except Exception:
            self._preview_failed.add(key)
            return None
        self._preview_cache[key] = pix
        while len(self._preview_cache) > 8:
            self._preview_cache.popitem(last=False)
        return pix

    def _page_items_for_current(self) -> list[LayoutItem]:
        if not self.items or self.current_index < 0:
            return []
        page = self.current_index // self.per_page
        return self.items[page * self.per_page : (page + 1) * self.per_page]

    def _ensure_current_page_previews(self) -> None:
        for it in self._page_items_for_current():
            self._ensure_preview(it)

    # ================================================================== thumbs
    def _enqueue_missing_thumbs(self) -> None:
        if not hasattr(self, "_thumb_timer"):
            return
        self._thumb_queue.clear()
        for item in self.items:
            key = (item.id, item.rotation)
            if key not in self._thumb_cache:
                self._thumb_queue.append(item.id)
        if self._thumb_queue:
            self._thumb_timer.start()
        else:
            self._thumb_timer.stop()

    def _process_one_thumb(self) -> None:
        if not self._thumb_queue:
            self._thumb_timer.stop()
            return
        item_id = self._thumb_queue.popleft()
        item = self._item_by_id.get(item_id)
        if item is None:
            return
        key = (item.id, item.rotation)
        pix = self._thumb_cache.get(key)
        if pix is None:
            try:
                img = engine.render_source_image(item, max_px=THUMB_MAX_PX, rotation=item.rotation)
                pix = pil_to_qpixmap(img)
            except Exception:
                return
            self._thumb_cache[key] = pix
            while len(self._thumb_cache) > 400:
                self._thumb_cache.popitem(last=False)
        card = self._cards.get(item_id)
        if card is not None and card.item_id == item.id and (item.id, item.rotation) == key:
            card.set_thumbnail(pix)
        if not self._thumb_queue:
            self._thumb_timer.stop()

    def _refresh_single_thumb(self, item: LayoutItem) -> None:
        key = (item.id, item.rotation)
        try:
            img = engine.render_source_image(item, max_px=THUMB_MAX_PX, rotation=item.rotation)
            pix = pil_to_qpixmap(img)
        except Exception:
            return
        self._thumb_cache[key] = pix
        card = self._cards.get(item.id)
        if card is not None:
            card.set_thumbnail(pix)

    # ================================================================== adjustment controls
    def _sync_controls_from_item(self) -> None:
        item = self._current_item()
        self._updating_controls = True
        try:
            if item is None:
                self.adjust_body.setEnabled(False)
                self.status_badge.hide()
                self.cur_name_lbl.set_full_text("未选择项目")
                self.rot_group.setExclusive(False)
                for b in self.rot_buttons.values():
                    b.setChecked(False)
                self.rot_group.setExclusive(True)
                self.zoom_slider.setValue(100)
                self.zoom_spin.setValue(100)
                self.x_slider.setValue(0)
                self.x_spin.setValue(0)
                self.y_slider.setValue(0)
                self.y_spin.setValue(0)
                self.actual_size_lbl.setText("实际尺寸  —")
                self.actual_size_lbl.setProperty("overflow", False)
                self.actual_size_lbl.setToolTip("")
                _repolish(self.actual_size_lbl)
                return

            self.adjust_body.setEnabled(True)
            self.cur_name_lbl.set_full_text(item.display_name)
            auto = item.is_auto
            self.status_badge.setText("自动最佳" if auto else "已手动调整")
            self.status_badge.setObjectName("StatusAuto" if auto else "StatusManual")
            _repolish(self.status_badge)
            self.status_badge.show()

            target = self.rot_buttons.get(item.rotation)
            if target is not None:
                target.setChecked(True)

            self.zoom_slider.setValue(int(round(item.zoom * 100)))
            self.zoom_spin.setValue(round(item.zoom * 100, 0))
            self.x_slider.setValue(int(round(item.offset_x_mm)))
            self.x_spin.setValue(round(item.offset_x_mm, 1))
            self.y_slider.setValue(int(round(item.offset_y_mm)))
            self.y_spin.setValue(round(item.offset_y_mm, 1))
            self._update_actual_size_label(item)
        finally:
            self._updating_controls = False

    def _update_actual_size_label(self, item: LayoutItem) -> None:
        dw, dh = item.display_size_mm()
        overflow = item.overflows(tol=0.05)
        pct = int(round(item.zoom * 100))
        text = f"实际 {dw:.1f} × {dh:.1f} mm · {pct}%"
        if overflow:
            text += " · 超出部分裁掉"
        self.actual_size_lbl.setText(text)
        self.actual_size_lbl.setProperty("overflow", overflow)
        self.actual_size_lbl.setToolTip(
            "超出 210×120 mm 裁切框的部分不会打印出来。" if overflow else "当前内容完整位于 210×120 mm 裁切框内。"
        )
        _repolish(self.actual_size_lbl)

    def _current_item(self) -> LayoutItem | None:
        if 0 <= self.current_index < len(self.items):
            return self.items[self.current_index]
        return None

    def _on_rotation_clicked(self, deg: int) -> None:
        if self._updating_controls:
            return
        item = self._current_item()
        if item is None:
            return
        old = item.rotation
        item.set_rotation(deg)
        self._sync_controls_from_item()
        self._on_item_mutated(rotation_changed=(old != item.rotation))

    def _on_zoom_slider_changed(self, value: int) -> None:
        if self._updating_controls:
            return
        item = self._current_item()
        if item is None:
            return
        item.set_zoom(value / 100.0)
        self._updating_controls = True
        try:
            self.zoom_spin.setValue(round(item.zoom * 100, 0))
        finally:
            self._updating_controls = False
        self._on_item_mutated()

    def _on_zoom_spin_changed(self, value: float) -> None:
        if self._updating_controls:
            return
        item = self._current_item()
        if item is None:
            return
        item.set_zoom(value / 100.0)
        self._updating_controls = True
        try:
            self.zoom_slider.setValue(int(round(item.zoom * 100)))
        finally:
            self._updating_controls = False
        self._on_item_mutated()

    def _on_x_slider_changed(self, value: int) -> None:
        if self._updating_controls:
            return
        item = self._current_item()
        if item is None:
            return
        item.set_offsets(float(value), item.offset_y_mm)
        self._updating_controls = True
        try:
            self.x_spin.setValue(round(item.offset_x_mm, 1))
        finally:
            self._updating_controls = False
        self._on_item_mutated()

    def _on_x_spin_changed(self, value: float) -> None:
        if self._updating_controls:
            return
        item = self._current_item()
        if item is None:
            return
        item.set_offsets(value, item.offset_y_mm)
        self._updating_controls = True
        try:
            self.x_slider.setValue(int(round(item.offset_x_mm)))
        finally:
            self._updating_controls = False
        self._on_item_mutated()

    def _on_y_slider_changed(self, value: int) -> None:
        if self._updating_controls:
            return
        item = self._current_item()
        if item is None:
            return
        item.set_offsets(item.offset_x_mm, float(value))
        self._updating_controls = True
        try:
            self.y_spin.setValue(round(item.offset_y_mm, 1))
        finally:
            self._updating_controls = False
        self._on_item_mutated()

    def _on_y_spin_changed(self, value: float) -> None:
        if self._updating_controls:
            return
        item = self._current_item()
        if item is None:
            return
        item.set_offsets(item.offset_x_mm, value)
        self._updating_controls = True
        try:
            self.y_slider.setValue(int(round(item.offset_y_mm)))
        finally:
            self._updating_controls = False
        self._on_item_mutated()

    def _on_offsets_dragged(self, item_id: str, x_mm: float, y_mm: float) -> None:
        item = self._current_item()
        if item is None or item.id != item_id:
            return
        item.set_offsets(x_mm, y_mm)
        self._on_item_mutated()

    def _on_zoom_step_requested(self, item_id: str, delta_zoom: float) -> None:
        item = self._current_item()
        if item is None or item.id != item_id:
            return
        item.set_zoom(item.zoom + delta_zoom)
        self._on_item_mutated()

    def _on_center_requested(self, item_id: str) -> None:
        item = self._current_item()
        if item is None or item.id != item_id:
            return
        item.set_offsets(0.0, 0.0)
        self._on_item_mutated()

    def _on_center_clicked(self) -> None:
        item = self._current_item()
        if item is None:
            return
        item.set_offsets(0.0, 0.0)
        self._on_item_mutated()

    def _on_auto_fit(self) -> None:
        item = self._current_item()
        if item is None:
            return
        old_rot = item.rotation
        item.reset_auto()
        self._on_item_mutated(rotation_changed=(old_rot != item.rotation))

    def _on_item_mutated(self, rotation_changed: bool = False) -> None:
        item = self._current_item()
        if item is None:
            return
        self._sync_controls_from_item()
        card = self._cards.get(item.id)
        if card is not None:
            card.update_item(item)
        if rotation_changed:
            self._refresh_single_thumb(item)
        self._ensure_current_page_previews()
        self.preview.refresh()

    # ================================================================== export
    def _ensure_export_dir(self) -> Path:
        d = Path(self._last_export_dir) if self._last_export_dir else (_documents_dir() / "报销单排版导出")
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            d = _documents_dir()
            try:
                d.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        self._last_export_dir = str(d)
        return d

    def export_current_single(self) -> None:
        item = self._current_item()
        if item is None:
            return
        out_dir = self._ensure_export_dir()
        default_path = out_dir / engine.default_single_filename(item)
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出当前单个（A4 居中，带裁剪线）",
            str(default_path),
            "PDF 文件 (*.pdf)",
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        out_path = Path(path)
        self._last_export_dir = str(out_path.parent)

        def job(cb):
            return engine.export_items([item], out_path, per_page=1, progress_cb=cb)

        result = self._run_export(job)
        if isinstance(result, engine.ExportResult):
            self._show_export_success(
                "已导出当前单个 A4 PDF",
                [f"内容：{item.display_name}", "版式：1 份居中，210 × 120 mm，带裁剪线", "页数：1 页 A4"],
                result.output_path,
                open_label="打开 PDF",
            )

    def export_merged(self) -> None:
        if not self.items:
            return
        out_dir = self._ensure_export_dir()
        default_path = out_dir / engine.default_merged_filename()
        path, _ = QFileDialog.getSaveFileName(
            self,
            f"批量导出合并 PDF（{len(self.items)} 份，每页 {self.per_page} 份）",
            str(default_path),
            "PDF 文件 (*.pdf)",
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        out_path = Path(path)
        self._last_export_dir = str(out_path.parent)
        items_snapshot = list(self.items)
        per_page = self.per_page

        def job(cb):
            return engine.export_items(items_snapshot, out_path, per_page=per_page, progress_cb=cb)

        result = self._run_export(job)
        if isinstance(result, engine.ExportResult):
            if result.per_page == 2:
                layout_line = "版式：每页 2 份，上下贴纸边，210 × 120 mm / 份；中间 57 mm 裁剪区放页眉，整页 2 条横向裁剪线"
            else:
                layout_line = "版式：每页 1 份居中，210 × 120 mm，上下共 2 条横向裁剪线"
            lines = [
                f"内容：{result.item_count} 份（多页 PDF 已按页拆分）",
                layout_line,
                f"页数：{result.page_count} 页 A4",
            ]
            self._show_export_success("批量导出完成", lines, result.output_path, open_label="打开 PDF")

    def export_individual(self) -> None:
        if not self.items:
            return
        out_dir = self._ensure_export_dir()
        folder = QFileDialog.getExistingDirectory(
            self,
            "选择保存文件夹：每一项各导出一个独立 A4 PDF",
            str(out_dir),
        )
        if not folder:
            return
        out_path = Path(folder)
        self._last_export_dir = str(out_path)
        items_snapshot = list(self.items)

        def job(cb):
            return engine.export_individual(items_snapshot, out_path, progress_cb=cb)

        result = self._run_export(job)
        if isinstance(result, list) and result:
            lines = [
                f"已生成 {len(result)} 个独立的 A4 PDF（每份居中、带裁剪线）",
                f"输出文件夹：{out_path}",
            ]
            self._show_export_success(
                "分别导出完成",
                lines,
                out_path,
                open_label="打开文件夹",
                is_dir=True,
            )

    def print_direct(self) -> None:
        """弹出系统打印对话框，把当前全部内容直接发送到所选打印机。"""
        if not self.items:
            return
        if not printing.available_printer_names():
            box = QMessageBox(self)
            box.setWindowTitle("未检测到打印机")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText("系统里还没有安装可用的打印机")
            box.setInformativeText(
                "请先在 Windows 的“设置 → 蓝牙和其他设备 → 打印机和扫描仪”里添加打印机，\n"
                "确认能正常打印后，再回来点“直接打印”。"
            )
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.button(QMessageBox.StandardButton.Ok).setText("知道了")
            box.exec()
            return

        items_snapshot = list(self.items)
        per_page = self.per_page
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printing.prepare_printer(printer)
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle("直接打印（A4 纵向 · 实际大小）")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        # 对话框里如果改了纸张或方向，打印前重新锁定 A4 纵向满页，保证 210×120 不缩放
        printing.prepare_printer(printer)
        printer_name = printer.printerName() or "默认打印机"

        progress: QProgressDialog | None = None
        tmp_dir: tempfile.TemporaryDirectory | None = None
        printed_pages = 0
        self._set_export_busy(True)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.footer_hint.setText("正在准备打印内容…")
        QApplication.processEvents()
        try:
            progress = QProgressDialog(self)
            progress.setWindowTitle("直接打印")
            progress.setLabelText("正在准备打印内容…")
            progress.setRange(0, 0)
            progress.setCancelButton(None)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.setAutoClose(False)
            progress.setAutoReset(False)
            progress.setFixedWidth(360)
            progress.show()
            QApplication.processEvents()

            tmp_dir = tempfile.TemporaryDirectory(prefix="receipt_layout_print_")
            print_pdf = Path(tmp_dir.name) / "print_job.pdf"

            def export_cb(done: int, total: int, text: str) -> None:
                self.footer_hint.setText(text)
                progress.setLabelText(text)
                QApplication.processEvents()

            engine.export_items(items_snapshot, print_pdf, per_page=per_page, progress_cb=export_cb)

            def print_cb(done: int, total: int, text: str) -> None:
                self.footer_hint.setText(text)
                progress.setRange(0, total)
                progress.setValue(done)
                progress.setLabelText(f"正在发送到打印机：第 {done} / {total} 页")
                QApplication.processEvents()

            printed_pages = printing.paint_pdf_to_printer(print_pdf, printer, progress_cb=print_cb)
        except Exception as exc:  # noqa: BLE001
            msg = str(exc).strip() or exc.__class__.__name__
            if len(msg) > 400:
                msg = msg[:397] + "…"
            box = QMessageBox(self)
            box.setWindowTitle("打印失败")
            box.setIcon(QMessageBox.Icon.Critical)
            box.setText("打印任务没有发送成功")
            box.setInformativeText(f"{msg}\n\n请检查打印机是否开机、在线，纸张是否为 A4，然后重试。")
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.button(QMessageBox.StandardButton.Ok).setText("知道了")
            box.exec()
            return
        finally:
            if progress is not None:
                progress.close()
            if tmp_dir is not None:
                tmp_dir.cleanup()
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()
            self._set_export_busy(False)
            self._reset_footer_hint()

        box = QMessageBox(self)
        box.setWindowTitle("已发送到打印机")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"已发送到打印机：{printer_name}")
        lines = [
            f"内容：{len(items_snapshot)} 份，共 {printed_pages} 页 A4（每页 {per_page} 份）",
            "设置：A4 纵向、实际大小 100%；两联上下贴纸边，中间 57 mm 裁剪区放页眉，每页整版 2 条裁剪线",
            "提示：若打印机上下有不可打印边距，请在打印机属性的“高级/页面设置”里选“无边距/满版”，避免上下纸边内容被裁掉。",
        ]
        box.setInformativeText("\n".join(lines))
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.button(QMessageBox.StandardButton.Ok).setText("完成")
        box.exec()

    def _run_export(self, job):
        self._set_export_busy(True)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.footer_hint.setText("正在准备导出…")
        QApplication.processEvents()
        try:
            def cb(done: int, total: int, text: str) -> None:
                self.footer_hint.setText(text)
                QApplication.processEvents()

            return job(cb)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            self._set_export_busy(False)
            self._reset_footer_hint()
            msg = str(exc).strip() or exc.__class__.__name__
            if len(msg) > 400:
                msg = msg[:397] + "…"
            box = QMessageBox(self)
            box.setWindowTitle("导出失败")
            box.setIcon(QMessageBox.Icon.Critical)
            box.setText("导出 PDF 时出错，文件没有生成")
            box.setInformativeText(f"{msg}\n\n如果目标 PDF 正在被打开，请关闭后重试。")
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.button(QMessageBox.StandardButton.Ok).setText("知道了")
            box.exec()
            return None
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()
            self._set_export_busy(False)
            self._reset_footer_hint()

    def _set_export_busy(self, busy: bool) -> None:
        has_items = bool(self.items)
        self.btn_import_files.setEnabled(not busy)
        self.btn_import_folder.setEnabled(not busy)
        self.btn_export_single.setEnabled(has_items and not busy)
        self.btn_export_individual.setEnabled(has_items and not busy)
        self.btn_print.setEnabled(has_items and not busy)
        self.btn_export_merged.setEnabled(has_items and not busy)
        self.btn_clear.setEnabled(has_items and not busy)
        self.btn_remove.setEnabled(has_items and not busy)

    def _reset_footer_hint(self) -> None:
        self.footer_hint.setText(DEFAULT_FOOTER_HINT)

    def _show_export_success(
        self,
        title: str,
        lines: list[str],
        path: Path,
        open_label: str = "打开 PDF",
        is_dir: bool = False,
    ) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("导出成功")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(title)
        box.setInformativeText("\n".join(lines) + f"\n\n保存位置：{path}")
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        open_btn = box.addButton(open_label, QMessageBox.ButtonRole.AcceptRole)
        folder_btn = box.addButton("打开文件夹", QMessageBox.ButtonRole.ActionRole)
        done_btn = box.addButton("完成", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(open_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked == open_btn:
            self._open_path(path)
        elif clicked == folder_btn:
            self._open_path(path if is_dir else path.parent)
        elif clicked == done_btn:
            return

    def _open_path(self, path: Path) -> None:
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            box = QMessageBox(self)
            box.setWindowTitle("无法打开")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText("系统没能打开这个位置，请手动前往：")
            box.setInformativeText(str(path))
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.button(QMessageBox.StandardButton.Ok).setText("知道了")
            box.exec()