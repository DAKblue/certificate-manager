"""Bounded diagnostics stored exclusively in the configured application directory."""
import faulthandler
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import platform
import sys
import threading
from datetime import datetime, timezone

from PySide6.QtCore import QtMsgType, qInstallMessageHandler, qVersion


class Diagnostics:
    def __init__(self, logs):
        self.logs = Path(logs)
        self.logs.mkdir(parents=True, exist_ok=True)
        self.session_path = self.logs / "session.json"
        self.closed = False
        self.logger = logging.getLogger()
        self.previous_handlers = self.logger.handlers[:]
        self.previous_level = self.logger.level
        self.handler = RotatingFileHandler(
            self.logs / "application.log", maxBytes=2 * 1024 * 1024,
            backupCount=3, encoding="utf-8",
        )
        self.handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s [%(threadName)s] %(message)s"))
        self.logger.handlers = [self.handler]
        self.logger.setLevel(logging.INFO)
        self.fault_file = None
        self.previous_qt = None
        self.previous_thread = threading.excepthook
        self.previous_unraisable = sys.unraisablehook
        try:
            previous = self._read_previous_session()
            if previous.get("status") == "running":
                logging.warning("Previous session did not exit normally; started=%s pid=%s; inspect crash.log",
                                previous.get("started"), previous.get("pid"))
            crash_path = self.logs / "crash.log"
            # Rotate only BEFORE faulthandler owns the descriptor. Runtime rotation
            # would leave the native crash handler writing to the wrong file.
            if crash_path.exists() and crash_path.stat().st_size >= 4 * 1024 * 1024:
                oldest = self.logs / "crash.log.2"
                oldest.unlink(missing_ok=True)
                prior = self.logs / "crash.log.1"
                if prior.exists():
                    prior.replace(oldest)
                crash_path.replace(prior)
            self.fault_file = crash_path.open("a", encoding="utf-8", buffering=1)
            self.started = datetime.now(timezone.utc).isoformat()
            self.fault_file.write(f"\n--- session {self.started} pid={os.getpid()} ---\n")
            self.fault_file.flush()
            faulthandler.enable(file=self.fault_file, all_threads=True)
            self.previous_qt = qInstallMessageHandler(self._qt_message)
            threading.excepthook = self._thread_error
            sys.unraisablehook = self._unraisable_error
            self._write_session("running")
            logging.info("Session started pid=%s Python=%s Qt=%s OS=%s", os.getpid(),
                         platform.python_version(), qVersion(), platform.platform())
        except Exception:
            self.close(clean=False)
            raise

    def _read_previous_session(self):
        try:
            value = json.loads(self.session_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_session(self, status):
        staging = self.logs / "session.json.tmp"
        staging.write_text(json.dumps({"started": getattr(self, "started", ""),
            "updated": datetime.now(timezone.utc).isoformat(), "pid": os.getpid(),
            "status": status}, ensure_ascii=False, indent=2), encoding="utf-8")
        staging.replace(self.session_path)

    def _qt_message(self, kind, context, message):
        # Do not call Qt or show a dialog from its logging callback.
        level = {QtMsgType.QtDebugMsg: logging.DEBUG,
                 QtMsgType.QtInfoMsg: logging.INFO,
                 QtMsgType.QtWarningMsg: logging.WARNING,
                 QtMsgType.QtCriticalMsg: logging.ERROR,
                 QtMsgType.QtFatalMsg: logging.CRITICAL}.get(kind, logging.WARNING)
        logging.log(level, "Qt [%s] %s", context.category or "default", message)
        if kind == QtMsgType.QtFatalMsg and self.fault_file:
            faulthandler.dump_traceback(file=self.fault_file, all_threads=True)

    def _thread_error(self, args):
        logging.critical("Unhandled worker thread exception", exc_info=(
            args.exc_type, args.exc_value, args.exc_traceback))

    def _unraisable_error(self, args):
        logging.error("Unraisable Python exception", exc_info=(
            args.exc_type, args.exc_value, args.exc_traceback))

    def close(self, *, clean=True):
        if self.closed:
            return
        self.closed = True
        try:
            logging.info("Session ended status=%s", "clean" if clean else "failed")
            self._write_session("clean" if clean else "failed")
        except OSError:
            logging.exception("Could not write session exit status")
        finally:
            qInstallMessageHandler(self.previous_qt)
            threading.excepthook = self.previous_thread
            sys.unraisablehook = self.previous_unraisable
            if self.fault_file:
                faulthandler.disable()
                self.fault_file.close()
            self.handler.flush()
            self.logger.handlers = self.previous_handlers
            self.logger.setLevel(self.previous_level)
            self.handler.close()
