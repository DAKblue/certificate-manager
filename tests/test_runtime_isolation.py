"""Regression checks for portable, EXE-directory data storage."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import app.runtime as runtime
from app.db import connect_db
from desktop_ui.app import _initialize_data


class RuntimeIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt_app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.previous_paths = runtime._configured_paths
        runtime._configured_paths = None

    def tearDown(self):
        runtime._configured_paths = self.previous_paths

    def test_default_runtime_path_is_the_directory_containing_exe(self):
        with tempfile.TemporaryDirectory(prefix="certmanager-portable-") as temporary:
            exe_dir = Path(temporary) / "portable"
            exe_dir.mkdir()
            executable = exe_dir / "证件管家.exe"
            executable.touch()
            local_appdata = Path(temporary) / "unrelated-localappdata"

            with patch.object(runtime.sys, "frozen", True, create=True):
                with patch.object(runtime.sys, "executable", str(executable)):
                    with patch.dict(os.environ, {"LOCALAPPDATA": str(local_appdata)}):
                        paths = runtime.get_runtime_paths()

            self.assertEqual(paths.root, exe_dir.resolve())
            self.assertEqual(paths.database, exe_dir.resolve() / "app.db")
            self.assertEqual(paths.attachments, exe_dir.resolve() / "attachments")
            self.assertEqual(paths.backups, exe_dir.resolve() / "backups")
            self.assertEqual(paths.exports, exe_dir.resolve() / "exports")
            self.assertEqual(paths.logs, exe_dir.resolve() / "logs")
            self.assertFalse(local_appdata.exists())

    def test_onefile_original_argv_path_wins_over_extracted_executable_path(self):
        with tempfile.TemporaryDirectory(prefix="certmanager-onefile-paths-") as temporary:
            original_dir = Path(temporary) / "release"
            extracted_dir = Path(temporary) / "onefile-temp"
            original_dir.mkdir()
            extracted_dir.mkdir()
            original_exe = original_dir / "证件管家.exe"
            extracted_exe = extracted_dir / "证件管家.exe"
            original_exe.touch()
            extracted_exe.touch()

            with patch.object(runtime.sys, "frozen", True, create=True):
                with patch.object(runtime.sys, "executable", str(extracted_exe)):
                    with patch.object(runtime.sys, "argv", [str(original_exe)]):
                        root = runtime.application_directory()

            self.assertEqual(root, original_dir.resolve())

    def test_source_execution_uses_project_root(self):
        with patch.object(runtime.sys, "frozen", False, create=True):
            with patch.object(runtime.sys, "argv", ["desktop_main.py"]):
                root = runtime.application_directory()

        self.assertEqual(root, Path(runtime.__file__).resolve().parents[1])

    def test_desktop_startup_creates_data_beside_exe_and_ignores_other_paths(self):
        with tempfile.TemporaryDirectory(prefix="certmanager-portable-startup-") as temporary:
            base = Path(temporary)
            exe_dir = base / "release"
            exe_dir.mkdir()
            executable = exe_dir / "证件管家.exe"
            executable.touch()

            legacy_instance = base / "unrelated-project" / "instance"
            legacy_instance.mkdir(parents=True)
            legacy_marker = b"unrelated legacy project database"
            legacy_db = legacy_instance / "app.db"
            legacy_db.write_bytes(legacy_marker)

            local_appdata = base / "profile"
            previous_root = local_appdata / "证件管家桌面版"
            previous_root.mkdir(parents=True)
            old_marker = b"previous profile data remains untouched"
            old_db = previous_root / "app.db"
            old_db.write_bytes(old_marker)

            old_cwd = Path.cwd()
            try:
                os.chdir(legacy_instance.parent)
                with patch.object(runtime.sys, "frozen", True, create=True):
                    with patch.object(runtime.sys, "executable", str(executable)):
                        with patch.dict(os.environ, {"LOCALAPPDATA": str(local_appdata)}):
                            paths, lock, diagnostics = _initialize_data()
                try:
                    self.assertEqual(paths.root, exe_dir.resolve())
                    self.assertTrue(paths.database.is_file())
                    self.assertEqual(legacy_db.read_bytes(), legacy_marker)
                    self.assertEqual(old_db.read_bytes(), old_marker)
                    self.assertTrue(paths.attachments.is_dir())
                    self.assertTrue(paths.backups.is_dir())
                    self.assertTrue(paths.exports.is_dir())
                    self.assertTrue(paths.logs.is_dir())
                    self.assertTrue((paths.logs / "application.log").is_file())
                    self.assertTrue((paths.logs / "crash.log").is_file())
                    self.assertEqual(diagnostics.logs, exe_dir.resolve() / "logs")
                    with connect_db(paths.database) as connection:
                        category_count = connection.execute(
                            "SELECT COUNT(*) FROM categories"
                        ).fetchone()[0]
                        account_count = connection.execute(
                            "SELECT COUNT(*) FROM local_account"
                        ).fetchone()[0]
                    self.assertEqual(category_count, 5)
                    self.assertEqual(account_count, 0)
                finally:
                    diagnostics.close()
                    lock.unlock()
            finally:
                os.chdir(old_cwd)


if __name__ == "__main__":
    unittest.main()
