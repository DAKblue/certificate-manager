"""Small, code-drawn app icon; no external image assets are required."""

from PySide6.QtCore import QRectF, Qt, QPointF
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap, QPen, QPainterPath
from PySide6.QtWidgets import QApplication


def create_app_icon():
    pixmap = QPixmap(128, 128)
    pixmap.fill(QColor("transparent"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor("#0969E8"))
    painter.setBrush(QColor("#0969E8"))
    painter.drawRoundedRect(QRectF(4, 4, 120, 120), 30, 30)
    painter.setPen(QColor("#FFFFFF"))
    painter.setFont(QFont(QApplication.font().family(), 75, QFont.Weight.Bold))
    painter.drawText(QRectF(10, 5, 108, 112), 0x84, "证")
    painter.end()
    return QIcon(pixmap)


def category_icon_name(name: str) -> str:
    for icon, words in (
        ("certificates", ("身份", "出行", "护照")),
        ("education", ("学习", "学历", "毕业")),
        ("transport", ("驾驶", "交通", "车")),
        ("shield", ("社保", "医保", "金融", "保险")),
        ("award", ("资格", "技能", "职称", "证")),
    ):
        if any(word in name for word in words):
            return icon
    return "categories"


def line_icon(name, color="#637085"):
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2, 2)
    pen = QPen(QColor(color), 1.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if name == "sun":
        painter.drawEllipse(QRectF(8,8,8,8))
        for x1,y1,x2,y2 in ((12,2,12,5),(12,19,12,22),(2,12,5,12),(19,12,22,12),(5,5,7,7),(17,17,19,19),(5,19,7,17),(17,7,19,5)):
            painter.drawLine(x1,y1,x2,y2)
    elif name == "moon":
        path=QPainterPath(QPointF(17,3)); path.cubicTo(5,0,0,17,12,21)
        path.cubicTo(17,23,21,18,22,14); path.cubicTo(14,18,8,9,17,3)
        painter.drawPath(path)
    elif name == "user":
        painter.drawEllipse(QRectF(8,3,8,8)); painter.drawArc(QRectF(4,13,16,14),0,180*16)
    elif name == "down":
        painter.drawLine(6,9,12,15); painter.drawLine(12,15,18,9)
    elif name == "eye":
        path=QPainterPath(QPointF(2,12)); path.cubicTo(7,3,17,3,22,12)
        path.cubicTo(17,21,7,21,2,12); painter.drawPath(path); painter.drawEllipse(QRectF(9,9,6,6))
    elif name == "overview":
        for x, y in ((4,4), (14,4), (4,14), (14,14)):
            painter.drawRoundedRect(QRectF(x,y,6,6), 1.5,1.5)
    elif name == "certificates":
        painter.drawRoundedRect(QRectF(3,5,18,14), 2,2)
        painter.drawEllipse(QRectF(6,8,4,4))
        painter.drawLine(6,15,10,15)
        painter.drawLine(14,10,18,10)
        painter.drawLine(14,14,18,14)
    elif name == "reminders":
        path = QPainterPath(QPointF(5,17))
        path.lineTo(7,14); path.lineTo(7,9)
        path.cubicTo(7,2,17,2,17,9)
        path.lineTo(17,14); path.lineTo(19,17); path.closeSubpath()
        painter.drawPath(path)
        painter.drawArc(QRectF(10,17,4,4), 180*16,180*16)
    elif name == "categories":
        path = QPainterPath(QPointF(3,7)); path.lineTo(3,5); path.lineTo(10,5)
        path.lineTo(12,7); path.lineTo(21,7); path.lineTo(21,19); path.lineTo(3,19); path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(3,10,21,10)
    elif name == "more":
        painter.setBrush(QColor(color)); painter.setPen(Qt.PenStyle.NoPen)
        for x in (5, 12, 19):
            painter.drawEllipse(QPointF(x, 12), 1.5, 1.5)
    elif name == "shield":
        path = QPainterPath(QPointF(12, 2))
        path.lineTo(20, 5); path.cubicTo(20, 14, 19, 17, 12, 22)
        path.cubicTo(5, 17, 4, 14, 4, 5); path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(8, 11, 11, 14); painter.drawLine(11, 14, 16, 9)
    elif name == "copy":
        painter.drawRoundedRect(QRectF(8, 8, 13, 13), 2, 2)
        painter.drawLine(4, 15, 3, 15); painter.drawLine(3, 15, 3, 3)
        painter.drawLine(3, 3, 15, 3); painter.drawLine(15, 3, 15, 4)
    elif name == "trash":
        painter.drawLine(3, 6, 21, 6); painter.drawLine(9, 3, 15, 3)
        painter.drawRoundedRect(QRectF(6, 6, 12, 15), 2, 2)
        for x in (10, 14):
            painter.drawLine(x, 10, x, 17)
    elif name == "watermark":
        path = QPainterPath(QPointF(12, 2))
        path.cubicTo(10, 6, 5, 10, 5, 14)
        path.cubicTo(5, 24, 19, 24, 19, 14)
        path.cubicTo(19, 10, 14, 6, 12, 2)
        painter.drawPath(path)
        painter.drawArc(QRectF(8, 10, 8, 8), 180*16, 80*16)
    elif name == "lock":
        painter.drawRoundedRect(QRectF(5, 10, 14, 11), 2, 2)
        painter.drawArc(QRectF(8, 3, 8, 14), 0, 180*16)
        painter.drawLine(12, 14, 12, 17)
    elif name == "info":
        painter.drawEllipse(QRectF(3, 3, 18, 18))
        painter.drawPoint(12, 8); painter.drawLine(12, 11, 12, 16)
    elif name == "rotate":
        painter.drawArc(QRectF(4, 4, 16, 16), 45*16, 290*16)
        painter.drawLine(18, 2, 18, 7); painter.drawLine(18, 7, 13, 7)
    elif name == "document":
        painter.drawRoundedRect(QRectF(5, 2, 14, 20), 2, 2)
        for y in (8, 12, 16):
            painter.drawLine(9, y, 15, y)
    elif name in ("zoom_in", "zoom_out"):
        painter.drawEllipse(QRectF(3, 3, 14, 14))
        painter.drawLine(15, 15, 21, 21); painter.drawLine(7, 10, 13, 10)
        if name == "zoom_in":
            painter.drawLine(10, 7, 10, 13)
    elif name == "search":
        painter.drawEllipse(QRectF(4, 3, 12, 12))
        painter.drawLine(14, 14, 21, 21)
    elif name == "calendar":
        painter.drawRoundedRect(QRectF(4, 5, 16, 16), 2, 2)
        painter.drawLine(4, 10, 20, 10)
        painter.drawLine(8, 3, 8, 7); painter.drawLine(16, 3, 16, 7)
        painter.drawLine(8, 15, 11, 18); painter.drawLine(11, 18, 17, 13)
    elif name == "chevron":
        painter.drawLine(9, 6, 15, 12); painter.drawLine(15, 12, 9, 18)
    elif name == "education":
        path = QPainterPath(QPointF(2, 9)); path.lineTo(12, 4)
        path.lineTo(22, 9); path.lineTo(12, 14); path.closeSubpath()
        painter.drawPath(path); painter.drawLine(6, 12, 6, 17)
        painter.drawLine(6, 17, 12, 20); painter.drawLine(12, 20, 18, 17)
        painter.drawLine(18, 17, 18, 12)
    elif name == "transport":
        painter.drawRoundedRect(QRectF(3, 9, 18, 9), 2, 2)
        painter.drawLine(5, 9, 8, 4); painter.drawLine(8, 4, 16, 4); painter.drawLine(16, 4, 19, 9)
        painter.drawLine(5, 18, 5, 20); painter.drawLine(19, 18, 19, 20)
        painter.drawLine(6, 13, 8, 13); painter.drawLine(16, 13, 18, 13)
    elif name == "award":
        painter.drawEllipse(QRectF(6, 3, 12, 12))
        painter.drawLine(7, 14, 5, 22); painter.drawLine(5, 22, 11, 18)
        painter.drawLine(17, 14, 19, 22); painter.drawLine(19, 22, 13, 18)
    else:
        painter.drawRoundedRect(QRectF(4,4,16,6),2,2)
        painter.drawRoundedRect(QRectF(4,14,16,6),2,2)
        painter.drawPoint(17,7); painter.drawPoint(17,17)
    painter.end()
    return QIcon(pixmap)
