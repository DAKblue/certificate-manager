"""Render native widgets using disposable demo data, entirely below build/."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
from pathlib import Path
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtWidgets import QApplication
from app.runtime import configure_runtime
from app.db import initialize_database
from app.services import certificate_service, category_service
from desktop_ui.theme import ThemeManager
from desktop_ui.window import MainWindow
from desktop_ui.dialogs import LoginDialog, CertificateDialog, CertificateDetailsDialog
from desktop_ui.fonts import load_application_font
from desktop_ui.widgets import RoundedMenu


def main():
    output = ROOT / "build" / "native-preview-v2"
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setStyle("Fusion")
    family = load_application_font(app)
    print("Loaded font:", family)
    with tempfile.TemporaryDirectory(prefix="demo-", dir=output) as directory:
        paths = configure_runtime(directory)
        initialize_database(database_path=paths.database)
        manager = ThemeManager(app)
        categories = category_service.list_categories()
        window = MainWindow("演示账户")
        window.show()
        for mode in ("light", "dark"):
            manager.set_mode(mode)
            for index, name in enumerate(("overview", "certificates", "reminders")):
                window._navigate(index); app.processEvents(); app.processEvents()
                window.grab().save(str(output / f"{mode}-{name}-empty.png"))
        ids = []
        for index, (name, days, kind) in enumerate([
            ("机动车驾驶证", 12, "dated"), ("建筑施工特种作业资格证", 68, "dated"),
            ("居民身份证", 420, "dated"), ("大学毕业证", 0, "no_expiry"),
            ("职业技能等级证书", -8, "dated"), ("待整理的证明材料", 0, "unknown")]):
            ids.append(certificate_service.save_certificate(dict(
                name=name, category_id=str(categories[index % 5]["id"]), certificate_type="演示证件",
                number="DEMO2026001234", issue_date="", expiry_kind=kind,
                expiry_date=(date.today() + timedelta(days=days)).isoformat() if kind == "dated" else "",
                issuer="演示机构", reminder_enabled=True, remind_days="30", remark="仅用于界面预览的虚构资料。")))
        for mode in ("light", "dark"):
            manager.set_mode(mode)
            for index, name in enumerate(("overview", "certificates", "reminders", "categories", "data")):
                window._navigate(index)
                app.processEvents(); app.processEvents()
                window.grab().save(str(output / f"{mode}-{name}.png"))
                if name == "certificates" and window.pages[1].table.rowCount():
                    window.pages[1].table.selectRow(0)
                    app.processEvents()
                    window.grab().save(str(output / f"{mode}-certificates-selected.png"))
                    window.pages[1].table.clearSelection()
            window._navigate(3)
            window.pages[3]._toggle(categories[0]["id"])
            app.processEvents()
            window.grab().save(str(output / f"{mode}-categories-expanded.png"))
            window.resize(1040, 680)
            window._navigate(1)
            app.processEvents()
            window.grab().save(str(output / f"{mode}-compact.png"))
            window.resize(1320, 850)
            menu = RoundedMenu(window)
            menu.setMinimumWidth(window.account_button.width())
            menu.addAction("演示账户").setEnabled(False)
            menu.addSeparator()
            selected_action = menu.addAction("数据管理")
            menu.addAction("退出登录")
            anchor = window.account_button.mapToGlobal(window.account_button.rect().topLeft())
            anchor.setY(anchor.y() - menu.sizeHint().height() - 8)
            menu.popup(anchor); menu.setActiveAction(selected_action); app.processEvents()
            menu.grab().save(str(output / f"{mode}-frosted-menu.png"))
            menu.close(); menu.deleteLater()
            for name, dialog in [("login", LoginDialog()), ("setup", LoginDialog(setup=True)),
                                 ("edit", CertificateDialog(categories)), ("detail", CertificateDetailsDialog(ids[0]))]:
                dialog.show(); app.processEvents()
                dialog.grab().save(str(output / f"{mode}-{name}.png"))
                dialog.close(); dialog.deleteLater()
        window.close(); app.processEvents()
    print(output)


if __name__ == "__main__":
    main()
