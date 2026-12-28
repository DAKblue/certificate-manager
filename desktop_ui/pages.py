"""Native pages backed by the existing local services."""
import shutil
import sqlite3
from pathlib import Path
from PySide6.QtCore import Qt, QUrl, Signal, QSize, QTimer, QRectF, QEvent, QSignalBlocker
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QFont, QPainterPath, QPen
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLineEdit,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QMessageBox, QDialog, QCheckBox, QListWidget, QMenu, QStyledItemDelegate,
    QStyle, QStyleOptionViewItem, QSizePolicy, QBoxLayout, QFrame, QListWidgetItem)
from app.runtime import get_runtime_paths
from app.services import certificate_service, category_service, backup_service, data_service
from .dialogs import CertificateDialog, CertificateDetailsDialog, RecycleBinDialog, move_to_bin
from .widgets import (show_toast, copy_number, choose_open_file, label, button, card, NativeDialog, BusyDialog, confirm,
                      EmptyState, CategoryEntry, FilterBar, ElidedLabel, RoundedMenu)
from .theme import theme
from .icons import category_icon_name, line_icon


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            _clear_layout(item.layout())


class Page(QWidget):
    navigate = Signal(int, object)

    def __init__(self, title, subtitle, parent=None):
        super().__init__(parent)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(20)
        self.header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(6)
        titles.addWidget(label(title, "heading"))
        titles.addWidget(label(subtitle, "muted"))
        self.header.addLayout(titles, 1)
        self.outer.addLayout(self.header)

    def refresh(self):
        pass

    def open_record(self, record_id, attachments=False):
        if certificate_service.get_certificate(record_id):
            dialog = CertificateDetailsDialog(record_id, self)
            if attachments: dialog.tabs.setCurrentIndex(1)
            dialog.exec()
            self.refresh()

    def add_record(self, checked=False, category_id=None):
        categories = category_service.list_categories()
        if not categories:
            QMessageBox.information(self, "先添加分类", "请先在证件分类中添加一个类别。")
            self.navigate.emit(3, None)
            return
        dialog = CertificateDialog(categories, parent=self)
        if category_id is not None:
            dialog.category_combo.setCurrentIndex(max(0, dialog.category_combo.findData(category_id)))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if dialog.upload_errors:
                QMessageBox.warning(self, "证件已保存，部分附件未添加",
                                    "\n".join(dialog.upload_errors) + "\n请在电子附件中重新添加。")
            if not dialog.uploaded_count:
                self.open_record(dialog.saved_id, attachments=True)
            self.refresh()
            if isinstance(self, CertificatePage):
                self.table.focus_record(dialog.saved_id)
            else:
                self.navigate.emit(1, {"record_id": dialog.saved_id})
            if dialog.uploaded_count:
                show_toast(self, f"已保存证件并添加 {dialog.uploaded_count} 个附件")

    def _selected_id(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        return item.data(Qt.ItemDataRole.UserRole) if item and self.table.selectedItems() else None

    def _edit(self, record_id=None):
        record_id = self._selected_id() if record_id is None else record_id
        if record_id is None:
            return
        record = certificate_service.get_certificate(record_id)
        if record and CertificateDialog(category_service.list_categories(), record, self).exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _delete(self, record_id=None):
        record_id = self._selected_id() if record_id is None else record_id
        if record_id is not None and move_to_bin(self, record_id):
            self.refresh()


class RecordDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        data = index.data(Qt.ItemDataRole.UserRole + 1)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = theme().colors
        table = self.parent()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = table.hover_row == index.row()
        painter.setClipRect(option.rect)
        # Every cell clips the same row-wide shape; custom status painting never
        # delegates a second background to the platform style.
        whole_row = QRectF(-table.horizontalOffset(), option.rect.y()+3,
                          table.horizontalHeader().length(), option.rect.height()-6)
        if selected or hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(t["selected"] if selected else t["well"]))
            painter.drawRoundedRect(whole_row, 10, 10)
        if selected and table.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            edge = QColor(t["accent"]); edge.setAlpha(125)
            painter.setPen(QPen(edge, 1))
            painter.drawRoundedRect(whole_row.adjusted(.5,.5,-.5,-.5), 10, 10)
        painter.setFont(option.font)
        rect = option.rect.adjusted(12, 8, -10, -8)
        if not data:
            painter.setPen(QColor(t["fg"]))
            text = painter.fontMetrics().elidedText(str(index.data() or ""), Qt.TextElideMode.ElideRight, rect.width())
            painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
            painter.restore()
            return
        if data[0] == "title":
            font = QFont(option.font)
            font.setPixelSize(14)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(t["fg"]))
            name = painter.fontMetrics().elidedText(data[1], Qt.TextElideMode.ElideRight, rect.width())
            painter.drawText(rect.adjusted(0,0,0,-16), Qt.AlignmentFlag.AlignVCenter, name)
            font.setWeight(QFont.Weight.Normal); font.setPixelSize(12)
            painter.setFont(font); painter.setPen(QColor(t["muted"]))
            subtitle = painter.fontMetrics().elidedText(data[2], Qt.TextElideMode.ElideRight, rect.width())
            painter.drawText(rect.adjusted(0,20,0,0), Qt.AlignmentFlag.AlignVCenter, subtitle)
        else:
            tone = {"expired": "danger", "urgent": "urgent", "upcoming": "warning",
                    "normal": "success", "no_expiry": "success"}.get(data[1], "muted")
            color = t[tone]
            pill = rect.adjusted(0,8,0,-8)
            pill.setWidth(min(rect.width(), painter.fontMetrics().horizontalAdvance(data[2]) + 20))
            background = QColor(color); background.setAlpha(42 if theme().mode == "dark" else 26)
            painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(background)
            painter.drawRoundedRect(pill, pill.height()/2, pill.height()/2)
            painter.setPen(QColor(color))
            painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, data[2])
        painter.restore()


class _RecordItem(QTableWidgetItem):
    def __init__(self, value, key):
        super().__init__(str(value))
        self.sort_key = key

    def __lt__(self, other):
        return self.sort_key < other.sort_key


class RecordTable(QTableWidget):
    record_opened = Signal(int)
    record_edited = Signal(int)
    record_deleted = Signal(int)

    def __init__(self, compact=False, reminder=False):
        self.compact = compact
        self.reminder = reminder
        headers = ["证件", "有效期", "状态"] if compact else ["证件名称 / 编号", "分类", "有效期", "状态", "距到期", "附件", "操作"]
        if reminder:
            headers = ["证件名称 / 类型", "分类", "截止日期", "距到期", "提前提醒"]
        super().__init__(0, len(headers))
        self.hover_row = -1
        self.setHorizontalHeaderLabels(headers)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(58)
        self.horizontalHeader().setFixedHeight(38)
        self.setMouseTracking(True)
        self.cellEntered.connect(self._hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed if compact else QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(180 if not compact else 0)
        self.setAccessibleName("证件清单，单击选择，双击或回车查看详情")
        self.setItemDelegate(RecordDelegate(self))
        self.horizontalHeader().setMinimumSectionSize(62)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        if compact:
            self.setColumnWidth(1, 116); self.setColumnWidth(2, 112)
        elif reminder:
            for column, width in ((1, 144), (2, 126), (3, 104), (4, 100)):
                self.setColumnWidth(column, width)
        else:
            for column, width in enumerate((0, 148, 138, 108, 104, 68, 64)):
                if column:
                    self.setColumnWidth(column, width)
        self.horizontalHeader().setSortIndicator(1 if compact else 2, Qt.SortOrder.AscendingOrder)
        self.setSortingEnabled(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        self.cellDoubleClicked.connect(self._open)
        theme().changed.connect(self._theme_changed)

    def _context_menu(self, pos):
        row = self.rowAt(pos.y())
        if row >= 0:
            self.selectRow(row)
            record_id = self.item(row, 0).data(Qt.ItemDataRole.UserRole)
            self._show_menu(record_id, self.viewport().mapToGlobal(pos))

    def _show_menu(self, record_id, pos):
        menu = RoundedMenu(self)
        view = menu.addAction("查看详情")
        copy = menu.addAction("复制完整编号")
        edit = menu.addAction("编辑证件")
        menu.addSeparator()
        remove = menu.addAction("移至回收站")
        chosen = menu.exec(pos)
        menu.deleteLater()
        if chosen == view:
            self.record_opened.emit(record_id)
        elif chosen == copy:
            record = certificate_service.get_certificate(record_id)
            if record:
                copy_number(self, record["number"])
        elif chosen == edit:
            self.record_edited.emit(record_id)
        elif chosen == remove:
            self.record_deleted.emit(record_id)

    def _hover(self, row, column):
        if self.hover_row != row:
            self.hover_row = row
            self.viewport().update()

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.Leave:
            self.hover_row = -1
            self.viewport().update()
        return super().viewportEvent(event)

    def focus_record(self, record_id):
        for row in range(self.rowCount()):
            item = self.item(row, 0)
            if item.data(Qt.ItemDataRole.UserRole) == record_id:
                self.selectRow(row)
                self.scrollToItem(item)
                break

    def _theme_changed(self):
        self.viewport().update()
        if not self.compact and not self.reminder:
            for row in range(self.rowCount()):
                holder = self.cellWidget(row, 6)
                if holder and holder.layout().count():
                    holder.layout().itemAt(0).widget().setIcon(line_icon("more", theme().colors["muted"]))

    def _open(self, row, column=0):
        if not self.compact and not self.reminder and column == 6:
            return
        item = self.item(row, 0)
        if item:
            self.record_opened.emit(item.data(Qt.ItemDataRole.UserRole))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.currentRow() >= 0:
            self._open(self.currentRow())
        else:
            super().keyPressEvent(event)

    def populate(self, items):
        previous = self.item(self.currentRow(), 0) if self.currentRow() >= 0 and self.selectedItems() else None
        previous_id = previous.data(Qt.ItemDataRole.UserRole) if previous else None
        scroll = self.verticalScrollBar().value()
        self.setSortingEnabled(False)
        self.clearContents()
        self.setRowCount(len(items))
        self.clearSelection()
        self.setCurrentCell(-1, -1)
        self.hover_row = -1
        for row, data in enumerate(items):
            remaining = data["remaining_days"]
            remaining_text = "—" if remaining is None else f"逾期 {-remaining} 天" if remaining < 0 else "今天到期" if remaining == 0 else f"{remaining} 天"
            expiry = data["expiry_date"] or ("长期有效" if data["expiry_kind"] == "no_expiry" else "待确认")
            values = [data["name"], expiry, data["status_label"]] if self.compact else [data["name"], data["category_name"], expiry, data["status_label"], remaining_text, str(data["attachment_count"]), ""]
            if self.reminder:
                values = [data["name"], data["category_name"], expiry, remaining_text, f"{data['remind_days']} 天"]
            keys = list(values)
            # ISO dates sort chronologically; undated records follow dated ones.
            keys[1 if self.compact else 2] = (not data["expiry_date"], data["expiry_date"] or expiry)
            if not self.compact:
                keys[3 if self.reminder else 4] = (remaining is None, remaining or 0)
                if self.reminder:
                    keys[4] = data["remind_days"]
                else:
                    keys[5] = data["attachment_count"]
            for column, value in enumerate(values):
                item = _RecordItem(value, keys[column])
                item.setToolTip(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, data["id"])
                    subtitle = data["certificate_type"] if self.reminder else data["masked_number"] or data["certificate_type"] or "未填写编号"
                    if data.get("holder_name") and not self.compact:
                        subtitle = f"{data['holder_name']} · {subtitle}"
                    item.setData(Qt.ItemDataRole.UserRole + 1, ("title", data["name"], subtitle))
                if not self.reminder and column == (2 if self.compact else 3):
                    item.setData(Qt.ItemDataRole.UserRole + 1, ("status", data["status"], data["status_label"]))
                self.setItem(row, column, item)
            if not self.compact and not self.reminder:
                holder = QWidget(); actions = QHBoxLayout(holder)
                holder.setStyleSheet("background: transparent;")
                actions.setContentsMargins(4, 0, 4, 0)
                trigger = button("", role="rowMenu"); trigger.setFixedSize(40, 40)
                trigger.setIcon(line_icon("more", theme().colors["muted"])); trigger.setIconSize(QSize(18, 18))
                trigger.setAccessibleName(f"{data['name']}的更多操作")
                trigger.clicked.connect(
                    lambda checked=False, rid=data["id"], b=trigger:
                    self._show_menu(rid, b.mapToGlobal(b.rect().bottomLeft()))
                )
                actions.addWidget(trigger, 0, Qt.AlignmentFlag.AlignCenter)
                self.setCellWidget(row, 6, holder)
            if data["id"] == previous_id:
                self.selectRow(row)
        if self.compact:
            self.setFixedHeight(self.horizontalHeader().height() + min(len(items), 4) * self.verticalHeader().defaultSectionSize() + 2)
        self.setSortingEnabled(True)
        self.verticalScrollBar().setValue(scroll)


class DashboardPage(Page):
    def __init__(self, parent=None):
        super().__init__("总览", "重要证件，有序收好。", parent)
        self.add_button = button("＋ 添加证件", self.add_record, "primary")
        self.header.addWidget(self.add_button)
        metrics, metrics_layout = card()
        row = QHBoxLayout()
        self.metric_values = []
        for index, title in enumerate(("全部证件", "90 天内到期", "已过期", "电子附件")):
            if index:
                divider = QFrame(); divider.setProperty("divider", True); divider.setFixedWidth(1)
                row.addWidget(divider); row.addSpacing(12)
            group = QVBoxLayout()
            if index < 3:
                filters = ({}, {"status":"soon"}, {"status":"expired"})[index]
                group.addWidget(button(title, lambda checked=False, f=filters: self.navigate.emit(1,f), "metricLink"))
            else:
                group.addWidget(label(title, "muted"))
            value = label("0", "metric")
            group.addWidget(value)
            self.metric_values.append(value)
            row.addLayout(group, 1)
        metrics_layout.addLayout(row)
        self.outer.addWidget(metrics)
        self.expired_notice = QFrame()
        self.expired_notice.setProperty("alertBanner", True)
        banner = QHBoxLayout(self.expired_notice)
        banner.setContentsMargins(18, 4, 6, 4)
        self.expired_text = label()
        banner.addWidget(self.expired_text, 1)
        banner.addWidget(button("立即查看处理 →", lambda: self.navigate.emit(1, {"status": "expired"}), "quiet"))
        self.outer.addWidget(self.expired_notice)
        self.expired_notice.hide()
        self.columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._wide_columns = None
        self._reflow_timer = QTimer(self)
        self._reflow_timer.setSingleShot(True)
        self._reflow_timer.timeout.connect(self._reflow_columns)
        self.columns.setSpacing(20)
        upcoming, content = card()
        top = QHBoxLayout()
        top.addWidget(label("近期到期", "section"))
        top.addStretch()
        self.show_upcoming = button("查看全部 →", lambda: self.navigate.emit(1, {"status": "soon"}), "quiet")
        top.addWidget(self.show_upcoming)
        content.addLayout(top)
        self.upcoming_hint = label("未来 90 天内到期的证件", "muted")
        self.upcoming_hint.setToolTip("列出未来 90 天内到期的证件，与是否开启提醒无关。")
        content.addWidget(self.upcoming_hint)
        self.table = RecordTable(compact=True)
        self.table.record_opened.connect(self.open_record)
        self.table.record_edited.connect(self._edit)
        self.table.record_deleted.connect(self._delete)
        content.addWidget(self.table)
        self.empty = EmptyState("calendar", compact=True)
        self.empty.primary.clicked.connect(self.add_record)
        self.empty.secondary.clicked.connect(lambda: self.navigate.emit(1, {}))
        content.addWidget(self.empty)
        self.columns.addWidget(upcoming, 3, Qt.AlignmentFlag.AlignTop)
        self.categories_card, category_layout = card()
        category_heading = QHBoxLayout()
        category_heading.addWidget(label("按分类浏览", "section")); category_heading.addStretch()
        category_heading.addWidget(button("管理分类", lambda: self.navigate.emit(3, None), "quiet"))
        category_layout.addLayout(category_heading)
        self.category_rows = QVBoxLayout()
        self.category_rows.setSpacing(8)
        category_layout.addLayout(self.category_rows)
        self.columns.addWidget(self.categories_card, 2, Qt.AlignmentFlag.AlignTop)
        self.outer.addLayout(self.columns)
        self.outer.addStretch()

    def refresh(self):
        items = certificate_service.list_certificates()
        soon = sorted([item for item in items if item["remaining_days"] is not None and 0 <= item["remaining_days"] <= 90], key=lambda item: item["remaining_days"])
        expired = sum(item["status"] == "expired" for item in items)
        for text, value in zip(self.metric_values, (len(items), len(soon), expired, sum(item["attachment_count"] for item in items))):
            text.setText(str(value))
        self.table.populate(soon[:4])
        self.table.setVisible(bool(soon)); self.empty.setVisible(not soon)
        self.add_button.setVisible(True)
        self.show_upcoming.setVisible(bool(soon)); self.upcoming_hint.setVisible(bool(soon))
        if items:
            self.empty.configure("未来 90 天暂无到期证件", "有效期情况会在你打开应用时更新。", secondary="查看全部证件")
        else:
            self.empty.configure("重要资料，从这里收好", "添加证件后，在这里查看有效期和到期状态。", )
        self.expired_text.setText(f"有 {expired} 份证件已过期，请及时更新。")
        self.expired_notice.setVisible(bool(expired))
        _clear_layout(self.category_rows)
        for item in category_service.list_categories():
            category_id = item["id"]
            icon_name = category_icon_name(item["name"])
            entry = CategoryEntry(item["name"], item["certificate_count"], lambda checked=False, cid=category_id: self.navigate.emit(1, {"category": cid}), icon_name)
            self.category_rows.addWidget(entry)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow_timer.start(0)

    def _reflow_columns(self):
        wide = self.width() >= (840 if self._wide_columns else 880)
        if wide == self._wide_columns:
            return
        self._wide_columns = wide
        self.columns.setDirection(QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom)
        if wide:
            self.categories_card.setFixedWidth(330)
        else:
            # Let the layout size the card; never pin a child's minimum width
            # to its parent's previous size during an interactive resize.
            self.categories_card.setMinimumWidth(0)
            self.categories_card.setMaximumWidth(16777215)


class CertificatePage(Page):
    def __init__(self, parent=None):
        super().__init__("我的证件", "查找、整理和更新你的证件资料。", parent)
        self.items = []
        self.add_button = button("＋ 添加证件", self._add_in_category, "primary")
        self.recycle_button = button("回收站", self._recycle_bin)
        self.header.addWidget(self.recycle_button)
        self.header.addWidget(self.add_button)
        self.container, layout = card()
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索名称、持有人、编号、类型或签发机构")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.category_filter = QComboBox()
        self.category_filter.setMinimumWidth(140)
        self.category_filter.currentIndexChanged.connect(self._filter)
        self.holder_filter = QComboBox()
        self.holder_filter.currentIndexChanged.connect(self._filter)
        self.status_filter = QComboBox()
        for text, key in (("全部状态", "all"), ("90 天内到期", "soon"), ("已过期", "expired"), ("正常", "normal"), ("长期有效", "no_expiry"), ("有效期待确认", "unknown")):
            self.status_filter.addItem(text, key)
        self.status_filter.currentIndexChanged.connect(self._filter)
        self.filters = FilterBar((("搜索证件", self.search), ("证件分类", self.category_filter), ("有效期状态", self.status_filter), ("持有人", self.holder_filter)))
        layout.addWidget(self.filters)
        count_row = QHBoxLayout()
        self.count_label = label("", "muted"); count_row.addWidget(self.count_label); count_row.addStretch()
        self.reset_button = button("清除筛选", self._reset, "quiet")
        count_row.addWidget(self.reset_button)
        self.view_button = button("查看详情", self._view)
        self.view_button.setEnabled(False); count_row.addWidget(self.view_button); layout.addLayout(count_row)
        self.table = RecordTable()
        self.table.record_opened.connect(self.open_record)
        self.table.record_edited.connect(self._edit)
        self.table.record_deleted.connect(self._delete)
        self.table.itemSelectionChanged.connect(lambda: self.view_button.setEnabled(self._selected_id() is not None))
        layout.addWidget(self.table, 1)
        self.empty = EmptyState()
        self.empty.primary.clicked.connect(self._empty_primary)
        self.empty.secondary.clicked.connect(self._empty_secondary)
        layout.addWidget(self.empty)
        self.container.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.outer.addWidget(self.container, 1)
        self.outer.addStretch(0)

    def _recycle_bin(self):
        dialog = RecycleBinDialog(self)
        dialog.exec()
        dialog.deleteLater()
        self.refresh()

    def _add_in_category(self):
        self.add_record(category_id=self.category_filter.currentData())

    def _empty_primary(self):
        if self.empty_mode == "filtered":
            self._reset()
        else:
            self._add_in_category()

    def _empty_secondary(self):
        if self.empty_mode == "welcome":
            self.navigate.emit(4, None)
        else:
            self._reset()

    def refresh(self):
        self.items = certificate_service.list_certificates()
        categories = category_service.list_categories()
        deleted = sum(item.get("deleted_count", 0) for item in categories)
        self.recycle_button.setText(f"回收站 ({deleted})" if deleted else "回收站")
        for combo, title, options in (
            (self.category_filter, "全部分类", [(c["name"], c["id"]) for c in categories]),
            (self.holder_filter, "全部持有人", [(h, h) for h in certificate_service.list_holders()]),
        ):
            selected = combo.currentData()
            with QSignalBlocker(combo):
                combo.clear()
                combo.addItem(title, None)
                for name, key in options:
                    combo.addItem(name, key)
                combo.setCurrentIndex(max(0, combo.findData(selected)))
        self._filter()

    def apply_filter(self, value):
        blockers = [QSignalBlocker(control) for control in (self.search, self.category_filter, self.status_filter, self.holder_filter)]
        self.search.clear()
        self.category_filter.setCurrentIndex(max(0, self.category_filter.findData(value.get("category"))))
        self.holder_filter.setCurrentIndex(max(0, self.holder_filter.findData(value.get("holder_name"))))
        self.status_filter.setCurrentIndex(max(0, self.status_filter.findData(value.get("status", "all"))))
        del blockers
        self.table.clearSelection()
        self._filter()
        if value.get("record_id") is not None:
            self.table.focus_record(value["record_id"])

    def _reset(self):
        self.apply_filter({})

    def _filter(self, *_):
        query = self.search.text().strip().casefold()
        category_id = self.category_filter.currentData()
        holder = self.holder_filter.currentData()
        status = self.status_filter.currentData()
        visible = []
        for item in self.items:
            if holder and item.get("holder_name", "本人") != holder:
                continue
            if category_id and item["category_id"] != category_id:
                continue
            if query and query not in " ".join(str(item.get(key) or "") for key in ("name", "holder_name", "number", "category_name", "certificate_type", "issuer")).casefold():
                continue
            if status == "soon":
                if item["remaining_days"] is None or not 0 <= item["remaining_days"] <= 90:
                    continue
            elif status not in (None, "all") and item["status"] != status:
                continue
            visible.append(item)
        self.table.populate(visible)
        description = [f"{len(visible)} 条证件"]
        if category_id:
            description.append(self.category_filter.currentText())
        if status not in (None, "all"):
            description.append(self.status_filter.currentText())
        self.count_label.setText(" · ".join(description))
        self.view_button.setEnabled(self._selected_id() is not None)
        self.table.setToolTip("单击选择；双击或按回车 / 空格查看详情")
        self.table.setVisible(bool(visible))
        self.empty.setVisible(not visible)
        self.container.setSizePolicy(QSizePolicy.Policy.Expanding,
                                     QSizePolicy.Policy.Expanding if visible else QSizePolicy.Policy.Maximum)
        self.outer.setStretch(1, 1 if visible else 0)
        self.outer.setStretch(2, 0 if visible else 1)
        filtered = bool(query or holder or category_id or status not in (None, "all"))
        self.empty_mode = "welcome" if not self.items and not filtered else "category" if category_id and not holder and not query and status in (None, "all") else "filtered"
        if self.empty_mode == "welcome":
            self.empty.configure("添加第一份证件", "记录基本信息和有效期，电子附件随时补充。\n从这里开始建立你的个人资料库。", "＋ 添加证件", "从备份恢复")
        elif self.empty_mode == "category":
            self.empty.configure(f"“{self.category_filter.currentText()}”暂无证件", "添加时会为你预选当前分类。", "＋ 添加此分类证件", "查看全部")
        else:
            self.empty.configure("没有找到符合条件的证件", "可以调整搜索词、分类或有效期状态。", "清除筛选")
        welcome = self.empty_mode == "welcome" and not visible
        self.filters.setVisible(not welcome)
        self.count_label.setVisible(True)
        self.view_button.setVisible(bool(visible))
        self.add_button.setVisible(bool(visible) or self.empty_mode == "filtered")
        self.reset_button.setVisible(filtered and bool(visible))

    def _view(self):
        record_id = self._selected_id()
        if record_id is not None:
            self.open_record(record_id)


class ReminderPage(Page):
    def __init__(self, parent=None):
        super().__init__("到期提醒", "及时查看已进入提醒期的证件。", parent)
        self.items = []
        self.header.addWidget(button("查看已过期证件 →", lambda: self.navigate.emit(1, {"status": "expired"}), "quiet"))
        container, layout = card()
        self.search = QLineEdit(); self.search.setPlaceholderText("搜索证件名称或类型"); self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.category_filter = QComboBox(); self.category_filter.setMinimumWidth(140)
        self.category_filter.currentIndexChanged.connect(self._filter)
        self.days_filter = QComboBox()
        for name, days in (("全部剩余天数", None), ("今天到期", 0), ("7 天内", 7), ("30 天内", 30)):
            self.days_filter.addItem(name, days)
        self.days_filter.currentIndexChanged.connect(self._filter)
        layout.addWidget(FilterBar((("搜索证件", self.search), ("证件分类", self.category_filter), ("距到期天数", self.days_filter))))
        counter = QHBoxLayout()
        self.count = label("", "muted"); counter.addWidget(self.count); counter.addStretch()
        self.reset_button = button("清除筛选", self._reset, "quiet"); counter.addWidget(self.reset_button)
        self.view_button = button("查看详情", self._view); counter.addWidget(self.view_button); layout.addLayout(counter)
        self.view_button.setEnabled(False)
        self.table = RecordTable(reminder=True)
        self.table.record_opened.connect(self.open_record)
        self.table.record_edited.connect(self._edit)
        self.table.record_deleted.connect(self._delete)
        self.table.itemSelectionChanged.connect(lambda: self.view_button.setEnabled(bool(self.table.selectedItems())))
        layout.addWidget(self.table,1)
        self.empty = EmptyState("calendar", compact=True)
        self.empty.primary.clicked.connect(self._empty_action)
        layout.addWidget(self.empty)
        container.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.container = container
        self.outer.addWidget(container,1)
        note = QHBoxLayout()
        note.addWidget(label("提醒在应用内查看", "muted")); note.addStretch()
        self.rule_button = button("展开提醒规则", self._toggle_rule, "quiet")
        note.addWidget(self.rule_button); self.outer.addLayout(note)
        self.rule = label("仅显示已开启提醒、未过期且进入各自提前提醒天数的证件。\n“距到期”是当前剩余时间，“提前提醒”是该证件设置的提醒阈值。系统支持托盘通知时，登录后会汇总提示已过期和进入提醒期的证件。", "notice")
        self.rule.hide(); self.outer.addWidget(self.rule)
        self.outer.addStretch(0)

    def _toggle_rule(self):
        opened = self.rule.isHidden()
        self.rule.setVisible(opened)
        self.rule_button.setText("收起提醒规则" if opened else "展开提醒规则")

    def _empty_action(self):
        if self.filtered:
            self._reset()
        else:
            self.navigate.emit(1, {})

    def refresh(self):
        self.items = certificate_service.list_certificates()
        selected = self.category_filter.currentData()
        self.category_filter.blockSignals(True)
        self.category_filter.clear(); self.category_filter.addItem("全部分类", None)
        for item in category_service.list_categories():
            self.category_filter.addItem(item["name"], item["id"])
        self.category_filter.setCurrentIndex(max(0, self.category_filter.findData(selected)))
        self.category_filter.blockSignals(False)
        self._filter()

    def _reset(self):
        self.search.clear(); self.category_filter.setCurrentIndex(0); self.days_filter.setCurrentIndex(0)

    def _filter(self, *_):
        category_id = self.category_filter.currentData()
        days = self.days_filter.currentData()
        query = self.search.text().strip().casefold()
        def matches(item):
            return (item["reminder_due"] and (not category_id or item["category_id"] == category_id)
                    and (days is None or item["remaining_days"] <= days)
                    and (not query or query in f"{item['name']} {item['certificate_type']}".casefold()))
        items = sorted([item for item in self.items if matches(item)], key=lambda item: item["remaining_days"] if item["remaining_days"] is not None else 999999)
        self.table.populate(items)
        self.table.setVisible(bool(items)); self.empty.setVisible(not items)
        self.container.setSizePolicy(QSizePolicy.Policy.Expanding,
                                     QSizePolicy.Policy.Expanding if items else QSizePolicy.Policy.Maximum)
        self.outer.setStretch(1, 1 if items else 0)
        self.outer.setStretch(self.outer.count()-1, 0 if items else 1)
        self.count.setText(f"{len(items)} 条证件")
        self.filtered = bool(query or category_id or days is not None)
        self.reset_button.setVisible(self.filtered and bool(items))
        self.count.setVisible(True)
        self.view_button.setVisible(bool(items))
        self.empty.configure("没有符合条件的提醒" if self.filtered else "当前暂无到期提醒",
                             "调整筛选条件，查看其他提醒。" if self.filtered else "已进入提醒期的证件会显示在这里。\n可在证件详情中设置提前提醒天数。",
                             "清除筛选" if self.filtered else "查看我的证件")

    def _view(self):
        row = self.table.currentRow()
        if row >= 0:
            self.open_record(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole))


class CategoryPage(Page):
    def __init__(self, parent=None):
        super().__init__("证件分类", "按你的习惯整理，每个分类都可自由命名。", parent)
        self.expanded_id = None; self.categories = []; self.drafts = {}; self.new_draft = ""
        self.header.addWidget(button("＋ 添加分类", self._add, "primary"))
        self.notice = label("", "notice"); self.notice.hide(); self.outer.addWidget(self.notice)
        self.rows = QVBoxLayout(); self.rows.setSpacing(10); self.outer.addLayout(self.rows); self.outer.addStretch()
        self.icons = []; theme().changed.connect(self._recolor)

    def _recolor(self):
        for icon, item in zip(self.icons, self.categories):
            icon.setPixmap(line_icon(category_icon_name(item["name"]), theme().colors["accent"]).pixmap(26, 26))

    def has_drafts(self):
        saved = {c["id"]:c["name"] for c in self.categories}
        return bool(self.new_draft or any(value != saved.get(cid,value) for cid,value in self.drafts.items()))

    def refresh(self):
        self.categories = category_service.list_categories()
        valid = {c["id"] for c in self.categories}
        self.drafts = {cid:value for cid,value in self.drafts.items() if cid in valid}
        self.icons = []; _clear_layout(self.rows)
        for category in self.categories:
            cid=category["id"]; container,layout=card(); layout.setContentsMargins(18,14,18,14)
            row=QHBoxLayout(); row.setSpacing(14)
            icon=label(); icon.setFixedSize(28,28); self.icons.append(icon); row.addWidget(icon)
            title=ElidedLabel(category["name"]); title.setProperty("section",True); row.addWidget(title,1)
            row.addWidget(label(f"{category['certificate_count']} 份", "badge"))
            opened=self.expanded_id==cid
            manage=button("收起管理" if opened else "展开管理",lambda checked=False,i=cid:self._toggle(i),"quiet")
            manage.setAccessibleName(f"{'收起' if opened else '展开'}{category['name']}的管理操作")
            row.addWidget(manage); layout.addLayout(row)
            if opened:
                controls=QHBoxLayout()
                edit=QLineEdit(self.drafts.get(cid,category["name"])); edit.setMaxLength(40); edit.setAccessibleName("分类名称")
                edit.textChanged.connect(lambda text,i=cid:self.drafts.__setitem__(i,text))
                error=label("","error"); error.hide()
                controls.addWidget(edit,1)
                save=button("保存",lambda checked=False,i=cid,e=edit,l=error:self._rename(i,e,l),"primary")
                edit.returnPressed.connect(save.click); controls.addWidget(save)
                controls.addWidget(button("取消修改",lambda checked=False,i=cid:self._cancel_edit(i)))
                layout.addLayout(controls); layout.addWidget(error)
                footer=QHBoxLayout(); footer.addWidget(label("收起保留草稿，保存后生效。", "muted"),1)
                remove=button("删除分类",lambda checked=False,c=category:self._delete(c),"danger")
                remove.setEnabled(len(self.categories)>1); remove.setToolTip("至少保留一个分类" if len(self.categories)==1 else "可转移证件后删除")
                footer.addWidget(remove); layout.addLayout(footer)
            self.rows.addWidget(container)
        self._recolor()

    def _toggle(self,cid):
        self.expanded_id=None if self.expanded_id==cid else cid; self.refresh()

    def _cancel_edit(self,cid):
        self.drafts.pop(cid,None); self.expanded_id=None; self.refresh()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape and self.expanded_id is not None:
            self.expanded_id=None; self.refresh(); event.accept()
        else: super().keyPressEvent(event)

    def _add(self):
        dialog=NativeDialog(self); dialog.setWindowTitle("添加分类"); dialog.setMinimumWidth(420)
        layout=QVBoxLayout(dialog); layout.setContentsMargins(24,24,24,24); layout.setSpacing(14)
        layout.addWidget(label("添加分类","section")); layout.addWidget(label("分类名称","fieldLabel"))
        edit=QLineEdit(self.new_draft); edit.setMaxLength(40); edit.setPlaceholderText("例如：职业资格"); layout.addWidget(edit)
        edit.textChanged.connect(lambda text:setattr(self,"new_draft",text))
        layout.addWidget(label("最多40个字符；返回后可继续填写。","muted"))
        error=label("","error"); error.hide(); layout.addWidget(error)
        def save():
            try: category_service.add_category(edit.text())
            except (ValueError,OSError,sqlite3.Error) as exc:
                error.setText(str(exc)); error.show(); edit.setFocus(); return
            self.new_draft=""; dialog.accept()
        row=QHBoxLayout(); row.addStretch(); row.addWidget(button("返回",dialog.reject))
        submit=button("添加分类",save,"primary"); submit.setDefault(True); row.addWidget(submit); layout.addLayout(row)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.refresh(); self.notice.setText("分类已添加。"); self.notice.show()

    def _rename(self,cid,edit,error):
        try: category_service.rename_category(cid,edit.text())
        except (ValueError,OSError,sqlite3.Error) as exc:
            error.setText(str(exc)); error.show(); edit.setFocus(); return
        self.drafts.pop(cid,None); self.expanded_id=None; self.refresh()
        self.notice.setText("分类名称已保存。"); self.notice.show()

    def _delete(self,category):
        if len(self.categories)<=1: return
        dialog=NativeDialog(self); dialog.setWindowTitle("删除分类"); dialog.setMinimumWidth(440)
        layout=QVBoxLayout(dialog); layout.setContentsMargins(24,24,24,24); layout.setSpacing(16)
        layout.addWidget(label(f"删除“{category['name']}”？","section"))
        target=QComboBox(); target.addItem("请选择转入分类",None)
        for item in self.categories:
            if item["id"]!=category["id"]: target.addItem(item["name"],item["id"])
        count=category["certificate_count"] + category["deleted_count"]
        if count:
            layout.addWidget(label(f"{count}份证件（含回收站）及附件将保留，请选择转入分类：")); layout.addWidget(target)
        else: layout.addWidget(label("分类为空，删除不会影响其他证件。"))
        error=label("","error"); error.hide(); layout.addWidget(error)
        def remove():
            if count and target.currentData() is None: return
            try: category_service.delete_category(category["id"],target.currentData() if count else None)
            except (ValueError,OSError,sqlite3.Error) as exc:
                error.setText(str(exc)); error.show(); return
            self.drafts.pop(category["id"],None); dialog.accept()
        row=QHBoxLayout(); row.addStretch(); cancel=button("取消",dialog.reject); cancel.setDefault(True); row.addWidget(cancel)
        submit=button("转移并删除" if count else "删除分类",remove,"danger"); submit.setEnabled(not count)
        target.currentIndexChanged.connect(lambda _:submit.setEnabled(target.currentData() is not None)); row.addWidget(submit); layout.addLayout(row)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.expanded_id=None; self.refresh(); self.notice.setText("分类已删除，证件已转移。" if count else "分类已删除。"); self.notice.show()


class _LocalArchive:
    def __init__(self, path):
        self.path = Path(path); self.filename = self.path.name

    def save(self, destination):
        shutil.copyfile(self.path, destination)


class DataPage(Page):
    def __init__(self, *, on_restore=None, parent=None):
        super().__init__("数据管理", "备份重要资料，安心整理每一份证件。", parent)
        self.on_restore=on_restore; self.busy=False; self.retry_actions={}; self.feedbacks={}; self.retry_buttons={}
        self.columns=QBoxLayout(QBoxLayout.Direction.LeftToRight); self.columns.setSpacing(18)
        self._wide=None; self._reflow_timer=QTimer(self); self._reflow_timer.setSingleShot(True); self._reflow_timer.timeout.connect(self._reflow)
        backup,bl=card(); bl.addWidget(label("备份与恢复","section"))
        bl.addWidget(label("保存账户、证件和附件，重要修改前留一份备份。","muted"))
        row=QHBoxLayout(); self.backup_button=button("立即备份",self._backup,"primary"); row.addWidget(self.backup_button)
        row.addWidget(button("选择外部备份",self._restore)); row.addStretch(); bl.addLayout(row)
        bl.addWidget(label("最近备份 · 选择一份后恢复","fieldLabel"))
        self.backup_list=QListWidget(); self.backup_list.setMinimumHeight(150); self.backup_list.setMaximumHeight(230)
        self.backup_list.setAccessibleName("备份列表，选择后可恢复")
        self.backup_list.itemSelectionChanged.connect(self._backup_selected); bl.addWidget(self.backup_list)
        row=QHBoxLayout(); self.restore_button=button("恢复所选备份",self._restore_selected); self.restore_button.setEnabled(False)
        row.addWidget(self.restore_button); row.addStretch(); row.addWidget(button("打开备份目录",lambda:self._open_folder(get_runtime_paths().backups),"quiet")); bl.addLayout(row)
        self._add_feedback(bl,"backup"); self._add_feedback(bl,"restore")
        self.columns.addWidget(backup,3)
        self.columns.setAlignment(backup,Qt.AlignmentFlag.AlignTop)
        export,el=card(); el.addWidget(label("导出证件清单","section"))
        el.addWidget(label("生成CSV表格，不包含电子附件。\n备份用于恢复，CSV用于查看与整理。","muted"))
        self.include_number=QCheckBox("包含完整证件编号"); el.addWidget(self.include_number)
        self.export_note=label("默认遮蔽编号，仅保留末4位。","muted"); el.addWidget(self.export_note)
        export_actions = QHBoxLayout()
        self.export_button = button("导出 CSV", self._export)
        export_actions.addWidget(self.export_button)
        export_actions.addWidget(button("打开导出目录", lambda: self._open_folder(get_runtime_paths().exports), "quiet"))
        export_actions.addStretch()
        el.addLayout(export_actions)
        self._add_feedback(el,"export"); self.columns.addWidget(export,2)
        self.columns.setAlignment(export,Qt.AlignmentFlag.AlignTop); self.outer.addLayout(self.columns)
        self.storage_button=button("数据位置",self._toggle_storage,"quiet"); self.outer.addWidget(self.storage_button,0,Qt.AlignmentFlag.AlignLeft)
        self.storage,sl=card(); sl.addWidget(label("程序所在文件夹","section"))
        path=label(str(get_runtime_paths().root),"muted"); path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); sl.addWidget(path)
        sl.addWidget(label("数据库、附件、备份、导出、日志和主题设置均保存在此处。","muted"))
        row=QHBoxLayout(); row.addWidget(button("打开程序文件夹",lambda:self._open_folder(get_runtime_paths().root))); row.addStretch(); sl.addLayout(row)
        self.storage.hide(); self.outer.addWidget(self.storage)
        self.advanced_button=button("高级操作",self._toggle_advanced,"quiet"); self.outer.addWidget(self.advanced_button,0,Qt.AlignmentFlag.AlignLeft)
        self.advanced,al=card(); al.addWidget(label("清空个人资料","section"))
        al.addWidget(label("删除证件、附件、导出和自定义分类。保留账户、现存预设分类及备份。","muted"))
        self.clear_button=button("清空个人资料",self._clear,"danger"); al.addWidget(self.clear_button,0,Qt.AlignmentFlag.AlignLeft)
        self._add_feedback(al,"clear"); self.advanced.hide(); self.outer.addWidget(self.advanced); self.outer.addStretch()
        theme().changed.connect(self._disclosure_icons); self._disclosure_icons()

    def _disclosure_icons(self):
        for trigger,panel in ((self.storage_button,self.storage),(self.advanced_button,self.advanced)):
            trigger.setIcon(line_icon("chevron" if panel.isHidden() else "down",theme().colors["accent"]))

    def _add_feedback(self,layout,kind):
        message=label("","notice"); message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        message.setFocusPolicy(Qt.FocusPolicy.StrongFocus); message.hide(); layout.addWidget(message); self.feedbacks[kind]=message
        retry=button("重试",lambda checked=False,k=kind:self._retry(k)); retry.hide(); layout.addWidget(retry,0,Qt.AlignmentFlag.AlignLeft); self.retry_buttons[kind]=retry

    def resizeEvent(self,event):
        super().resizeEvent(event); self._reflow_timer.start(0)

    def _reflow(self):
        wide=self.width()>=(800 if self._wide else 840)
        if wide != self._wide:
            self._wide=wide; self.columns.setDirection(QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom)

    def _toggle_storage(self):
        self.storage.setVisible(self.storage.isHidden()); self._disclosure_icons()

    def _toggle_advanced(self):
        self.advanced.setVisible(self.advanced.isHidden()); self._disclosure_icons()

    def _backup_selected(self):
        item=self.backup_list.currentItem(); self.restore_button.setEnabled(bool(item and item.data(Qt.ItemDataRole.UserRole)) and not self.busy)

    def refresh(self):
        item=self.backup_list.currentItem(); selected=item.data(Qt.ItemDataRole.UserRole) if item else None
        self.backup_list.clear()
        count=len(certificate_service.list_certificates()); self.export_button.setEnabled(bool(count) and not self.busy)
        self.export_note.setText("默认遮蔽编号，仅保留末4位。" if count else "暂无证件，添加资料后可导出。")
        from datetime import datetime
        for path in backup_service.list_backups():
            try: stat=path.stat()
            except OSError: continue
            row=QListWidgetItem(f"{path.name}\n{datetime.fromtimestamp(stat.st_mtime):%Y-%m-%d %H:%M} · {stat.st_size/1024:.1f} KB")
            row.setData(Qt.ItemDataRole.UserRole,str(path)); row.setToolTip(str(path)); self.backup_list.addItem(row)
            if str(path)==selected: self.backup_list.setCurrentItem(row)
        if not self.backup_list.count():
            row=QListWidgetItem("暂无备份\n可先点击“立即备份”保存当前资料")
            row.setFlags(Qt.ItemFlag.NoItemFlags); self.backup_list.addItem(row)
        self._backup_selected()

    def _retry(self,kind):
        action=self.retry_actions.get(kind)
        if action and not self.busy: action()

    def _run_task(self,kind,title,function,on_success,retry):
        if self.busy: return
        self.busy=True; self.retry_actions[kind]=retry; self.retry_buttons[kind].hide()
        message=self.feedbacks[kind]; message.setText(title+"…"); message.show()
        try:
            value,error=BusyDialog(self,title,function).execute()
        finally:
            self.busy=False
        if error:
            try: self.refresh()
            except (OSError,sqlite3.Error): pass
            message.setText(f"操作未完成：{error}"); message.show(); message.setFocus()
            self.retry_buttons[kind].show(); return
        on_success(value)

    def _complete(self,kind,text):
        self.refresh(); self.feedbacks[kind].setText(text); self.feedbacks[kind].show(); self.feedbacks[kind].setFocus()
        self.retry_buttons[kind].hide(); self.retry_actions.pop(kind,None)

    def _backup(self):
        self._run_task("backup","正在备份资料",backup_service.create_backup,
                       lambda path:self._complete("backup",f"备份已保存\n{path}"),self._backup)

    def _restore_selected(self):
        item=self.backup_list.currentItem()
        if item and item.data(Qt.ItemDataRole.UserRole): self._restore_path(item.data(Qt.ItemDataRole.UserRole))

    def _restore(self):
        path = choose_open_file(self, "选择备份", str(get_runtime_paths().backups), "证件管家备份 (*.zip)")
        if path: self._restore_path(path)

    def _restore_path(self,path):
        if not confirm(self,"恢复所选备份",f"恢复“{Path(path).name}”将替换当前账户、证件及附件。\n先校验备份，再自动备份当前资料。成功后使用备份中的账户重新登录。","备份当前资料并恢复"):
            return
        def done(previous):
            QMessageBox.information(self,"恢复完成",f"资料已恢复，请使用备份中的账户重新登录。\n操作前备份：{previous}")
            if self.on_restore: self.on_restore()
        self._run_task("restore","正在校验、备份并恢复",lambda:backup_service.restore_backup(_LocalArchive(path)),done,lambda:self._restore_path(path))

    def _export(self):
        self._export_with_number(self.include_number.isChecked())

    def _export_with_number(self,full,confirmed=False):
        if full and not confirmed and not confirm(self,"导出完整编号","CSV将包含完整证件编号，请妥善保管。","导出完整清单"): return
        self._run_task("export","正在导出清单",lambda:data_service.save_csv_export(full),
                       lambda path:self._complete("export",f"CSV已保存\n{path}"),lambda:self._export_with_number(full,True))

    def _clear(self):
        items=certificate_service.list_certificates(); custom=sum(not c["is_builtin"] for c in category_service.list_categories())
        dialog=NativeDialog(self); dialog.setWindowTitle("清空个人资料"); dialog.setMinimumWidth(460)
        layout=QVBoxLayout(dialog); layout.setContentsMargins(24,24,24,24); layout.setSpacing(16)
        layout.addWidget(label("清空个人资料？","section"))
        layout.addWidget(label(f"将删除{len(items)}份证件、{sum(i['attachment_count'] for i in items)}个附件、{custom}个自定义分类及导出文件。"))
        layout.addWidget(label("先自动备份。账户、现存预设分类（包括已改名）、备份、日志和主题设置会保留。","muted"))
        layout.addWidget(label("输入“清空”以确认","fieldLabel")); text=QLineEdit(); text.setPlaceholderText("清空"); layout.addWidget(text)
        row=QHBoxLayout(); row.addStretch(); cancel=button("取消",dialog.reject); cancel.setDefault(True); row.addWidget(cancel)
        submit=button("备份并清空",dialog.accept,"danger"); submit.setEnabled(False)
        text.textChanged.connect(lambda value:submit.setEnabled(value=="清空")); row.addWidget(submit); layout.addLayout(row)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self._run_task("clear","正在备份并清空资料",data_service.clear_personal_data,
                           lambda path:self._complete("clear",f"个人资料已清空。\n操作前备份：{path}"),self._clear)

    def _open_folder(self,path):
        try:
            path.mkdir(parents=True,exist_ok=True)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))): raise OSError("系统未能打开该目录。")
        except OSError as error: QMessageBox.warning(self,"无法打开目录",str(error))
