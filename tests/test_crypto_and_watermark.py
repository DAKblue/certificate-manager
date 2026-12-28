"""Unit tests for AES-256-GCM envelope encryption, account security, and A4 watermark export."""

import io
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication
from werkzeug.security import generate_password_hash

from app.db import connect_db, initialize_database
from app.runtime import configure_runtime, get_runtime_paths
from app.services import (
    account_service,
    attachment_service,
    category_service,
    certificate_service,
    crypto_service,
)
from app.services.watermark_service import (
    WatermarkConfig,
    compose_watermarked_image,
    export_watermarked_pdf,
    export_watermarked_png,
)
from desktop_ui.dialogs import (
    ChangePasswordDialog,
    ForgotPasswordDialog,
    LoginDialog,
    RecoveryKeyDialog,
    RegenerateRecoveryKeyDialog,
)
from desktop_ui.theme import ThemeManager
from desktop_ui.watermark_dialog import WatermarkExportDialog, decode_image


class _BytesUpload:
    def __init__(self, filename: str, payload: bytes):
        self.filename = filename
        self.stream = io.BytesIO(payload)


def _make_png_bytes(width: int = 160, height: int = 100, color: str = "#2563EB") -> bytes:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    arr = QByteArray()
    buf = QBuffer(arr)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    buf.close()
    return bytes(arr)


class CryptoAndWatermarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cert-s1a-test-")
        self.root = Path(self.temp.name)
        configure_runtime(self.root)
        initialize_database()
        account_service.reset_login_guard()
        crypto_service.clear_session_key()
        ThemeManager(self.app)
        self.category_id = category_service.list_categories()[0]["id"]

    def tearDown(self):
        account_service.reset_login_guard()
        crypto_service.clear_session_key()
        self.temp.cleanup()

    def _sample_form(self, number="110101199001011234", remark="机密备注内容"):
        return {
            "name": "居民身份证",
            "category_id": str(self.category_id),
            "certificate_type": "身份证",
            "number": number,
            "issue_date": "",
            "expiry_kind": "dated",
            "expiry_date": (date.today() + timedelta(days=60)).isoformat(),
            "issuer": "北京市公安局",
            "reminder_enabled": True,
            "remind_days": "30",
            "remark": remark,
        }

    def test_encryption_at_rest_and_change_password_preserves_data(self):
        account_service.create_account("owner", "PassWord123!")
        self.assertTrue(crypto_service.has_session_key())

        cert_id = certificate_service.save_certificate(self._sample_form())
        # Verify raw SQLite columns are encrypted
        with connect_db() as conn:
            raw = conn.execute("SELECT number, remark FROM certificates WHERE id=?", (cert_id,)).fetchone()
        self.assertTrue(raw["number"].startswith("enc:v1:"))
        self.assertTrue(raw["remark"].startswith("enc:v1:"))
        self.assertNotIn("110101199001011234", raw["number"])

        # Upload attachment -> stored encrypted on disk with FILE_MAGIC
        png_bytes = _make_png_bytes()
        saved = attachment_service.save_upload(cert_id, _BytesUpload("front.png", png_bytes))
        self.assertTrue(saved)
        # Duplicate upload with identical plaintext must be detected even though on-disk bytes are encrypted
        dup = attachment_service.save_upload(cert_id, _BytesUpload("front.png", png_bytes))
        self.assertFalse(dup)

        att = attachment_service.list_for_certificate(cert_id)[0]
        stored_meta = attachment_service.get_attachment(att["id"])
        disk_bytes = (get_runtime_paths().attachments / stored_meta["relative_path"]).read_bytes()
        self.assertTrue(crypto_service.is_encrypted_bytes(disk_bytes))

        # Change password -> old password fails, new password unlocks same DEK
        account_service.change_password("PassWord123!", "NewSecret456!")
        account_service.lock_session()
        self.assertFalse(crypto_service.has_session_key())
        self.assertIsNone(account_service.authenticate("owner", "PassWord123!"))
        user = account_service.authenticate("owner", "NewSecret456!")
        self.assertIsNotNone(user)

        loaded = certificate_service.get_certificate(cert_id)
        self.assertEqual(loaded["number"], "110101199001011234")
        self.assertEqual(loaded["remark"], "机密备注内容")
        meta, decrypted = attachment_service.read_attachment_bytes(att["id"])
        self.assertTrue(meta["encrypted"])
        self.assertEqual(decrypted, png_bytes)

    def test_legacy_plaintext_database_and_attachment_migrate_seamlessly(self):
        # Simulate v0 plaintext account & plaintext record & plaintext attachment
        with connect_db() as conn:
            conn.execute(
                "INSERT INTO local_account(id, username, password_hash, encryption_version, created_at) VALUES(1, ?, ?, 0, '2026-01-01T00:00:00')",
                ("legacy", generate_password_hash("LegacyPass123")),
            )
        cert_id = certificate_service.save_certificate(self._sample_form(number="LEGACY-9988", remark="老版本明文"))
        plain_png = _make_png_bytes(color="#10B981")
        attachment_service.save_upload(cert_id, _BytesUpload("legacy.png", plain_png))
        att_id = attachment_service.list_for_certificate(cert_id)[0]["id"]

        # Authenticate triggers transparent v0 -> v1 migration
        self.assertIsNotNone(account_service.authenticate("legacy", "LegacyPass123"))
        with connect_db() as conn:
            acc = conn.execute("SELECT encryption_version FROM local_account WHERE id=1").fetchone()
            raw = conn.execute("SELECT number, remark FROM certificates WHERE id=?", (cert_id,)).fetchone()
        self.assertEqual(acc["encryption_version"], 1)
        self.assertTrue(raw["number"].startswith("enc:v1:"))
        self.assertTrue(raw["remark"].startswith("enc:v1:"))

        loaded = certificate_service.get_certificate(cert_id)
        self.assertEqual(loaded["number"], "LEGACY-9988")
        self.assertEqual(loaded["remark"], "老版本明文")
        meta, data = attachment_service.read_attachment_bytes(att_id)
        self.assertFalse(meta["encrypted"])
        self.assertEqual(data, plain_png)

    def test_login_throttle_blocks_after_five_failures(self):
        account_service.create_account("guarduser", "CorrectPass123")
        account_service.lock_session()
        for _ in range(4):
            self.assertIsNone(account_service.authenticate("guarduser", "WrongPass"))
        with self.assertRaisesRegex(ValueError, "登录尝试次数过多"):
            account_service.authenticate("guarduser", "WrongPass")

    def test_watermark_compose_and_export_png_and_pdf_and_dialogs(self):
        account_service.create_account("wmuser", "WatermarkPass1")
        cert_id = certificate_service.save_certificate(self._sample_form())
        front_bytes = _make_png_bytes(320, 200, "#1D4ED8")
        back_bytes = _make_png_bytes(320, 200, "#0F766E")
        attachment_service.save_upload(cert_id, _BytesUpload("front.png", front_bytes))
        attachment_service.save_upload(cert_id, _BytesUpload("back.png", back_bytes))

        front_img = decode_image(front_bytes)
        back_img = decode_image(back_bytes)
        for mode in ("single", "a4_single", "a4_duplex"):
            cfg = WatermarkConfig(
                text="仅限办理租房签约使用",
                opacity=0.28,
                angle=-30,
                grayscale=(mode == "a4_duplex"),
                layout_mode=mode,
            )
            composed = compose_watermarked_image(front_img, back_img if mode == "a4_duplex" else None, cfg)
            self.assertFalse(composed.isNull())
            if mode != "single":
                self.assertEqual((composed.width(), composed.height()), (1240, 1754))

        png_out = export_watermarked_png(composed, self.root / "exports" / "out.png")
        pdf_out = export_watermarked_pdf(composed, self.root / "exports" / "out.pdf", title="测试复印件")
        self.assertTrue(png_out.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(pdf_out.read_bytes().startswith(b"%PDF-"))

        attachments = attachment_service.list_for_certificate(cert_id)
        for mode in ("light", "dark"):
            self.app.theme_manager.set_mode(mode)
            wm_dlg = WatermarkExportDialog(attachments)
            self.assertFalse(wm_dlg._composed.isNull())
            wm_dlg.deleteLater()
            pwd_dlg = ChangePasswordDialog()
            pwd_dlg.deleteLater()

    def test_recovery_key_reset_preserves_encrypted_data_and_prefills_username(self):
        recovery_key = account_service.create_account("alice", "OriginalPass1!")
        self.assertTrue(account_service.has_recovery_key())
        self.assertEqual(len(recovery_key.replace("-", "")), 24)

        cert_id = certificate_service.save_certificate(self._sample_form(number="REC-8888", remark="恢复验证备注"))
        png_bytes = _make_png_bytes(color="#EF4444")
        attachment_service.save_upload(cert_id, _BytesUpload("id.png", png_bytes))
        att_id = attachment_service.list_for_certificate(cert_id)[0]["id"]

        # Login dialog auto-prefills existing local username
        login = LoginDialog(setup=False)
        self.assertEqual(login.username_edit.text(), "alice")
        self.assertIsNotNone(login.forgot_button)
        login.deleteLater()

        # Lock session and reset password using recovery key (tolerant of lowercase/spaces/no hyphens)
        account_service.lock_session()
        noisy_key = "  " + recovery_key.replace("-", " ").lower() + "  "
        recovered_user = account_service.reset_password_with_recovery_key(noisy_key, "RecoveredPass9!")
        self.assertEqual(recovered_user, "alice")
        self.assertTrue(crypto_service.has_session_key())

        # Data and encrypted attachment remain 100% intact
        loaded = certificate_service.get_certificate(cert_id)
        self.assertEqual(loaded["number"], "REC-8888")
        self.assertEqual(loaded["remark"], "恢复验证备注")
        _, decrypted = attachment_service.read_attachment_bytes(att_id)
        self.assertEqual(decrypted, png_bytes)

        # Old password rejected, new password works
        account_service.lock_session()
        self.assertIsNone(account_service.authenticate("alice", "OriginalPass1!"))
        self.assertIsNotNone(account_service.authenticate("alice", "RecoveredPass9!"))

        # Regenerate recovery key invalidates old key and works with new key
        new_key = account_service.regenerate_recovery_key("RecoveredPass9!")
        self.assertNotEqual(new_key, recovery_key)
        account_service.lock_session()
        with self.assertRaisesRegex(ValueError, "紧急恢复密钥不正确"):
            account_service.reset_password_with_recovery_key(recovery_key, "AnotherPass1!")
        self.assertEqual(
            account_service.reset_password_with_recovery_key(new_key, "FinalPass77!"),
            "alice",
        )

        # Last-resort wipe creates before-reset backup and removes account
        backup_path = account_service.reset_account_and_wipe_data()
        self.assertTrue(backup_path.is_file())
        self.assertFalse(account_service.account_exists())
        self.assertFalse(crypto_service.has_session_key())

        # New dialogs instantiate cleanly in both themes
        for mode in ("light", "dark"):
            self.app.theme_manager.set_mode(mode)
            for dlg in (
                RecoveryKeyDialog(new_key, initial=True),
                ForgotPasswordDialog(),
                RegenerateRecoveryKeyDialog(),
            ):
                dlg.deleteLater()


if __name__ == "__main__":
    unittest.main()
