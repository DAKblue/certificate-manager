"""Interactive watermark & A4 copy composition dialog using pure Qt graphics."""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.runtime import get_runtime_paths
from app.services import attachment_service
from app.services.watermark_service import (
    COLORS,
    WATERMARK_PRESETS,
    WatermarkConfig,
    compose_watermarked_image,
    export_watermarked_pdf,
    export_watermarked_png,
)
from .theme import theme
from .widgets import (
    NativeDialog,
    SegmentChoice,
    ToggleSwitch,
    button,
    card,
    choose_save_file,
    label,
)


def decode_image(data: bytes, max_size: QSize | None = None) -> QImage:
    """Decode image bytes strictly in memory without writing plaintext temp files."""
    raw = QByteArray(data)
    buf = QBuffer(raw)
    if not buf.open(QIODevice.OpenModeFlag.ReadOnly):
        raise ValueError("无法读取图片内存缓冲区。")
    reader = QImageReader(buf)
    reader.setAllocationLimit(64)
    reader.setAutoTransform(True)
    if max_size is not None:
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(max_size, Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    buf.close()
    if image.isNull():
        raise ValueError("图片无法解码，可能已损坏或尺寸过大。")
    return image


class _PreviewCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._image = QImage()
        self.setMinimumSize(360, 460)

    def set_image(self, image: QImage):
        self._image = image
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        colors = theme().colors
        bg_rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setBrush(QColor(colors["well"]))
        painter.setPen(QPen(QColor(colors["border"]), 1))
        painter.drawRoundedRect(bg_rect, 12, 12)
        if self._image.isNull():
            painter.setPen(QColor(colors["muted"]))
            painter.drawText(bg_rect, Qt.AlignmentFlag.AlignCenter, "请选择图片附件以预览效果")
            painter.end()
            return
        inner = bg_rect.adjusted(16, 16, -16, -16)
        scaled = self._image.size().scaled(
            QSize(max(1, int(inner.width())), max(1, int(inner.height()))),
            Qt.AspectRatioMode.KeepAspectRatio,
        )
        target = QRectF(
            inner.x() + (inner.width() - scaled.width()) / 2,
            inner.y() + (inner.height() - scaled.height()) / 2,
            scaled.width(),
            scaled.height(),
        )
        painter.setPen(QPen(QColor(colors["border"]), 1))
        painter.drawRect(target.adjusted(-1, -1, 1, 1))
        painter.drawImage(target, self._image)
        painter.end()


class WatermarkExportDialog(NativeDialog):
    """Configure anti-misuse watermarks and A4 single/duplex layouts with live preview."""

    def __init__(self, images, parent=None):
        super().__init__(parent)
        self.images = list(images or [])
        self._loaded: dict[int, QImage] = {}
        self._composed = QImage()
        self._rotate_front = 0
        self._rotate_back = 0

        self.setWindowTitle("制作水印复印件 / A4 拼版")
        self.setMinimumSize(880, 620)
        self.resize(1020, 720)

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._render_preview)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(label("制作水印复印件 / A4 拼版", "heading"))
        root.addWidget(label("全本地图形合成，添加用途限定防盗水印，支持单图导出或正反面 A4 复印件拼版。", "muted"))

        body = QHBoxLayout()
        body.setSpacing(18)

        controls_scroll = QScrollArea()
        controls_scroll.setWidgetResizable(True)
        controls_scroll.setMinimumWidth(360)
        controls_scroll.setMaximumWidth(410)
        controls_host = QWidget()
        controls_host.setAutoFillBackground(False)
        controls_scroll.viewport().setAutoFillBackground(False)
        ctrl = QVBoxLayout(controls_host)
        ctrl.setContentsMargins(0, 0, 8, 0)
        ctrl.setSpacing(14)

        # Card 1: Image sources & layout
        src_card, src_layout = card()
        src_layout.addWidget(label("图像与版式", "section"))

        src_layout.addWidget(label("排布模式", "fieldLabel"))
        self.layout_choice = SegmentChoice()
        self.layout_choice.addItem("A4 双面", "a4_duplex")
        self.layout_choice.addItem("A4 单面", "a4_single")
        self.layout_choice.addItem("原图水印", "single")
        self.layout_choice.currentIndexChanged.connect(self._on_layout_changed)
        src_layout.addWidget(self.layout_choice)

        src_layout.addWidget(label("正面图片", "fieldLabel"))
        front_row = QHBoxLayout()
        self.front_combo = QComboBox()
        for item in self.images:
            self.front_combo.addItem(item["original_name"], item["id"])
        self.front_combo.currentIndexChanged.connect(self._schedule_preview)
        self.rotate_front_btn = button("旋转 90°", self._rot_front)
        front_row.addWidget(self.front_combo, 1)
        front_row.addWidget(self.rotate_front_btn)
        src_layout.addLayout(front_row)

        src_layout.addWidget(label("反面图片（双面拼版）", "fieldLabel"))
        back_row = QHBoxLayout()
        self.back_combo = QComboBox()
        self.back_combo.addItem("无 / 仅单面", None)
        for item in self.images:
            self.back_combo.addItem(item["original_name"], item["id"])
        if len(self.images) >= 2:
            self.back_combo.setCurrentIndex(2)
        self.back_combo.currentIndexChanged.connect(self._schedule_preview)
        self.rotate_back_btn = button("旋转 90°", self._rot_back)
        back_row.addWidget(self.back_combo, 1)
        back_row.addWidget(self.rotate_back_btn)
        src_layout.addLayout(back_row)

        gray_row = QHBoxLayout()
        gray_row.addWidget(label("黑白复印件效果"))
        gray_row.addStretch()
        self.grayscale_switch = ToggleSwitch("黑白复印件效果")
        self.grayscale_switch.toggled.connect(self._schedule_preview)
        gray_row.addWidget(self.grayscale_switch)
        src_layout.addLayout(gray_row)
        ctrl.addWidget(src_card)

        # Card 2: Watermark settings
        wm_card, wm_layout = card()
        wm_layout.addWidget(label("防盗水印参数", "section"))

        wm_layout.addWidget(label("常用用途预设", "fieldLabel"))
        self.preset_combo = QComboBox()
        for preset in WATERMARK_PRESETS:
            self.preset_combo.addItem(preset, preset)
        self.preset_combo.currentIndexChanged.connect(self._apply_preset)
        wm_layout.addWidget(self.preset_combo)

        wm_layout.addWidget(label("自定义水印文案", "fieldLabel"))
        self.text_edit = QLineEdit(WATERMARK_PRESETS[0])
        self.text_edit.setMaxLength(80)
        self.text_edit.setPlaceholderText("输入限定用途，如：仅限办理宽带入网使用")
        self.text_edit.textChanged.connect(self._schedule_preview)
        wm_layout.addWidget(self.text_edit)

        date_row = QHBoxLayout()
        date_row.addWidget(label("自动附加今天日期"))
        date_row.addStretch()
        self.date_switch = ToggleSwitch("自动附加今天日期")
        self.date_switch.setChecked(True)
        self.date_switch.toggled.connect(self._schedule_preview)
        date_row.addWidget(self.date_switch)
        wm_layout.addLayout(date_row)

        wm_layout.addWidget(label("水印颜色", "fieldLabel"))
        self.color_combo = QComboBox()
        for cname, hex_val in COLORS.items():
            self.color_combo.addItem(cname, hex_val)
        self.color_combo.currentIndexChanged.connect(self._schedule_preview)
        wm_layout.addWidget(self.color_combo)

        self.opacity_slider, self.opacity_val = self._add_slider(wm_layout, "不透明度", 8, 60, 24, "%")
        self.size_slider, self.size_val = self._add_slider(wm_layout, "文字字号", 12, 64, 24, "px")
        self.angle_slider, self.angle_val = self._add_slider(wm_layout, "倾斜角度", -60, 60, -30, "°")
        self.spacing_slider, self.spacing_val = self._add_slider(wm_layout, "平铺间距", 80, 360, 160, "px")

        ctrl.addWidget(wm_card)
        ctrl.addStretch()
        controls_scroll.setWidget(controls_host)
        body.addWidget(controls_scroll)

        # Right preview column
        preview_card, preview_layout = card()
        preview_head = QHBoxLayout()
        preview_head.addWidget(label("实时预览", "section"))
        preview_head.addStretch()
        self.meta_label = label("", "muted")
        preview_head.addWidget(self.meta_label)
        preview_layout.addLayout(preview_head)
        self.canvas = _PreviewCanvas()
        preview_layout.addWidget(self.canvas, 1)
        self.feedback = label("", "notice")
        self.feedback.hide()
        preview_layout.addWidget(self.feedback)
        body.addWidget(preview_card, 1)
        root.addLayout(body, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.quick_png_btn = button("导出 PNG 到 exports", lambda: self._export("png", False))
        self.quick_pdf_btn = button("导出 A4 PDF 到 exports", lambda: self._export("pdf", False), "primary")
        self.save_png_btn = button("另存为 PNG…", lambda: self._export("png", True), "quiet")
        self.save_pdf_btn = button("另存为 PDF…", lambda: self._export("pdf", True), "quiet")
        footer.addWidget(self.quick_png_btn)
        footer.addWidget(self.quick_pdf_btn)
        footer.addWidget(self.save_png_btn)
        footer.addWidget(self.save_pdf_btn)
        footer.addStretch()
        footer.addWidget(button("关闭", self.accept))
        root.addLayout(footer)

        if len(self.images) < 2:
            self.layout_choice.setCurrentIndex(1)  # a4_single by default if only 1 image
        self._on_layout_changed()
        self._render_preview()

    def _add_slider(self, layout, title, minimum, maximum, initial, unit):
        row = QHBoxLayout()
        row.addWidget(label(title, "fieldLabel"))
        row.addStretch()
        val_label = label(f"{initial}{unit}", "muted")
        row.addWidget(val_label)
        layout.addLayout(row)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(initial)
        slider.valueChanged.connect(lambda v, lbl=val_label, u=unit: (lbl.setText(f"{v}{u}"), self._schedule_preview()))
        layout.addWidget(slider)
        return slider, val_label

    def _apply_preset(self):
        preset = self.preset_combo.currentData()
        if preset:
            self.text_edit.setText(preset)

    def _rot_front(self):
        self._rotate_front = (self._rotate_front + 90) % 360
        self._schedule_preview()

    def _rot_back(self):
        self._rotate_back = (self._rotate_back + 90) % 360
        self._schedule_preview()

    def _on_layout_changed(self, *_):
        duplex = self.layout_choice.currentData() == "a4_duplex"
        self.back_combo.setEnabled(duplex)
        self.rotate_back_btn.setEnabled(duplex and self.back_combo.currentData() is not None)
        self._schedule_preview()

    def _schedule_preview(self, *_):
        duplex = self.layout_choice.currentData() == "a4_duplex"
        self.rotate_back_btn.setEnabled(duplex and self.back_combo.currentData() is not None)
        self._preview_timer.start(80)

    def _load_attachment_image(self, attachment_id) -> QImage | None:
        if attachment_id is None:
            return None
        if attachment_id not in self._loaded:
            _, raw = attachment_service.read_attachment_bytes(attachment_id)
            self._loaded[attachment_id] = decode_image(raw, QSize(2200, 2200))
        return self._loaded[attachment_id]

    def current_config(self) -> WatermarkConfig:
        return WatermarkConfig(
            text=self.text_edit.text(),
            opacity=self.opacity_slider.value() / 100.0,
            angle=self.angle_slider.value(),
            font_size=self.size_slider.value(),
            spacing=self.spacing_slider.value(),
            color=self.color_combo.currentData() or "#64748B",
            include_date=self.date_switch.isChecked(),
            grayscale=self.grayscale_switch.isChecked(),
            layout_mode=self.layout_choice.currentData(),
            rotate_front=self._rotate_front,
            rotate_back=self._rotate_back,
        )

    def _render_preview(self):
        has_images = bool(self.images)
        for btn in (self.quick_png_btn, self.quick_pdf_btn, self.save_png_btn, self.save_pdf_btn):
            btn.setEnabled(has_images)
        if not has_images:
            self._composed = QImage()
            self.canvas.set_image(self._composed)
            self.meta_label.setText("暂无图片附件")
            return
        try:
            front = self._load_attachment_image(self.front_combo.currentData())
            back_id = self.back_combo.currentData() if self.layout_choice.currentData() == "a4_duplex" else None
            back = self._load_attachment_image(back_id)
            cfg = self.current_config()
            self._composed = compose_watermarked_image(front, back, cfg)
            self.canvas.set_image(self._composed)
            self.meta_label.setText(f"{self._composed.width()} × {self._composed.height()} px")
        except (ValueError, OSError, RuntimeError) as exc:
            self._composed = QImage()
            self.canvas.set_image(self._composed)
            self.feedback.setText(f"预览失败：{exc}")
            self.feedback.show()

    def _export(self, fmt: str, ask_path: bool):
        self._render_preview()
        if self._composed.isNull():
            QMessageBox.warning(self, "无法导出", "当前没有可导出的合成图像。")
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        default_name = f"证件水印复印件-{stamp}.{fmt}"
        export_dir = get_runtime_paths().exports
        if ask_path:
            name_filter = "PNG 图片 (*.png)" if fmt == "png" else "PDF 文档 (*.pdf)"
            chosen = choose_save_file(self, f"保存 {fmt.upper()} 文件", str(export_dir), name_filter, default_name)
            if not chosen:
                return
            output = Path(chosen)
            if output.suffix.lower() != f".{fmt}":
                output = output.with_suffix(f".{fmt}")
        else:
            output = export_dir / default_name
        try:
            if fmt == "png":
                saved = export_watermarked_png(self._composed, output)
            else:
                saved = export_watermarked_pdf(self._composed, output, title="证件水印复印件")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        self.feedback.setText(f"已导出：{saved}")
        self.feedback.show()
