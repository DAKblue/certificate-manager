"""Small, code-drawn app icon; no external image assets are required."""

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap


def create_app_icon():
    pixmap = QPixmap(128, 128)
    pixmap.fill(QColor("transparent"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor("#25877C"))
    painter.setBrush(QColor("#25877C"))
    painter.drawRoundedRect(QRectF(4, 4, 120, 120), 30, 30)
    painter.setPen(QColor("#FFFFFF"))
    painter.setFont(QFont("Microsoft YaHei UI", 75, QFont.Weight.Bold))
    painter.drawText(QRectF(10, 5, 108, 112), 0x84, "证")
    painter.end()
    return QIcon(pixmap)
