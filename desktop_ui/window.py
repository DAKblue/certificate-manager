"""Main native window and navigation shell."""

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
    QApplication,
)

from .pages import CategoryPage, CertificatePage, DashboardPage, DataPage, ReminderPage


class MainWindow(QMainWindow):
    RELAUNCH_FOR_LOGIN = 23

    def __init__(self, username):
        super().__init__()
        self.username = username
        self.setWindowTitle("证件管家 · 个人资料管理")
        self.setMinimumSize(1040, 680)
        self.resize(1320, 850)
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.setCentralWidget(root)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(224)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(18, 22, 18, 16)
        sidebar_layout.setSpacing(8)

        brand = QHBoxLayout()
        logo = QLabel("证")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedSize(42, 42)
        logo.setObjectName("BrandLogo")
        title_box = QVBoxLayout()
        title = QLabel("证件管家")
        title.setObjectName("BrandTitle")
        subtitle = QLabel("个人资料管理")
        subtitle.setObjectName("BrandSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        brand.addWidget(logo)
        brand.addSpacing(8)
        brand.addLayout(title_box)
        brand.addStretch(1)
        sidebar_layout.addLayout(brand)
        sidebar_layout.addSpacing(28)

        self.stack = QStackedWidget()
        self.pages = [
            DashboardPage(),
            CertificatePage(),
            ReminderPage(),
            CategoryPage(),
            DataPage(on_restore=self._relaunch_for_login),
        ]
        labels = ["总览", "我的证件", "到期提醒", "证件分类", "数据管理"]
        icons = ["⌂", "▤", "◷", "▦", "⇄"]
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for index, (page, label, icon) in enumerate(zip(self.pages, labels, icons)):
            button = QPushButton(f"{icon}    {label}")
            button.setProperty("navigation", True)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, page_index=index: self._navigate(page_index))
            self.nav_group.addButton(button, index)
            sidebar_layout.addWidget(button)
            self.stack.addWidget(page)
        sidebar_layout.addStretch(1)

        local_card = QFrame()
        local_card.setObjectName("LocalCard")
        local_layout = QVBoxLayout(local_card)
        local_layout.setContentsMargins(13, 11, 13, 11)
        local_status = QLabel("●  本机存储")
        local_status.setObjectName("LocalStatus")
        local_hint = QLabel("资料保存在此设备")
        local_hint.setObjectName("LocalHint")
        local_layout.addWidget(local_status)
        local_layout.addWidget(local_hint)
        sidebar_layout.addWidget(local_card)
        account = QLabel(f"●   {username}\n      本机账户")
        account.setObjectName("AccountLabel")
        account.setMinimumHeight(62)
        sidebar_layout.addWidget(account)
        root_layout.addWidget(sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        topbar = QFrame()
        topbar.setObjectName("Topbar")
        topbar.setFixedHeight(64)
        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(24, 0, 26, 0)
        top_layout.addStretch(1)
        mode = QLabel("●  本机模式")
        mode.setObjectName("ModeBadge")
        date_label = QLabel(date.today().strftime("%Y年%m月%d日"))
        date_label.setObjectName("TodayLabel")
        top_layout.addWidget(mode)
        top_layout.addSpacing(16)
        top_layout.addWidget(date_label)
        content_layout.addWidget(topbar)

        page_host = QWidget()
        page_layout = QVBoxLayout(page_host)
        page_layout.setContentsMargins(28, 24, 28, 22)
        page_layout.addWidget(self.stack, 1)
        content_layout.addWidget(page_host, 1)
        self.setStatusBar(QStatusBar())
        root_layout.addWidget(content, 1)

        self.setStyleSheet("""
            #Sidebar { background: #172A34; }
            #BrandLogo { background: #25877C; color: white; border-radius: 13px; font-size: 17pt; font-weight: 700; }
            #BrandTitle { color: #F4F8F8; font-size: 12pt; font-weight: 700; }
            #BrandSubtitle { color: #9FB2B8; font-size: 9pt; }
            QPushButton[navigation="true"] {
                text-align: left; color: #B8C7CB; background: transparent;
                border: 0; border-radius: 9px; min-height: 44px; padding: 0 12px;
            }
            QPushButton[navigation="true"]:hover { background: #203A43; color: #FFFFFF; }
            QPushButton[navigation="true"]:checked { background: #284641; color: #FFFFFF; border-left: 3px solid #66B5A9; }
            #LocalCard { background: #20343E; border: 1px solid #2B424C; border-radius: 10px; }
            #LocalStatus { color: #E7F0EF; font-weight: 600; }
            #LocalHint, #AccountLabel { color: #9EB2B9; font-size: 9pt; }
            #AccountLabel { border-top: 1px solid #2A3C45; padding: 12px 6px 0; color: #E4ECEE; }
            #Topbar { background: #FFFFFF; border-bottom: 1px solid #E4EAEC; }
            #ModeBadge { color: #397B73; background: #EFF7F5; border: 1px solid #DFEEEB; border-radius: 16px; padding: 7px 12px; }
            #TodayLabel { color: #8A999F; }
        """)
        self.statusBar().showMessage("资料保存在本机。请定期在“数据管理”中创建备份。")
        self.nav_group.button(0).setChecked(True)
        self._navigate(0)

    def _navigate(self, index):
        self.stack.setCurrentIndex(index)
        self.pages[index].refresh()

    def _relaunch_for_login(self):
        QApplication.exit(self.RELAUNCH_FOR_LOGIN)
