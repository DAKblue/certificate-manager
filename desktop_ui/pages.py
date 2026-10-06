"""Content pages for dashboard, certificates, categories and data tools."""

import shutil
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
    QAbstractItemView,
)

from app.runtime import get_runtime_paths
from app.services import backup_service, category_service, certificate_service, data_service
from .dialogs import CertificateDetailsDialog, CertificateDialog


def _label(text, *, muted=False):
    label = QLabel(text)
    if muted:
        label.setProperty("muted", True)
    return label


def _card_layout(parent=None):
    card = QFrame(parent)
    card.setProperty("card", True)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(20, 18, 20, 20)
    layout.setSpacing(13)
    return card, layout


def _heading(layout, eyebrow, title, subtitle=""):
    tag = _label(eyebrow.upper())
    tag.setProperty("eyebrow", True)
    title_label = _label(title)
    title_label.setStyleSheet("font-size: 20pt; font-weight: 700; color: #1F303A;")
    layout.addWidget(tag)
    layout.addWidget(title_label)
    if subtitle:
        layout.addWidget(_label(subtitle, muted=True))


def _button(text, role=None):
    button = QPushButton(text)
    if role:
        button.setProperty("role", role)
    return button


class _WorkerSignals(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()


class _Worker(QRunnable):
    def __init__(self, function):
        super().__init__()
        self.function = function
        self.signals = _WorkerSignals()

    @Slot()
    def run(self):
        try:
            self.signals.succeeded.emit(self.function())
        except Exception as error:  # surfaced in the window rather than lost in a worker
            self.signals.failed.emit(str(error) or error.__class__.__name__)
        finally:
            self.signals.finished.emit()


class Page(QWidget):
    def refresh(self):
        pass


class DashboardPage(Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)
        header, header_layout = _card_layout()
        _heading(header_layout, "OVERVIEW", "个人证件概览", "在一个窗口中管理证件、附件和有效期提醒。")
        outer.addWidget(header)
        cards = QGridLayout()
        cards.setSpacing(12)
        self.metric_values = []
        for column, (title, _) in enumerate(
            [("证件总数", "total"), ("近期到期", "soon"), ("已过期", "expired"), ("附件", "attachments")]
        ):
            card, layout = _card_layout()
            layout.addWidget(_label(title, muted=True))
            value = _label("—")
            value.setStyleSheet("font-size: 23pt; font-weight: 700; color: #20323D;")
            layout.addWidget(value)
            self.metric_values.append(value)
            cards.addWidget(card, 0, column)
        outer.addLayout(cards)
        upcoming_card, upcoming_layout = _card_layout()
        row = QHBoxLayout()
        row.addWidget(_label("近期到期证件"))
        row.addStretch(1)
        self.upcoming_count = _label("")
        self.upcoming_count.setProperty("muted", True)
        row.addWidget(self.upcoming_count)
        upcoming_layout.addLayout(row)
        self.table = self._make_table(["证件", "分类", "有效期", "状态"])
        upcoming_layout.addWidget(self.table)
        outer.addWidget(upcoming_card, 1)

    def refresh(self):
        items = certificate_service.list_certificates()
        soon = [
            item for item in items
            if item["expiry_kind"] == "dated"
            and item["remaining_days"] is not None
            and 0 <= item["remaining_days"] <= 90
        ]
        expired = sum(item["status"] == "expired" for item in items)
        attachments = sum(item["attachment_count"] for item in items)
        for label, value in zip(self.metric_values, (len(items), len(soon), expired, attachments)):
            label.setText(str(value))
        soon.sort(key=lambda item: (item["remaining_days"] is None, item["remaining_days"] or 0))
        self.upcoming_count.setText(f"{len(soon)} 项")
        _fill_table(self.table, ["证件", "分类", "有效期", "状态"], [
            [item["name"], item["category_name"], item["expiry_date"] or "—", item["status_label"]]
            for item in soon[:8]
        ])

    @staticmethod
    def _make_table(headers):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setMinimumHeight(210)
        return table


def _fill_table(table, headers, rows):
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setRowCount(len(rows))
    for row_index, row in enumerate(rows):
        for column, value in enumerate(row):
            item = QTableWidgetItem(str(value))
            if column == 0:
                item.setData(Qt.ItemDataRole.UserRole, row_index)
            table.setItem(row_index, column, item)
    table.resizeRowsToContents()


class CertificatePage(Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)
        header, header_layout = _card_layout()
        _heading(header_layout, "CERTIFICATES", "我的证件", "查看和维护本机保存的证件记录。")
        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索名称、类型、分类、编号或签发机构")
        self.search.textChanged.connect(self._filter)
        self.category_filter = QComboBox()
        self.category_filter.currentIndexChanged.connect(self._filter)
        controls.addWidget(self.search, 1)
        controls.addWidget(self.category_filter)
        header_layout.addLayout(controls)
        outer.addWidget(header)

        card, layout = _card_layout()
        toolbar = QHBoxLayout()
        self.count_label = _label("0 条")
        self.count_label.setProperty("muted", True)
        toolbar.addWidget(self.count_label)
        toolbar.addStretch(1)
        add_button = _button("添加证件", "primary")
        view_button = _button("查看与附件")
        edit_button = _button("编辑")
        delete_button = _button("删除", "danger")
        add_button.clicked.connect(self._add)
        view_button.clicked.connect(self._view)
        edit_button.clicked.connect(self._edit)
        delete_button.clicked.connect(self._delete)
        for button in (add_button, view_button, edit_button, delete_button):
            toolbar.addWidget(button)
        layout.addLayout(toolbar)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["证件名称", "分类", "类型", "有效期", "状态", "剩余", "附件"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self._view)
        layout.addWidget(self.table, 1)
        outer.addWidget(card, 1)

    def refresh(self):
        self.items = certificate_service.list_certificates()
        categories = category_service.list_categories()
        selected_id = self.category_filter.currentData()
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("全部分类", None)
        for category in categories:
            self.category_filter.addItem(category["name"], category["id"])
        index = self.category_filter.findData(selected_id)
        self.category_filter.setCurrentIndex(index if index >= 0 else 0)
        self.category_filter.blockSignals(False)
        self._filter()

    def _filter(self, *_):
        query = self.search.text().strip().casefold()
        category_id = self.category_filter.currentData()
        visible = [
            item for item in self.items
            if (not category_id or item["category_id"] == category_id)
            and (
                not query
                or query in " ".join(
                    str(item[key] or "")
                    for key in ("name", "category_name", "certificate_type", "number", "issuer")
                ).casefold()
            )
        ]
        self.count_label.setText(f"{len(visible)} 条证件")
        self.table.setRowCount(len(visible))
        for row, item in enumerate(visible):
            remaining = "—" if item["remaining_days"] is None else f"{item['remaining_days']} 天"
            values = [item["name"], item["category_name"], item["certificate_type"], item["expiry_date"] or "—", item["status_label"], remaining, str(item["attachment_count"])]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item["id"])
                self.table.setItem(row, column, cell)
        self.table.resizeRowsToContents()

    def _selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "选择证件", "请先选择一条证件记录。")
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _add(self):
        dialog = CertificateDialog(category_service.list_categories(), parent=self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            self.refresh()
            CertificateDetailsDialog(dialog.saved_id, self).exec()
            self.refresh()

    def _view(self, *_):
        certificate_id = self._selected_id()
        if certificate_id is None:
            return
        CertificateDetailsDialog(certificate_id, self).exec()
        self.refresh()

    def _edit(self):
        certificate_id = self._selected_id()
        if certificate_id is None:
            return
        certificate = certificate_service.get_certificate(certificate_id)
        dialog = CertificateDialog(category_service.list_categories(), certificate, self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            self.refresh()

    def _delete(self):
        certificate_id = self._selected_id()
        if certificate_id is None:
            return
        result = QMessageBox.question(self, "删除证件", "删除该证件会同时删除关联附件，确定继续吗？")
        if result != QMessageBox.StandardButton.Yes:
            return
        try:
            cleanup_failed = certificate_service.delete_certificate(certificate_id)
        except ValueError as error:
            QMessageBox.warning(self, "证件未删除", str(error))
            return
        self.refresh()
        message = "证件及关联附件已删除。"
        if cleanup_failed:
            message += "部分附件文件未能清理，请检查附件目录。"
        QMessageBox.information(self, "操作完成", message)


class ReminderPage(Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card, layout = _card_layout()
        _heading(layout, "REMINDERS", "到期提醒", "显示已启用提醒且进入提醒期限的证件。")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["证件", "分类", "有效期", "剩余", "提醒设置"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        outer.addWidget(card, 1)

    def refresh(self):
        rows = [item for item in certificate_service.list_certificates() if item["reminder_due"]]
        _fill_table(self.table, ["证件", "分类", "有效期", "剩余", "提醒设置"], [
            [item["name"], item["category_name"], item["expiry_date"], f"{item['remaining_days']} 天", f"提前 {item['remind_days']} 天"]
            for item in rows
        ])


class CategoryPage(Page):
    """Keep destructive controls in one toolbar, not repeated on every row."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.categories = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)
        header, head_layout = _card_layout()
        _heading(head_layout, "ORGANIZE", "证件分类", "分类名称均可修改；删除分类时可将证件转入其他分类。")
        outer.addWidget(header)

        list_card, list_layout = _card_layout()
        top = QHBoxLayout()
        top.addWidget(_label("当前分类"))
        top.addStretch(1)
        self.count = _label("")
        self.count.setProperty("muted", True)
        top.addWidget(self.count)
        list_layout.addLayout(top)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["分类名称", "证件数量", "类别"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        list_layout.addWidget(self.table)
        actions = QHBoxLayout()
        self.rename_button = _button("修改所选分类")
        self.delete_button = _button("删除所选分类", "danger")
        self.rename_button.clicked.connect(self._rename)
        self.delete_button.clicked.connect(self._delete)
        actions.addWidget(self.rename_button)
        actions.addWidget(self.delete_button)
        actions.addStretch(1)
        list_layout.addLayout(actions)
        outer.addWidget(list_card, 1)

        add_card, add_layout = _card_layout()
        _heading(add_layout, "NEW CATEGORY", "添加分类", "最多40个字符，分类名称不能重复。")
        add_row = QHBoxLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如：出国材料")
        self.name_edit.setMaxLength(40)
        add = _button("添加分类", "primary")
        add.clicked.connect(self._add)
        add_row.addWidget(self.name_edit, 1)
        add_row.addWidget(add)
        add_layout.addLayout(add_row)
        outer.addWidget(add_card)

    def refresh(self):
        self.categories = category_service.list_categories()
        self.count.setText(f"{len(self.categories)} 个分类")
        self.table.setRowCount(len(self.categories))
        for row, category in enumerate(self.categories):
            name = QTableWidgetItem(category["name"])
            name.setData(Qt.ItemDataRole.UserRole, category["id"])
            self.table.setItem(row, 0, name)
            self.table.setItem(row, 1, QTableWidgetItem(str(category["certificate_count"])))
            self.table.setItem(row, 2, QTableWidgetItem("预设" if category["is_builtin"] else "自定义"))
        self.table.resizeRowsToContents()

    def _selected(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "选择分类", "请先选择一个分类。")
            return None
        identifier = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return next((item for item in self.categories if item["id"] == identifier), None)

    def _add(self):
        try:
            category_service.add_category(self.name_edit.text())
        except ValueError as error:
            QMessageBox.warning(self, "分类未添加", str(error))
            return
        self.name_edit.clear()
        self.refresh()

    def _rename(self):
        category = self._selected()
        if not category:
            return
        name, accepted = QInputDialog.getText(self, "修改分类名称", "分类名称", text=category["name"])
        if not accepted:
            return
        try:
            category_service.rename_category(category["id"], name)
        except ValueError as error:
            QMessageBox.warning(self, "名称未保存", str(error))
            return
        self.refresh()

    def _delete(self):
        category = self._selected()
        if not category:
            return
        target_id = None
        if category["certificate_count"]:
            targets = [item for item in self.categories if item["id"] != category["id"]]
            names = [item["name"] for item in targets]
            selected, accepted = QInputDialog.getItem(
                self, "转移证件", f"该分类有 {category['certificate_count']} 条证件，选择转入分类：", names, 0, False
            )
            if not accepted:
                return
            target_id = next(item["id"] for item in targets if item["name"] == selected)
        result = QMessageBox.question(
            self, "删除分类", f"确定删除“{category['name']}”吗？" + ("证件将转入所选分类。" if target_id else "")
        )
        if result != QMessageBox.StandardButton.Yes:
            return
        try:
            moved_count, target_name = category_service.delete_category(category["id"], target_id)
        except ValueError as error:
            QMessageBox.warning(self, "分类未删除", str(error))
            return
        self.refresh()
        moved = f"{moved_count} 条证件已转入“{target_name}”。" if moved_count else ""
        QMessageBox.information(self, "分类已删除", moved or "所选分类已删除。")


class _LocalArchive:
    def __init__(self, path):
        self.path = Path(path)
        self.filename = self.path.name

    def save(self, destination):
        shutil.copyfile(self.path, destination)


class _TaskRunner(QObject):
    """Run file operations off the GUI thread and return results by Qt signals."""

    def __init__(self, page, button, function, on_success):
        from PySide6.QtCore import QThreadPool

        super().__init__(page)
        self.page = page
        self.button = button
        self.function = function
        self.on_success = on_success
        self.pool = QThreadPool.globalInstance()
        self.worker = _Worker(function)
        self.worker.signals.succeeded.connect(self._success)
        self.worker.signals.failed.connect(self._failure)
        self.worker.signals.finished.connect(self._finished)
        button.setEnabled(False)
        button.setText("处理中…")
        page.window().setEnabled(False)

    def start(self):
        self.pool.start(self.worker)

    def _success(self, value):
        self.page.window().setEnabled(True)
        self.on_success(value)

    def _failure(self, message):
        self.page.window().setEnabled(True)
        QMessageBox.warning(self.page, "操作未完成", message)

    def _finished(self):
        self.button.setEnabled(True)
        self.button.setText(self.button.property("originalText"))


class DataPage(Page):
    def __init__(self, *, on_restore=None, parent=None):
        super().__init__(parent)
        self.on_restore = on_restore
        self._tasks = set()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)
        header, header_layout = _card_layout()
        _heading(header_layout, "LOCAL DATA", "数据管理", "备份、恢复或导出本机证件资料。数据仅保存在此设备。")
        outer.addWidget(header)

        backup_card, backup_layout = _card_layout()
        backup_layout.addWidget(_label("本机备份"))
        backup_layout.addWidget(_label("备份文件包含证件数据库和附件，请妥善保管。", muted=True))
        backup_row = QHBoxLayout()
        self.backup_button = _button("立即备份", "primary")
        self.restore_button = _button("从备份恢复")
        self.backup_button.setProperty("originalText", "立即备份")
        self.restore_button.setProperty("originalText", "从备份恢复")
        self.backup_button.clicked.connect(self._backup)
        self.restore_button.clicked.connect(self._restore)
        backup_row.addWidget(self.backup_button)
        backup_row.addWidget(self.restore_button)
        backup_row.addStretch(1)
        self.backup_folder_button = _button("打开备份目录")
        self.backup_folder_button.clicked.connect(self._open_backup_folder)
        backup_row.addWidget(self.backup_folder_button)
        backup_layout.addLayout(backup_row)
        self.backup_list = QListWidget()
        self.backup_list.setMaximumHeight(130)
        backup_layout.addWidget(self.backup_list)
        outer.addWidget(backup_card)

        export_card, export_layout = _card_layout()
        export_layout.addWidget(_label("导出证件清单"))
        export_layout.addWidget(_label("CSV 固定保存在 EXE 同目录的 exports 文件夹；默认隐藏完整证件编号。", muted=True))
        export_row = QHBoxLayout()
        self.include_number = QCheckBox("导出完整证件编号")
        self.export_button = _button("导出 CSV", "primary")
        self.export_button.setProperty("originalText", "导出 CSV")
        self.export_button.clicked.connect(self._export)
        export_folder_button = _button("打开导出目录")
        export_folder_button.clicked.connect(self._open_export_folder)
        export_row.addWidget(self.include_number)
        export_row.addStretch(1)
        export_row.addWidget(export_folder_button)
        export_row.addWidget(self.export_button)
        export_layout.addLayout(export_row)
        outer.addWidget(export_card)

        clear_card, clear_layout = _card_layout()
        clear_layout.addWidget(_label("清空个人数据"))
        clear_layout.addWidget(_label("清空证件、附件和自定义分类；账户及预设分类保留。清空前会自动生成备份。", muted=True))
        clear_row = QHBoxLayout()
        clear_row.addStretch(1)
        self.clear_button = _button("清空个人数据", "danger")
        self.clear_button.setProperty("originalText", "清空个人数据")
        self.clear_button.clicked.connect(self._clear)
        clear_row.addWidget(self.clear_button)
        clear_layout.addLayout(clear_row)
        outer.addWidget(clear_card)
        outer.addStretch(1)

    def refresh(self):
        self.backup_list.clear()
        for path in backup_service.list_backups():
            self.backup_list.addItem(f"{path.name}    ·    {path.stat().st_size:,} B")

    def _run_task(self, button, function, on_success):
        runner = _TaskRunner(self, button, function, on_success)
        self._tasks.add(runner)
        runner.worker.signals.finished.connect(lambda: self._tasks.discard(runner))
        runner.start()

    def _backup(self):
        self._run_task(
            self.backup_button,
            backup_service.create_backup,
            lambda path: (self.refresh(), QMessageBox.information(self, "备份完成", f"备份已保存：\n{path}")),
        )

    def _restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择备份", str(get_runtime_paths().backups), "证件管家备份 (*.zip)")
        if not path:
            return
        result = QMessageBox.warning(
            self, "恢复备份", "恢复会替换当前证件数据库和附件。恢复前会自动备份当前数据。\n是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if result != QMessageBox.StandardButton.Yes:
            return
        selected = Path(path)

        def done(previous):
            QMessageBox.information(
                self, "恢复完成", f"数据已恢复。恢复前数据已备份至：\n{previous.name}\n请使用备份中的账户重新登录。"
            )
            if self.on_restore:
                self.on_restore()

        self._run_task(self.restore_button, lambda: backup_service.restore_backup(_LocalArchive(selected)), done)

    def _export(self):
        include_number = self.include_number.isChecked()
        if include_number:
            result = QMessageBox.warning(
                self, "导出完整编号", "导出文件会包含完整证件编号。请确认保存位置安全。\n仍要继续吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            )
            if result != QMessageBox.StandardButton.Yes:
                return
        self._run_task(
            self.export_button,
            lambda: data_service.save_csv_export(include_number),
            lambda path: QMessageBox.information(self, "导出完成", f"清单已保存：\n{path}"),
        )

    def _open_export_folder(self):
        path = get_runtime_paths().exports
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _clear(self):
        text, accepted = QInputDialog.getText(self, "清空个人数据", "请输入“清空”以确认。")
        if not accepted or text != "清空":
            return
        self._run_task(
            self.clear_button,
            data_service.clear_personal_data,
            lambda backup: (self.refresh(), QMessageBox.information(self, "已清空", f"清空前备份：{backup.name}")),
        )

    def _open_backup_folder(self):
        path = get_runtime_paths().backups
        path.mkdir(parents=True, exist_ok=True)
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
