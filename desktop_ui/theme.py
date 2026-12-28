"""Shared native theme. Preferences stay in the portable application folder."""
import json
import logging
import os
from pathlib import Path
from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from app.runtime import get_runtime_paths

PALETTES = {
    "light": dict(bg="#F3F5F9", surface="#FFFFFF", fg="#182230", muted="#475569", subtle="#58677C",
                  border="#DCE3EC", control="#8491A5", accent="#0066CC", hover="#0056B0", ink="#FFFFFF",
                  well="#EDF2F8", selected="#E7F0FF", danger="#DC2626", urgent="#C2410C", warning="#B45309", success="#15803D",
                  glass_start="#F8FBFF", glass_end="#E9F0FA", rim="#FFFFFF"),
    "dark": dict(bg="#171C24", surface="#232A35", fg="#F2F5FA", muted="#BDC8D8", subtle="#AAB6C8",
                 border="#394353", control="#7F8BA0", accent="#78AFFF", hover="#9AC3FF", ink="#101923",
                 well="#2A3443", selected="#283F60", danger="#F87171", urgent="#FB923C", warning="#FBBF24", success="#4ADE80",
                 glass_start="#293649", glass_end="#1F2837", rim="#48556A"),
}


def stylesheet(t):
    variant = "light" if t is PALETTES["light"] else "dark"
    shell_fill = "rgba(255,255,255,145)" if variant == "light" else "rgba(35,42,53,150)"
    shell_edge = "rgba(255,255,255,205)" if variant == "light" else "rgba(220,232,250,35)"
    alert_fill = "#FEF2F2" if variant == "light" else "rgba(248,113,113,26)"
    alert_edge = "#FECACA" if variant == "light" else "rgba(248,113,113,70)"
    assets = Path(__file__).resolve().parent / "assets"
    arrow = (assets / f"chevron-{variant}.svg").as_posix()
    check = (assets / f"check-{variant}.svg").as_posix()
    return f"""
    QWidget {{ color: {t['fg']}; font-size: 14px; }}
    QMainWindow, QDialog, QWidget#pageHost {{ background: {t['bg']}; }}
    QLabel {{ background: transparent; border: none; }}
    QLabel[muted="true"] {{ color: {t['muted']}; font-size: 13px; }}
    QLabel[heading="true"] {{ font-size: 24px; font-weight: 600; }}
    QLabel[section="true"] {{ font-size: 15px; font-weight: 600; }}
    QLabel[metric="true"] {{ font-size: 28px; font-weight: 700; }}
    QLabel[fieldLabel="true"] {{ color: {t['muted']}; font-size: 13px; font-weight: 500; }}
    QLabel[fieldValue="true"] {{ font-size: 14px; padding-top: 2px; }}
    QLabel[emptyHeading="true"] {{ font-size: 20px; font-weight: 500; }}
    QLabel[badge="true"] {{ background: {t['well']}; border: 1px solid {t['border']};
                           border-radius: 7px; padding: 3px 8px; color: {t['muted']}; font-size: 13px; }}
    QLabel[emblem="true"] {{ background: {t['selected']}; border: 1px solid {t['border']}; border-radius: 18px; }}
    QLabel[error="true"] {{ color: {t['danger']}; }}
    QLabel[notice="true"] {{ background: {t['well']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 12px; }}
    QFrame[alertBanner="true"] {{ background: {alert_fill}; border: 1px solid {alert_edge}; border-radius: 12px; }}
    QFrame[alertBanner="true"] QLabel, QFrame[alertBanner="true"] QPushButton {{ color: {t['danger']}; font-weight: 600; }}
    QFrame[fieldCell="true"] {{ background: {t['well']}; border: 1px solid {t['border']}; border-radius: 9px; }}
    QFrame[divider="true"] {{ background: {t['border']}; border: none; }}
    QFrame#themeSwitch {{ background: {shell_fill}; border: 1px solid {shell_edge}; border-radius: 14px; }}
    QFrame[card="true"] {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 16px; }}
    QFrame#sidebar {{ border-right: 1px solid {t['border']}; }}
    QFrame#topbar {{ border-bottom: 1px solid {t['border']}; }}
    QPushButton {{ background: {t['surface']}; border: 1px solid {t['control']}; border-radius: 11px;
                  padding: 8px 14px; min-height: 26px; font-size: 14px; font-weight: 500; }}
    QPushButton:hover {{ background: {t['well']}; border-color: {t['accent']}; }}
    QPushButton:pressed {{ background: {t['selected']}; }}
    QPushButton:focus {{ border: 1px solid {t['accent']}; }}
    QPushButton:disabled {{ color: {t['muted']}; background: {t['well']}; border-color: {t['border']}; }}
    QPushButton[role="primary"] {{ background: {t['accent']}; color: {t['ink']}; border-color: {t['accent']}; font-weight: 600; }}
    QPushButton[role="primary"]:hover {{ background: {t['hover']}; }}
    QPushButton[role="danger"] {{ color: {t['danger']}; }}
    QPushButton[role="nav"] {{ text-align: left; background: transparent; border: 1px solid transparent;
                               padding: 12px 16px; min-height: 20px; }}
    QPushButton[role="nav"]:checked {{ background: {t['selected']}; color: {t['accent']}; font-weight: 600; }}
    QPushButton[role="nav"]:hover {{ background: {t['well']}; }}
    QPushButton[role="quiet"] {{ background: transparent; border-color: transparent; color: {t['accent']}; }}
    QPushButton[role="quiet"]:hover {{ background: {t['selected']}; border-color: transparent; }}
    QPushButton[role="category"] {{ background: {t['bg']}; border-color: {t['border']}; padding: 0; min-height: 56px; text-align: left; }}
    QPushButton[role="category"]:hover {{ background: {t['selected']}; border-color: {t['accent']}; }}
    QPushButton[role="category"]:focus {{ border: 2px solid {t['accent']}; }}
    QPushButton[role="rowMenu"] {{ background: transparent; border-color: transparent; padding: 0; min-height: 30px; }}
    QPushButton[role="rowMenu"]:hover {{ background: {t['well']}; border-color: {t['border']}; }}
    QPushButton[role="segment"] {{ background: transparent; border-color: transparent; padding: 5px 10px; border-radius: 16px; }}
    QPushButton[role="segment"]:checked {{ background: {t['surface']}; color: {t['accent']}; border-color: {t['border']}; }}
    QLineEdit, QComboBox, QDateEdit, QSpinBox, QTextEdit {{ font-size: 14px; background: {t['surface']}; color: {t['fg']};
            border: 1px solid {t['control']}; border-radius: 10px; padding: 8px 10px; min-height: 26px;
            selection-background-color: {t['accent']}; selection-color: {t['ink']}; }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QTextEdit:focus {{ border-color: {t['accent']}; }}
    QLineEdit:disabled, QDateEdit:disabled, QSpinBox:disabled {{ background: {t['well']}; color: {t['muted']}; }}
    QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; subcontrol-origin: padding; subcontrol-position: top right; }}
    QComboBox {{ padding-right: 30px; }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url("{arrow}"); width: 16px; height: 16px; }}
    QComboBox QAbstractItemView {{ background: {t['surface']}; selection-background-color: {t['selected']}; color: {t['fg']}; }}
    QCheckBox {{ spacing: 8px; padding: 5px 0; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 4px; border: 1px solid {t['control']}; background: {t['surface']}; }}
    QCheckBox::indicator:hover {{ border-color: {t['accent']}; }}
    QCheckBox::indicator:checked {{ image: url("{check}"); background: {t['accent']}; border-color: {t['accent']}; }}
    QTableWidget, QListWidget {{ background: {t['surface']}; alternate-background-color: {t['surface']};
           border: none; gridline-color: {t['border']}; selection-background-color: {t['selected']};
           selection-color: {t['fg']}; outline: none; }}
    QTableWidget {{ selection-background-color: transparent; }}
    QTableWidget::item {{ padding: 0; border: none; background: transparent; }}
    QTableWidget::item:selected, QTableWidget::item:hover {{ background: transparent; }}
    QListWidget#pendingFiles {{ background: {t['well']}; border: 1px dashed {t['control']}; border-radius: 10px; }}
    QListWidget#pendingFiles::item {{ padding: 7px 12px; }}
    QListWidget::item {{ padding: 12px; border-bottom: 1px solid {t['border']}; }}
    QHeaderView::section {{ background: {t['surface']}; color: {t['muted']}; padding: 10px;
                            border: none; border-bottom: 1px solid {t['border']}; font-size: 13px; font-weight: 500; text-align: left; }}
    QTableCornerButton::section {{ background: {t['well']}; border: none; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{ width: 8px; background: transparent; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {t['border']}; min-height: 28px; border-radius: 3px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QMenu {{ background: {t['surface']}; border: 1px solid {t['border']}; padding: 6px; }}
    QMenu::item {{ padding: 9px 24px; }} QMenu::item:selected {{ background: {t['selected']}; }}
    QMenu#roundedMenu {{ background: transparent; border: none; padding: 10px; }}
    QMenu#roundedMenu::item {{ padding: 10px 18px; margin: 2px; border-radius: 8px; }}
    QMenu#roundedMenu::item:selected {{ background: {t['selected']}; color: {t['accent']}; }}
    QMenu#roundedMenu::item:disabled {{ color: {t['muted']}; }}
    QMenu#roundedMenu::separator {{ height: 1px; background: {t['border']}; margin: 6px 12px; }}
    QToolTip {{ background: {t['surface']}; color: {t['fg']}; border: 1px solid {t['border']}; padding: 6px; }}
    QProgressBar {{ border: none; border-radius: 4px; background: {t['well']}; min-height: 6px; max-height: 6px; }}
    QProgressBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
    QToolButton[role="theme"] {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 0; }}
    QToolButton[role="theme"]:checked {{ background: {t['surface']}; border-color: {t['control']}; }}
    QToolButton[role="theme"]:hover {{ background: {t['selected']}; }}
    QToolButton[role="theme"]:focus {{ border: 2px solid {t['accent']}; }}
    QFrame#segmentChoice {{ background: {t['well']}; border: 1px solid {t['border']}; border-radius: 18px; }}
    QFrame#daysStepper {{ background: {t['surface']}; border: 1px solid {t['control']}; border-radius: 8px; }}
    QFrame#daysStepper QSpinBox {{ border: none; padding: 6px 0; background: transparent; }}
    QPushButton[role="stepper"] {{ border: none; padding: 0; min-height: 0; background: transparent; font-size: 20px; }}
    QPushButton[role="stepper"]:hover {{ background: {t['selected']}; }}
    QPushButton[role="account"] {{ background: {shell_fill}; border: 1px solid {shell_edge}; border-radius: 14px; padding: 0; min-height: 66px; text-align: left; }}
    QPushButton[role="account"]:hover {{ border-color: {t['accent']}; background: {t['well']}; }}
    QPushButton[role="metricLink"] {{ background: transparent; border: none; padding: 0; text-align: left; }}
    QPushButton[role="metricLink"]:hover {{ background: {t['selected']}; }}
    QWidget[invalid="true"] {{ border: 1px solid {t['danger']}; }}
    QStatusBar {{ background: {t['bg']}; color: {t['muted']}; font-size: 13px; }}
    """


class ThemeManager(QObject):
    changed = Signal()

    def __init__(self, app):
        super().__init__(app)
        self.mode = "light"
        self.path = get_runtime_paths().root / "ui-preferences.json"
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            if value.get("theme") in PALETTES:
                self.mode = value["theme"]
        except (OSError, ValueError, AttributeError):
            pass
        app.theme_manager = self
        self.apply()

    @property
    def colors(self):
        return PALETTES[self.mode]

    def set_mode(self, mode):
        if mode not in PALETTES or mode == self.mode:
            return
        temporary = self.path.with_suffix(".json.tmp")
        try:
            temporary.write_text(json.dumps({"theme": mode}, ensure_ascii=False), encoding="utf-8")
            os.replace(temporary, self.path)
        except OSError:
            logging.exception("Cannot save theme preference at %s", self.path)
            raise
        self.mode = mode
        self.apply()

    def apply(self):
        app = QApplication.instance()
        t = self.colors
        # The Windows platform uses this scheme when it creates native frames.
        # A dark QSS/palette alone leaves that frame on the system's light scheme.
        scheme = Qt.ColorScheme.Dark if self.mode == "dark" else Qt.ColorScheme.Light
        app.styleHints().setColorScheme(scheme)
        palette = QPalette()
        for role, color in [(QPalette.ColorRole.Window,t['bg']), (QPalette.ColorRole.Base,t['surface']),
                            (QPalette.ColorRole.AlternateBase,t['well']), (QPalette.ColorRole.WindowText,t['fg']),
                            (QPalette.ColorRole.Text,t['fg']), (QPalette.ColorRole.ButtonText,t['fg']),
                            (QPalette.ColorRole.Button,t['surface']), (QPalette.ColorRole.Highlight,t['accent']),
                            (QPalette.ColorRole.HighlightedText,t['ink']), (QPalette.ColorRole.PlaceholderText,t['muted'])]:
            palette.setColor(role, QColor(color))
        app.setPalette(palette)
        app.setStyleSheet(stylesheet(t))
        logging.info("Application theme=%s platform-scheme=%s", self.mode,
                     app.styleHints().colorScheme().name)
        self.changed.emit()


def theme():
    return QApplication.instance().theme_manager


APP_STYLE = stylesheet(PALETTES["light"])
