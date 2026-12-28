"""Render owned Qt test widgets and verify the four reported UI regressions."""
import ctypes
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont, QFontInfo
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from app.runtime import configure_runtime
from app.db import initialize_database
from app.services import category_service
from desktop_ui.fonts import load_application_font
from desktop_ui.theme import ThemeManager
from desktop_ui.widgets import RoundedMenu
from desktop_ui.window import MainWindow
from desktop_ui.dialogs import CertificateDialog


def main():
    output = ROOT / 'build' / 'visual-regressions'
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setStyle('Fusion')
    load_application_font(app)
    report = {'platform': app.platformName(), 'themes': {}}
    with tempfile.TemporaryDirectory(prefix='data-', dir=output) as directory:
        paths = configure_runtime(directory)
        initialize_database(database_path=paths.database)
        manager = ThemeManager(app)
        window = MainWindow('核验账户')
        window.show()
        dialog = CertificateDialog(category_service.list_categories(), parent=window)
        dialog.show()
        for mode in ('light', 'dark', 'light', 'dark'):
            manager.set_mode(mode)
            QTest.qWait(300)
            sample = next(w for w in window.findChildren(QLabel)
                          if w.property('muted') and w.isVisible() and w.text())
            font = sample.font()
            assert font.pixelSize() >= 16, font.pixelSize()
            assert QFontInfo(font).family() == 'HarmonyOS Sans SC'
            assert font.styleStrategy() & QFont.StyleStrategy.PreferAntialias
            assert font.styleStrategy() & QFont.StyleStrategy.PreferOutline
            assert font.hintingPreference() == QFont.HintingPreference.PreferNoHinting
            state = {'font': QFontInfo(font).family(), 'smallTextPx': font.pixelSize(),
                     'devicePixelRatio': window.devicePixelRatioF()}
            if sys.platform == 'win32' and app.platformName() == 'windows':
                getter = ctypes.windll.dwmapi.DwmGetWindowAttribute
                getter.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
                getter.restype = ctypes.c_long
                for name, widget in [('main', window), ('dialog', dialog)]:
                    value = ctypes.c_int()
                    status = getter(ctypes.c_void_p(int(widget.winId())), 20, ctypes.byref(value), 4)
                    assert status == 0 and value.value == int(mode == 'dark'), (name, mode, status, value.value)
                    state[name + 'DarkTitle'] = value.value
            window.grab().save(str(output / (mode + '-overview.png')))
            dialog.form_scroll.ensureWidgetVisible(dialog.issue_enabled)
            QTest.qWait(80)
            position = dialog.issue_enabled.mapTo(dialog, dialog.issue_enabled.rect().center())
            date_rect = dialog.issue_date.geometry()
            for enabled in (True, False, True, False):
                dialog.issue_enabled.setChecked(enabled)
                QTest.qWait(30)
                assert dialog.issue_enabled.mapTo(dialog, dialog.issue_enabled.rect().center()) == position
                assert dialog.issue_date.geometry() == date_rect
                assert dialog.issue_date.isEnabled() == enabled
                dialog.grab().save(str(output / f'{mode}-issue-{enabled}.png'))
            state['issueToggleStable'] = True
            menu = RoundedMenu(window)
            menu.addAction('核验账户').setEnabled(False)
            menu.addSeparator()
            selected = menu.addAction('数据管理')
            menu.addAction('退出登录')
            menu.popup(window.mapToGlobal(QPoint(24, 200)))
            menu.setActiveAction(selected)
            QTest.qWait(100)
            pixmap = menu.grab()
            image = pixmap.toImage()
            assert image.pixelColor(0, 0).alpha() == 0
            assert image.pixelColor(image.width()-1, image.height()-1).alpha() == 0
            assert image.pixelColor(image.width()//2, image.height()//2).alpha() == 255
            pixmap.save(str(output / (mode + '-account-menu.png')))
            state['menuCornersTransparent'] = True
            menu.close()
            menu.deleteLater()
            report['themes'][mode] = state
        dialog.close()
        window.close()
        app.processEvents()
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
