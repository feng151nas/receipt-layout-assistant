"""报销单排版引擎：导入、自动适配、手动变换与 A4 裁剪线 PDF 导出。

所有对外坐标统一使用毫米（mm），槽位尺寸固定为 210 × 120 mm。
页面内部使用 PDF 点（pt），1 mm = 72 / 25.4 pt。
"""
from __future__ import annotations

import io
import math
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Sequence

import pymupdf as fitz
from PIL import Image, ImageOps

APP_NAME = "报销单排版助手"
APP_VERSION = "1.2.0"

MM_TO_PT = 72.0 / 25.4
PT_TO_MM = 25.4 / 72.0

SLOT_W_MM = 210.0
SLOT_H_MM = 120.0
A4_W_MM = 210.0
A4_H_MM = 297.0

SLOT_W_PT = SLOT_W_MM * MM_TO_PT
SLOT_H_PT = SLOT_H_MM * MM_TO_PT
A4_W_PT = A4_W_MM * MM_TO_PT
A4_H_PT = A4_H_MM * MM_TO_PT

# A4 竖向放两份 210×120：上格贴纸顶（0–120 mm），下格贴纸底（177–297 mm），
# 上下边距均为 0，中间留 57 mm 裁剪区（页眉与页码印在这里，随空白带裁掉）。
# 横向裁剪线只有 120 / 177 mm 两条；上下外边即 A4 纸边，不画线，整页只需裁 2 刀。
# （对比 v1.1.0：上格顶边 19 mm 且页眉在顶部，需裁 19/139/177 共 3 刀。）
TWO_UP_TOPS_MM: tuple[float, float] = (0.0, A4_H_MM - SLOT_H_MM)
SINGLE_TOP_MM = (A4_H_MM - SLOT_H_MM) / 2.0  # 88.5 mm

PDF_EXTS = {".pdf"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
SUPPORTED_EXTS = PDF_EXTS | IMAGE_EXTS

MIN_ZOOM = 0.40
MAX_ZOOM = 2.50
OFFSET_X_LIMIT_MM = 150.0
OFFSET_Y_LIMIT_MM = 100.0

CROP_LINE_COLOR = (0.42, 0.45, 0.50)  # 中性灰，黑白激光打印也清晰
HEADER_COLOR = (0.56, 0.59, 0.64)

ProgressCallback = Callable[[int, int, str], None]


def slot_top_mm(slot_index: int, per_page: int) -> float:
    """返回某份报销单在 A4 页面上的上边缘位置（mm）。"""
    if per_page == 1:
        return SINGLE_TOP_MM
    if per_page != 2:
        raise ValueError("per_page 只支持 1 或 2")
    return TWO_UP_TOPS_MM[slot_index]


def slot_rect_mm(slot_index: int, per_page: int) -> tuple[float, float, float, float]:
    top = slot_top_mm(slot_index, per_page)
    return (0.0, top, SLOT_W_MM, top + SLOT_H_MM)


def _norm_rotation(value: float) -> int:
    v = int(round(value / 90.0) * 90) % 360
    return v


def pick_auto_rotation(width: float, height: float) -> int:
    """默认最佳方向：竖图顺时针旋转 90°，让长边沿 210 mm 展开，面积最大。"""
    return 90 if height > width + 1e-6 else 0


def rotate_image_cw(img: Image.Image, rotation: int) -> Image.Image:
    """将 PIL 图像顺时针旋转 0/90/180/270 度。"""
    r = _norm_rotation(rotation)
    if r == 90:
        return img.transpose(Image.Transpose.ROTATE_270)
    if r == 180:
        return img.transpose(Image.Transpose.ROTATE_180)
    if r == 270:
        return img.transpose(Image.Transpose.ROTATE_90)
    return img


@dataclass
class LayoutItem:
    """队列中的一份待排版内容。多页 PDF 的每一页各占一项。"""

    source_path: Path
    kind: str  # "pdf" 或 "image"
    page_index: int
    page_count: int
    display_name: str
    source_w: float  # 按阅读方向（已含 PDF 自带旋转 / 图片 EXIF）的宽，单位 pt 或 px
    source_h: float
    intrinsic_rotation: int = 0
    rotation: int = 0
    zoom: float = 1.0
    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self) -> None:
        self.source_path = Path(self.source_path)
        self.intrinsic_rotation = _norm_rotation(self.intrinsic_rotation)
        self.rotation = _norm_rotation(self.rotation)
        self.zoom = min(MAX_ZOOM, max(MIN_ZOOM, float(self.zoom)))
        self.offset_x_mm = min(OFFSET_X_LIMIT_MM, max(-OFFSET_X_LIMIT_MM, float(self.offset_x_mm)))
        self.offset_y_mm = min(OFFSET_Y_LIMIT_MM, max(-OFFSET_Y_LIMIT_MM, float(self.offset_y_mm)))

    @property
    def key(self) -> tuple[str, int]:
        return (str(self.source_path.resolve()), self.page_index)

    @property
    def auto_rotation(self) -> int:
        return pick_auto_rotation(self.source_w, self.source_h)

    @property
    def is_auto(self) -> bool:
        return (
            self.rotation == self.auto_rotation
            and abs(self.zoom - 1.0) < 1e-6
            and abs(self.offset_x_mm) < 1e-6
            and abs(self.offset_y_mm) < 1e-6
        )

    @property
    def kind_label(self) -> str:
        if self.kind == "pdf":
            return "PDF"
        return self.source_path.suffix.upper().lstrip(".") or "图片"

    def reset_auto(self) -> None:
        self.rotation = self.auto_rotation
        self.zoom = 1.0
        self.offset_x_mm = 0.0
        self.offset_y_mm = 0.0

    def set_rotation(self, rotation: int) -> None:
        self.rotation = _norm_rotation(rotation)

    def set_zoom(self, zoom: float) -> None:
        self.zoom = min(MAX_ZOOM, max(MIN_ZOOM, float(zoom)))

    def set_offsets(self, x_mm: float, y_mm: float) -> None:
        self.offset_x_mm = min(OFFSET_X_LIMIT_MM, max(-OFFSET_X_LIMIT_MM, float(x_mm)))
        self.offset_y_mm = min(OFFSET_Y_LIMIT_MM, max(-OFFSET_Y_LIMIT_MM, float(y_mm)))

    def rotated_source_size(self) -> tuple[float, float]:
        if _norm_rotation(self.rotation) in (90, 270):
            return (self.source_h, self.source_w)
        return (self.source_w, self.source_h)

    def fit_size_mm(self) -> tuple[float, float]:
        """zoom=1 时，保持比例最大化放入 210×120 的尺寸。"""
        rw, rh = self.rotated_source_size()
        scale = min(SLOT_W_MM / rw, SLOT_H_MM / rh)
        return (rw * scale, rh * scale)

    def display_size_mm(self) -> tuple[float, float]:
        fw, fh = self.fit_size_mm()
        return (fw * self.zoom, fh * self.zoom)

    def content_rect_mm(self) -> tuple[float, float, float, float]:
        """内容在 210×120 槽位坐标系内的显示矩形（左上角为原点）。"""
        dw, dh = self.display_size_mm()
        x0 = SLOT_W_MM / 2.0 - dw / 2.0 + self.offset_x_mm
        y0 = SLOT_H_MM / 2.0 - dh / 2.0 + self.offset_y_mm
        return (x0, y0, x0 + dw, y0 + dh)

    def overflows(self, tol: float = 0.05) -> bool:
        x0, y0, x1, y1 = self.content_rect_mm()
        return x0 < -tol or y0 < -tol or x1 > SLOT_W_MM + tol or y1 > SLOT_H_MM + tol

    def export_stem(self) -> str:
        base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", self.source_path.stem).strip(" .")
        if not base:
            base = "发票"
        if self.page_count > 1:
            base += f"_第{self.page_index + 1}页"
        return base


@dataclass
class ImportResult:
    items: list[LayoutItem] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    skipped_duplicates: int = 0
    unsupported: int = 0


@dataclass
class ExportResult:
    output_path: Path
    page_count: int
    item_count: int
    per_page: int


def _natural_key(text: str) -> list[object]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def expand_input_paths(paths: Sequence[str | os.PathLike[str]]) -> tuple[list[Path], int, int]:
    """展开文件/文件夹；返回 (支持的文件列表, 不支持的文件数, 不存在的路径数)。"""
    files: list[Path] = []
    unsupported = 0
    missing = 0
    seen: set[str] = set()

    def add_file(p: Path) -> None:
        nonlocal unsupported
        if p.name.startswith("~$") or p.name.startswith("."):
            return
        if p.suffix.lower() not in SUPPORTED_EXTS:
            unsupported += 1
            return
        key = str(p.resolve()).lower()
        if key in seen:
            return
        seen.add(key)
        files.append(p.resolve())

    for raw in paths:
        p = Path(raw)
        if not p.exists():
            missing += 1
            continue
        if p.is_dir():
            found = [x for x in p.rglob("*") if x.is_file()]
            found.sort(key=lambda x: (_natural_key(str(x.parent)), _natural_key(x.name)))
            for f in found:
                add_file(f)
        else:
            add_file(p)
    return files, unsupported, missing


def load_items_from_paths(
    paths: Sequence[str | os.PathLike[str]],
    existing_keys: Iterable[tuple[str, int]] | None = None,
) -> ImportResult:
    """批量导入 PDF 与图片；多页 PDF 按页拆成多项，自动采用最佳方向与尺寸。"""
    result = ImportResult()
    existing = set(existing_keys or [])

    files, unsupported, missing = expand_input_paths(paths)
    result.unsupported += unsupported
    if missing:
        result.errors.append(f"有 {missing} 个路径不存在，已跳过")

    for path in files:
        ext = path.suffix.lower()
        if ext in PDF_EXTS:
            doc = None
            try:
                doc = fitz.open(path)
                if doc.needs_pass and not doc.authenticate(""):
                    result.errors.append(f"{path.name}：PDF 已加密，无法读取")
                    continue
                count = doc.page_count
                if count <= 0:
                    result.errors.append(f"{path.name}：PDF 没有页面")
                    continue
                added_any = False
                for i in range(count):
                    key = (str(path.resolve()), i)
                    if key in existing:
                        result.skipped_duplicates += 1
                        continue
                    page = doc[i]
                    w, h = float(page.rect.width), float(page.rect.height)
                    if w <= 0 or h <= 0:
                        result.errors.append(f"{path.name} 第 {i + 1} 页：页面尺寸异常")
                        continue
                    name = path.name if count == 1 else f"{path.name}（第 {i + 1} 页）"
                    item = LayoutItem(
                        source_path=path,
                        kind="pdf",
                        page_index=i,
                        page_count=count,
                        display_name=name,
                        source_w=w,
                        source_h=h,
                        intrinsic_rotation=int(page.rotation) % 360,
                    )
                    item.reset_auto()
                    result.items.append(item)
                    existing.add(key)
                    added_any = True
                _ = added_any
            except Exception as exc:  # 单个文件损坏不应中断整批导入
                result.errors.append(f"{path.name}：无法读取 PDF（{_short_error(exc)}）")
            finally:
                if doc is not None:
                    try:
                        doc.close()
                    except Exception:
                        pass
        else:
            key = (str(path.resolve()), 0)
            if key in existing:
                result.skipped_duplicates += 1
                continue
            try:
                with Image.open(path) as im:
                    im = ImageOps.exif_transpose(im)
                    w, h = im.size
                    if w <= 0 or h <= 0:
                        raise ValueError("图片尺寸为 0")
                item = LayoutItem(
                    source_path=path,
                    kind="image",
                    page_index=0,
                    page_count=1,
                    display_name=path.name,
                    source_w=float(w),
                    source_h=float(h),
                )
                item.reset_auto()
                result.items.append(item)
                existing.add(key)
            except Exception as exc:
                result.errors.append(f"{path.name}：无法读取图片（{_short_error(exc)}）")
    return result


def _short_error(exc: Exception) -> str:
    msg = str(exc).strip().replace("\n", " ")
    if len(msg) > 70:
        msg = msg[:67] + "…"
    return msg or exc.__class__.__name__


def load_image_rgb_white(path: Path) -> Image.Image:
    """读取图片，应用 EXIF 方向，并把透明区域铺白底。"""
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src)
        im.load()
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.getchannel("A"))
            return bg
        return im.convert("RGB")


def render_source_image(item: LayoutItem, max_px: int = 1600, rotation: int | None = None) -> Image.Image:
    """生成用于界面预览的位图（已按 rotation 顺时针旋转，白底）。"""
    rot = item.rotation if rotation is None else _norm_rotation(rotation)
    if item.kind == "pdf":
        doc = fitz.open(item.source_path)
        try:
            page = doc[item.page_index]
            w, h = float(page.rect.width), float(page.rect.height)
            scale = max(0.05, min(12.0, float(max_px) / max(w, h)))
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        finally:
            doc.close()
    else:
        img = load_image_rgb_white(item.source_path)
        if max(img.size) > max_px:
            ratio = max_px / float(max(img.size))
            img = img.resize(
                (max(1, int(round(img.width * ratio))), max(1, int(round(img.height * ratio)))),
                Image.Resampling.LANCZOS,
            )
    return rotate_image_cw(img, rot)


def _render_pdf_page_png(item: LayoutItem, slot_rect_mm: tuple[float, float, float, float], cw_total: int) -> bytes:
    """极端兜底：将带复杂裁切框/旋转的 PDF 页面按输出区域 400 DPI 栅格化后嵌入。"""
    doc = fitz.open(item.source_path)
    try:
        page = doc[item.page_index]
        x0, y0, x1, y1 = slot_rect_mm
        out_w_mm, out_h_mm = x1 - x0, y1 - y0
        # 预览像素：400 DPI 相对于最终打印尺寸，限制上下限避免内存异常。
        target_px_w = int(round(out_w_mm / 25.4 * 400))
        target_px_h = int(round(out_h_mm / 25.4 * 400))
        target_px_w = max(64, min(6000, target_px_w))
        target_px_h = max(64, min(6000, target_px_h))
        vis_w, vis_h = _source_rotated_dims(item.source_w, item.source_h, cw_total)
        scale = min(target_px_w / vis_w, target_px_h / vis_h)
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        # 页面自带旋转已体现在 pixmap 中；再补 item.rotation（而非 cw_total）。
        img = rotate_image_cw(img, item.rotation)
        buf = io.BytesIO()
        img.save(buf, format="PNG", compress_level=6)
        return buf.getvalue()
    finally:
        doc.close()


def _source_rotated_dims(w: float, h: float, rotation: int) -> tuple[float, float]:
    if _norm_rotation(rotation) in (90, 270):
        return (h, w)
    return (w, h)


def _place_item_in_slot(page: fitz.Page, item: LayoutItem, slot_rect: fitz.Rect) -> None:
    """把一项内容按当前变换放入 A4 页面的 slot_rect 中，超出部分按槽位裁切。"""
    # 槽位内部坐标系（原点在槽位左上角，单位 mm）
    rect_mm = item.content_rect_mm()
    local_rect_pt = fitz.Rect(
        rect_mm[0] * MM_TO_PT,
        rect_mm[1] * MM_TO_PT,
        rect_mm[2] * MM_TO_PT,
        rect_mm[3] * MM_TO_PT,
    )

    slot_doc = fitz.open()
    try:
        sp = slot_doc.new_page(width=SLOT_W_PT, height=SLOT_H_PT)
        if item.kind == "pdf":
            src = fitz.open(item.source_path)
            flat = fitz.open()
            try:
                flat.insert_pdf(src, from_page=item.page_index, to_page=item.page_index)
                fp = flat[0]
                fp.set_rotation(0)
                base_rect = fp.rect
                cw_total = (item.intrinsic_rotation + item.rotation) % 360
                # PyMuPDF 的 show_pdf_page(rotate=90) 实际是逆时针；转成顺时针所需角度。
                show_rot = (-cw_total) % 360
                expected_w, expected_h = _source_rotated_dims(base_rect.width, base_rect.height, cw_total)
                actual_w, actual_h = _source_rotated_dims(item.source_w, item.source_h, item.rotation)
                use_raster_fallback = (
                    abs(expected_w - actual_w) > max(1.0, actual_w * 0.01)
                    or abs(expected_h - actual_h) > max(1.0, actual_h * 0.01)
                )
                if not use_raster_fallback:
                    sp.show_pdf_page(local_rect_pt, flat, 0, keep_proportion=False, rotate=show_rot)
                else:
                    png = _render_pdf_page_png(item, rect_mm, cw_total)
                    sp.insert_image(local_rect_pt, stream=png, keep_proportion=False)
            finally:
                flat.close()
                src.close()
        else:
            img = load_image_rgb_white(item.source_path)
            img = rotate_image_cw(img, item.rotation)
            buf = io.BytesIO()
            # 发票截图用无损 PNG 避免二次压缩；照片类大图也可接受。
            img.save(buf, format="PNG", compress_level=6)
            sp.insert_image(local_rect_pt, stream=buf.getvalue(), keep_proportion=False)

        page.show_pdf_page(slot_rect, slot_doc, 0, keep_proportion=False)
    finally:
        slot_doc.close()


def _draw_crop_marks(page: fitz.Page, slot_rect: fitz.Rect) -> None:
    """绘制裁剪线：未贴纸边的边画横向虚线 + 对应两角短竖线；左右两边即 A4 纸边。

    两联时上格贴纸顶、下格贴纸底，贴住纸边的边本身就是成品边，不再画线，
    整页由 3 刀减为 2 刀。
    """
    x0, y0, x1, y1 = slot_rect.x0, slot_rect.y0, slot_rect.x1, slot_rect.y1
    width = 0.45
    tick = 3.2 * MM_TO_PT
    eps = 0.28 * MM_TO_PT
    dashes = "[4 2.5] 0"
    top_at_edge = abs(y0 - page.rect.y0) <= eps
    bottom_at_edge = abs(y1 - page.rect.y1) <= eps

    if not top_at_edge:
        page.draw_line(fitz.Point(x0, y0), fitz.Point(x1, y0), color=CROP_LINE_COLOR, width=width, dashes=dashes)
        for tx in (x0 + eps, x1 - eps):
            page.draw_line(fitz.Point(tx, y0), fitz.Point(tx, y0 + tick), color=CROP_LINE_COLOR, width=width)
    if not bottom_at_edge:
        page.draw_line(fitz.Point(x0, y1), fitz.Point(x1, y1), color=CROP_LINE_COLOR, width=width, dashes=dashes)
        for tx in (x0 + eps, x1 - eps):
            page.draw_line(fitz.Point(tx, y1 - tick), fitz.Point(tx, y1), color=CROP_LINE_COLOR, width=width)


def _mixed_text_width(parts: Sequence[tuple[str, str]], fontsize: float) -> float:
    return sum(fitz.get_text_length(text, fontname=font, fontsize=fontsize) for text, font in parts)


def _draw_mixed_text(page: fitz.Page, x: float, y: float, parts: Sequence[tuple[str, str]], fontsize: float) -> None:
    cursor = x
    for text, font in parts:
        page.insert_text(fitz.Point(cursor, y), text, fontsize=fontsize, fontname=font, color=HEADER_COLOR)
        cursor += fitz.get_text_length(text, fontname=font, fontsize=fontsize)


def _draw_page_header(page: fitz.Page, page_no: int, total_pages: int, per_page: int = 2) -> None:
    """页眉与页码：两联时放在中间 57 mm 裁剪区（会被裁掉），单份时放顶部空白区。"""
    fs = 6.8
    if per_page == 2:
        band_center_mm = (SLOT_H_MM + TWO_UP_TOPS_MM[1]) / 2.0
        y = (band_center_mm + 1.2) * MM_TO_PT
    else:
        y = 11.2 * MM_TO_PT
    left_parts = [("报销单粘贴页", "china-s"), ("  ·  210 × 120 mm", "helv")]
    _draw_mixed_text(page, 6.0 * MM_TO_PT, y, left_parts, fs)
    right_parts = [("第 ", "china-s"), (f"{page_no} / {total_pages}", "helv"), (" 页", "china-s")]
    tw = _mixed_text_width(right_parts, fs)
    _draw_mixed_text(page, 204.0 * MM_TO_PT - tw, y, right_parts, fs)


def _atomic_save(doc: fitz.Document, output_path: Path) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=".receipt_layout_", suffix=".pdf", dir=str(output_path.parent))
        os.close(fd)
        tmp_path = Path(tmp_name)
        doc.save(tmp_path, garbage=4, deflate=True, clean=True)
        doc.close()
        os.replace(tmp_path, output_path)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def export_items(
    items: Sequence[LayoutItem],
    output_path: str | os.PathLike[str],
    per_page: int = 2,
    progress_cb: ProgressCallback | None = None,
) -> ExportResult:
    """导出若干项为 A4 PDF。per_page=2 时默认每页 2 份；单项导出建议 per_page=1（居中）。"""
    items = list(items)
    if not items:
        raise ValueError("没有可导出的内容")
    if per_page not in (1, 2):
        raise ValueError("per_page 只支持 1 或 2")
    output_path = Path(output_path)

    total_pages = math.ceil(len(items) / per_page)
    doc = fitz.open()
    doc.set_metadata(
        {
            "title": f"{APP_NAME} - 210×120mm 报销单 A4 排版",
            "author": APP_NAME,
            "creator": f"{APP_NAME} {APP_VERSION}",
            "producer": "PyMuPDF",
        }
    )
    try:
        for page_idx in range(total_pages):
            page_items = items[page_idx * per_page : (page_idx + 1) * per_page]
            page = doc.new_page(width=A4_W_PT, height=A4_H_PT)
            _draw_page_header(page, page_idx + 1, total_pages, per_page)

            for slot_idx, item in enumerate(page_items):
                top = slot_top_mm(slot_idx, per_page)
                slot_rect = fitz.Rect(
                    0.0,
                    top * MM_TO_PT,
                    SLOT_W_PT,
                    (top + SLOT_H_MM) * MM_TO_PT,
                )
                _place_item_in_slot(page, item, slot_rect)
                _draw_crop_marks(page, slot_rect)

            if progress_cb is not None:
                progress_cb(page_idx + 1, total_pages, f"正在生成第 {page_idx + 1} / {total_pages} 页")
        _atomic_save(doc, output_path)
    except Exception:
        try:
            doc.close()
        except Exception:
            pass
        raise

    return ExportResult(output_path=output_path, page_count=total_pages, item_count=len(items), per_page=per_page)


def export_individual(
    items: Sequence[LayoutItem],
    output_dir: str | os.PathLike[str],
    progress_cb: ProgressCallback | None = None,
) -> list[ExportResult]:
    """把每一项分别导出为单独的 A4 PDF（单项居中、带裁剪线）。同名时自动追加 _2、_3。"""
    items = list(items)
    if not items:
        raise ValueError("没有可导出的内容")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    used_names: set[str] = set()
    results: list[ExportResult] = []
    total = len(items)
    for idx, item in enumerate(items):
        base = item.export_stem()
        candidate = f"{base}_A4.pdf"
        suffix = 2
        while candidate.lower() in used_names:
            candidate = f"{base}_A4_{suffix}.pdf"
            suffix += 1
        used_names.add(candidate.lower())
        path = out_dir / candidate
        if progress_cb is not None:
            progress_cb(idx, total, f"正在导出 {idx + 1} / {total}：{candidate}")
        res = export_items([item], path, per_page=1)
        results.append(res)
        if progress_cb is not None:
            progress_cb(idx + 1, total, f"正在导出 {idx + 1} / {total}：{candidate}")
    return results


def default_merged_filename() -> str:
    from datetime import datetime

    return f"报销单_A4排版_{datetime.now():%Y%m%d_%H%M%S}.pdf"


def default_single_filename(item: LayoutItem) -> str:
    return f"{item.export_stem()}_A4单个.pdf"