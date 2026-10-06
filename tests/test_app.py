import csv
import io
import re
import struct
import tempfile
import unittest
import zipfile
import zlib
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from werkzeug.datastructures import FileStorage

import config
from app.web import create_app
from app.db import connect_db
from app.services import attachment_service, backup_service, category_service, data_service
from app.runtime import get_runtime_paths
from app.services.expiry_service import calculate_expiry


def _png_chunk(kind, payload):
    return (
        struct.pack(">I", len(payload))
        + kind
        + payload
        + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
    )


def tiny_png():
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    pixels = zlib.compress(b"\x00\x20\x40\x60")
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", pixels)
        + _png_chunk(b"IEND", b"")
    )


class AppFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="document-manager-test-")
        self.root = Path(self.temp.name)
        self.patches = [
            patch.object(config, "INSTANCE_DIR", self.root / "instance"),
            patch.object(config, "DATABASE_PATH", self.root / "instance" / "app.db"),
            patch.object(config, "ATTACHMENT_DIR", self.root / "instance" / "attachments"),
            patch.object(config, "BACKUP_DIR", self.root / "instance" / "backups"),
        ]
        for item in self.patches:
            item.start()

        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        setup_page = self.client.get("/setup")
        self.client.post(
            "/setup",
            data={
                "_csrf_token": self.csrf(setup_page),
                "username": "test-user",
                "password": "test-password-123",
            },
        )
        login_page = self.client.get("/login")
        self.client.post(
            "/login",
            data={
                "_csrf_token": self.csrf(login_page),
                "username": "test-user",
                "password": "test-password-123",
            },
        )
        self.client.get("/")
        with self.app.app_context():
            with connect_db() as connection:
                self.category_id = connection.execute(
                    "SELECT id FROM categories ORDER BY id LIMIT 1"
                ).fetchone()["id"]

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    @staticmethod
    def csrf(response):
        match = re.search(
            r'name="_csrf_token" value="([^"]+)"',
            response.get_data(as_text=True),
        )
        if not match:
            raise AssertionError("页面没有渲染CSRF令牌")
        return match.group(1)

    def add_certificate(self, name, *, expiry_date=None, number="", category_id=None):
        page = self.client.get("/certificates/new")
        selected_category = category_id if category_id is not None else self.category_id
        data = {
            "_csrf_token": self.csrf(page),
            "name": name,
            "category_id": str(selected_category),
            "certificate_type": "测试证件",
            "number": number,
            "issue_date": "",
            "expiry_kind": "dated",
            "expiry_date": expiry_date or (date.today() + timedelta(days=10)).isoformat(),
            "issuer": "测试机构",
            "reminder_enabled": "1",
            "remind_days": "30",
            "remark": "",
        }
        response = self.client.post(
            "/certificates/new", data=data, follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            with connect_db() as connection:
                row = connection.execute(
                    "SELECT id FROM certificates WHERE name = ?", (name,)
                ).fetchone()
        self.assertIsNotNone(row)
        return row["id"]

    def test_csrf_certificate_search_and_reminders(self):
        blocked = self.client.post("/data/backup")
        self.assertEqual(blocked.status_code, 400)

        certificate_id = self.add_certificate(
            "测试护照", expiry_date=(date.today() + timedelta(days=2)).isoformat()
        )
        detail = self.client.get(f"/certificates/{certificate_id}")
        self.assertIn("紧急", detail.get_data(as_text=True))
        self.assertIn("测试护照", detail.get_data(as_text=True))
        reminders = self.client.get("/reminders")
        self.assertIn("测试护照", reminders.get_data(as_text=True))
        search = self.client.get("/certificates?q=测试护照")
        self.assertIn("测试护照", search.get_data(as_text=True))
        empty_search = self.client.get("/certificates?q=不存在的名称")
        self.assertNotIn("测试护照", empty_search.get_data(as_text=True))

    def test_category_upload_signature_and_attachment_limit(self):
        page = self.client.get("/categories")
        response = self.client.post(
            "/categories",
            data={"_csrf_token": self.csrf(page), "name": "临时分类"},
            follow_redirects=True,
        )
        self.assertIn("临时分类", response.get_data(as_text=True))

        certificate_id = self.add_certificate("附件测试证件")
        bad_page = self.client.get(f"/certificates/{certificate_id}")
        bad = self.client.post(
            f"/attachments/certificate/{certificate_id}",
            data={
                "_csrf_token": self.csrf(bad_page),
                "attachment": (io.BytesIO(tiny_png()), "fake.pdf"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertIn("文件内容与扩展名不匹配", bad.get_data(as_text=True))

        for index in range(5):
            page = self.client.get(f"/certificates/{certificate_id}")
            self.client.post(
                f"/attachments/certificate/{certificate_id}",
                data={
                    "_csrf_token": self.csrf(page),
                    "attachment": (io.BytesIO(tiny_png()), f"photo-{index}.png"),
                },
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        page = self.client.get(f"/certificates/{certificate_id}")
        over_limit = self.client.post(
            f"/attachments/certificate/{certificate_id}",
            data={
                "_csrf_token": self.csrf(page),
                "attachment": (io.BytesIO(tiny_png()), "photo-extra.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertIn("每条证件最多添加5个附件", over_limit.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(len(attachment_service.list_for_certificate(certificate_id)), 5)

    def test_backup_restore_and_reject_traversal_archive(self):
        kept_id = self.add_certificate("恢复后应保留", number="123456789012")
        page = self.client.get(f"/certificates/{kept_id}")
        self.client.post(
            f"/attachments/certificate/{kept_id}",
            data={
                "_csrf_token": self.csrf(page),
                "attachment": (io.BytesIO(tiny_png()), "keep.png"),
            },
            content_type="multipart/form-data",
        )
        page = self.client.get("/data")
        self.client.post(
            "/data/backup",
            data={"_csrf_token": self.csrf(page)},
        )
        with self.app.app_context():
            backup = backup_service.list_backups()[0]

        self.add_certificate("恢复后应消失")
        malformed = io.BytesIO()
        with zipfile.ZipFile(malformed, "w") as archive:
            archive.writestr("../escape.txt", "no")
        malformed.seek(0)
        with self.app.app_context():
            with self.assertRaises(ValueError):
                backup_service.restore_backup(
                    FileStorage(stream=malformed, filename="bad.zip")
                )

        page = self.client.get("/data")
        restored = self.client.post(
            "/data/restore",
            data={
                "_csrf_token": self.csrf(page),
                "backup_file": (io.BytesIO(backup.read_bytes()), backup.name),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(restored.status_code, 302)
        login_page = self.client.get("/login")
        self.client.post(
            "/login",
            data={
                "_csrf_token": self.csrf(login_page),
                "username": "test-user",
                "password": "test-password-123",
            },
        )
        listing = self.client.get("/certificates")
        listing_text = listing.get_data(as_text=True)
        self.assertIn("恢复后应保留", listing_text)
        self.assertNotIn("恢复后应消失", listing_text)
        with self.app.app_context():
            self.assertEqual(len(attachment_service.list_for_certificate(kept_id)), 1)

    def test_csv_formula_masking_and_clear_data(self):
        self.add_certificate("=1+1", number="123456789012")
        exported_csv = data_service.save_csv_export(include_number=True)
        self.assertTrue(exported_csv.is_file())
        response = self.client.get("/data/export.csv")
        rows = list(csv.reader(io.StringIO(response.get_data(as_text=True).lstrip("\ufeff"))))
        data_row = next(row for row in rows[1:] if row[0] == "'=1+1")
        self.assertEqual(data_row[3], "•••• 9012")

        page = self.client.get("/data")
        cleared = self.client.post(
            "/data/clear",
            data={"_csrf_token": self.csrf(page), "confirmation": "清空"},
            follow_redirects=True,
        )
        self.assertIn("清空前备份", cleared.get_data(as_text=True))
        self.assertFalse(exported_csv.exists())
        self.assertEqual(list(get_runtime_paths().exports.iterdir()), [])
        with self.app.app_context():
            with connect_db() as connection:
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM certificates").fetchone()[0],
                    0,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM categories WHERE is_builtin = 0"
                    ).fetchone()[0],
                    0,
                )
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM local_account").fetchone()[0],
                    1,
                )
        with self.app.app_context():
            self.assertTrue(
                any(
                    path.name.startswith("before-clear-")
                    for path in backup_service.list_backups()
                )
            )

    def test_csv_export_file_is_saved_inside_runtime_directory(self):
        path = data_service.save_csv_export()
        second_path = data_service.save_csv_export()
        paths = get_runtime_paths()
        self.assertEqual(path.parent.resolve(), paths.exports.resolve())
        self.assertEqual(second_path.parent.resolve(), paths.exports.resolve())
        self.assertNotEqual(path, second_path)
        self.assertTrue(path.name.startswith("证件清单-"))
        self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_edit_validation_category_restriction_and_delete_cleanup(self):
        categories_page = self.client.get("/categories")
        self.client.post(
            "/categories",
            data={
                "_csrf_token": self.csrf(categories_page),
                "name": "待删除分类",
            },
        )
        with self.app.app_context():
            with connect_db() as connection:
                custom_category_id = connection.execute(
                    "SELECT id FROM categories WHERE name = ?", ("待删除分类",)
                ).fetchone()["id"]

        expiry = date.today() + timedelta(days=20)
        certificate_id = self.add_certificate(
            "待编辑证件",
            expiry_date=expiry.isoformat(),
            category_id=custom_category_id,
        )
        detail_page = self.client.get(f"/certificates/{certificate_id}")
        self.client.post(
            f"/attachments/certificate/{certificate_id}",
            data={
                "_csrf_token": self.csrf(detail_page),
                "attachment": (io.BytesIO(tiny_png()), "delete-me.png"),
            },
            content_type="multipart/form-data",
        )

        category_page = self.client.get("/categories")
        blocked_delete = self.client.post(
            f"/categories/{custom_category_id}/delete",
            data={"_csrf_token": self.csrf(category_page)},
            follow_redirects=True,
        )
        self.assertIn("该分类下有证件，请先选择转入类别", blocked_delete.get_data(as_text=True))

        edit_page = self.client.get(f"/certificates/{certificate_id}/edit")
        invalid = self.client.post(
            f"/certificates/{certificate_id}/edit",
            data={
                "_csrf_token": self.csrf(edit_page),
                "name": "不应保存",
                "category_id": str(custom_category_id),
                "certificate_type": "测试证件",
                "issue_date": (date.today() + timedelta(days=2)).isoformat(),
                "expiry_kind": "dated",
                "expiry_date": (date.today() + timedelta(days=1)).isoformat(),
                "remind_days": "30",
            },
        )
        self.assertEqual(invalid.status_code, 400)
        with self.app.app_context():
            with connect_db() as connection:
                saved_name = connection.execute(
                    "SELECT name FROM certificates WHERE id = ?", (certificate_id,)
                ).fetchone()["name"]
                attachment_path = connection.execute(
                    "SELECT relative_path FROM attachments WHERE certificate_id = ?",
                    (certificate_id,),
                ).fetchone()["relative_path"]
        self.assertEqual(saved_name, "待编辑证件")

        edit_page = self.client.get(f"/certificates/{certificate_id}/edit")
        updated = self.client.post(
            f"/certificates/{certificate_id}/edit",
            data={
                "_csrf_token": self.csrf(edit_page),
                "name": "编辑后证件",
                "category_id": str(custom_category_id),
                "certificate_type": "测试证件",
                "issue_date": "",
                "expiry_kind": "no_expiry",
                "expiry_date": "",
                "remind_days": "30",
                "reminder_enabled": "1",
            },
            follow_redirects=True,
        )
        self.assertIn("编辑后证件", updated.get_data(as_text=True))
        self.assertIn("长期有效", updated.get_data(as_text=True))

        detail_page = self.client.get(f"/certificates/{certificate_id}")
        deleted = self.client.post(
            f"/certificates/{certificate_id}/delete",
            data={"_csrf_token": self.csrf(detail_page)},
            follow_redirects=True,
        )
        self.assertIn("证件及其关联附件已删除", deleted.get_data(as_text=True))
        self.assertFalse((config.ATTACHMENT_DIR / attachment_path).exists())

        categories_page = self.client.get("/categories")
        removed = self.client.post(
            f"/categories/{custom_category_id}/delete",
            data={"_csrf_token": self.csrf(categories_page)},
            follow_redirects=True,
        )
        self.assertNotIn("待删除分类", removed.get_data(as_text=True))

    def test_attachment_selection_is_configured_for_immediate_upload(self):
        certificate_id = self.add_certificate("自动上传证件")
        page = self.client.get(f"/certificates/{certificate_id}")
        markup = page.get_data(as_text=True)
        self.assertIn('data-auto-upload', markup)
        self.assertIn("选择并上传附件", markup)
        self.assertIn("data-upload-status", markup)
        self.assertNotIn(">添加附件</button>", markup)

    def test_rename_builtin_keeps_links_and_does_not_reseed_old_name(self):
        certificate_id = self.add_certificate("预设分类关联证件")
        with self.app.app_context():
            with connect_db() as connection:
                builtin = connection.execute(
                    "SELECT id, name FROM categories WHERE is_builtin = 1 ORDER BY id LIMIT 1"
                ).fetchone()
        old_name = builtin["name"]
        new_name = "我的身份资料"
        page = self.client.get("/categories")
        renamed = self.client.post(
            f"/categories/{builtin['id']}/rename",
            data={"_csrf_token": self.csrf(page), "name": new_name},
            follow_redirects=True,
        )
        self.assertIn("分类名称已更新", renamed.get_data(as_text=True))

        with self.app.app_context():
            with connect_db() as connection:
                saved_category = connection.execute(
                    "SELECT id, name FROM categories WHERE id = ?", (builtin["id"],)
                ).fetchone()
                linked_category_id = connection.execute(
                    "SELECT category_id FROM certificates WHERE id = ?",
                    (certificate_id,),
                ).fetchone()["category_id"]
        self.assertEqual(saved_category["name"], new_name)
        self.assertEqual(linked_category_id, builtin["id"])

        create_app()
        with self.app.app_context():
            with connect_db() as connection:
                names = {
                    row["name"]
                    for row in connection.execute("SELECT name FROM categories")
                }
        self.assertIn(new_name, names)
        self.assertNotIn(old_name, names)

    def test_delete_category_transfers_records_and_keeps_one_category(self):
        page = self.client.get("/categories")
        self.client.post(
            "/categories",
            data={"_csrf_token": self.csrf(page), "name": "待转移分类"},
        )
        with self.app.app_context():
            with connect_db() as connection:
                source_id = connection.execute(
                    "SELECT id FROM categories WHERE name = ?", ("待转移分类",)
                ).fetchone()["id"]
                target_id = connection.execute(
                    "SELECT id FROM categories WHERE is_builtin = 1 ORDER BY id LIMIT 1"
                ).fetchone()["id"]
        certificate_id = self.add_certificate(
            "待转移证件", category_id=source_id
        )

        page = self.client.get("/categories")
        missing_target = self.client.post(
            f"/categories/{source_id}/delete",
            data={"_csrf_token": self.csrf(page)},
            follow_redirects=True,
        )
        self.assertIn("请先选择转入类别", missing_target.get_data(as_text=True))

        page = self.client.get("/categories")
        deleted = self.client.post(
            f"/categories/{source_id}/delete",
            data={
                "_csrf_token": self.csrf(page),
                "target_category_id": str(target_id),
            },
            follow_redirects=True,
        )
        self.assertIn("1 条证件已转入", deleted.get_data(as_text=True))
        with self.app.app_context():
            with connect_db() as connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT category_id FROM certificates WHERE id = ?",
                        (certificate_id,),
                    ).fetchone()["category_id"],
                    target_id,
                )
                self.assertIsNone(
                    connection.execute(
                        "SELECT id FROM categories WHERE id = ?", (source_id,)
                    ).fetchone()
                )
                remaining = connection.execute(
                    "SELECT id FROM categories WHERE id != ?", (target_id,)
                ).fetchall()
            for row in remaining:
                category_service.delete_category(row["id"])

        with self.app.app_context():
            with self.assertRaisesRegex(ValueError, "至少保留一个"):
                category_service.delete_category(target_id)
        create_app()
        with self.app.app_context():
            with connect_db() as connection:
                categories = connection.execute(
                    "SELECT id, name FROM categories"
                ).fetchall()
        self.assertEqual(len(categories), 1)
        self.assertEqual(categories[0]["id"], target_id)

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
                    "dated", (today + timedelta(days=days)).isoformat(), today=today
                )
                self.assertEqual(result["status"], expected)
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
