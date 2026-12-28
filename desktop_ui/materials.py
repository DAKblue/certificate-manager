"""Application-local frosted backgrounds. Only background pixels are blurred.

No desktop capture, persistent image cache or external rendering runtime is used.
The shell samples one cached background; popup snapshots stay in memory.
"""
from functools import lru_cache
from PySide6.QtCore import Qt, QRectF, QPoint
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap, QRadialGradient
from PySide6.QtWidgets import QFrame, QGraphicsBlurEffect, QGraphicsScene
from .theme import theme


def blur_background(source, radius=16):
    if source.isNull():
        return source
    source = source.copy()
    source.setDevicePixelRatio(1)
    scene = QGraphicsScene()
    item = scene.addPixmap(QPixmap.fromImage(source))
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(radius)
    effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(effect)
    result = QImage(source.size(), QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    bounds = QRectF(0, 0, source.width(), source.height())
    scene.render(painter, bounds, bounds)
    painter.end()
    return result


@lru_cache(maxsize=2)
def shell_background(mode):
    # Normalized background shared by all shell surfaces, not a separate
    # gradient on each panel. Fixed resolution avoids resize-time filtering.
    dark = mode == "dark"
    source = QImage(640, 480, QImage.Format.Format_ARGB32_Premultiplied)
    source.fill(QColor("#192331" if dark else "#EAF0F8"))
    painter = QPainter(source)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    colors = ("#335B8B", "#4D436E", "#276572") if dark else ("#A9CCF4", "#DDD0F2", "#B6DCE3")
    for (x, y, radius), color in zip(((35, 95, 250), (500, 25, 260), (40, 465, 200)), colors):
        gradient = QRadialGradient(x, y, radius)
        gradient.setColorAt(0, QColor(color))
        transparent = QColor(color); transparent.setAlpha(0)
        gradient.setColorAt(1, transparent)
        painter.fillRect(source.rect(), gradient)
    painter.end()
    return blur_background(source, 36)


def draw_shell_background(painter, widget):
    image = shell_background(theme().mode)
    window = widget.window()
    origin = widget.mapTo(window, QPoint(0, 0))
    sx = image.width() / max(1, window.width())
    sy = image.height() / max(1, window.height())
    sample = QRectF(origin.x()*sx, origin.y()*sy, widget.width()*sx, widget.height()*sy)
    painter.drawImage(QRectF(widget.rect()), image, sample)


def paint_glass(painter, widget, *, radius=0, inset=0, snapshot=None, opaque=False):
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    area = QRectF(widget.rect()).adjusted(inset, inset, -inset, -inset)
    path = QPainterPath(); path.addRoundedRect(area, radius, radius)
    painter.setClipPath(path)
    allowed = not opaque and widget.window().property("materialAllowed") is not False
    if allowed:
        if snapshot is not None and not snapshot.isNull():
            painter.drawImage(QRectF(widget.rect()), snapshot)
            tint = QColor(theme().colors["surface"]); tint.setAlpha(205)
        else:
            draw_shell_background(painter, widget)
            tint = QColor(theme().colors["surface"])
            tint.setAlpha(110 if theme().mode == "light" else 115)
        painter.fillRect(area, tint)
    else:
        painter.fillRect(area, QColor(theme().colors["surface"]))
    painter.setClipping(False)
    rim = QColor("#FFFFFF"); rim.setAlpha(175 if theme().mode == "light" else 36)
    painter.setPen(rim); painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(area.adjusted(.5,.5,-.5,-.5), radius, radius)
    painter.restore()


class AmbientCanvas(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        theme().changed.connect(self.update)

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.window().property("materialAllowed") is False:
            painter.fillRect(self.rect(), QColor(theme().colors["bg"]))
        else:
            draw_shell_background(painter, self)
        painter.end()


def popup_snapshot(menu):
    """Sample the owning app before showing a menu; never capture the desktop."""
    parent = menu.parentWidget()
    if parent is None:
        return QImage()
    owner = parent.window()
    if not owner.isVisible() or owner.property("materialAllowed") is False:
        return QImage()
    position = owner.mapFromGlobal(menu.pos())
    logical = menu.rect().translated(position)
    # An out-of-window popup uses the shell material, never grabs other apps.
    if not owner.rect().contains(logical):
        return QImage()
    pixmap = owner.grab(logical)
    source = pixmap.toImage()
    source = source.scaled(max(1, menu.width()//2), max(1, menu.height()//2),
                           Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    source.setDevicePixelRatio(1)
    return blur_background(source, 14)
