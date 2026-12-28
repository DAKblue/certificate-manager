"""Shared Qt widgets, native material adaptation and guarded background jobs."""
import ctypes
import logging
import sys
from PySide6.QtCore import QObject, QRunnable, Signal, Slot, Qt, QThreadPool, QSize, QTimer, QRectF
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QProgressBar, QMessageBox, QButtonGroup,
                             QSizePolicy, QWidget, QGridLayout, QToolButton, QCheckBox, QSpinBox, QAbstractSpinBox, QMenu, QApplication)
from .theme import theme
from .icons import line_icon
from .materials import paint_glass, popup_snapshot


def label(text="", kind=None):
    result = QLabel(text)
    result.setTextFormat(Qt.TextFormat.PlainText)
    if kind:
        result.setProperty(kind, True)
    result.setWordWrap(True)
    result.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
    return result


def button(text, callback=None, role=None):
    result = QPushButton(text)
    result.setCursor(Qt.CursorShape.PointingHandCursor)
    if role:
        result.setProperty("role", role)
    if callback:
        result.clicked.connect(callback)
    return result


def card():
    widget = QFrame()
    widget.setProperty("card", True)
    widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(14)
    return widget, layout


class ClipboardGuard(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._text = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.clear_now)

    def copy_sensitive(self, text: str, ttl_seconds: int = 30):
        QApplication.clipboard().setText(text)
        self._text = text
        self._timer.start(max(0, int(ttl_seconds * 1000)))

    def clear_now(self):
        self._timer.stop()
        text, self._text = self._text, None
        if text is not None and QApplication.clipboard().text() == text:
            QApplication.clipboard().clear()


def clipboard_guard():
    # Keep protection alive when the details dialog closes before the timeout.
    app = QApplication.instance()
    if not hasattr(app, "_certificate_guard"):
        app._certificate_guard = ClipboardGuard(app)
        app.aboutToQuit.connect(app._certificate_guard.clear_now)
    return app._certificate_guard


def show_toast(parent, message, duration_ms=2600):
    window = parent.window()
    banner = window.findChild(QLabel, "certificateToast", Qt.FindChildOption.FindDirectChildrenOnly)
    if banner is None:
        banner = QLabel(window)
        banner.setObjectName("certificateToast")
        banner.setTextFormat(Qt.TextFormat.PlainText)
        banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        banner.setStyleSheet("background:#243447;color:white;padding:10px 18px;border-radius:8px")
        banner.timer = QTimer(banner)
        banner.timer.setSingleShot(True)
        banner.timer.timeout.connect(banner.hide)
    banner.setText(message)
    banner.adjustSize()
    banner.move((window.width() - banner.width()) // 2, window.height() - banner.height() - 24)
    banner.show()
    banner.raise_()
    banner.timer.start(duration_ms)


def copy_number(parent, number):
    if number:
        clipboard_guard().copy_sensitive(number)
        show_toast(parent, "已复制完整编号，30 秒后自动清空剪贴板")
    else:
        show_toast(parent, "该证件未填写编号")


class EmptyState(QWidget):
    """Content-sized empty state. Surplus window height belongs outside this widget."""
    def __init__(self, icon="certificates", compact=False, parent=None):
        super().__init__(parent)
        self.icon_name = icon
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 24 if compact else 36, 20, 24 if compact else 36)
        layout.setSpacing(12)
        self.emblem = label(kind="emblem")
        self.emblem.setFixedSize(58, 58)
        self.emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.emblem, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = label(kind="emptyHeading")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title)
        self.description = label(kind="muted")
        self.description.setMaximumWidth(420)
        self.description.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        description_row = QHBoxLayout()
        description_row.addStretch()
        description_row.addWidget(self.description, 1)
        description_row.addStretch()
        layout.addLayout(description_row)
        self.primary = button("", role="primary")
        self.secondary = button("", role="quiet")
        actions = QHBoxLayout()
        actions.addStretch(); actions.addWidget(self.primary); actions.addWidget(self.secondary); actions.addStretch()
        layout.addSpacing(6); layout.addLayout(actions)
        theme().changed.connect(self._theme_changed)
        self._theme_changed()

    def _theme_changed(self):
        self.emblem.setPixmap(line_icon(self.icon_name, theme().colors["accent"]).pixmap(30, 30))

    def configure(self, title, description, primary="", secondary=""):
        self.title.setText(title); self.description.setText(description)
        self.primary.setText(primary); self.primary.setVisible(bool(primary))
        self.secondary.setText(secondary); self.secondary.setVisible(bool(secondary))
        # QLabel/QBoxLayout negotiate height-for-width. Setting fixed dimensions
        # from resizeEvent re-enters Qt's layout engine and can overflow its stack.


class ElidedLabel(QLabel):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.full_text = text
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setToolTip(text)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(self.contentsRect(), self.alignment(),
                         self.fontMetrics().elidedText(self.full_text, Qt.TextElideMode.ElideRight, self.contentsRect().width()))
        painter.end()


class CategoryEntry(QPushButton):
    def __init__(self, name, count, callback, icon="categories", parent=None):
        super().__init__(parent)
        self.icon_name = icon
        self.setProperty("role", "category")
        self.setMinimumHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"浏览{name}，{count}份证件")
        self.setToolTip(name)
        self.clicked.connect(callback)
        row = QHBoxLayout(self); row.setContentsMargins(12, 9, 12, 9); row.setSpacing(10)
        self.symbol = label(); self.symbol.setFixedSize(30, 30)
        self.name_label = ElidedLabel(name)
        self.count_label = label(str(count), "badge"); self.count_label.setWordWrap(False)
        self.arrow = label(); self.arrow.setFixedSize(16, 16)
        for child in (self.symbol, self.name_label, self.count_label, self.arrow):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(self.symbol); row.addWidget(self.name_label, 1)
        row.addWidget(self.count_label); row.addWidget(self.arrow)
        theme().changed.connect(self._theme_changed)
        self._theme_changed()

    def _theme_changed(self):
        self.symbol.setPixmap(line_icon(self.icon_name, theme().colors["accent"]).pixmap(26, 26))
        self.arrow.setPixmap(line_icon("chevron", theme().colors["muted"]).pixmap(16, 16))


class FilterBar(QWidget):
    """Persistent field labels and a second row when the content area narrows."""
    def __init__(self, fields, parent=None):
        super().__init__(parent)
        self.grid = QGridLayout(self); self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14); self.grid.setVerticalSpacing(12)
        self.fields = []
        self.narrow = None
        self._reflow_timer = QTimer(self)
        self._reflow_timer.setSingleShot(True)
        self._reflow_timer.timeout.connect(self._reflow)
        for title, control in fields:
            field = QWidget(); column = QVBoxLayout(field)
            column.setContentsMargins(0, 0, 0, 0); column.setSpacing(7)
            caption = label(title, "fieldLabel"); caption.setBuddy(control)
            control.setAccessibleName(title)
            column.addWidget(caption); column.addWidget(control)
            self.fields.append(field)
        self._arrange(False)

    def _arrange(self, narrow):
        if self.narrow == narrow:
            return
        self.narrow = narrow
        for field in self.fields:
            self.grid.removeWidget(field)
        for column in range(len(self.fields)):
            self.grid.setColumnStretch(column, 0)
        if narrow:
            columns = len(self.fields) - 1
            self.grid.addWidget(self.fields[0], 0, 0, 1, columns)
            for column, field in enumerate(self.fields[1:]):
                self.grid.addWidget(field, 1, column)
                self.grid.setColumnStretch(column, 1)
        else:
            for column, field in enumerate(self.fields):
                self.grid.addWidget(field, 0, column)
                self.grid.setColumnStretch(column, 1 if column else 3)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow_timer.start(0)

    def _reflow(self):
        # Reconfigure only after the current layout pass, with a small dead band
        # so a scrollbar appearing at the breakpoint does not toggle the layout.
        self._arrange(self.width() < (740 if self.narrow else 700) + 140 * (len(self.fields) - 3))


class FieldGrid(QWidget):
    def __init__(self, fields, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(8)
        self.values = {}
        for index, (key, title) in enumerate(fields):
            box = QFrame(); box.setProperty("fieldCell", True)
            group = QVBoxLayout(box); group.setContentsMargins(14, 11, 14, 12); group.setSpacing(5)
            group.addWidget(label(title, "fieldLabel"))
            value = label("—", "fieldValue")
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setMinimumWidth(0)
            group.addWidget(value); self.values[key] = value
            layout.addWidget(box, index // 2, index % 2, 1, 2 if index == len(fields) - 1 and index % 2 == 0 else 1)
        layout.setColumnStretch(0, 1); layout.setColumnStretch(1, 1)

    def set_values(self, values):
        for key, widget in self.values.items():
            widget.setText(str(values.get(key) or "未填写"))

    def clear(self):
        self.set_values({})


class ThemeSwitch(QFrame):
    """Two accessible icon controls; theme changes never rebuild the page."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("themeSwitch")
        self.setFixedHeight(46)
        row = QHBoxLayout(self); row.setContentsMargins(3,3,3,3); row.setSpacing(2)
        self.group = QButtonGroup(self); self.buttons = {}; self.previous_focus = None
        for mode, text in (("light", "浅色"), ("dark", "深色")):
            item = QToolButton(); item.setProperty("role", "theme")
            item.setCheckable(True); item.setFixedSize(40,40); item.setIconSize(QSize(20,20))
            item.setCursor(Qt.CursorShape.PointingHandCursor)
            item.setToolTip(f"切换至{text}主题"); item.setAccessibleName(f"切换至{text}主题")
            item.pressed.connect(self._remember_focus)
            item.clicked.connect(lambda checked=False, m=mode: self.switch(m))
            self.group.addButton(item); self.buttons[mode] = item; row.addWidget(item)
        theme().changed.connect(self.sync); self.sync()

    def _remember_focus(self):
        from PySide6.QtWidgets import QApplication
        current = QApplication.focusWidget()
        self.previous_focus = current if current and not self.isAncestorOf(current) else None

    def sync(self):
        for mode, item in self.buttons.items():
            item.setChecked(mode == theme().mode)
            item.setIcon(line_icon("sun" if mode == "light" else "moon",
                          theme().colors["accent"] if item.isChecked() else theme().colors["muted"]))

    def switch(self, mode):
        try:
            theme().set_mode(mode)
            if self.previous_focus and self.previous_focus.isVisible():
                self.previous_focus.setFocus(Qt.FocusReason.OtherFocusReason)
        except OSError as error:
            self.sync(); QMessageBox.warning(self, "主题未保存", f"无法写入程序目录的主题设置：\n{error}")
        finally:
            self.previous_focus = None


class ToggleSwitch(QCheckBox):
    """Native keyboard/accessibility semantics with the shared switch visual."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName(text); self.setFixedSize(48,44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        theme().changed.connect(self.update)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        from PySide6.QtCore import QRectF
        painter = QPainter(self); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = theme().colors
        active = self.isChecked() and self.isEnabled()
        painter.setPen(QPen(QColor(t["accent"] if active else t["control"]),1))
        painter.setBrush(QColor(t["accent"] if active else t["well"]))
        painter.drawRoundedRect(QRectF(5,10,38,24),12,12)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(t["ink"] if active else t["muted"]))
        painter.drawEllipse(QRectF(23 if active else 9,14,16,16))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush); painter.setPen(QPen(QColor(t["accent"]),2))
            painter.drawRoundedRect(QRectF(1,5,46,34),16,16)
        painter.end()


class DaysStepper(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent); self.setObjectName("daysStepper")
        row = QHBoxLayout(self); row.setContentsMargins(0,0,0,0); row.setSpacing(0)
        self.spin = QSpinBox(); self.spin.setRange(1,365); self.spin.setValue(30)
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter); self.spin.setFixedWidth(66)
        self.spin.setAccessibleName("提前提醒天数，1至365天")
        self.minus = button("−", self.spin.stepDown, "stepper")
        self.plus = button("＋", self.spin.stepUp, "stepper")
        self.minus.setAccessibleName("减少一天"); self.plus.setAccessibleName("增加一天")
        for item in (self.minus,self.plus): item.setFixedSize(42,44)
        row.addWidget(self.minus); row.addWidget(self.spin); row.addWidget(self.plus)
        self.spin.valueChanged.connect(self._sync); self._sync()

    def _sync(self, *_):
        self.minus.setEnabled(self.spin.value()>self.spin.minimum())
        self.plus.setEnabled(self.spin.value()<self.spin.maximum())


class SegmentChoice(QFrame):
    currentIndexChanged = Signal(int)
    def __init__(self, parent=None):
        super().__init__(parent); self.setObjectName("segmentChoice")
        self.row = QHBoxLayout(self); self.row.setContentsMargins(3,3,3,3); self.row.setSpacing(2)
        self.group = QButtonGroup(self); self.items=[]; self.index=-1
        self.group.idClicked.connect(self.setCurrentIndex)

    def addItem(self, text, data):
        item=button(text, role="segment"); item.setCheckable(True)
        i=len(self.items); self.items.append((item,data)); self.group.addButton(item,i); self.row.addWidget(item,1)
        if self.index<0: self.setCurrentIndex(0)

    @property
    def currentChanged(self):
        return self.currentIndexChanged

    def addTab(self, text):
        index = self.count()
        self.addItem(text, index)
        return index

    def count(self):
        return len(self.items)

    def setTabText(self, index, text):
        if 0 <= index < self.count():
            self.items[index][0].setText(text)

    def tabText(self, index):
        return self.items[index][0].text() if 0 <= index < self.count() else ""

    def currentData(self): return self.items[self.index][1]
    def currentIndex(self): return self.index
    def findData(self, data): return next((i for i,(_,d) in enumerate(self.items) if d==data),-1)
    def setCurrentIndex(self, index):
        if 0<=index<len(self.items):
            changed=self.index!=index; self.index=index; self.items[index][0].setChecked(True)
            if changed: self.currentIndexChanged.emit(index)


class RoundedMenu(QMenu):
    """Real translucent corners, with QMenu keyboard and dismissal behavior."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("roundedMenu")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumWidth(200)
        self._snapshot = None

    def showEvent(self, event):
        self._snapshot = popup_snapshot(self)
        super().showEvent(event)

    def hideEvent(self, event):
        self._snapshot = None
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        painter.setPen(Qt.PenStyle.NoPen)
        for spread in (3, 2, 1):
            painter.setBrush(QColor(0, 0, 0, 9))
            painter.drawRoundedRect(area.adjusted(-spread, -spread, spread, spread), 12+spread, 12+spread)
        paint_glass(painter, self, radius=14, inset=4, snapshot=self._snapshot)
        painter.end()
        super().paintEvent(event)


def native_material(window):
    if sys.platform != "win32" or QApplication.platformName() != "windows":
        return
    _apply_native_material(window)


def prepare_window(window):
    window.ensurePolished()
    window.setPalette(QApplication.palette())
    if window.layout():
        window.layout().activate()
    if sys.platform == "win32" and QApplication.platformName() == "windows":
        # Create only the actual top-level window, after its form is complete.
        # Unlike winId(), create() does not set WA_NativeWindow on the widget.
        # Never create handles from a WinIdChange or destruction callback.
        if not window.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
            window.create()
    native_material(window)


def _choose_files(parent, title, directory, name_filter, mode, default_name=""):
    dialog = QFileDialog(parent)
    # Set this before configuring the dialog: never invoke the Windows shell picker.
    dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
    dialog.setOption(QFileDialog.Option.DontUseCustomDirectoryIcons, True)
    try:
        dialog.setWindowTitle(title)
        if mode == QFileDialog.FileMode.AnyFile:
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setFileMode(mode)
        dialog.setDirectory(str(directory))
        dialog.setNameFilter(name_filter)
        if default_name:
            dialog.selectFile(default_name)
        dialog.setFont(QApplication.font())
        prepare_window(dialog)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return dialog.selectedFiles()
        return []
    finally:
        dialog.deleteLater()


def choose_open_files(parent, title, directory, name_filter):
    return _choose_files(parent, title, directory, name_filter, QFileDialog.FileMode.ExistingFiles)


def choose_open_file(parent, title, directory, name_filter):
    paths = _choose_files(parent, title, directory, name_filter, QFileDialog.FileMode.ExistingFile)
    return paths[0] if paths else ""


def choose_save_file(parent, title, directory, name_filter, default_name=""):
    paths = _choose_files(parent, title, directory, name_filter, QFileDialog.FileMode.AnyFile, default_name)
    return paths[0] if paths else ""


def _existing_window_handle(window):
    """Read an existing top-level HWND without creating or resurrecting it."""
    if (not window.isWindow()
            or not window.testAttribute(Qt.WidgetAttribute.WA_WState_Created)):
        return None
    handle = int(window.effectiveWinId() or 0)
    if not handle:
        return None
    valid = ctypes.windll.user32.IsWindow
    valid.argtypes = [ctypes.c_void_p]
    valid.restype = ctypes.c_int
    return handle if valid(ctypes.c_void_p(handle)) else None


def _apply_native_material(window):
    """Keep the system title bar. Unsupported versions use a painted fallback."""
    if sys.platform != "win32" or QApplication.platformName() != "windows":
        return
    try:
        handle = _existing_window_handle(window)
        if handle is None:
            return
        import winreg
        class HighContrast(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint), ("flags", ctypes.c_uint), ("scheme", ctypes.c_void_p)]
        hc = HighContrast()
        hc.size = ctypes.sizeof(hc)
        ctypes.windll.user32.SystemParametersInfoW(0x0042, hc.size, ctypes.byref(hc), 0)
        transparent = True
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                transparent = bool(winreg.QueryValueEx(key, "EnableTransparency")[0])
        except OSError:
            pass
        window.setProperty("materialAllowed", transparent and not bool(hc.flags & 1))
        hwnd = ctypes.c_void_p(handle)
        dark = ctypes.c_int(theme().mode == "dark")
        setter = ctypes.windll.dwmapi.DwmSetWindowAttribute
        setter.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        setter.restype = ctypes.c_long
        result = setter(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        if result != 0:
            logging.warning("DWM dark title bar request failed: %s", result)
        if sys.getwindowsversion().build >= 22000:
            for attribute, key in ((35, "glass_start"), (36, "fg"), (34, "border")):
                color = QColor(theme().colors[key])
                value = ctypes.c_uint(color.red() | color.green() << 8 | color.blue() << 16)
                result = setter(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
                if result != 0:
                    logging.warning("DWM color attribute %s failed: %s", attribute, result)
        if sys.getwindowsversion().build >= 22621:
            # Dialog glass is already painted in Qt. A second system backdrop
            # creates another first-show surface/transition beneath that content.
            material = ctypes.c_int(2 if transparent and not (hc.flags & 1)
                                    and not isinstance(window, QDialog) else 1)
            status = setter(hwnd, 38, ctypes.byref(material), ctypes.sizeof(material))
            state = (handle, theme().mode, material.value, status)
            if getattr(window, "_last_material_state", None) != state:
                logging.info("Window material hwnd=%s theme=%s backdrop=%s result=%s", *state)
                window._last_material_state = state
        if isinstance(window, QDialog):
            no_transition = ctypes.c_int(1)
            result = setter(hwnd, 3, ctypes.byref(no_transition), ctypes.sizeof(no_transition))
            if result:
                logging.warning("Dialog transition attribute failed: %s", result)
    except (OSError, AttributeError):
        logging.debug("Native material unavailable", exc_info=True)


class NativeDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPalette(QApplication.palette())
        self.setAutoFillBackground(True)
        self._awaiting_first_paint = False
        self._reveal_timer = QTimer(self)
        self._reveal_timer.setSingleShot(True)
        self._reveal_timer.timeout.connect(self._reveal_painted_window)
        theme().changed.connect(self._material)

    def _material(self):
        self.setPalette(QApplication.palette())
        if self.isVisible():
            native_material(self)
            self.update()

    def setVisible(self, visible):
        if visible and not self.isVisible():
            self.ensurePolished()
            screen = self.screen()
            if screen:
                available = screen.availableGeometry()
                self.resize(min(self.width(), available.width()-48), min(self.height(), available.height()-72))
            if sys.platform == "win32" and QApplication.platformName() == "windows":
                self._saved_opacity = self.windowOpacity()
                self._awaiting_first_paint = True
                self.setWindowOpacity(0)
            prepare_window(self)
            logging.info("Dialog prepared: class=%s theme=%s platform-scheme=%s",
                         type(self).__name__, theme().mode,
                         QApplication.styleHints().colorScheme().name)
        super().setVisible(visible)
        if not visible and self._awaiting_first_paint:
            self._reveal_timer.stop()
            self._awaiting_first_paint = False
            self.setWindowOpacity(self._saved_opacity)

    def _reveal_painted_window(self):
        if not self._awaiting_first_paint or not self.isVisible():
            return
        # This callback is queued by paintEvent, after Qt has painted the widget
        # tree and flushed its backing store. A timer queued by show() can run
        # before the first native expose/paint and reveal a blank white surface.
        self._awaiting_first_paint = False
        self.setWindowOpacity(self._saved_opacity)
        logging.info("Dialog first paint presented: class=%s theme=%s",
                     type(self).__name__, theme().mode)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(theme().colors["bg"]))
        paint_glass(painter, self)
        painter.end()
        if self._awaiting_first_paint and not self._reveal_timer.isActive():
            self._reveal_timer.start(0)


class GlassFrame(QFrame):
    """Frosted application backdrop with a separately painted clear foreground."""
    def __init__(self, parent=None):
        super().__init__(parent)
        theme().changed.connect(self.update)

    def paintEvent(self, event):
        painter = QPainter(self)
        paint_glass(painter, self)
        painter.end()


class _Signals(QObject):
    done = Signal(object, str)


class _Work(QRunnable):
    def __init__(self, function):
        super().__init__()
        self.function = function
        self.signals = _Signals()

    @Slot()
    def run(self):
        try:
            value = self.function()
        except Exception as error:
            logging.exception("Background operation failed")
            self.signals.done.emit(None, str(error) or type(error).__name__)
        else:
            self.signals.done.emit(value, "")


class BusyDialog(NativeDialog):
    """Protect atomic file jobs against window close; never offer fake cancellation."""
    def __init__(self, parent, title, function):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedWidth(400)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.value = None
        self.error = ""
        self.running = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)
        layout.addWidget(label(title, "section"))
        layout.addWidget(label("正在处理，请稍候…", "muted"))
        bar = QProgressBar()
        bar.setRange(0, 0)
        layout.addWidget(bar)
        self.work = _Work(function)
        self.work.signals.done.connect(self._done)

    def execute(self):
        QThreadPool.globalInstance().start(self.work)
        self.exec()
        return self.value, self.error

    @Slot(object, str)
    def _done(self, value, error):
        self.value, self.error, self.running = value, error, False
        self.accept()

    def reject(self):
        if not self.running:
            super().reject()

    def closeEvent(self, event):
        if self.running:
            event.ignore()
        else:
            super().closeEvent(event)


def confirm(parent, title, message, action="确认", danger=False):
    dialog = NativeDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setMinimumWidth(400)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.setSpacing(18)
    layout.addWidget(label(title, "section"))
    layout.addWidget(label(message))
    row = QHBoxLayout()
    row.addStretch()
    cancel = button("取消", dialog.reject); cancel.setDefault(True); cancel.setFocus()
    row.addWidget(cancel)
    row.addWidget(button(action, dialog.accept, "danger" if danger else "primary"))
    layout.addLayout(row)
    return dialog.exec() == QDialog.DialogCode.Accepted
