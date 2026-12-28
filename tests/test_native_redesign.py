"""Native redesign checks with disposable data; no user's database is opened."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication, QPushButton, QLineEdit, QFileDialog, QLabel
from app.db import initialize_database
from app.runtime import configure_runtime
from app.services import certificate_service, category_service, account_service, backup_service
from desktop_ui.theme import ThemeManager
from desktop_ui.widgets import BusyDialog, choose_open_file, choose_open_files, choose_save_file
from desktop_ui.pages import DashboardPage, CertificatePage, CategoryPage, ReminderPage, DataPage
from desktop_ui.icons import category_icon_name
from desktop_ui.dialogs import format_file_size, AboutDialog, CertificateDialog, CertificateDetailsDialog, LoginDialog
from desktop_ui.window import MainWindow
from desktop_ui.fonts import load_application_font


class NativeRedesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        load_application_font(cls.app)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.paths = configure_runtime(self.directory.name)
        initialize_database(database_path=self.paths.database)
        self.theme = ThemeManager(self.app)
        self.categories = category_service.list_categories()
        self.widgets = []

    def tearDown(self):
        for widget in self.widgets:
            widget.close(); widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.theme.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.directory.cleanup()

    def keep(self, widget):
        self.widgets.append(widget)
        return widget

    def record(self, days=12, remind=30):
        return certificate_service.save_certificate(dict(
            name="原生核验资料", category_id=str(self.categories[0]["id"]), certificate_type="演示类型",
            number="SYNTHETIC-123456", issue_date="", expiry_kind="dated",
            expiry_date=(date.today()+timedelta(days=days)).isoformat(), issuer="虚构机构",
            reminder_enabled=True, remind_days=str(remind), remark="仅测试"))

    def test_dashboard_expiry_banner_and_table_text(self):
        dashboard = self.keep(DashboardPage())
        dashboard.refresh()
        self.assertTrue(dashboard.expired_notice.isHidden())
        for days in (-8, 0, 12):
            self.record(days)
        dashboard.refresh()
        self.assertFalse(dashboard.expired_notice.isHidden())
        self.assertTrue(dashboard.expired_notice.property("alertBanner"))
        page = self.keep(CertificatePage())
        page.refresh()
        self.assertEqual(page.table.verticalHeader().defaultSectionSize(), 58)
        self.assertEqual(page.table.horizontalHeader().height(), 38)
        self.assertEqual({page.table.item(i, 4).text() for i in range(3)}, {"逾期 8 天", "今天到期", "12 天"})

    def test_category_icons_and_file_units(self):
        for name, icon in [("护照", "certificates"), ("毕业证", "education"), ("驾驶证", "transport"),
                           ("社保证明", "shield"), ("资格证", "award"), ("其它", "categories")]:
            self.assertEqual(category_icon_name(name), icon)
        self.assertEqual(format_file_size(512), "512 B")
        self.assertEqual(format_file_size(1536), "1.5 KB")
        self.assertEqual(format_file_size(2**20), "1.0 MB")

    def test_new_record_with_files_and_image_preview(self):
        image = self.paths.root / "demo.png"
        picture = QImage(80, 40, QImage.Format.Format_RGB32)
        picture.fill(QColor("blue"))
        self.assertTrue(picture.save(str(image)))
        pdf = self.paths.root / "demo.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF")
        dialog = self.keep(CertificateDialog(self.categories))
        dialog.name_edit.setText("附件测试")
        dialog.type_edit.setText("证明")
        dialog.file_list.files_dropped.emit([str(image), str(pdf), str(image)])
        dialog._save()
        self.assertEqual(dialog.upload_errors, [])
        self.assertEqual(dialog.uploaded_count, 2)
        details = self.keep(CertificateDetailsDialog(dialog.saved_id))
        details.show()
        self.assertEqual(details.tabs.tabText(1), "电子附件 · 2")
        details.tabs.setCurrentIndex(1)
        self.assertEqual(details.attachments.iconSize().width(), 44)
        for i in range(2):
            self.assertFalse(details.attachments.item(i).icon().isNull())
        details.attachments.setCurrentRow(0)
        details._open()
        details.canvas.zoom_in()
        self.assertGreater(details.canvas.zoom, 1)
        details.canvas.rotate()
        self.assertEqual(details.canvas.rotation, 90)
        details.canvas.fit_to_window()
        self.assertEqual(details.canvas.zoom, 1)
        self.app.processEvents()
        QTest.keyClick(details, Qt.Key.Key_Escape)
        self.assertEqual(details.sections.currentIndex(), 1)
        self.assertTrue(details.isVisible())

    def test_about_dialog_in_both_themes(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                self.theme.set_mode(mode)
                dialog = self.keep(AboutDialog())
                dialog.show()
                self.app.processEvents()
                texts = [item.text() for item in dialog.findChildren(QLabel) if item.isVisible()]
                self.assertIn("证件管家本地电子证件管理系统", texts)
                self.assertIn("V1.0", texts)
                self.assertIn(str(self.paths.root), texts)
                self.assertTrue(any("MIT" in text for text in texts))
                dialog.close()

    def test_file_pickers_use_qt_widgets_and_current_theme(self):
        modes = QFileDialog.FileMode
        for choose, mode, cancelled in (
            (choose_open_files, modes.ExistingFiles, []),
            (choose_open_file, modes.ExistingFile, ""),
            (choose_save_file, modes.AnyFile, ""),
        ):
            def inspect_dialog(dialog):
                self.assertTrue(dialog.testOption(QFileDialog.Option.DontUseNativeDialog))
                self.assertEqual(dialog.fileMode(), mode)
                self.assertEqual(dialog.palette().window().color(), self.app.palette().window().color())
                self.assertEqual(dialog.font().family(), self.app.font().family())
                if mode == modes.AnyFile:
                    self.assertEqual(dialog.acceptMode(), QFileDialog.AcceptMode.AcceptSave)
                    self.assertEqual(Path(dialog.selectedFiles()[0]).name, "export.csv")
                return QFileDialog.DialogCode.Rejected

            with self.subTest(mode=mode), patch.object(QFileDialog, "exec", inspect_dialog):
                self.theme.set_mode("dark")
                args = ("export.csv",) if mode == modes.AnyFile else ()
                self.assertEqual(choose(None, "测试", self.paths.root, "CSV (*.csv)", *args), cancelled)

    def test_theme_is_persisted_only_under_runtime_root(self):
        self.theme.set_mode("dark")
        self.assertEqual(self.theme.path, self.paths.root / "ui-preferences.json")
        self.assertIn('"dark"', self.theme.path.read_text())
        with patch.object(Path, "write_text", side_effect=OSError("readonly")):
            with self.assertRaises(OSError):
                self.theme.set_mode("light")
        self.assertEqual(self.theme.mode, "dark")

    def test_category_management_is_truly_collapsed_and_exclusive(self):
        page = self.keep(CategoryPage()); page.refresh(); page.show()
        self.app.processEvents()
        self.assertEqual(len(page.findChildren(QLineEdit)), 0)
        page._toggle(self.categories[0]["id"])
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(len(page.findChildren(QLineEdit)), 1)
        page._toggle(self.categories[1]["id"])
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(len(page.findChildren(QLineEdit)), 1)
        page._toggle(self.categories[1]["id"])
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(len(page.findChildren(QLineEdit)), 0)
        self.assertFalse(any(b.text() == "删除分类" for b in page.findChildren(QPushButton)))

    def test_form_defaults_and_long_term_expiry(self):
        dialog = self.keep(CertificateDialog(self.categories))
        self.assertEqual(dialog.remind_days.value(), 30)
        self.assertTrue(dialog.reminder_enabled.isChecked())
        dialog.name_edit.setText("长期资料")
        dialog.type_edit.setText("毕业证明")
        dialog.expiry_kind.setCurrentIndex(dialog.expiry_kind.findData("no_expiry"))
        dialog._save()
        saved = certificate_service.get_certificate(dialog.saved_id)
        self.assertIsNone(saved["expiry_date"])
        self.assertFalse(saved["reminder_enabled"])
        with patch("desktop_ui.dialogs.confirm") as discard:
            dialog.close()
        discard.assert_not_called()

    def test_reminder_filters_use_each_records_own_threshold(self):
        self.record(0); self.record(7); self.record(18, 10); self.record(-1)
        page = self.keep(ReminderPage()); page.refresh()
        self.assertEqual(page.table.rowCount(), 2)
        page.days_filter.setCurrentIndex(page.days_filter.findData(0))
        self.assertEqual(page.table.rowCount(), 1)
        page.search.setText("不存在")
        self.assertEqual(page.table.rowCount(), 0)
        page._reset(); self.assertEqual(page.table.rowCount(), 2)

    def test_attachment_immediate_add_duplicate_and_retry(self):
        record_id = self.record()
        image_path = self.paths.root / "synthetic.png"
        picture = QImage(8, 8, QImage.Format.Format_RGB32); picture.fill(QColor("blue")); picture.save(str(image_path))
        details = self.keep(CertificateDetailsDialog(record_id))
        details._upload_paths([str(image_path)])
        self.assertEqual(len(certificate_service.get_certificate(record_id)["attachments"]), 1)
        details._upload_paths([str(image_path)])
        self.assertEqual(len(certificate_service.get_certificate(record_id)["attachments"]), 1)
        self.assertIn("未重复添加", details.feedback.text())
        invalid = self.paths.root / "bad.png"; invalid.write_bytes(b"not an image")
        details._upload_paths([str(invalid)])
        self.assertTrue(details.pending_upload)
        picture.save(str(invalid)); details._retry_upload()
        self.assertEqual(len(certificate_service.get_certificate(record_id)["attachments"]), 2)
        self.assertFalse(details.pending_upload)

    def test_login_uses_real_account_service_and_inline_error(self):
        account_service.create_account("sample", "Password123")
        dialog = self.keep(LoginDialog())
        dialog.username_edit.setText("sample"); dialog.password_edit.setText("wrong")
        dialog._submit()
        self.assertIn("不正确", dialog.error_label.text())
        dialog.password_edit.setText("Password123"); dialog._submit()
        self.assertEqual(dialog.username, "sample")

    def test_data_jobs_and_restore_reauthentication(self):
        account_service.create_account("sample", "Password123")
        self.record()
        restored = []
        page = self.keep(DataPage(on_restore=lambda: restored.append(True)))
        self.assertTrue(page.advanced.isHidden())
        page._backup()
        backups = list(self.paths.backups.glob("*.zip")); self.assertEqual(len(backups), 1)
        page._export(); self.assertEqual(len(list(self.paths.exports.glob("*.csv"))), 1)
        self.record(20)
        with patch("desktop_ui.pages.choose_open_file", return_value=str(backups[0])), patch("desktop_ui.pages.confirm", return_value=True), patch("desktop_ui.pages.QMessageBox.information"):
            page._restore()
        self.assertTrue(restored)
        self.assertIsNotNone(account_service.authenticate("sample", "Password123"))
        self.assertEqual(len(certificate_service.list_certificates()), 1)

    def test_all_pages_and_theme_changes_keep_same_runtime(self):
        self.record()
        window = self.keep(MainWindow("演示账户"))
        for mode in ("light", "dark"):
            self.theme.set_mode(mode)
            for index in range(5):
                window._navigate(index)
                self.assertEqual(window.stack.currentIndex(), index)
        self.assertEqual(self.theme.path.parent, self.paths.root)

    def test_background_failure_is_reported(self):
        def fail():
            raise ValueError("模拟只读错误")
        dialog = self.keep(BusyDialog(None, "核验", fail))
        value, error = dialog.execute()
        self.assertIsNone(value); self.assertEqual(error, "模拟只读错误")

    def test_category_draft_survives_collapse_and_can_be_cancelled(self):
        page = self.keep(CategoryPage()); page.refresh()
        first, second = [item["id"] for item in self.categories[:2]]
        page._toggle(first)
        page.findChild(QLineEdit).setText("尚未保存的分类")
        page._toggle(second)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        page._toggle(first)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(page.findChild(QLineEdit).text(), "尚未保存的分类")
        self.assertTrue(page.has_drafts())
        page._cancel_edit(first)
        self.assertFalse(page.has_drafts())

    def test_account_card_and_empty_list_survive_theme_and_resize(self):
        window = self.keep(MainWindow("较长的演示账户名称")); window.show()
        window._navigate(1)
        for mode, width in (("light", 1320), ("dark", 1040)):
            self.theme.set_mode(mode); window.resize(width, 850)
            self.app.processEvents(); self.app.processEvents()
            account = window.account_button
            self.assertTrue(account.rect().contains(window.account_name.geometry()))
            self.assertGreaterEqual(window.account_name.height(), window.account_name.fontMetrics().height())
            self.assertLess(window.pages[1].container.height(), window.height() * .7)

    def test_failed_backup_does_not_publish_partial_archive(self):
        before = list(self.paths.backups.glob("*.zip"))
        with patch("app.services.backup_service.zipfile.ZipFile.write", side_effect=OSError("full disk")):
            with self.assertRaises(OSError):
                backup_service.create_backup()
        self.assertEqual(list(self.paths.backups.glob("*.zip")), before)

    def test_issue_date_toggle_stays_in_place(self):
        dialog = self.keep(CertificateDialog(self.categories)); dialog.show()
        self.app.processEvents()
        dialog.form_scroll.ensureWidgetVisible(dialog.issue_enabled)
        self.app.processEvents()
        position = dialog.issue_enabled.mapTo(dialog, dialog.issue_enabled.rect().center())
        date_geometry = dialog.issue_date.geometry()
        for enabled in (True, False, True, False):
            dialog.issue_enabled.setChecked(enabled)
            self.app.processEvents()
            self.assertEqual(dialog.issue_enabled.mapTo(dialog, dialog.issue_enabled.rect().center()), position)
            self.assertEqual(dialog.issue_date.geometry(), date_geometry)
            self.assertEqual(dialog.issue_date.isEnabled(), enabled)


if __name__ == "__main__":
    unittest.main()
