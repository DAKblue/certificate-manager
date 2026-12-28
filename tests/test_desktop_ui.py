"""Focused tests for native UI calculations that are not covered by web-flow tests."""

import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from desktop_ui.pages import CertificatePage, DashboardPage
from desktop_ui.theme import ThemeManager
from app.runtime import configure_runtime
from app.db import initialize_database


class DashboardPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])
        cls.directory = tempfile.TemporaryDirectory()
        paths = configure_runtime(Path(cls.directory.name))
        initialize_database(database_path=paths.database)
        cls.theme = ThemeManager(cls.application)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_upcoming_metric_excludes_expired_and_includes_day_90(self):
        items = [
            {
                "name": "已过期",
                "category_name": "身份与出行",
                "expiry_kind": "dated",
                "expiry_date": "2026-01-01",
                "remaining_days": -1,
                "status": "expired",
                "status_label": "已过期",
                "attachment_count": 0,
            },
            {
                "name": "今天到期",
                "category_name": "身份与出行",
                "expiry_kind": "dated",
                "expiry_date": "2026-10-03",
                "remaining_days": 0,
                "status": "urgent",
                "status_label": "紧急",
                "attachment_count": 1,
            },
            {
                "name": "第90天到期",
                "category_name": "学习与学历",
                "expiry_kind": "dated",
                "expiry_date": "2027-01-01",
                "remaining_days": 90,
                "status": "upcoming",
                "status_label": "即将到期",
                "attachment_count": 0,
            },
            {
                "name": "第91天到期",
                "category_name": "学习与学历",
                "expiry_kind": "dated",
                "expiry_date": "2027-01-02",
                "remaining_days": 91,
                "status": "normal",
                "status_label": "正常",
                "attachment_count": 0,
            },
            {
                "name": "长期有效",
                "category_name": "其他",
                "expiry_kind": "no_expiry",
                "expiry_date": None,
                "remaining_days": None,
                "status": "no_expiry",
                "status_label": "长期有效",
                "attachment_count": 2,
            },
        ]
        for index, item in enumerate(items):
            item.update(id=index + 1, masked_number="****1234", certificate_type="证件")
        with patch("desktop_ui.pages.certificate_service.list_certificates", return_value=items):
            page = DashboardPage()
            page.refresh()

        self.assertEqual([label.text() for label in page.metric_values], ["5", "2", "1", "3"])
        self.assertEqual(page.table.rowCount(), 2)
        page.close()

    def test_certificate_search_includes_issuer(self):
        items = [
            {
                "id": 1,
                "name": "工程证书",
                "category_id": 1,
                "category_name": "资格与技能",
                "certificate_type": "职业资格",
                "number": "AB-1234",
                "issuer": "南昌市住建局",
                "expiry_date": "2027-01-01",
                "status_label": "正常",
                "remaining_days": 90,
                "attachment_count": 0,
                "masked_number": "AB-****",
                "expiry_kind": "dated",
                "status": "normal",
            }
        ]
        with patch("desktop_ui.pages.certificate_service.list_certificates", return_value=items):
            with patch("desktop_ui.pages.category_service.list_categories", return_value=[{"id": 1, "name": "资格与技能"}]):
                page = CertificatePage()
                page.refresh()
                page.search.setText("住建局")

        self.assertEqual(page.table.rowCount(), 1)
        self.assertTrue(page.count_label.text().startswith("1 条证件"))
        page.close()


if __name__ == "__main__":
    unittest.main()
