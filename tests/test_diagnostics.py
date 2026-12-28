"""Diagnostics checks; all generated files live under the project build folder."""
import faulthandler
import json
import logging
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

from PySide6.QtCore import qWarning
from desktop_ui.diagnostics import Diagnostics

ROOT = Path(__file__).resolve().parents[1]


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        target = ROOT / "build" / "diagnostics-check"
        target.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=target)
        self.logs = Path(self.temporary.name) / "logs"
        self.diagnostics = None

    def tearDown(self):
        if self.diagnostics:
            self.diagnostics.close()
        self.temporary.cleanup()

    def start(self):
        self.diagnostics = Diagnostics(self.logs)
        return self.diagnostics

    def test_qt_thread_fault_capture_and_clean_exit(self):
        diag = self.start()
        qWarning("synthetic Qt warning")
        def fail():
            raise RuntimeError("synthetic worker failure")
        worker = threading.Thread(target=fail)
        worker.start(); worker.join()
        faulthandler.dump_traceback(file=diag.fault_file, all_threads=True)
        diag.close()
        content = (self.logs / "application.log").read_text(encoding="utf-8")
        self.assertIn("synthetic Qt warning", content)
        self.assertIn("synthetic worker failure", content)
        self.assertIn("test_qt_thread_fault_capture", (self.logs / "crash.log").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(diag.session_path.read_text())["status"], "clean")
        self.assertFalse(faulthandler.is_enabled())

    def test_abrupt_exit_is_detected_on_next_start(self):
        code = "from desktop_ui.diagnostics import Diagnostics; import os, sys; d=Diagnostics(sys.argv[1]); os._exit(7)"
        result = subprocess.run([sys.executable, "-c", code, str(self.logs)], cwd=ROOT,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 7, result.stderr)
        diag = self.start()
        diag.close()
        self.assertIn("Previous session did not exit normally", (self.logs / "application.log").read_text())

    def test_rotation_and_failed_exit(self):
        self.logs.mkdir(parents=True)
        (self.logs / "crash.log").write_bytes(b"x" * (4 * 1024 * 1024))
        diag = self.start()
        self.assertTrue((self.logs / "crash.log.1").exists())
        diag.handler.maxBytes = 500
        for number in range(30):
            logging.info("synthetic bounded logging %s %s", number, "x" * 200)
        diag.close(clean=False)
        self.assertLessEqual(len(list(self.logs.glob("application.log*"))), 4)
        self.assertEqual(json.loads(diag.session_path.read_text())["status"], "failed")


if __name__ == "__main__":
    unittest.main()
