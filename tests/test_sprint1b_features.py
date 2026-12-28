"""Sprint 1-B regressions using disposable databases and the offscreen clipboard."""
import csv
import io
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import runtime
from app.db import connect_db, initialize_database
from app.services import account_service, attachment_service, backup_service
from app.services import category_service, certificate_service as certs, data_service, template_service
from desktop_ui.dialogs import CertificateDetailsDialog, CertificateDialog, LocalFile, RecycleBinDialog
from desktop_ui.pages import CertificatePage, RecordTable
from desktop_ui.theme import ThemeManager
from desktop_ui.widgets import ClipboardGuard, clipboard_guard
from desktop_ui.window import MainWindow


class SprintFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(runtime, "_configured_paths", None))
        self.paths = runtime.configure_runtime(directory.name)
        initialize_database()
        self.theme = ThemeManager(self.app)
        self.categories = category_service.list_categories()
        self.form = dict(name="样本", category_id=self.categories[0]["id"], certificate_type="护照",
                         expiry_kind="dated", expiry_date=(date.today() + timedelta(days=2)).isoformat(),
                         number="ABC123456", reminder_enabled=True)
        self.widgets = []

    def keep(self, widget):
        self.widgets.append(widget)
        return widget

    def tearDown(self):
        clipboard_guard().clear_now()
        for widget in self.widgets:
            widget.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.theme.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        account_service.lock_session()

    def add(self, **values):
        return certs.save_certificate(self.form | values)

    def attach(self, key):
        path = self.paths.root / "doc.pdf"
        path.write_bytes(b"%PDF-1.4")
        with path.open("rb") as stream:
            attachment_service.save_upload(key, LocalFile(path, stream))

    def test_version_one_upgrade_and_restore(self):
        account_service.create_account("sample", "password")
        key = self.add()
        with connect_db() as db:
            db.execute("ALTER TABLE certificates DROP COLUMN holder_name")
            db.execute("ALTER TABLE certificates DROP COLUMN deleted_at")
        backup = backup_service.create_backup()
        initialize_database()
        self.assertEqual(certs.get_certificate(key)["holder_name"], "本人")
        certs.soft_delete_certificate(key)
        with backup.open("rb") as stream:
            backup_service.restore_backup(LocalFile(backup, stream))
        account_service.authenticate("sample", "password")
        self.assertIsNone(certs.get_certificate(key)["deleted_at"])
        self.assertEqual(certs.get_certificate(key)["holder_name"], "本人")

    def test_holder_validation_and_export(self):
        key = self.add(holder_name=" ")
        self.assertEqual(certs.get_certificate(key)["holder_name"], "本人")
        certs.save_certificate(self.form | {"holder_name": "  家人  "}, key)
        self.assertEqual(certs.get_certificate(key)["holder_name"], "家人")
        with self.assertRaisesRegex(ValueError, "持有人"):
            self.add(holder_name="长" * 41)
        self.add(holder_name="家人")
        self.add(holder_name="=1+1")
        certs.soft_delete_certificate(self.add(holder_name="不可见"))
        self.assertEqual(certs.list_holders(), ["本人", "=1+1", "家人"])
        rows = list(csv.reader(io.StringIO(data_service.export_csv().lstrip("\ufeff"))))
        self.assertEqual(rows[0][:3], ["证件名称", "持有人", "类别"])
        self.assertCountEqual([row[1] for row in rows[1:]], ["家人", "家人", "'=1+1"])

    def test_holder_filter_search_and_details(self):
        self.add()
        key = self.add(holder_name="外婆")
        page = self.keep(CertificatePage())
        page.refresh()
        page.search.setText("外婆")
        self.assertEqual(page.table.rowCount(), 1)
        page.apply_filter({"holder_name": "外婆"})
        page.refresh()
        self.assertEqual(page.table.item(0, 0).data(Qt.ItemDataRole.UserRole), key)
        self.assertEqual(page.table.rowCount(), 1)
        page._reset()
        self.assertEqual(page.table.rowCount(), 2)
        details = self.keep(CertificateDetailsDialog(key))
        self.assertEqual(details.summary.values["holder_name"].text(), "外婆")
        details.copy_button.click()
        self.assertEqual(self.app.clipboard().text(), self.form["number"])
        edit = self.keep(CertificateDialog(self.categories, certs.get_certificate(key)))
        self.assertFalse(hasattr(edit, "template_combo"))
        self.assertEqual(edit.holder_combo.currentText(), "外婆")

    def test_template_match_and_apply(self):
        presets = template_service.list_templates()
        self.assertGreaterEqual(len(presets), 8)
        self.assertEqual(len({item["key"] for item in presets}), len(presets))
        diploma = next(item for item in presets if item["name"] == "学历毕业证")
        resolve = template_service.resolve_template_category
        self.assertIsNone(resolve(diploma, []))
        self.assertEqual(resolve(diploma, [{"id": 7, "name": "自定义"}]), 7)
        self.assertEqual(resolve(diploma, [{"id": 7, "name": "其他"}, {"id": 8, "name": "教育资料"}]), 8)
        dialog = self.keep(CertificateDialog(self.categories))
        dialog.number_edit.setText("KEEP")
        dialog.remark_edit.setPlainText("保留")
        dialog.holder_combo.setCurrentText("弟弟")
        for index, template in enumerate(presets, 1):
            dialog.template_combo.setCurrentIndex(index)
            self.assertEqual(dialog.name_edit.text(), template["name"])
            self.assertEqual(dialog.type_edit.text(), template["certificate_type"])
            self.assertEqual(dialog.remind_days.value(), template["remind_days"])
            self.assertEqual(dialog.issuer_edit.placeholderText(), template["issuer_placeholder"])
            self.assertEqual(dialog.expiry_kind.currentData(), template["expiry_kind"])
        dialog.template_combo.setCurrentIndex(dialog.template_combo.findText("学历毕业证"))
        self.assertEqual(dialog.category_combo.currentText(), "学习与学历")
        dialog._save()
        record = certs.get_certificate(dialog.saved_id)
        self.assertEqual((record["number"], record["remark"], record["holder_name"]), ("KEEP", "保留", "弟弟"))
        self.assertEqual(record["expiry_kind"], "no_expiry")

    def test_recycle_restore_purge_and_clear(self):
        key = self.add(holder_name="父亲")
        self.attach(key)
        path, = self.paths.attachments.iterdir()
        certs.soft_delete_certificate(key)
        self.assertTrue(path.exists())
        self.assertIsNone(certs.get_certificate(key))
        self.assertEqual(certs.list_certificates(), [])
        self.assertEqual(category_service.list_categories()[0]["certificate_count"], 0)
        self.assertEqual(certs.list_certificates(include_deleted=True)[0]["id"], key)
        self.assertTrue(certs.get_certificate(key, include_deleted=True)["deleted_at"].endswith("+00:00"))
        self.assertEqual(certs.list_deleted_certificates()[0]["id"], key)
        certs.restore_certificate(key)
        self.assertEqual(category_service.list_categories()[0]["certificate_count"], 1)
        attachment, = certs.get_certificate(key)["attachments"]
        self.assertEqual(attachment_service.read_attachment_bytes(attachment["id"])[1], b"%PDF-1.4")
        certs.soft_delete_certificate(key)
        self.assertFalse(certs.purge_certificate(key))
        self.assertFalse(path.exists())
        self.assertIsNone(certs.get_certificate(key, True))
        active = self.add()
        for _ in range(2):
            key = self.add()
            self.attach(key)
            certs.soft_delete_certificate(key)
        self.assertEqual(certs.purge_all_deleted(), (2, False))
        self.assertEqual(list(self.paths.attachments.iterdir()), [])
        self.assertEqual(certs.purge_all_deleted(), (0, False))
        self.assertIsNotNone(certs.get_certificate(active))

    def test_cleanup_failure_and_category_transfer(self):
        active = self.add()
        key = self.add()
        self.attach(key)
        certs.soft_delete_certificate(key)
        target = self.categories[1]["id"]
        category_service.delete_category(self.form["category_id"], target)
        for record_id in (key, active):
            self.assertEqual(certs.get_certificate(record_id, True)["category_id"], target)
        with patch.object(Path, "unlink", side_effect=PermissionError):
            self.assertEqual(certs.purge_all_deleted(), (1, True))

    def test_recycle_dialog_actions(self):
        key = self.add(holder_name="母亲")
        page = self.keep(CertificatePage())
        page.refresh()
        with patch("desktop_ui.dialogs.confirm", return_value=True):
            page._delete(key)
            self.assertEqual(page.recycle_button.text(), "回收站 (1)")
            dialog = self.keep(RecycleBinDialog())
            self.assertEqual(dialog.table.item(0, 1).text(), "母亲")
            dialog.table.selectRow(0)
            dialog.restore_button.click()
            self.assertIsNotNone(certs.get_certificate(key))
            self.assertEqual(dialog.table.rowCount(), 0)
            certs.soft_delete_certificate(key)
            dialog.refresh()
            dialog.table.selectRow(0)
            dialog.purge_button.click()
            self.assertIsNone(certs.get_certificate(key, True))
            certs.soft_delete_certificate(self.add())
            dialog.refresh()
            dialog.clear_button.click()
            self.assertEqual(dialog.table.rowCount(), 0)

    def test_clipboard_timeout_replacement_and_clear(self):
        guard = ClipboardGuard()
        clipboard = self.app.clipboard()
        guard.copy_sensitive("sample", 0)
        self.assertEqual(clipboard.text(), "sample")
        QTest.qWait(20)
        self.assertEqual(clipboard.text(), "")
        guard.copy_sensitive("second", 0)
        clipboard.setText("external")
        QTest.qWait(20)
        self.assertEqual(clipboard.text(), "external")
        guard.copy_sensitive("previous", 0)
        guard.copy_sensitive("current")
        QTest.qWait(20)
        self.assertEqual(clipboard.text(), "current")
        guard.clear_now()
        self.assertEqual(clipboard.text(), "")

    def test_sort_numeric_dates_and_selection(self):
        table = self.keep(RecordTable())
        for days in (10, -3, 2):
            self.add(name=str(days), expiry_date=(date.today() + timedelta(days=days)).isoformat())
        records = certs.list_certificates()
        for item, count in zip(records, (10, 2, 0)):
            item["attachment_count"] = count
        table.populate(records[::-1])
        self.assertTrue(table.isSortingEnabled())
        table.focus_record(records[1]["id"])
        for column in (2, 4, 5):
            table.sortItems(column, Qt.SortOrder.AscendingOrder)
            values = [table.item(i, 0).text() for i in range(3)]
            self.assertEqual(values, ["10", "2", "-3"] if column == 5 else ["-3", "2", "10"])
        table.populate(records)
        self.assertEqual(table.item(table.currentRow(), 0).text(), "2")
        self.assertEqual(table.item(0, 5).text(), "0")

    def test_context_menu_uses_sorted_record(self):
        self.add(name="A", number="first")
        key = self.add(name="B", number="second")
        page = self.keep(CertificatePage())
        page.refresh()
        table = page.table
        table.sortItems(0, Qt.SortOrder.DescendingOrder)
        point = table.visualItemRect(table.item(0, 0)).center()
        with patch("desktop_ui.pages.RoundedMenu.exec", lambda menu, pos: menu.actions()[1]):
            table._context_menu(point)
        self.assertEqual(self.app.clipboard().text(), "second")
        self.assertEqual(page._selected_id(), key)
        with patch("desktop_ui.pages.RoundedMenu.exec", lambda menu, pos: menu.actions()[-1]), \
                patch("desktop_ui.dialogs.confirm", return_value=True):
            table._context_menu(point)
        self.assertIsNone(certs.get_certificate(key))
        self.assertEqual(table.rowCount(), 1)

    def test_shortcuts_refresh_and_lock(self):
        self.add()
        window = self.keep(MainWindow("sample"))
        self.assertIsNone(window.tray_icon)
        window.show()
        self.app.processEvents()
        page = window.pages[1]
        QTest.keyClick(window, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        self.app.processEvents()
        self.assertEqual(window.stack.currentIndex(), 1)
        self.assertTrue(page.search.hasFocus())
        with patch.object(page, "add_record") as add:
            QTest.keyClick(window, Qt.Key.Key_N, Qt.KeyboardModifier.ControlModifier)
            add.assert_called_once()
        self.add()
        window._navigate(1)
        self.assertEqual(page.table.rowCount(), 2)
        window.clipboard_guard.copy_sensitive("secret")
        with patch("desktop_ui.window.QApplication.exit") as exit_app:
            QTest.keyClick(window, Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier)
            exit_app.assert_called_once_with(window.RELAUNCH_FOR_LOGIN)
        self.assertEqual(self.app.clipboard().text(), "")

    def test_tray_notification_and_cleanup(self):
        self.add()
        self.add(expiry_date="2001-01-01")
        certs.soft_delete_certificate(self.add())
        with patch("desktop_ui.window.QApplication.platformName", return_value="windows"), \
                patch("desktop_ui.window.QSystemTrayIcon") as tray:
            window = self.keep(MainWindow("sample"))
            icon = tray.return_value
            icon.show.assert_called_once()
            icon.showMessage.assert_called_once()
            self.assertEqual(icon.showMessage.call_args.args[1], "1 份证件已过期，1 份证件已进入提醒期。")
            window.show()
            window.close()
            self.assertFalse(window.isVisible())
            icon.hide.assert_not_called()
            window._cleanup()
            icon.hide.assert_called_once()
            icon.deleteLater.assert_called_once()
