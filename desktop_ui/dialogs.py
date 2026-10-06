"""Native dialogs for local account setup and certificate workflows."""

import shutil
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.runtime import get_runtime_paths
from app.services import account_service, attachment_service, certificate_service


class LoginDialog(QDialog):
    def __init__(self, *, setup=False, parent=None):
        super().__init__(parent)
        self.setup = setup
        self.username = None
        self.setWindowTitle("创建本机账户" if setup else "登录证件管家")
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        heading = QLabel("创建本机账户" if setup else "欢迎回来")
        heading.setStyleSheet("font-size: 19pt; font-weight: 700; color: #20323D;")
        layout.addWidget(heading)
        subtitle = QLabel("账户只用于保护本机资料，不会连接网络。" if setup else "登录以查看本机证件资料。")
        subtitle.setProperty("muted", True)
        layout.addWidget(subtitle)

        form = QFormLayout()
        self.username_edit = QLineEdit()
        self.username_edit.setMaxLength(40)
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("用户名", self.username_edit)
        form.addRow("密码", self.password_edit)
        self.confirm_edit = None
        if setup:
            self.confirm_edit = QLineEdit()
            self.confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow("确认密码", self.confirm_edit)
        layout.addSpacing(14)
        layout.addLayout(form)
        layout.addSpacing(12)
        buttons = QDialogButtonBox()
        self.submit_button = buttons.addButton(
            "创建账户" if setup else "登录", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.submit_button.setProperty("role", "primary")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self._submit)
        layout.addWidget(buttons)
        self.username_edit.setFocus()

    def _submit(self):
        username = self.username_edit.text().strip()
        password = self.password_edit.text()
        try:
            if self.setup:
                if password != self.confirm_edit.text():
                    raise ValueError("两次输入的密码不一致。")
                account_service.create_account(username, password)
                self.username = username
            else:
                account = account_service.authenticate(username, password)
                if not account:
                    raise ValueError("用户名或密码不正确。")
                self.username = account["username"]
        except ValueError as error:
            QMessageBox.warning(self, "无法继续", str(error))
            return
        self.accept()


class CertificateDialog(QDialog):
    def __init__(self, categories, certificate=None, parent=None):
        super().__init__(parent)
        self.certificate = certificate
        self.setWindowTitle("编辑证件" if certificate else "添加证件")
        self.setMinimumWidth(550)
        root = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(120)
        self.category_combo = QComboBox()
        for category in categories:
            self.category_combo.addItem(category["name"], category["id"])
        self.type_edit = QLineEdit()
        self.type_edit.setMaxLength(80)
        self.number_edit = QLineEdit()
        self.number_edit.setMaxLength(120)
        self.issue_enabled = QCheckBox("填写签发日期")
        self.issue_date = QDateEdit(QDate.currentDate())
        self.issue_date.setCalendarPopup(True)
        self.issue_date.setEnabled(False)
        self.issue_enabled.toggled.connect(self.issue_date.setEnabled)
        issue_row = QHBoxLayout()
        issue_row.addWidget(self.issue_enabled)
        issue_row.addWidget(self.issue_date, 1)
        issue_widget = QWidget()
        issue_widget.setLayout(issue_row)
        self.expiry_kind = QComboBox()
        self.expiry_kind.addItem("有截止日期", "dated")
        self.expiry_kind.addItem("长期有效", "no_expiry")
        self.expiry_kind.addItem("暂不清楚", "unknown")
        self.expiry_date = QDateEdit(QDate.currentDate())
        self.expiry_date.setCalendarPopup(True)
        self.expiry_kind.currentIndexChanged.connect(self._update_expiry_controls)
        expiry_row = QHBoxLayout()
        expiry_row.addWidget(self.expiry_kind)
        expiry_row.addWidget(self.expiry_date, 1)
        expiry_widget = QWidget()
        expiry_widget.setLayout(expiry_row)
        self.issuer_edit = QLineEdit()
        self.issuer_edit.setMaxLength(120)
        self.reminder_enabled = QCheckBox("开启到期提醒")
        self.remind_days = QSpinBox()
        self.remind_days.setRange(1, 365)
        self.remind_days.setSuffix(" 天前")
        self.reminder_enabled.toggled.connect(self._update_reminder_days)
        reminder_row = QHBoxLayout()
        reminder_row.addWidget(self.reminder_enabled)
        reminder_row.addWidget(self.remind_days)
        reminder_row.addStretch(1)
        reminder_widget = QWidget()
        reminder_widget.setLayout(reminder_row)
        self.remark_edit = QTextEdit()
        self.remark_edit.setMaximumHeight(96)
        form.addRow("证件名称", self.name_edit)
        form.addRow("证件分类", self.category_combo)
        form.addRow("证件类型", self.type_edit)
        form.addRow("证件编号", self.number_edit)
        form.addRow("签发日期", issue_widget)
        form.addRow("有效期", expiry_widget)
        form.addRow("签发机构", self.issuer_edit)
        form.addRow("提醒设置", reminder_widget)
        form.addRow("备注", self.remark_edit)
        root.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setProperty("role", "primary")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        if certificate:
            self.name_edit.setText(certificate["name"])
            category_index = self.category_combo.findData(certificate["category_id"])
            if category_index >= 0:
                self.category_combo.setCurrentIndex(category_index)
            self.type_edit.setText(certificate["certificate_type"])
            self.number_edit.setText(certificate["number"] or "")
            if certificate["issue_date"]:
                self.issue_enabled.setChecked(True)
                self.issue_date.setDate(QDate.fromString(certificate["issue_date"], "yyyy-MM-dd"))
            expiry_index = self.expiry_kind.findData(certificate["expiry_kind"])
            self.expiry_kind.setCurrentIndex(max(0, expiry_index))
            if certificate["expiry_date"]:
                self.expiry_date.setDate(QDate.fromString(certificate["expiry_date"], "yyyy-MM-dd"))
            self.issuer_edit.setText(certificate["issuer"] or "")
            self.reminder_enabled.setChecked(bool(certificate["reminder_enabled"]))
            self.remind_days.setValue(certificate["remind_days"])
            self.remark_edit.setPlainText(certificate["remark"] or "")
        self._update_expiry_controls()

    def _update_expiry_controls(self, *_):
        dated = self.expiry_kind.currentData() == "dated"
        self.expiry_date.setEnabled(dated)
        self.reminder_enabled.setEnabled(dated)
        self._update_reminder_days()

    def _update_reminder_days(self, *_):
        self.remind_days.setEnabled(
            self.expiry_kind.currentData() == "dated"
            and self.reminder_enabled.isChecked()
        )

    def _save(self):
        expiry_kind = self.expiry_kind.currentData()
        issue_date = self.issue_date.date().toString("yyyy-MM-dd") if self.issue_enabled.isChecked() else ""
        expiry_date = self.expiry_date.date().toString("yyyy-MM-dd") if expiry_kind == "dated" else ""
        form = {
            "name": self.name_edit.text(),
            "category_id": str(self.category_combo.currentData() or ""),
            "certificate_type": self.type_edit.text(),
            "number": self.number_edit.text(),
            "issue_date": issue_date,
            "expiry_kind": expiry_kind,
            "expiry_date": expiry_date,
            "issuer": self.issuer_edit.text(),
            "reminder_enabled": self.reminder_enabled.isChecked(),
            "remind_days": str(self.remind_days.value()),
            "remark": self.remark_edit.toPlainText(),
        }
        try:
            self.saved_id = certificate_service.save_certificate(
                form, self.certificate["id"] if self.certificate else None
            )
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "证件未保存", str(error))
            return
        self.accept()


class LocalFile:
    """Adapt a selected local path to the small interface used by old services."""

    def __init__(self, path, stream):
        self.path = Path(path)
        self.filename = self.path.name
        self.stream = stream

    def save(self, destination):
        shutil.copyfile(self.path, destination)


class CertificateDetailsDialog(QDialog):
    def __init__(self, certificate_id, parent=None):
        super().__init__(parent)
        self.certificate_id = certificate_id
        self.setWindowTitle("证件详情")
        self.setMinimumSize(620, 490)
        root = QVBoxLayout(self)
        self.heading = QLabel()
        self.heading.setStyleSheet("font-size: 17pt; font-weight: 700;")
        root.addWidget(self.heading)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setProperty("muted", True)
        root.addWidget(self.summary)
        root.addSpacing(10)
        attachment_header = QHBoxLayout()
        attachment_header.addWidget(QLabel("电子附件"))
        attachment_header.addStretch(1)
        self.upload_button = QPushButton("选择并添加附件")
        self.upload_button.setProperty("role", "primary")
        self.upload_button.clicked.connect(self._upload)
        attachment_header.addWidget(self.upload_button)
        root.addLayout(attachment_header)
        self.attachments = QListWidget()
        root.addWidget(self.attachments, 1)
        actions = QHBoxLayout()
        self.open_button = QPushButton("打开附件")
        self.delete_button = QPushButton("删除附件")
        self.delete_button.setProperty("role", "danger")
        close_button = QPushButton("关闭")
        self.open_button.clicked.connect(self._open)
        self.delete_button.clicked.connect(self._delete)
        close_button.clicked.connect(self.accept)
        actions.addWidget(self.open_button)
        actions.addWidget(self.delete_button)
        actions.addStretch(1)
        actions.addWidget(close_button)
        root.addLayout(actions)
        self.refresh()

    def refresh(self):
        certificate = certificate_service.get_certificate(self.certificate_id)
        if not certificate:
            self.heading.setText("该证件已不存在")
            self.summary.clear()
            self.attachments.clear()
            return
        expiry = certificate["expiry_date"] or certificate["status_label"]
        self.heading.setText(certificate["name"])
        self.summary.setText(
            f"分类：{certificate['category_name']}　　类型：{certificate['certificate_type']}\n"
            f"编号：{certificate['masked_number']}　　有效期：{expiry}\n"
            f"签发机构：{certificate['issuer'] or '未填写'}　　备注：{certificate['remark'] or '无'}"
        )
        self.attachments.clear()
        for item in certificate["attachments"]:
            row = QListWidgetItem(f"{item['original_name']}   ·   {item['size_bytes']:,} B")
            row.setData(Qt.ItemDataRole.UserRole, item["id"])
            self.attachments.addItem(row)

    def _selected_id(self):
        item = self.attachments.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _upload(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择并添加附件",
            str(get_runtime_paths().attachments),
            "支持的附件 (*.jpg *.jpeg *.png *.webp *.pdf)",
        )
        if not path:
            return
        try:
            with Path(path).open("rb") as stream:
                attachment_service.save_upload(self.certificate_id, LocalFile(path, stream))
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "附件未添加", str(error))
            return
        self.refresh()
        QMessageBox.information(self, "附件已添加", f"已添加：{Path(path).name}")

    def _open(self):
        attachment_id = self._selected_id()
        if attachment_id is None:
            QMessageBox.information(self, "选择附件", "请先选择一项附件。")
            return
        attachment = attachment_service.get_attachment(attachment_id)
        root = get_runtime_paths().attachments.resolve()
        path = (root / attachment["relative_path"]).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            QMessageBox.warning(self, "无法打开", "附件文件不存在或路径无效。")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _delete(self):
        attachment_id = self._selected_id()
        if attachment_id is None:
            QMessageBox.information(self, "选择附件", "请先选择一项附件。")
            return
        result = QMessageBox.question(self, "删除附件", "确定删除所选附件吗？")
        if result != QMessageBox.StandardButton.Yes:
            return
        try:
            attachment_service.delete_attachment(attachment_id)
        except ValueError as error:
            QMessageBox.warning(self, "附件未删除", str(error))
            return
        self.refresh()
