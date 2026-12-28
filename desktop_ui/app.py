"""Application startup and the single-window event loop."""

import logging
import sys

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from app.version import APP_FULL_NAME, APP_SHORT_NAME, APP_VERSION
from app.db import initialize_database
from app.runtime import application_directory, configure_runtime
from app.services.account_service import account_exists
from .dialogs import LoginDialog, RecoveryKeyDialog
from .theme import ThemeManager
from .icons import create_app_icon
from .fonts import load_application_font
from .window import MainWindow
from .diagnostics import Diagnostics


def _initialize_data():
    root = application_directory()
    lock = QLockFile(str(root / "证件管家.lock"))
    lock.setStaleLockTime(30000)
    if not lock.tryLock(100):
        QMessageBox.information(
            None,
            "无法启动证件管家",
            f"程序目录中已有实例运行，或目录无法写入：\n{root}\n请检查目录权限后重试。",
        )
        return None, None, None

    diagnostics = None
    try:
        paths = configure_runtime(root)
        diagnostics = Diagnostics(paths.logs)
        logging.info("Desktop app started; data root: %s", paths.root)
        initialize_database(database_path=paths.database)
    except Exception as error:
        if logging.getLogger().handlers:
            logging.exception("Desktop app initialization failed")
        if diagnostics:
            diagnostics.close(clean=False)
        lock.unlock()
        if isinstance(error, OSError):
            raise RuntimeError(
                f"无法在 EXE 所在目录创建或写入应用数据：\n{root}\n"
                f"请检查该目录的写入权限。\n详细信息：{error}"
            ) from error
        raise
    return paths, lock, diagnostics


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_SHORT_NAME)
    app.setApplicationDisplayName(APP_FULL_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("CertificateManager")
    error_notice_pending = False
    def report_callback_error(error_type, value, traceback):
        nonlocal error_notice_pending
        logging.error("Unhandled UI callback", exc_info=(error_type, value, traceback))
        if error_notice_pending:
            return
        error_notice_pending = True
        def show_notice():
            nonlocal error_notice_pending
            try:
                QMessageBox.warning(app.activeWindow(), "操作未完成",
                    "操作出现异常，详细信息已记录到程序文件夹中的 logs/application.log。")
            finally:
                error_notice_pending = False
        # Never start a nested modal event loop inside paint/resize callbacks.
        QTimer.singleShot(0, show_notice)

    sys.excepthook = report_callback_error

    try:
        _paths, lock, diagnostics = _initialize_data()
    except Exception as error:
        logging.exception("Application startup failed")
        QMessageBox.critical(None, "启动失败", f"证件管家未能启动：\n{error}")
        return 1
    if lock is None:
        return 0

    clean_exit = False
    try:
        app.setStyle("Fusion")
        load_application_font(app)
        app.setWindowIcon(create_app_icon())
        ThemeManager(app)
        while True:
            first_run = not account_exists()
            auth = LoginDialog(setup=first_run)
            accepted = auth.exec() == auth.DialogCode.Accepted
            relaunch_setup = getattr(auth, "relaunch_setup", False)
            username = auth.username
            recovery_key = getattr(auth, "recovery_key", None)
            auth.deleteLater()
            if relaunch_setup:
                continue
            if not accepted:
                break
            if first_run and recovery_key:
                key_dialog = RecoveryKeyDialog(recovery_key, initial=True)
                key_dialog.exec()
                key_dialog.deleteLater()
            window = MainWindow(username)
            window.show()
            result = app.exec()
            window.close()
            window.deleteLater()
            if result != MainWindow.RELAUNCH_FOR_LOGIN:
                break
        clean_exit = True
    except Exception as error:
        logging.exception("Unhandled desktop application failure")
        QMessageBox.critical(None, "程序错误", f"程序遇到错误并即将退出：\n{error}")
        return 1
    finally:
        diagnostics.close(clean=clean_exit)
        lock.unlock()
    return 0
