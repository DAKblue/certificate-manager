"""Native Windows shell with independently scrollable pages and a shared theme."""
from datetime import date
import logging
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                             QStackedWidget, QScrollArea, QButtonGroup, QMenu)
from app.version import APP_SHORT_NAME, APP_VERSION
from PySide6.QtGui import QKeySequence, QShortcut
from app.services import account_service
from .dialogs import AboutDialog, ChangePasswordDialog
from .pages import DashboardPage, CertificatePage, ReminderPage, CategoryPage, DataPage
from .widgets import GlassFrame, ThemeSwitch, ElidedLabel, label, button, confirm, native_material, RoundedMenu, prepare_window
from .materials import AmbientCanvas
from .icons import create_app_icon, line_icon
from .theme import theme


class MainWindow(QMainWindow):
    RELAUNCH_FOR_LOGIN = 23
    NAMES = ("总览", "我的证件", "到期提醒", "证件分类", "数据管理")
    ICONS = ("overview", "certificates", "reminders", "categories", "data")

    def __init__(self, username):
        super().__init__()
        self._session_exit = False
        self.lock_shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
        self.lock_shortcut.activated.connect(self._relaunch_for_login)
        self.setWindowTitle(f"{APP_SHORT_NAME} {APP_VERSION}")
        self.setWindowIcon(create_app_icon())
        self.setMinimumSize(1040, 680)
        self.resize(1320, 850)
        central = AmbientCanvas(); self.setCentralWidget(central)
        root = QHBoxLayout(central); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        self.sidebar = GlassFrame(); self.sidebar.setObjectName("sidebar"); self.sidebar.setFixedWidth(216)
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.timeout.connect(self._resize_sidebar)
        self._resize_log_timer = QTimer(self)
        self._resize_log_timer.setSingleShot(True)
        self._resize_log_timer.timeout.connect(self._log_window_size)
        side = QVBoxLayout(self.sidebar); side.setContentsMargins(16,24,16,20); side.setSpacing(8)
        brand = QHBoxLayout(); icon = label(); icon.setPixmap(create_app_icon().pixmap(40,40)); brand.addWidget(icon)
        text = QVBoxLayout(); text.setSpacing(3); text.addWidget(label(APP_SHORT_NAME, "section")); text.addWidget(label(APP_VERSION, "muted")); brand.addLayout(text); brand.addStretch()
        side.addLayout(brand); side.addSpacing(28)
        side.addWidget(label("我的空间", "muted")); side.addSpacing(6)
        self.nav_group = QButtonGroup(self); self.nav_buttons = []
        for index, name in enumerate(self.NAMES):
            item = button("  " + name, lambda checked=False, i=index: self._navigate(i), "nav")
            item.setCheckable(True); item.setIconSize(QSize(20,20))
            self.nav_group.addButton(item, index); self.nav_buttons.append(item); side.addWidget(item)
        side.addStretch()
        self.account_button = button("", self._account_menu, "account")
        self.account_button.setFixedHeight(68)
        self.account_button.setToolTip(username)
        self.account_button.setAccessibleName(f"账户 {username}，打开账户菜单")
        account_row = QHBoxLayout(self.account_button); account_row.setContentsMargins(10,10,10,10); account_row.setSpacing(10)
        self.avatar = label(); self.avatar.setFixedSize(28,28)
        names = QVBoxLayout(); names.setSpacing(2)
        self.account_name = ElidedLabel(username); names.addWidget(self.account_name)
        hint = label("本机账户", "muted"); hint.setWordWrap(False); names.addWidget(hint)
        self.account_arrow = label(); self.account_arrow.setFixedSize(16,16)
        account_row.addWidget(self.avatar); account_row.addLayout(names,1); account_row.addWidget(self.account_arrow)
        for child in (self.avatar,self.account_name,hint,self.account_arrow):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        side.addWidget(self.account_button)
        self.username = username
        root.addWidget(self.sidebar)
        right = QVBoxLayout(); right.setContentsMargins(0,0,0,0); right.setSpacing(0)
        top = GlassFrame(); top.setObjectName("topbar"); top.setFixedHeight(64)
        top_row = QHBoxLayout(top); top_row.setContentsMargins(24,8,24,8)
        self.breadcrumb = label("", "muted"); self.breadcrumb.setWordWrap(False)
        top_row.addWidget(self.breadcrumb, 1)
        top_row.addWidget(ThemeSwitch())
        right.addWidget(top)
        self.stack = QStackedWidget(); self.pages = [DashboardPage(), CertificatePage(), ReminderPage(), CategoryPage(), DataPage(on_restore=self._relaunch_for_login)]
        for page in self.pages:
            page.navigate.connect(self._navigate)
            scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            host = QWidget(); host.setObjectName("pageHost")
            contents = QVBoxLayout(host); contents.setContentsMargins(24,24,24,24)
            page.setMaximumWidth(1200)
            contents.addWidget(page, 1)
            if isinstance(page, (CertificatePage, ReminderPage)):
                scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(host); self.stack.addWidget(scroll)
        right.addWidget(self.stack, 1); root.addLayout(right, 1)
        theme().changed.connect(self._theme_changed)
        self._navigate(0)

    def _navigate(self, index, filters=None):
        logging.info("Navigate page=%s", self.NAMES[index])
        self.stack.setCurrentIndex(index); self.nav_buttons[index].setChecked(True)
        self.breadcrumb.setText("个人资料管理  /  " + self.NAMES[index])
        self.pages[index].refresh()
        if index == 1:
            self.pages[index].apply_filter(filters or {})
        self._theme_changed()

    def _theme_changed(self):
        self.avatar.setPixmap(line_icon("user", theme().colors["accent"]).pixmap(28,28))
        self.account_arrow.setPixmap(line_icon("down", theme().colors["muted"]).pixmap(16,16))
        for index, item in enumerate(self.nav_buttons):
            item.setIcon(line_icon(self.ICONS[index], theme().colors["accent"] if item.isChecked() else theme().colors["muted"]))
        if self.isVisible():
            native_material(self)

    def showEvent(self, event):
        super().showEvent(event)
        native_material(self)

    def setVisible(self, visible):
        if visible:
            prepare_window(self)
        super().setVisible(visible)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_resize_timer"):
            self._resize_timer.start(0)
            self._resize_log_timer.start(350)

    def _resize_sidebar(self):
        width = 200 if self.width() < (1120 if self.sidebar.width()==200 else 1100) else 216
        if self.sidebar.width() != width:
            self.sidebar.setFixedWidth(width)

    def _log_window_size(self):
        logging.info("Window resize settled width=%s height=%s page=%s",
                     self.width(), self.height(), self.stack.currentIndex())

    def _account_menu(self):
        menu = RoundedMenu(self)
        menu.setMinimumWidth(self.account_button.width())
        title = menu.addAction(self.username); title.setEnabled(False)
        menu.addSeparator()
        menu.addAction("数据管理", lambda: self._navigate(4))
        menu.addAction("修改密码", self._change_password)
        menu.addAction("锁定应用 (Ctrl+L)", self._relaunch_for_login)
        menu.addAction("关于软件", self._show_about)
        menu.addSeparator(); menu.addAction("退出登录", self._logout)
        anchor = self.account_button.mapToGlobal(self.account_button.rect().topLeft())
        anchor.setY(anchor.y()-menu.sizeHint().height()-8)
        menu.exec(anchor); self.account_button.setFocus()

    def _change_password(self):
        dialog = ChangePasswordDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def _show_about(self):
        dialog = AboutDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def _has_drafts(self):
        return self.pages[3].has_drafts()

    def _logout(self):
        message = "退出后返回登录界面，已保存资料会保留。"
        if self._has_drafts():
            message += "\n分类中有未保存修改，退出会放弃这些草稿。"
        if confirm(self, "退出登录", message, "退出登录"):
            self._relaunch_for_login()

    def closeEvent(self, event):
        if not self._session_exit and self._has_drafts():
            if not confirm(self, "放弃未保存修改？", "分类草稿尚未保存，关闭程序会放弃这些修改。", "放弃并关闭", True):
                event.ignore(); return
        account_service.lock_session()
        event.accept()

    def _relaunch_for_login(self):
        self._session_exit = True
        self.hide()
        account_service.lock_session()
        QApplication.exit(self.RELAUNCH_FOR_LOGIN)
