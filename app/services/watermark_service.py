"""Qt-only raster composition and single-page A4 output."""
from dataclasses import dataclass
from datetime import date
from math import ceil
from pathlib import Path

from PySide6.QtCore import QIODevice, QMarginsF, QPointF, QRectF, QSaveFile, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QImage,
                           QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QTransform)

WATERMARK_PRESETS = (
    "仅供本次业务核验，他用无效", "仅限办理租房签约使用",
    "仅限银行开户实名核验", "仅限入职备案归档使用",
)
COLORS = {"水印灰": "#64748B", "防伪蓝": "#1D4ED8", "警示红": "#B91C1C"}


@dataclass
class WatermarkConfig:
    text: str = WATERMARK_PRESETS[0]
    opacity: float = 0.24
    angle: int = -30
    font_size: int = 24
    spacing: int = 160
    color: str = "#64748B"
    include_date: bool = True
    grayscale: bool = False
    layout_mode: str = "a4_duplex"
    rotate_front: int = 0
    rotate_back: int = 0

    def __post_init__(self):
        for key, low, high in (("opacity", .08, .60), ("angle", -60, 60),
                               ("font_size", 12, 64), ("spacing", 80, 360)):
            setattr(self, key, max(low, min(high, getattr(self, key))))
        if self.layout_mode not in ("single", "a4_single", "a4_duplex"):
            raise ValueError("不支持的排布模式。")
        if not QColor(self.color).isValid():
            raise ValueError("水印颜色无效。")


def apply_grayscale(image: QImage) -> QImage:
    return image.convertToFormat(QImage.Format.Format_Grayscale8)


def rotate_image(image: QImage, degrees: int) -> QImage:
    if degrees % 90:
        raise ValueError("旋转角度须为 90° 的整数倍。")
    return image.transformed(QTransform().rotate(degrees % 360))


def draw_tiled_watermark(painter: QPainter, width: int, height: int, config: WatermarkConfig):
    text = config.text.strip()
    if config.include_date:
        text = f"{text}  {date.today().isoformat()}".strip()
    if not text:
        return
    painter.save()
    try:
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = QFont(QGuiApplication.instance().property("bundledFontFamily") or "HarmonyOS Sans SC")
        font.setPixelSize(config.font_size)
        painter.setFont(font)
        painter.setOpacity(config.opacity)
        painter.setPen(QColor(config.color))
        metrics = QFontMetricsF(font, painter.device())
        length = metrics.horizontalAdvance(text)
        dx = length + config.spacing
        dy = max(config.spacing, ceil(metrics.height() * 1.2))
        painter.translate(width / 2, height / 2)
        painter.rotate(config.angle)
        # Bound the traversal in rotated coordinates, including staggered edge tiles.
        bounds = QTransform().rotate(-config.angle).mapRect(
            QRectF(-width / 2, -height / 2, width, height))
        rows = ceil(bounds.height() / (2 * dy)) + 1
        cols = ceil(bounds.width() / (2 * dx)) + 1
        baseline = (metrics.ascent() - metrics.descent()) / 2
        for row in range(-rows, rows + 1):
            start = (row % 2) * dx / 2 - length / 2
            for col in range(-cols, cols + 1):
                painter.drawText(QPointF(start + col * dx, row * dy + baseline), text)
    finally:
        painter.restore()


def _fit(image, box):
    scale = min(box.width() / image.width(), box.height() / image.height())
    target = QRectF(0, 0, image.width() * scale, image.height() * scale)
    target.moveCenter(box.center())
    return target


def compose_watermarked_image(front_image: QImage, back_image: QImage | None,
                              config: WatermarkConfig) -> QImage:
    if not QGuiApplication.instance():
        raise RuntimeError("请先初始化 Qt 图形应用。")

    def prepare(source, rotation):
        if source.isNull():
            raise ValueError("图片无法解码。")
        image = rotate_image(source, rotation)
        return apply_grayscale(image) if config.grayscale else image

    front = prepare(front_image, config.rotate_front)
    if config.layout_mode == "single":
        result = front.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        result.setDevicePixelRatio(1)
    else:
        images = [front]
        if config.layout_mode == "a4_duplex" and back_image is not None:
            images.append(prepare(back_image, config.rotate_back))
        result = QImage(1240, 1754, QImage.Format.Format_RGB32)
        result.setDotsPerMeterX(5906)
        result.setDotsPerMeterY(5906)
        result.fill(Qt.GlobalColor.white)
        with QPainter(result) as painter:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.setPen(QPen(QColor("#DDE2E8"), 1, Qt.PenStyle.DashLine))
            zone = result.height() / len(images)
            for index, source in enumerate(images):
                box = QRectF(100, index * zone + 90, 1040, zone - 180)
                target = _fit(source, box)
                painter.drawImage(target, source)
                painter.drawRect(target.adjusted(-8, -8, 8, 8))
    with QPainter(result) as painter:
        draw_tiled_watermark(painter, result.width(), result.height(), config)
    return result


def _output(image, path):
    if image.isNull():
        raise ValueError("没有可导出的图像。")
    path.parent.mkdir(parents=True, exist_ok=True)
    device = QSaveFile(str(path))
    if not device.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(device.errorString())
    return device


def export_watermarked_png(image: QImage, output_path: Path) -> Path:
    path = Path(output_path)
    device = _output(image, path)
    if not image.save(device, "PNG") or not device.commit():
        raise OSError("PNG 写入失败：" + device.errorString())
    return path


def export_watermarked_pdf(image: QImage, output_path: Path, title: str = "") -> Path:
    path = Path(output_path)
    device = _output(image, path)
    writer = QPdfWriter(device)
    writer.setTitle(title)
    writer.setResolution(150)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                                     QPageLayout.Orientation.Portrait, QMarginsF()))
    painter = QPainter()
    if not painter.begin(writer):
        raise OSError("无法创建 PDF。")
    try:
        painter.drawImage(_fit(image, QRectF(0, 0, writer.width(), writer.height())), image)
    finally:
        painter.end()
    del writer
    if not device.commit():
        raise OSError("PDF 写入失败：" + device.errorString())
    return path
