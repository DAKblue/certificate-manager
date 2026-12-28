"""Native dialogs for local account setup and certificate workflows."""

import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QTemporaryFile, QDate, Qt, QUrl, Signal, QSize, QRectF, QPointF
from PySide6.QtGui import QIcon, QPixmap, QDesktopServices, QImageReader, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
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
    QScrollArea,
    QStackedWidget, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)

from app.version import APP_FULL_NAME, APP_VERSION, COPYRIGHT_NOTICE
from app.runtime import get_runtime_paths
from app.services import account_service, attachment_service, certificate_service, category_service, template_service
from .widgets import ElidedLabel, copy_number, choose_open_files, choose_save_file, show_toast, NativeDialog, ThemeSwitch, BusyDialog, label, button, confirm, FieldGrid, card, ToggleSwitch, DaysStepper, SegmentChoice
from .icons import create_app_icon, line_icon
from .theme import theme
from .watermark_dialog import WatermarkExportDialog, decode_image


class AboutDialog(NativeDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("关于软件")
        self.setWindowIcon(create_app_icon())
        self.resize(540, 400)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 22)
        layout.setSpacing(12)
        layout.addWidget(label(APP_FULL_NAME, "heading"))
        layout.addWidget(label(APP_VERSION, "section"))
        layout.addWidget(label("Python / PySide6 桌面应用，使用 SQLite 本地数据库，附件保存在本机。"))
        layout.addWidget(label("数据目录", "muted"))
        path = label(str(get_runtime_paths().root))
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |
                                     Qt.TextInteractionFlag.TextSelectableByKeyboard)
        layout.addWidget(path)
        layout.addWidget(label(f"{COPYRIGHT_NOTICE} · MIT 许可证"))
        layout.addWidget(label(
            "PySide6 / Qt、Werkzeug、cryptography、Nuitka 和 HarmonyOS Sans SC 字体"
            "分别适用各自的许可证。", "muted"))
        layout.addStretch()
        layout.addWidget(button("关闭", self.accept, "primary"), 0, Qt.AlignmentFlag.AlignRight)


class RecoveryKeyDialog(NativeDialog):
    """Display a 24-character offline emergency recovery key for copying or saving."""

    def __init__(self, recovery_key: str, *, initial: bool = False, parent=None):
        super().__init__(parent)
        self.recovery_key = recovery_key
        self.setWindowTitle("保存紧急恢复密钥" if initial else "新的紧急恢复密钥")
        self.setWindowIcon(create_app_icon())
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        layout.addWidget(label("请妥善保存紧急恢复密钥", "heading"))
        desc = (
            "本软件采用本地加密存储且无云端找回服务。若日后忘记登录密码，可使用下方 24 位紧急恢复密钥零损重设密码并保留全部证件资料。"
            if initial
            else "已生成新的 24 位紧急恢复密钥，旧的恢复密钥同时失效。请立即复制或保存至安全介质。"
        )
        layout.addWidget(label(desc, "muted"))

        key_card, key_layout = card()
        key_layout.setContentsMargins(20, 18, 20, 18)
        key_layout.setSpacing(8)
        key_layout.addWidget(label("24 位紧急恢复密钥（离线凭证）", "fieldLabel"))
        self.key_label = label(recovery_key, "section")
        self.key_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.key_label.setStyleSheet("font-family: Consolas, 'Courier New', monospace; font-size: 18px; letter-spacing: 1px;")
        key_layout.addWidget(self.key_label)
        layout.addWidget(key_card)

        tools = QHBoxLayout()
        tools.setSpacing(10)
        copy_btn = button("复制恢复密钥", self._copy)
        copy_btn.setIcon(line_icon("copy", theme().colors["accent"]))
        save_btn = button("导出恢复凭证 (.txt)…", self._save_file)
        tools.addWidget(copy_btn)
        tools.addWidget(save_btn)
        tools.addStretch()
        layout.addLayout(tools)

        self.feedback = label("", "notice")
        self.feedback.hide()
        layout.addWidget(self.feedback)

        layout.addWidget(label("提示：此密钥仅展示这一次，请勿与加密数据库存放在同一公开位置。", "muted"))
        done_btn = button("我已妥善保存，进入应用" if initial else "我已妥善保存", self.accept, "primary")
        done_btn.setDefault(True)
        layout.addWidget(done_btn, 0, Qt.AlignmentFlag.AlignRight)

    def _copy(self):
        QApplication.clipboard().setText(self.recovery_key)
        self.feedback.setText("已复制到剪贴板，请尽快粘贴至离线备忘或打印保管。")
        self.feedback.show()
        show_toast(self, "紧急恢复密钥已复制")

    def _save_file(self):
        default_name = f"证件管家-紧急恢复密钥-{date.today().isoformat()}.txt"
        chosen = choose_save_file(
            self,
            "保存紧急恢复密钥凭证",
            str(get_runtime_paths().exports),
            "文本文件 (*.txt)",
            default_name,
        )
        if not chosen:
            return
        path = Path(chosen)
        if path.suffix.lower() != ".txt":
            path = path.with_suffix(".txt")
        content = (
            f"{APP_FULL_NAME}（{APP_VERSION}）紧急恢复密钥凭证\n"
            f"生成日期：{date.today().isoformat()}\n"
            f"本机账户：{account_service.current_username() or ''}\n"
            f"紧急恢复密钥：{self.recovery_key}\n\n"
            "使用说明：若忘记登录密码，在登录界面点击「忘记密码？」，输入上述 24 位密钥即可重设密码并保留全部证件与加密附件。\n"
            "安全提示：请妥善离线保管此凭证，切勿随意转发他人。\n"
        )
        try:
            path.write_text(content, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "保存失败", f"无法写入恢复凭证文件：\n{exc}")
            return
        self.feedback.setText(f"恢复凭证已保存至：{path}")
        self.feedback.show()


class RegenerateRecoveryKeyDialog(NativeDialog):
    """Verify current password before generating a fresh emergency recovery key."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.recovery_key = None
        self.setWindowTitle("紧急恢复密钥")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        layout.addWidget(label("生成新的紧急恢复密钥", "heading"))
        has_key = account_service.has_recovery_key()
        tip = (
            "生成新密钥后，此前保存的旧恢复密钥将立即失效。"
            if has_key
            else "当前账户尚未配置紧急恢复密钥（例如从旧版本升级而来），建议立即生成并离线保管。"
        )
        layout.addWidget(label(tip, "muted"))
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("输入当前登录密码以验证身份")
        action = self.password_edit.addAction(
            line_icon("eye", theme().colors["muted"]), QLineEdit.ActionPosition.TrailingPosition
        )
        action.setCheckable(True)
        action.setText("显示密码")
        action.toggled.connect(lambda visible, f=self.password_edit, a=action: LoginDialog._toggle_password(self, f, a, visible))
        form.addRow("当前密码", self.password_edit)
        layout.addLayout(form)
        self.error_label = label("", "error")
        self.error_label.hide()
        layout.addWidget(self.error_label)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("取消", self.reject))
        submit = button("验证并生成密钥", self._submit, "primary")
        submit.setDefault(True)
        row.addWidget(submit)
        layout.addLayout(row)
        self.password_edit.setFocus()

    def _submit(self):
        pwd = self.password_edit.text()
        self.error_label.hide()
        key, error = BusyDialog(self, "正在生成恢复密钥", lambda: account_service.regenerate_recovery_key(pwd)).execute()
        if error:
            self.error_label.setText(error)
            self.error_label.show()
            return
        self.recovery_key = key
        self.password_edit.clear()
        self.accept()


class ForgotPasswordDialog(NativeDialog):
    """Offline password reset via 24-char recovery key, plus last-resort wipe & recreate."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = None  # "recovered" or "wiped"
        self.username = None
        self.setWindowTitle("找回或重置密码")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        layout.addWidget(label("忘记登录密码？", "heading"))
        current = account_service.current_username()
        prefix = f"当前本机账户：{current}。" if current else ""
        layout.addWidget(label(f"{prefix}本软件无云端账号体系，请通过离线恢复密钥重置密码。", "muted"))

        recover_card, rl = card()
        rl.addWidget(label("方式一：使用 24 位紧急恢复密钥重设（保留全部数据）", "section"))
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setSpacing(10)
        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("XXXX-XXXX-XXXX-XXXX-XXXX-XXXX（忽略大小写与连字符）")
        self.new_edit = QLineEdit()
        self.new_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_edit.setPlaceholderText("至少 8 个字符")
        self.confirm_edit = QLineEdit()
        self.confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_edit.setPlaceholderText("再次输入新密码")
        for field in (self.new_edit, self.confirm_edit):
            action = field.addAction(
                line_icon("eye", theme().colors["muted"]), QLineEdit.ActionPosition.TrailingPosition
            )
            action.setCheckable(True)
            action.setText("显示密码")
            action.toggled.connect(lambda visible, f=field, a=action: LoginDialog._toggle_password(self, f, a, visible))
        form.addRow("紧急恢复密钥", self.key_edit)
        form.addRow("新密码", self.new_edit)
        form.addRow("确认新密码", self.confirm_edit)
        rl.addLayout(form)
        self.error_label = label("", "error")
        self.error_label.hide()
        rl.addWidget(self.error_label)
        recover_btn = button("验证恢复密钥并重设密码", self._recover, "primary")
        recover_btn.setDefault(True)
        rl.addWidget(recover_btn, 0, Qt.AlignmentFlag.AlignRight)
        layout.addWidget(recover_card)

        wipe_card, wl = card()
        wl.addWidget(label("方式二：若密码与恢复密钥均已遗失", "section"))
        wl.addWidget(label("可清空当前数据并重新创建本机账户。清空前会自动在 backups/ 目录保留一份 before-reset 快照。", "muted"))
        wipe_btn = button("清空数据并重建账户…", self._wipe, "danger")
        wl.addWidget(wipe_btn, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(wipe_card)

        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(button("返回登录", self.reject))
        layout.addLayout(footer)
        self.key_edit.setFocus()

    def _recover(self):
        self.error_label.hide()
        key = self.key_edit.text()
        new_pwd = self.new_edit.text()
        if new_pwd != self.confirm_edit.text():
            self.error_label.setText("两次输入的新密码不一致。")
            self.error_label.show()
            return
        username, error = BusyDialog(
            self, "正在验证恢复密钥", lambda: account_service.reset_password_with_recovery_key(key, new_pwd)
        ).execute()
        if error:
            self.error_label.setText(error)
            self.error_label.show()
            return
        self.mode = "recovered"
        self.username = username
        self.new_edit.clear()
        self.confirm_edit.clear()
        self.accept()

    def _wipe(self):
        if not confirm(
            self,
            "确认清空数据并重建账户？",
            "此操作将清除当前证件、附件与账户记录，并返回首次建号界面。\n操作前会自动在 backups/ 中保存一份加密快照（before-reset）。",
            "确认清空并重建",
            True,
        ):
            return
        backup_path, error = BusyDialog(
            self, "正在备份并重置本机账户", account_service.reset_account_and_wipe_data
        ).execute()
        if error:
            self.error_label.setText(error)
            self.error_label.show()
            return
        QMessageBox.information(
            self,
            "账户已重置",
            f"原资料已归档至备份文件：\n{backup_path}\n\n现在可以创建全新的本机账户。",
        )
        self.mode = "wiped"
        self.accept()


class LoginDialog(NativeDialog):
    def __init__(self, *, setup=False, parent=None):
        super().__init__(parent)
        self.setup = setup
        self.username = None
        self.recovery_key = None
        self.relaunch_setup = False
        self.setWindowTitle("创建本机账户" if setup else "登录证件管家")
        self.setFixedWidth(480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 30)
        layout.setSpacing(16)
        top = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(create_app_icon().pixmap(48, 48))
        top.addWidget(icon)
        top.addStretch()
        top.addWidget(ThemeSwitch())
        layout.addLayout(top)
        layout.addSpacing(12)
        heading = label("创建本机账户" if setup else "欢迎回来", "heading")
        layout.addWidget(heading)
        subtitle = label("设置一个账户，开始整理你的证件。" if setup else "登录证件管家，重要资料尽在掌握。")
        subtitle.setProperty("muted", True)
        layout.addWidget(subtitle)

        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setSpacing(10)
        self.username_edit = QLineEdit()
        self.username_edit.setMaxLength(40)
        self.username_edit.setPlaceholderText("3–40 个字符" if setup else "输入用户名")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("至少 8 个字符" if setup else "输入密码")
        form.addRow("用户名", self.username_edit)
        form.addRow("密码", self.password_edit)
        self.confirm_edit = None
        if setup:
            self.confirm_edit = QLineEdit()
            self.confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow("确认密码", self.confirm_edit)
        layout.addSpacing(14)
        layout.addLayout(form)
        self._password_actions = []
        for field in (self.password_edit, self.confirm_edit):
            if field is None: continue
            action = field.addAction(line_icon("eye", theme().colors["muted"]), QLineEdit.ActionPosition.TrailingPosition)
            action.setText("显示密码"); action.setToolTip("显示密码"); action.setCheckable(True)
            action.toggled.connect(lambda visible, f=field, a=action: self._toggle_password(f,a,visible))
            self._password_actions.append(action)
        theme().changed.connect(self._password_icons)
        self.error_label = label("", "error")
        self.error_label.hide()
        layout.addWidget(self.error_label)
        self.submit_button = button("创建账户并进入" if setup else "登录", self._submit, "primary")
        self.submit_button.setDefault(True)
        layout.addWidget(self.submit_button)
        self.forgot_button = None
        if not setup:
            forgot_row = QHBoxLayout()
            forgot_row.setContentsMargins(0, 0, 0, 0)
            forgot_row.addStretch()
            self.forgot_button = button("忘记密码？", self._forgot_password, "quiet")
            forgot_row.addWidget(self.forgot_button)
            layout.addLayout(forgot_row)
        layout.addWidget(label("本机账户 · 数据保存在程序所在文件夹\n编号、备注和新增附件加密保存，请妥善保管密码与恢复密钥。", "muted"))
        if not setup:
            existing_user = account_service.current_username()
            if existing_user:
                self.username_edit.setText(existing_user)
                self.password_edit.setFocus()
            else:
                self.username_edit.setFocus()
        else:
            self.username_edit.setFocus()

    def _forgot_password(self):
        dialog = ForgotPasswordDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if dialog.mode == "recovered":
                self.username = dialog.username
                self.password_edit.clear()
                self.accept()
            elif dialog.mode == "wiped":
                self.relaunch_setup = True
                self.reject()
        dialog.deleteLater()

    def _password_icons(self):
        for action in self._password_actions:
            action.setIcon(line_icon("eye",theme().colors["muted"]))

    def _toggle_password(self, field, action, visible):
        cursor = field.cursorPosition()
        field.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        field.setCursorPosition(cursor)
        action.setToolTip("隐藏密码" if visible else "显示密码")
        action.setText("隐藏密码" if visible else "显示密码")

    def _show_password(self, visible):
        mode = QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        self.password_edit.setEchoMode(mode)
        if self.confirm_edit:
            self.confirm_edit.setEchoMode(mode)

    def _submit(self):
        username = self.username_edit.text().strip()
        password = self.password_edit.text()
        self.error_label.hide()
        if self.setup and password != self.confirm_edit.text():
            self.error_label.setText("两次输入的密码不一致。")
            self.error_label.show()
            return

        def authenticate():
            if self.setup:
                key = account_service.create_account(username, password)
                return username, key
            else:
                account = account_service.authenticate(username, password)
                if not account:
                    raise ValueError("用户名或密码不正确。")
                return account["username"], None

        value, error = BusyDialog(self, "正在创建账户" if self.setup else "正在登录", authenticate).execute()
        if error:
            self.error_label.setText(error)
            self.error_label.show()
            return
        self.username, self.recovery_key = value
        self.password_edit.clear()
        if self.confirm_edit: self.confirm_edit.clear()
        self.accept()


class ChangePasswordDialog(NativeDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("修改密码")
        self.setMinimumWidth(450)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        layout.addWidget(label("修改本机账户密码", "heading"))
        layout.addWidget(label("修改前创建的备份仍需使用当时的密码登录。", "muted"))
        form = QFormLayout()
        layout.addLayout(form)
        self.current_edit, self.new_edit, self.confirm_edit = QLineEdit(), QLineEdit(), QLineEdit()
        self.new_edit.setPlaceholderText("至少 8 个字符")
        for title, field in (("当前密码", self.current_edit), ("新密码", self.new_edit),
                             ("确认新密码", self.confirm_edit)):
            field.setEchoMode(QLineEdit.EchoMode.Password)
            action = field.addAction(line_icon("eye", theme().colors["muted"]),
                                     QLineEdit.ActionPosition.TrailingPosition)
            action.setCheckable(True)
            action.setText("显示密码")
            action.toggled.connect(lambda visible, f=field, a=action:
                                   LoginDialog._toggle_password(self, f, a, visible))
            form.addRow(title, field)
        self.error_label = label("", "error")
        self.error_label.hide()
        layout.addWidget(self.error_label)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("取消", self.reject))
        submit = button("修改密码", self._submit, "primary")
        submit.setDefault(True)
        actions.addWidget(submit)
        layout.addLayout(actions)

    def _submit(self):
        current, new = self.current_edit.text(), self.new_edit.text()
        if new != self.confirm_edit.text():
            error = "两次输入的新密码不一致。"
        else:
            _, error = BusyDialog(self, "正在修改密码",
                                  lambda: account_service.change_password(current, new)).execute()
        if error:
            self.error_label.setText(error)
            self.error_label.show()
            return
        self.accept()

    def done(self, result):
        for field in (self.current_edit, self.new_edit, self.confirm_edit):
            field.clear()
        super().done(result)


class CertificateDialog(NativeDialog):
    def __init__(self, categories, certificate=None, parent=None):
        super().__init__(parent)
        self.certificate = certificate
        self._initial_draft = None
        self.setWindowTitle("编辑证件" if certificate else "添加证件")
        self.setMinimumWidth(600)
        self.resize(720, 760)
        self.pending_paths = []
        self.uploaded_count = 0
        self.upload_errors = []
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 16, 22, 16)
        root.setSpacing(8)
        root.addWidget(label("编辑证件" if certificate else "添加新证件", "heading"))
        root.addWidget(label("带 * 的项目必填。电子附件可在详情页管理。", "muted"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        form = QVBoxLayout(content)
        form.setContentsMargins(0, 0, 8, 0)
        form.setSpacing(10)
        self.categories = categories
        if not certificate:
            templates = QHBoxLayout()
            templates.addWidget(label("常用证件模板", "fieldLabel"))
            self.template_combo = QComboBox()
            self.template_combo.setAccessibleName("常用证件模板")
            self.template_combo.addItem("选择模板自动填写")
            for template in template_service.list_templates():
                self.template_combo.addItem(template["label"], template)
            self.template_combo.currentIndexChanged.connect(self._apply_template)
            templates.addWidget(self.template_combo, 1)
            form.addLayout(templates)
        self.form_sections = []
        for section_title in ("基本信息", "有效期与提醒", "其他信息"):
            section, section_layout = card()
            section_layout.setContentsMargins(16, 10, 16, 12)
            section_layout.setSpacing(6)
            section_layout.addWidget(label(section_title, "section"))
            fields = QGridLayout(); fields.setHorizontalSpacing(16); fields.setVerticalSpacing(6)
            fields.setColumnStretch(0, 1); fields.setColumnStretch(1, 1)
            section_layout.addLayout(fields)
            self.form_sections.append(fields); form.addWidget(section)
        if not certificate:
            files, layout = card()
            layout.setContentsMargins(16, 10, 16, 12)
            layout.setSpacing(6)
            actions = QHBoxLayout()
            actions.addWidget(label("附加电子文件（可选）", "section"), 1)
            actions.addWidget(button("选择文件", self._choose_files))
            self.remove_file = button("移除", self._remove_file, "quiet")
            self.remove_file.setEnabled(False)
            actions.addWidget(self.remove_file)
            layout.addLayout(actions)
            self.file_list = AttachmentList()
            self.file_list.setObjectName("pendingFiles")
            self.file_list.setFixedHeight(112)
            self.drop_hint = label("拖放文件到这里，或点击上方「选择文件」", "muted")
            self.drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.drop_hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            QVBoxLayout(self.file_list.viewport()).addWidget(self.drop_hint)
            self.file_list.setAccessibleName("待保存附件，拖入文件后随证件保存")
            self.file_list.files_dropped.connect(self._queue_files)
            self.file_list.currentRowChanged.connect(lambda row: self.remove_file.setEnabled(row >= 0))
            layout.addWidget(self.file_list)
            self.file_hint = label("拖入 JPG、PNG、WEBP 或 PDF，每项最多 10 MB，共 5 项。", "muted")
            layout.addWidget(self.file_hint)
            form.addWidget(files)
        form.addStretch()
        scroll.setWidget(content)
        content.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        self.form_scroll = scroll
        self.field_errors = {}
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(120)
        self.holder_combo = QComboBox()
        self.holder_combo.setEditable(True)
        self.holder_combo.lineEdit().setMaxLength(40)
        holders = ["本人", "配偶", "父亲", "母亲", "子女", *certificate_service.list_holders()]
        self.holder_combo.addItems(list(dict.fromkeys(holders)))
        if certificate:
            self.holder_combo.setCurrentText(certificate.get("holder_name", "本人"))
        self.category_combo = QComboBox()
        for category in categories:
            self.category_combo.addItem(category["name"], category["id"])
        self.type_edit = QLineEdit()
        self.type_edit.setMaxLength(80)
        self.number_edit = QLineEdit()
        self.number_edit.setMaxLength(120)
        self.issue_enabled = ToggleSwitch("填写签发日期")
        self.issue_date = QDateEdit(QDate.currentDate())
        self.issue_date.setCalendarPopup(True)
        self.issue_date.setEnabled(False)
        self.issue_enabled.toggled.connect(self.issue_date.setEnabled)
        issue_row = QHBoxLayout()
        issue_row.addWidget(label("填写签发日期"))

        issue_row.addWidget(self.issue_enabled)
        issue_widget = QWidget()
        issue_layout = QHBoxLayout(issue_widget)
        issue_layout.setContentsMargins(0, 0, 0, 0)
        issue_layout.setSpacing(8)
        issue_layout.addLayout(issue_row)
        issue_layout.addStretch()
        issue_layout.addWidget(self.issue_date, 1)
        self.issue_date.setToolTip("开启填写签发日期后可修改；关闭时不会保存该日期")
        self.expiry_kind = SegmentChoice()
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
        self.reminder_enabled = ToggleSwitch("开启到期提醒")
        self.days_stepper = DaysStepper()
        self.remind_days = self.days_stepper.spin
        self.reminder_enabled.setChecked(True)
        self.reminder_enabled.toggled.connect(self._update_reminder_days)
        reminder_row = QHBoxLayout()
        reminder_row.addWidget(label("到期前提醒"))
        reminder_row.addWidget(self.reminder_enabled)
        reminder_row.addStretch(1)
        reminder_row.addWidget(self.days_stepper)
        reminder_row.addWidget(label("天", "muted"))
        reminder_widget = QWidget()
        reminder_widget.setLayout(reminder_row)
        self.remark_edit = QTextEdit()
        self.remark_edit.setMaximumHeight(96)
        def add_field(grid, row, column, title, control, span=1):
            field = QVBoxLayout(); field.setSpacing(3)
            caption = label(title, "fieldLabel"); caption.setBuddy(control)
            control.setAccessibleName(title)
            field.addWidget(caption); field.addWidget(control)
            error = label("", "error"); error.hide(); field.addWidget(error)
            self.field_errors[control] = error
            grid.addLayout(field, row, column, 1, span)
        basic, validity, other = self.form_sections
        add_field(basic, 0, 0, "证件名称 *", self.name_edit)
        add_field(basic, 0, 1, "持有人", self.holder_combo)
        add_field(basic, 1, 0, "证件分类 *", self.category_combo)
        add_field(basic, 1, 1, "证件类型 *", self.type_edit)
        add_field(basic, 2, 0, "证件编号", self.number_edit, 2)
        validity.addWidget(issue_widget, 0, 0, 1, 2)
        validity.addWidget(expiry_widget, 1, 0, 1, 2)
        validity.addWidget(reminder_widget, 2, 0, 1, 2)
        self.expiry_kind.setAccessibleName("有效期")
        self.expiry_date.setAccessibleName("截止日期")
        self.issue_date.setAccessibleName("签发日期")
        add_field(other, 0, 0, "签发机构", self.issuer_edit, 2)
        add_field(other, 1, 0, "备注", self.remark_edit, 2)
        for row in (issue_row, expiry_row, reminder_row):
            row.setContentsMargins(0, 0, 0, 0)
        self.name_edit.setPlaceholderText("例如：机动车驾驶证")
        self.type_edit.setPlaceholderText("例如：C1")
        self.issue_date.setDisplayFormat("yyyy-MM-dd")
        self.expiry_date.setDisplayFormat("yyyy-MM-dd")
        root.addWidget(scroll, 1)
        self.error_label = label("", "error")
        self.error_label.hide()
        root.addWidget(self.error_label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存证件")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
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
        self._initial_draft = self._draft()

    def _choose_files(self):
        paths = choose_open_files(self, "选择电子文件", str(get_runtime_paths().attachments),
                                  "支持的附件 (*.jpg *.jpeg *.png *.webp *.pdf)")
        if paths:
            self._queue_files(paths)

    def _queue_files(self, paths):
        problems = []
        for raw in paths:
            path = Path(raw)
            if path in self.pending_paths:
                continue
            if len(self.pending_paths) >= 5:
                problems.append("最多添加 5 项附件。")
                break
            try:
                if path.suffix.lower() not in attachment_service.ALLOWED_EXTENSIONS or not path.is_file():
                    raise ValueError("请选择 JPG、PNG、WEBP 或 PDF 文件。")
                size = path.stat().st_size
                if not 0 < size <= 10 * 1024 * 1024:
                    raise ValueError("文件为空或超过 10 MB。")
            except (OSError, ValueError) as exc:
                problems.append(f"{path.name}：{exc}")
                continue
            self.pending_paths.append(path)
            self.drop_hint.hide()
            self.file_list.addItem(f"{path.name}   ·   {format_file_size(size)}")
            self.file_list.setCurrentRow(len(self.pending_paths) - 1)
        self.file_hint.setText("；".join(problems) or f"已选 {len(self.pending_paths)} / 5 项，保存证件时一起添加。")

    def _remove_file(self):
        row = self.file_list.currentRow()
        if row >= 0:
            self.pending_paths.pop(row)
            self.file_list.takeItem(row)
            self.drop_hint.setVisible(not self.pending_paths)
            self.file_hint.setText(f"已选 {len(self.pending_paths)} / 5 项，可继续拖入图片或 PDF。")

    def _apply_template(self, index):
        template = self.template_combo.itemData(index)
        if not template:
            return
        self.name_edit.setText(template["name"])
        category_id = template_service.resolve_template_category(template, self.categories)
        self.category_combo.setCurrentIndex(self.category_combo.findData(category_id))
        self.type_edit.setText(template["certificate_type"])
        self.expiry_kind.setCurrentIndex(self.expiry_kind.findData(template["expiry_kind"]))
        self.remind_days.setValue(template["remind_days"])
        self.issuer_edit.setPlaceholderText(template["issuer_placeholder"])

    def _draft(self):
        return (tuple(self.pending_paths), self.name_edit.text(), self.holder_combo.currentText(), self.category_combo.currentData(), self.type_edit.text(),
                self.number_edit.text(), self.issue_enabled.isChecked(), self.issue_date.date().toString("yyyy-MM-dd"),
                self.expiry_kind.currentData(), self.expiry_date.date().toString("yyyy-MM-dd"),
                self.reminder_enabled.isChecked(), self.remind_days.value(), self.issuer_edit.text(), self.remark_edit.toPlainText())

    def reject(self):
        if self._initial_draft is not None and self._draft() != self._initial_draft:
            if not confirm(self, "放弃未保存修改？", "当前填写内容尚未保存。返回可继续编辑。", "放弃修改", True):
                return
        super().reject()

    def closeEvent(self, event):
        event.ignore(); self.reject()

    def _update_expiry_controls(self, *_):
        dated = self.expiry_kind.currentData() == "dated"
        self.expiry_date.setEnabled(dated)
        self.expiry_date.setToolTip("有截止日期时填写；长期有效或暂不清楚时不保存此日期")
        self.reminder_enabled.setEnabled(dated)
        self.reminder_enabled.setToolTip("仅有截止日期的证件可设置提醒" if not dated else "开启后按设置的提前天数提醒")
        self._update_reminder_days()

    def _update_reminder_days(self, *_):
        self.days_stepper.setEnabled(
            self.expiry_kind.currentData() == "dated"
            and self.reminder_enabled.isChecked()
        )

    def _save(self):
        for error in self.field_errors.values(): error.hide()
        self.error_label.hide()
        expiry_kind = self.expiry_kind.currentData()
        issue_date = self.issue_date.date().toString("yyyy-MM-dd") if self.issue_enabled.isChecked() else ""
        expiry_date = self.expiry_date.date().toString("yyyy-MM-dd") if expiry_kind == "dated" else ""
        form = {
            "name": self.name_edit.text(),
            "holder_name": self.holder_combo.currentText(),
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
        except (ValueError, OSError, sqlite3.Error) as error:
            message = str(error)
            self.error_label.setText(message); self.error_label.show()
            candidates = (("证件名称",self.name_edit),("证件类型",self.type_edit),("证件编号",self.number_edit),
                          ("签发机构",self.issuer_edit),("备注",self.remark_edit),("类别",self.category_combo),
                          ("签发日期",self.issue_date),("有效期",self.expiry_date),("提醒",self.remind_days))
            field = next((control for word,control in candidates if word in message),self.name_edit)
            if field in self.field_errors:
                self.field_errors[field].setText(message); self.field_errors[field].show()
            self.form_scroll.ensureWidgetVisible(field); field.setFocus()
            return
        if self.pending_paths:
            result, error = BusyDialog(self, "正在添加附件",
                                       lambda: upload_files(self.saved_id, self.pending_paths)).execute()
            if error:
                self.upload_errors = [str(error)]
            else:
                added, _, failed = result
                self.uploaded_count = len(added)
                self.upload_errors = [f"{Path(path).name}：{reason}" for path, reason in failed]
        self._initial_draft = self._draft()
        self.accept()


class LocalFile:
    """Adapt a selected local path to the small interface used by attachment services."""

    def __init__(self, path, stream):
        self.path = Path(path)
        self.filename = self.path.name
        self.stream = stream

    def save(self, destination):
        shutil.copyfile(self.path, destination)


def upload_files(certificate_id, paths):
    added, skipped, failed = [], [], []
    for raw_path in paths:
        path = Path(raw_path)
        try:
            with path.open("rb") as stream:
                size = path.stat().st_size
                if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and size <= 10 * 1024 * 1024:
                    reader = QImageReader(str(path)); reader.setAllocationLimit(64); reader.setAutoTransform(True)
                    dimensions = reader.size()
                    if dimensions.isValid():
                        reader.setScaledSize(dimensions.scaled(QSize(128, 128), Qt.AspectRatioMode.KeepAspectRatio))
                    if reader.read().isNull():
                        raise ValueError("图片无法解码，可能已损坏或尺寸过大。")
                stream.seek(0)
                saved = attachment_service.save_upload(certificate_id, LocalFile(path, stream))
                (added if saved else skipped).append(path.name)
        except (ValueError, OSError, sqlite3.Error) as error:
            failed.append((str(path), str(error)))
    return added, skipped, failed


def format_file_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 ** 2:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / 1024 ** 2:.1f} MB"


class AttachmentList(QListWidget):
    files_dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setAccessibleName("电子附件列表，可拖入本地文件自动添加")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and all(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.files_dropped.emit(paths)


class ImageCanvas(QWidget):
    def __init__(self, image):
        super().__init__()
        self.image = image
        self.zoom = 1.0
        self.rotation = 0
        self.offset = QPointF()
        self.drag_start = None
        self.setMinimumSize(320, 240)

    def _target_size(self):
        size = self.image.size()
        if self.rotation % 180:
            size.transpose()
        return size.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio) * self.zoom

    def set_zoom(self, value):
        self.zoom = max(0.25, min(8.0, value))
        self.offset = QPointF()
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.zoom > 1 else Qt.CursorShape.ArrowCursor)
        self.update()

    def zoom_in(self):
        self.set_zoom(self.zoom * 1.25)

    def zoom_out(self):
        self.set_zoom(self.zoom / 1.25)

    def fit_to_window(self):
        self.set_zoom(1.0)

    def rotate(self):
        self.rotation = (self.rotation + 90) % 360
        self.offset = QPointF()
        self.update()

    def mousePressEvent(self, event):
        if self.zoom > 1 and event.button() == Qt.MouseButton.LeftButton:
            self.drag_start = event.position() - self.offset
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag_start is not None:
            delta = event.position() - self.drag_start
            size = self._target_size()
            x = max(0, (size.width() - self.width()) / 2)
            y = max(0, (size.height() - self.height()) / 2)
            self.offset = QPointF(max(-x, min(x, delta.x())), max(-y, min(y, delta.y())))
            self.update()

    def mouseReleaseEvent(self, event):
        if self.drag_start is not None:
            self.drag_start = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def resizeEvent(self, event):
        self.offset = QPointF()
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        size = self._target_size()
        if self.rotation % 180:
            size.transpose()
        painter.translate(QRectF(self.rect()).center() + self.offset)
        painter.rotate(self.rotation)
        painter.drawImage(QRectF(-size.width()/2, -size.height()/2, size.width(), size.height()), self.image)
        painter.end()


class CertificateDetailsDialog(NativeDialog):
    def __init__(self, certificate_id, parent=None):
        super().__init__(parent)
        self.certificate_id=certificate_id; self.number_visible=False; self.pending_upload=None
        self.setWindowTitle("证件详情"); self.setMinimumSize(620,490); self.resize(800,740)
        root=QVBoxLayout(self); root.setContentsMargins(24,22,24,20); root.setSpacing(16)
        self.heading=label("","heading"); root.addWidget(self.heading)
        self.tabs = SegmentChoice()
        self.tabs.addTab("证件资料")
        self.tabs.addTab("电子附件")
        self.tabs.setAccessibleName("详情分区"); root.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignLeft)
        self.sections=QStackedWidget(); root.addWidget(self.sections,1); self.tabs.currentChanged.connect(self.sections.setCurrentIndex)
        info=QWidget(); info_layout=QVBoxLayout(info); info_layout.setContentsMargins(0,0,0,0); info_layout.setSpacing(12)
        self.summary=FieldGrid((("holder_name","持有人"),("category","证件分类"),("type","证件类型"),("number","证件编号"),("status","有效期状态"),
                                ("issue","签发日期"),("expiry","截止日期"),("issuer","签发机构"),("reminder","提前提醒"),("remark","备注")))
        summary_scroll=QScrollArea(); summary_scroll.setWidgetResizable(True); summary_scroll.setWidget(self.summary)
        self.summary.setAutoFillBackground(False)
        summary_scroll.viewport().setAutoFillBackground(False)
        info_layout.addWidget(summary_scroll,1)
        number_row = QHBoxLayout()
        self.number_button = button("显示完整编号", self._toggle_number, "quiet")
        self.copy_button = button("一键复制编号", self._copy_number)
        number_row.addWidget(self.number_button)
        number_row.addWidget(self.copy_button)
        number_row.addStretch()
        info_layout.addLayout(number_row)
        self.sections.addWidget(info)
        attachments_page=QWidget(); attachment_layout=QVBoxLayout(attachments_page); attachment_layout.setContentsMargins(0,0,0,0); attachment_layout.setSpacing(12)
        attachment_header=QHBoxLayout(); attachment_header.addWidget(label("电子附件","section")); attachment_header.addStretch()
        self.upload_button=button("＋ 添加附件",self._upload,"primary"); attachment_header.addWidget(self.upload_button); attachment_layout.addLayout(attachment_header)
        attachment_layout.addWidget(label("选择或拖入即添加。支持图片、PDF；每项10 MB以内，最多5个。","muted"))
        self.feedback=label("","notice"); self.feedback.hide(); attachment_layout.addWidget(self.feedback)
        self.retry_button=button("重试失败的附件",self._retry_upload); self.retry_button.hide(); attachment_layout.addWidget(self.retry_button)
        self.attachments=AttachmentList(); self.attachments.setMinimumHeight(90)
        self.attachments.setIconSize(QSize(44, 44))
        self.attachments.files_dropped.connect(self._upload_paths); self.attachments.itemDoubleClicked.connect(lambda item:self._open())
        self.attachments.itemSelectionChanged.connect(self._selection_changed); attachment_layout.addWidget(self.attachments,1)
        actions=QHBoxLayout(); self.open_button=button("查看附件",self._open); self.delete_button=button("删除附件",self._delete,"danger")
        self.watermark_button = button("制作水印复印件 / A4 拼版", self._watermark)
        for action, icon in ((self.copy_button, "copy"), (self.open_button, "eye"),
                             (self.watermark_button, "watermark"), (self.delete_button, "trash")):
            action.setIcon(line_icon(icon, theme().colors["danger" if icon == "trash" else "accent"]))
        actions.addWidget(self.open_button)
        actions.addWidget(self.watermark_button)
        actions.addStretch(); actions.addWidget(self.delete_button); attachment_layout.addLayout(actions)
        self.sections.addWidget(attachments_page)
        self.image_page=QWidget(); self.image_layout=QVBoxLayout(self.image_page); self.image_layout.setContentsMargins(0,0,0,0)
        self.sections.addWidget(self.image_page)
        footer=QHBoxLayout()
        delete=button("移至回收站",self._delete_record,"danger"); footer.addWidget(delete); footer.addStretch()
        footer.addWidget(button("返回",self.accept)); footer.addWidget(button("编辑证件",self._edit_record,"primary")); root.addLayout(footer)
        self.refresh()

    def _selection_changed(self):
        selected = self._selected_id() is not None
        self.open_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)

    def _toggle_number(self):
        self.number_visible = not self.number_visible
        self.number_button.setText("隐藏完整编号" if self.number_visible else "显示完整编号")
        self.refresh()

    def _edit_record(self):
        certificate = certificate_service.get_certificate(self.certificate_id)
        if not certificate:
            self.reject()
            return
        dialog = CertificateDialog(category_service.list_categories(), certificate, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _copy_number(self):
        record = certificate_service.get_certificate(self.certificate_id)
        if record:
            copy_number(self, record["number"])

    def _delete_record(self):
        if move_to_bin(self, self.certificate_id):
            self.accept()

    def refresh(self):
        certificate = certificate_service.get_certificate(self.certificate_id)
        if not certificate:
            self.heading.setText("该证件已不存在")
            self.summary.clear()
            self.attachments.clear()
            return
        expiry = certificate["expiry_date"] or certificate["status_label"]
        self.heading.setText(certificate["name"])
        self.summary.set_values({
            "holder_name": certificate["holder_name"],
            "category": certificate["category_name"], "type": certificate["certificate_type"],
            "number": (certificate["number"] or "未填写") if self.number_visible else certificate["masked_number"] or "未填写",
            "status": certificate["status_label"], "issue": certificate["issue_date"], "expiry": expiry,
            "issuer": certificate["issuer"],
            "reminder": f"提前 {certificate['remind_days']} 天" if certificate["reminder_enabled"] and certificate["expiry_kind"] == "dated" else "未开启",
            "remark": certificate["remark"] or "无",
        })
        self.number_button.setVisible(bool(certificate["number"]))
        self.copy_button.setEnabled(bool(certificate["number"]))
        selected_id = self._selected_id()
        scroll_position = self.attachments.verticalScrollBar().value()
        self.attachments.clear()
        for item in certificate["attachments"]:
            icon = line_icon("document", theme().colors["muted"])
            if item["media_type"].startswith("image/"):
                try:
                    _, data = attachment_service.read_attachment_bytes(item["id"])
                    thumbnail = decode_image(data, self.attachments.iconSize())
                    icon = QIcon(QPixmap.fromImage(thumbnail))
                except (OSError, ValueError, sqlite3.Error):
                    pass  # Keep missing or damaged attachments selectable for removal.
            row = QListWidgetItem(icon, f"{item['original_name']}   ·   {format_file_size(item['size_bytes'])}")
            row.setData(Qt.ItemDataRole.UserRole, item["id"])
            self.attachments.addItem(row)
            if item["id"] == selected_id: self.attachments.setCurrentItem(row)
        self.attachments.verticalScrollBar().setValue(scroll_position)
        self.tabs.setTabText(1, f"电子附件 · {len(certificate['attachments'])}")
        self.images = [a for a in certificate["attachments"] if a["media_type"].startswith("image/")]
        self.watermark_button.setEnabled(bool(self.images))
        self.upload_button.setEnabled(len(certificate["attachments"]) < 5)
        if not certificate["attachments"]:
            empty = QListWidgetItem("暂无电子附件 · 点击右上方按钮，选完文件即可添加")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.attachments.addItem(empty)
        self._selection_changed()

    def _selected_id(self):
        item = self.attachments.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _upload(self):
        paths = choose_open_files(
            self,
            "选择并添加附件",
            str(get_runtime_paths().attachments),
            "支持的附件 (*.jpg *.jpeg *.png *.webp *.pdf)",
        )
        if not paths:
            return
        self._upload_paths(paths)

    def _upload_paths(self, paths):
        self.pending_upload = list(dict.fromkeys(paths))
        self._retry_upload()

    def _retry_upload(self):
        paths = self.pending_upload
        if not paths:
            return
        self.retry_button.hide()

        result, error = BusyDialog(self, "正在添加附件", lambda: upload_files(self.certificate_id, paths)).execute()
        self.feedback.show()
        if error:
            self.feedback.setText(f"附件未添加：{error}")
            self.retry_button.show()
            return
        added, skipped, failed = result
        self.pending_upload = [path for path, error in failed]
        self.refresh()
        messages = []
        if added:
            messages.append(f"已添加 {len(added)} 个附件。")
        if skipped:
            messages.append(f"{len(skipped)} 个相同附件已存在，未重复添加。")
        messages.extend(f"{Path(path).name}：{error}" for path, error in failed)
        self.feedback.setText("\n".join(messages))
        self.retry_button.setVisible(bool(failed))

    def _watermark(self):
        dialog = WatermarkExportDialog(self.images, self)
        selected = dialog.front_combo.findData(self._selected_id())
        if selected >= 0:
            dialog.front_combo.setCurrentIndex(selected)
        dialog.exec()
        dialog.deleteLater()

    def _open(self):
        attachment_id = self._selected_id()
        if attachment_id is None:
            QMessageBox.information(self, "选择附件", "请先选择一项附件。")
            return
        try:
            attachment, data = attachment_service.read_attachment_bytes(attachment_id)
            if attachment["media_type"].startswith("image/"):
                image = decode_image(data, QSize(1600, 1200))
            elif attachment["media_type"] == "application/pdf" and data.startswith(b"%PDF-"):
                paths = get_runtime_paths()
                path = (paths.attachments / attachment["relative_path"]).resolve()
                if attachment["encrypted"]:
                    temporary = QTemporaryFile(str(paths.root / "view-XXXXXX.pdf"), QApplication.instance())
                    if not temporary.open():
                        raise OSError(temporary.errorString())
                    QApplication.instance().aboutToQuit.connect(temporary.remove)
                    if temporary.write(data) != len(data) or not temporary.flush():
                        temporary.remove()
                        raise OSError("无法暂存 PDF。")
                    temporary.close()
                    path = Path(temporary.fileName())
                elif path.suffix.lower() != ".pdf" or not path.is_relative_to(paths.attachments.resolve()):
                    raise ValueError("附件路径无效。")
                if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                    if attachment["encrypted"]:
                        temporary.remove()
                    raise OSError("系统未能打开文件，请检查是否已安装 PDF 查看器。")
                return
            else:
                raise ValueError("附件类型或内容无效。")
        except (ValueError, OSError, sqlite3.Error) as error:
            QMessageBox.warning(self, "无法打开", str(error))
            return
        while self.image_layout.count():
            widget = self.image_layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        toolbar = QWidget()
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(4)
        tools.addWidget(ElidedLabel(attachment["original_name"]), 1)
        self.canvas = ImageCanvas(image)
        for title, icon, callback in (
            ("缩小", "zoom_out", self.canvas.zoom_out),
            ("放大", "zoom_in", self.canvas.zoom_in),
            ("适应窗口", None, self.canvas.fit_to_window),
            ("旋转 90°", "rotate", self.canvas.rotate),
        ):
            action = button("" if icon else title, callback)
            action.setAccessibleName(title)
            action.setToolTip(title)
            if icon:
                action.setIcon(line_icon(icon, theme().colors["fg"]))
                action.setFixedWidth(44)
                action.setStyleSheet("padding: 8px 0;")
            tools.addWidget(action)
        tools.addWidget(button("制作水印复印件", self._watermark, "primary"))
        back = button("返回附件", self._back_to_files, "quiet")
        tools.addWidget(back)
        self.image_layout.addWidget(toolbar)
        self.image_layout.addWidget(self.canvas, 1)
        self.tabs.hide()
        self.sections.setCurrentIndex(2)
        back.setFocus()

    def _back_to_files(self):
        self.tabs.show()
        self.tabs.setCurrentIndex(1)
        self.sections.setCurrentIndex(1)
        self.attachments.setFocus()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.sections.currentIndex() == 2:
            self._back_to_files()
            event.accept()
            return
        super().keyPressEvent(event)

    def _delete(self):
        attachment_id = self._selected_id()
        if attachment_id is None:
            QMessageBox.information(self, "选择附件", "请先选择一项附件。")
            return
        current=attachment_service.get_attachment(attachment_id)
        if not current: self.refresh(); return
        if not confirm(self, "删除附件", f"删除“{current['original_name']}”？证件资料会保留。", "删除附件", True):
            return
        try:
            _, cleanup_failed = attachment_service.delete_attachment(attachment_id)
        except (ValueError, OSError, sqlite3.Error) as error:
            QMessageBox.warning(self, "附件未删除", str(error))
            return
        self.refresh()
        self.feedback.setText("附件记录已删除，部分文件清理失败，请检查目录权限。" if cleanup_failed else "附件已删除。")
        self.feedback.show()


def move_to_bin(parent, record_id):
    try:
        record = certificate_service.get_certificate(record_id)
        if not record or not confirm(parent, "移至回收站",
                f"将“{record['name']}”移至回收站？证件和附件可在回收站恢复。", "移至回收站", True):
            return False
        certificate_service.soft_delete_certificate(record_id)
        return True
    except (ValueError, OSError, sqlite3.Error) as error:
        QMessageBox.warning(parent, "未能移至回收站", str(error))
        return False


class RecycleBinDialog(NativeDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("回收站")
        self.resize(780, 480)
        layout = QVBoxLayout(self)
        layout.addWidget(label("回收站", "heading"))
        layout.addWidget(label("恢复后，证件和附件将重新出现在我的证件中。", "muted"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["证件名称", "持有人", "分类", "删除时间"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(3, 190)
        self.table.verticalHeader().hide()
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table)
        actions = QHBoxLayout()
        self.restore_button = button("恢复选中", lambda: self._act("restore"), "primary")
        self.purge_button = button("彻底删除", lambda: self._act("purge"), "danger")
        self.clear_button = button("清空回收站", lambda: self._act("clear"), "danger")
        for action in (self.restore_button, self.purge_button, self.clear_button):
            actions.addWidget(action)
        actions.addStretch()
        actions.addWidget(button("关闭", self.accept))
        layout.addLayout(actions)
        self.refresh()

    def refresh(self):
        rows = certificate_service.list_deleted_certificates()
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for row, record in enumerate(rows):
            deleted = datetime.fromisoformat(record["deleted_at"]).astimezone()
            values = (record["name"], record["holder_name"], record["category_name"],
                      deleted.strftime("%Y-%m-%d %H:%M:%S"))
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, record["id"])
                self.table.setItem(row, column, item)
        self.clear_button.setEnabled(bool(rows))
        self._selection_changed()

    def _selection_changed(self):
        selected = bool(self.table.selectedItems())
        self.restore_button.setEnabled(selected)
        self.purge_button.setEnabled(selected)

    def _act(self, action):
        selected = self.table.selectedItems()
        if action != "clear" and not selected:
            return
        if action != "restore":
            title = "清空回收站" if action == "clear" else "彻底删除"
            target = f"全部 {self.table.rowCount()} 份证件" if action == "clear" else f"“{selected[0].text()}”"
            if not confirm(self, title, f"彻底删除{target}及对应附件？此操作无法撤销。", title, True):
                return
        try:
            failed = False
            if action == "clear":
                _, failed = certificate_service.purge_all_deleted()
            elif action == "restore":
                certificate_service.restore_certificate(selected[0].data(Qt.ItemDataRole.UserRole))
            else:
                failed = certificate_service.purge_certificate(selected[0].data(Qt.ItemDataRole.UserRole))
            self.refresh()
            if failed:
                QMessageBox.warning(self, "记录已删除", "部分附件文件未能清理，请检查目录权限。")
        except (ValueError, OSError, sqlite3.Error) as error:
            QMessageBox.warning(self, "操作失败", str(error))
