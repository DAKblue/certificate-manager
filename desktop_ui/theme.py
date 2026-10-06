"""Shared visual tokens for the native widget UI."""

APP_STYLE = """
QWidget {
    color: #20323D;
    font-family: "Microsoft YaHei UI";
    font-size: 10pt;
}
QMainWindow, QDialog { background: #F4F7F8; }
QLabel[muted="true"] { color: #81919A; }
QLabel[eyebrow="true"] {
    color: #24877D; font-size: 8pt; font-weight: 700; letter-spacing: 1px;
}
QFrame[card="true"] {
    background: #FFFFFF; border: 1px solid #E3EAEC; border-radius: 12px;
}
QPushButton {
    background: #FFFFFF; border: 1px solid #D9E3E5; border-radius: 8px;
    color: #304650; min-height: 34px; padding: 0 13px;
}
QPushButton:hover { background: #F1F7F6; border-color: #9CC9C3; }
QPushButton:pressed { background: #E5F1EF; }
QPushButton:disabled { color: #A8B4B8; background: #F2F4F5; }
QPushButton[role="primary"] {
    background: #25877C; border-color: #25877C; color: #FFFFFF; font-weight: 600;
}
QPushButton[role="primary"]:hover { background: #1E766D; }
QPushButton[role="danger"] { color: #B8544A; border-color: #EBCAC6; }
QPushButton[role="danger"]:hover { background: #FFF5F3; border-color: #DBA39D; }
QLineEdit, QComboBox, QDateEdit, QSpinBox, QTextEdit {
    background: #FFFFFF; border: 1px solid #DCE5E7; border-radius: 7px;
    padding: 7px 9px; selection-background-color: #25877C;
}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QTextEdit:focus {
    border: 1px solid #4A9D93;
}
QComboBox::drop-down { border: 0; width: 26px; }
QTableWidget, QTableView, QListWidget {
    background: #FFFFFF; alternate-background-color: #F8FAFA;
    border: 1px solid #E4EAEC; border-radius: 9px; gridline-color: #EDF1F2;
    selection-background-color: #E7F2F0; selection-color: #20323D;
}
QHeaderView::section {
    background: #F7F9F9; color: #687A82; border: 0;
    border-bottom: 1px solid #E5EBEC; padding: 10px 8px; font-weight: 600;
}
QTableWidget::item { padding: 6px; border-bottom: 1px solid #F0F3F4; }
QListWidget::item { padding: 9px; }
QScrollBar:vertical { width: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: #CBD7D9; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QStatusBar { background: #FFFFFF; color: #71828A; border-top: 1px solid #E4EAEC; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; }
QToolTip { background: #20323D; color: white; border: 0; padding: 5px; }
"""
