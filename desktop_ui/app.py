"""Application startup and the single-window event loop."""

import logging
import sys

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from app.db import initialize_database
from app.runtime import application_directory, configure_runtime
from app.services.account_service import account_exists
from .dialogs import LoginDialog
from .theme import APP_STYLE
from .icons import create_app_icon
from .window import MainWindow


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
        return None, None

    try:
        paths = configure_runtime(root)
        logging.basicConfig(
            filename=paths.logs / "application.log",
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(message)s",
            encoding="utf-8",
            force=True,
        )
        logging.info("Desktop app started; data root: %s", paths.root)
        initialize_database(database_path=paths.database)
    except Exception as error:
        if logging.getLogger().handlers:
            logging.exception("Desktop app initialization failed")
        lock.unlock()
        if isinstance(error, OSError):
            raise RuntimeError(
                f"无法在 EXE 所在目录创建或写入应用数据：\n{root}\n"
                f"请检查该目录的写入权限。\n详细信息：{error}"
            ) from error
        raise
    return paths, lock


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("证件管家")
    app.setOrganizationName("CertificateManager")
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(APP_STYLE)
    app.setWindowIcon(create_app_icon())

    try:
        _paths, lock = _initialize_data()
    except Exception as error:
        logging.exception("Application startup failed")
        QMessageBox.critical(None, "启动失败", f"证件管家未能启动：\n{error}")
        return 1
    if lock is None:
        return 0

    try:
        while True:
            first_run = not account_exists()
            auth = LoginDialog(setup=first_run)
            if auth.exec() != auth.DialogCode.Accepted:
                break
            window = MainWindow(auth.username)
            window.show()
            result = app.exec()
            window.close()
            window.deleteLater()
            if result != MainWindow.RELAUNCH_FOR_LOGIN:
                break
    except Exception as error:
        logging.exception("Unhandled desktop application failure")
        QMessageBox.critical(None, "程序错误", f"程序遇到错误并即将退出：\n{error}")
        return 1
    finally:
        lock.unlock()
    return 0