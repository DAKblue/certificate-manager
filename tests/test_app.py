"""Service regressions with an isolated portable runtime for every test."""

import csv
import io
import stat
import tempfile
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from app import runtime, version
from app.db import connect_db, initialize_database
from app.services import (
    account_service as accounts,
    attachment_service as attachments,
    backup_service as backups,
    category_service as categories,
    certificate_service as certificates,
    data_service,
)
from app.services.expiry_service import calculate_expiry


class MemoryFile:
    def __init__(self, name, data):
        self.filename = name
        self.stream = io.BytesIO(data)

    def save(self, destination):
        Path(destination).write_bytes(self.stream.read())


class VersionTests(unittest.TestCase):
    def test_version_constants(self):
        self.assertEqual(version.APP_FULL_NAME, "证件管家本地电子证件管理系统")
        self.assertEqual(version.APP_SHORT_NAME, "证件管家")
        self.assertEqual(version.APP_VERSION, "V1.0")
        self.assertEqual(version.APP_SEMVER, "1.0.0")
        self.assertEqual(version.COPYRIGHT_HOLDER, "DAKblue")
        self.assertEqual(version.COPYRIGHT_NOTICE, "Copyright (c) 2026 DAKblue")
        self.assertEqual(version.PROJECT_URL, "https://github.com/DAKblue/certificate-manager")


class ServiceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="certificate-test-")
        self.addCleanup(directory.cleanup)
        configured = patch.object(runtime, "_configured_paths", None)
        configured.start()
        self.addCleanup(configured.stop)
        self.paths = runtime.configure_runtime(Path(directory.name))
        initialize_database()
        self.category = categories.list_categories()[0]
        self.form = dict(
            name="测试护照", category_id=self.category["id"], certificate_type="护照",
            expiry_kind="dated", expiry_date=(date.today() + timedelta(days=2)).isoformat(),
            reminder_enabled=True, remind_days="30", number="123456789012",
        )

    def add_certificate(self, **fields):
        return certificates.save_certificate(self.form | fields)

    def test_local_account(self):
        self.assertFalse(accounts.account_exists())
        for name, password in [("ab", "password"), ("sample", "short")]:
            with self.assertRaises(ValueError):
                accounts.create_account(name, password)
        accounts.create_account(" sample ", "password")
        self.assertTrue(accounts.account_exists())
        self.assertEqual(accounts.current_username(), "sample")
        self.assertEqual(accounts.authenticate("sample", "password")["id"], 1)
        self.assertIsNone(accounts.authenticate("other", "password"))
        self.assertIsNone(accounts.authenticate("sample", "incorrect"))
        with self.assertRaisesRegex(ValueError, "已经创建"):
            accounts.create_account("second", "password")

    def test_certificate_crud_and_attachment_cleanup(self):
        key = self.add_certificate()
        item, = certificates.list_certificates()
        self.assertEqual(item["id"], key)
        self.assertEqual(item["name"], "测试护照")
        self.assertEqual(item["status"], "urgent")
        self.assertTrue(item["reminder_due"])
        certificates.save_certificate(self.form | dict(name="已更新", expiry_kind="no_expiry"), key)
        updated = certificates.get_certificate(key)
        self.assertEqual(updated["name"], "已更新")
        self.assertEqual(updated["status_label"], "长期有效")
        self.assertIsNone(updated["expiry_date"])
        self.assertFalse(updated["reminder_enabled"])
        attachments.save_upload(key, MemoryFile("doc.pdf", b"%PDF-1.4"))
        path, = self.paths.attachments.iterdir()
        self.assertFalse(certificates.delete_certificate(key))
        self.assertIsNone(certificates.get_certificate(key))
        self.assertFalse(path.exists())
        self.assertEqual(attachments.list_for_certificate(key), [])

    def test_invalid_edits_leave_record_unchanged(self):
        key = self.add_certificate()
        before = certificates.get_certificate(key)
        for fields in (
            dict(name=" "), dict(name="x" * 121), dict(certificate_type=""),
            dict(category_id=-1), dict(category_id="bad"), dict(expiry_kind="bad"),
            dict(expiry_date=""), dict(expiry_date="2026-02-30"),
            dict(issue_date="2026-05-01", expiry_date="2026-04-30"),
            dict(remind_days=0), dict(remind_days=366), dict(remind_days="abc"),
            dict(remark="x" * 2001),
        ):
            with self.subTest(fields=fields):
                with self.assertRaises(ValueError):
                    certificates.save_certificate(self.form | fields, key)
                self.assertEqual(certificates.get_certificate(key), before)

    def test_builtin_rename_preserves_links_and_seed_state(self):
        key = self.add_certificate()
        categories.rename_category(self.category["id"], "我的身份资料")
        initialize_database()
        item = certificates.get_certificate(key)
        self.assertEqual(item["category_id"], self.category["id"])
        self.assertEqual(item["category_name"], "我的身份资料")
        self.assertNotIn(self.category["name"], [c["name"] for c in categories.list_categories()])

    def test_category_transfer_and_last_category(self):
        categories.add_category("待转移")
        source = next(c["id"] for c in categories.list_categories() if c["name"] == "待转移")
        target = self.category["id"]
        key = self.add_certificate(category_id=source)
        for invalid in (None, source, -1):
            with self.assertRaises(ValueError):
                categories.delete_category(source, invalid)
            self.assertEqual(certificates.get_certificate(key)["category_id"], source)
        self.assertEqual(categories.delete_category(source, target), (1, self.category["name"]))
        self.assertEqual(certificates.get_certificate(key)["category_id"], target)
        self.assertNotIn(source, [c["id"] for c in categories.list_categories()])
        for category in categories.list_categories():
            if category["id"] != target:
                categories.delete_category(category["id"])
        with self.assertRaisesRegex(ValueError, "至少保留一个"):
            categories.delete_category(target)
        initialize_database()
        self.assertEqual([c["id"] for c in categories.list_categories()], [target])

    def test_attachment_signature_duplicates_and_limit(self):
        key = self.add_certificate()
        for name, data in [("fake.pdf", b"\x89PNG\r\n\x1a\n"), ("fake.png", b"%PDF-1.4")]:
            with self.assertRaisesRegex(ValueError, "文件内容与扩展名不匹配"):
                attachments.save_upload(key, MemoryFile(name, data))
        self.assertEqual(list(self.paths.attachments.iterdir()), [])
        def upload(name, data=b"%PDF-1.4"):
            return attachments.save_upload(key, MemoryFile(name, data))

        self.assertTrue(upload("one.pdf"))
        self.assertFalse(upload("one.pdf"))
        self.assertTrue(upload("one.pdf", b"%PDF-1.5"))
        for index in range(3):
            self.assertTrue(upload(f"{index}.pdf"))
        self.assertFalse(upload("one.pdf"))
        with self.assertRaisesRegex(ValueError, "最多添加5个"):
            upload("extra.pdf")
        self.assertEqual(len(attachments.list_for_certificate(key)), 5)
        self.assertEqual(len(list(self.paths.attachments.iterdir())), 5)

    def test_backup_restores_account_records_and_file_contents(self):
        accounts.create_account("sample", "password")
        key = self.add_certificate()
        attachments.save_upload(key, MemoryFile("keep.pdf", b"%PDF-1.4"))
        backup = backups.create_backup()
        self.assertIn(backup, backups.list_backups())
        certificates.delete_certificate(key)
        self.add_certificate(name="恢复后应消失")
        backups.restore_backup(MemoryFile(backup.name, backup.read_bytes()))
        self.assertIsNotNone(accounts.authenticate("sample", "password"))
        item, = certificates.list_certificates()
        self.assertEqual(item["name"], "测试护照")
        self.assertEqual(item["attachment_count"], 1)
        path, = self.paths.attachments.iterdir()
        self.assertTrue(path.read_bytes().startswith(b"CMENC1\x00\x00"))
        record, = attachments.list_for_certificate(item["id"])
        self.assertEqual(attachments.read_attachment_bytes(record["id"])[1], b"%PDF-1.4")

    def test_restore_rejects_traversal_and_symlinks_before_replacement(self):
        key = self.add_certificate()
        link = zipfile.ZipInfo("attachments/link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for member, message in [("../escape.txt", "无效路径"), (link, "符号链接")]:
            with self.subTest(member=member):
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w") as archive:
                    archive.writestr(member, "target")
                with self.assertRaisesRegex(ValueError, message):
                    backups.restore_backup(MemoryFile("bad.zip", stream.getvalue()))
                self.assertEqual(certificates.get_certificate(key)["name"], "测试护照")
                self.assertEqual(list(self.paths.backups.iterdir()), [])

    def test_csv_masking_and_formula_escaping(self):
        self.add_certificate(name="=1+1", issuer="+123", remark="@test", certificate_type="-1")
        row = next(csv.DictReader(io.StringIO(data_service.export_csv().lstrip("\ufeff"))))
        self.assertEqual([row[i] for i in ("证件名称", "类型", "证件编号", "签发机构", "备注")],
                         ["'=1+1", "'-1", "•••• 9012", "'+123", "'@test"])
        path = data_service.save_csv_export(include_number=True)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(next(csv.DictReader(stream))["证件编号"], self.form["number"])

    def test_clear_backs_up_and_retains_account(self):
        accounts.create_account("sample", "password")
        categories.add_category("临时")
        key = self.add_certificate()
        attachments.save_upload(key, MemoryFile("test.pdf", b"%PDF-1.4"))
        data_service.save_csv_export()
        backup = data_service.clear_personal_data()
        self.assertIn(backup, backups.list_backups())
        self.assertTrue(backup.name.startswith("before-clear-"))
        self.assertEqual(list(self.paths.exports.iterdir()), [])
        self.assertEqual(list(self.paths.attachments.iterdir()), [])
        self.assertTrue(all(c["is_builtin"] for c in categories.list_categories()))
        self.assertTrue(accounts.account_exists())
        with connect_db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM certificates").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM attachments").fetchone()[0], 0)

    def test_csv_export_file_is_saved_inside_runtime_directory(self):
        path = data_service.save_csv_export()
        second_path = data_service.save_csv_export()
        paths = runtime.get_runtime_paths()
        self.assertEqual(path.parent.resolve(), paths.exports.resolve())
        self.assertEqual(second_path.parent.resolve(), paths.exports.resolve())
        self.assertNotEqual(path, second_path)
        self.assertTrue(path.name.startswith("证件清单-"))
        self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_expiry_boundaries(self):
        today = date.today()
        cases = {
            -1: "expired",
            0: "urgent",
            30: "urgent",
            31: "upcoming",
            90: "upcoming",
            91: "normal",
        }
        for days, expected in cases.items():
            with self.subTest(days=days):
                result = calculate_expiry(
                    "dated", (today + timedelta(days=days)).isoformat(), today=today, reminder_enabled=True
                )
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["reminder_due"], 0 <= days <= 30)
        self.assertEqual(
            calculate_expiry("no_expiry", None, today=today)["status"],
            "no_expiry",
        )
        self.assertEqual(
            calculate_expiry("unknown", None, today=today)["status"],
            "unknown",
        )


if __name__ == "__main__":
    unittest.main()
