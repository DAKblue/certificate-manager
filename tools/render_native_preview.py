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
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtCore import Qt, QRect
from app.runtime import configure_runtime
from app.db import initialize_database
from app.services import account_service, attachment_service, certificate_service, category_service
from desktop_ui.theme import ThemeManager
from desktop_ui.window import MainWindow
from desktop_ui.watermark_dialog import WatermarkExportDialog
from desktop_ui.dialogs import (
    AboutDialog,
    ForgotPasswordDialog,
    LocalFile,
    LoginDialog,
    RecoveryKeyDialog,
    CertificateDialog,
    CertificateDetailsDialog,
)
from desktop_ui.fonts import load_application_font
from desktop_ui.widgets import RoundedMenu


def demo_attachment(root, record_id):
    path = Path(root) / "驾驶证示例.png"
    image = QImage(1080, 680, QImage.Format.Format_RGB32)
    image.fill(QColor("#E5F1FA"))
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(0, 0, 1080, 134, QColor("#194B78"))
        painter.setPen(Qt.GlobalColor.white)
        font = QFont(QApplication.font())
        font.setPixelSize(48)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(58, 86, "机动车驾驶证   /   演示样张")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#BCD4E8"))
        painter.drawRoundedRect(60, 188, 254, 310, 18, 18)
        painter.setBrush(QColor("#749BBB"))
        painter.drawEllipse(132, 234, 110, 110)
        painter.drawRoundedRect(89, 361, 196, 102, 48, 48)
        font.setPixelSize(34)
        font.setBold(False)
        painter.setFont(font)
        for i, (title, value) in enumerate((("持有人", "演示用户"), ("编号", "DEMO 2026 001234"),
                                            ("准驾车型", "C1"), ("签发机构", "演示机构"))):
            painter.setPen(QColor("#466784"))
            painter.drawText(368, 235 + i*80, title)
            painter.setPen(QColor("#183956"))
            painter.drawText(570, 235 + i*80, value)
        painter.drawText(QRect(0, 550, 1080, 80), Qt.AlignmentFlag.AlignCenter, "虚构资料  ·  仅供界面预览  ·  无实际效力")
    if not image.save(str(path)):
        raise OSError("无法生成示例图片")
    with path.open("rb") as stream:
        attachment_service.save_upload(record_id, LocalFile(path, stream))
    return attachment_service.list_for_certificate(record_id)


def main():
    output = ROOT / "build" / "native-preview-v10"
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setStyle("Fusion")
    family = load_application_font(app)
    print("Loaded font:", family)
    with tempfile.TemporaryDirectory(prefix="demo-", dir=output) as directory:
        paths = configure_runtime(directory)
        initialize_database(database_path=paths.database)
        account_service.create_account("演示账户", "DemoPass123!")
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
                name=name, category_id=str(categories[(2, 3, 0, 1, 3, 4)[index]]["id"]), certificate_type="演示证件",
                number="DEMO2026001234", issue_date="", expiry_kind=kind,
                expiry_date=(date.today() + timedelta(days=days)).isoformat() if kind == "dated" else "",
                issuer="演示机构", reminder_enabled=True, remind_days="30", remark="仅用于界面预览的虚构资料。")))
        images = demo_attachment(directory, ids[0])
        for mode in ("light", "dark"):
            manager.set_mode(mode)
            window.resize(1320, 850)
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
            window.pages[3]._toggle(categories[0]["id"])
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
            watermark = WatermarkExportDialog(images)
            watermark._render_preview()
            if watermark._composed.isNull():
                raise RuntimeError(watermark.feedback.text())
            for name, dialog in [
                ("about", AboutDialog()),
                ("watermark", watermark),
                ("login", LoginDialog()),
                ("setup", LoginDialog(setup=True)),
                ("forgot", ForgotPasswordDialog()),
                ("recovery-key", RecoveryKeyDialog("ABCD-EFGH-JKLM-NPQR-STUV-WXYZ", initial=True)),
                ("edit", CertificateDialog(categories)),
                ("detail", CertificateDetailsDialog(ids[0])),
            ]:
                if name == "about":
                    from PySide6.QtWidgets import QLabel
                    for lbl in dialog.findChildren(QLabel):
                        if str(paths.root) in lbl.text():
                            lbl.setText(r"D:\证件管家")
                dialog.show(); app.processEvents()
                dialog.grab().save(str(output / f"{mode}-{name}.png"))
                if name == "edit":
                    dialog.form_scroll.verticalScrollBar().setValue(dialog.form_scroll.verticalScrollBar().maximum())
                    app.processEvents()
                    dialog.grab().save(str(output / f"{mode}-add-files.png"))
                if name == "detail":
                    dialog.tabs.setCurrentIndex(1)
                    dialog.attachments.setCurrentRow(0)
                    app.processEvents()
                    dialog.grab().save(str(output / f"{mode}-attachments.png"))
                    dialog._open()
                    app.processEvents()
                    dialog.grab().save(str(output / f"{mode}-image.png"))
                dialog.close(); dialog.deleteLater()
        window.close(); app.processEvents()
    print(output)


if __name__ == "__main__":
    main()
