"""Modern clean Windows 11 QSS theme and shared UI helper widgets."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config import get_assets_dir

def get_app_stylesheet() -> str:
    chevron_path = (get_assets_dir() / "chevron_down.png").as_posix()
    return APP_STYLESHEET.replace("__CHEVRON_DOWN_URL__", chevron_path)


APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #F5F7FA;
    color: #0F172A;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}

QTabWidget::pane {
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    background-color: #F5F7FA;
    top: -1px;
}

QTabBar::tab {
    background-color: #E8EEF5;
    color: #475569;
    border: 1px solid #CBD5E1;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 10px 22px;
    margin-right: 4px;
    font-size: 13px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #1D4ED8;
    border-color: #CBD5E1;
    border-bottom: 2px solid #2563EB;
}

QTabBar::tab:hover:!selected {
    background-color: #F1F5F9;
    color: #1E293B;
}

QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
}

QFrame#DropZone {
    background-color: #F8FAFC;
    border: 2px dashed #94A3B8;
    border-radius: 10px;
}

QFrame#DropZone[dragActive="true"] {
    background-color: #EFF6FF;
    border: 2px dashed #2563EB;
}

QLabel#SectionTitle {
    font-size: 13px;
    font-weight: 600;
    color: #1E293B;
    background-color: transparent;
}

QLabel#DropTitle {
    font-size: 14px;
    font-weight: 600;
    color: #1E293B;
    background-color: transparent;
}

QLabel#MutedLabel {
    color: #64748B;
    font-size: 12px;
    background-color: transparent;
}

QLabel#VideoTitle {
    font-size: 14px;
    font-weight: 600;
    color: #0F172A;
    background-color: transparent;
}

QLabel#BannerNormal {
    color: #334155;
    background-color: transparent;
    font-size: 13px;
}

QLabel#BannerSuccess {
    color: #166534;
    background-color: #DCFCE7;
    border: 1px solid #BBF7D0;
    border-radius: 7px;
    padding: 8px 10px;
    font-size: 12.5px;
    font-weight: 500;
}

QLabel#BannerError {
    color: #991B1B;
    background-color: #FEE2E2;
    border: 1px solid #FECACA;
    border-radius: 7px;
    padding: 8px 10px;
    font-size: 12.5px;
    font-weight: 500;
}

QLabel#BannerWarning {
    color: #92400E;
    background-color: #FEF3C7;
    border: 1px solid #FDE68A;
    border-radius: 7px;
    padding: 8px 10px;
    font-size: 12.5px;
    font-weight: 500;
}

QLineEdit, QComboBox {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    padding: 6px 10px;
    min-height: 20px;
    selection-background-color: #DBEAFE;
    selection-color: #1E3A8A;
}

QLineEdit:focus, QComboBox:focus {
    border: 1.5px solid #2563EB;
}

QLineEdit:disabled, QComboBox:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border-left: 1px solid #E2E8F0;
    border-top-right-radius: 7px;
    border-bottom-right-radius: 7px;
    background-color: #F8FAFC;
}

QComboBox::down-arrow {
    image: url("__CHEVRON_DOWN_URL__");
    width: 12px;
    height: 12px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    selection-background-color: #EFF6FF;
    selection-color: #1D4ED8;
    outline: 0;
}

QRadioButton {
    spacing: 8px;
    background-color: transparent;
    color: #1E293B;
    font-weight: 500;
}

QRadioButton::indicator {
    width: 14px;
    height: 14px;
    border-radius: 9px;
    border: 2px solid #94A3B8;
    background-color: #FFFFFF;
}

QRadioButton::indicator:hover {
    border-color: #2563EB;
}

QRadioButton::indicator:checked {
    width: 8px;
    height: 8px;
    border-radius: 9px;
    border: 5px solid #2563EB;
    background-color: #FFFFFF;
}

QPushButton {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 500;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #F8FAFC;
    border-color: #94A3B8;
}

QPushButton:pressed {
    background-color: #F1F5F9;
}

QPushButton:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QPushButton#PrimaryButton {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #2563EB;
    font-weight: 600;
    padding: 8px 18px;
}

QPushButton#PrimaryButton:hover {
    background-color: #1D4ED8;
    border-color: #1D4ED8;
}

QPushButton#PrimaryButton:pressed {
    background-color: #1E40AF;
}

QPushButton#PrimaryButton:disabled {
    background-color: #93C5FD;
    border-color: #93C5FD;
    color: #FFFFFF;
}

QPushButton#DangerButton {
    background-color: #FEF2F2;
    color: #DC2626;
    border: 1px solid #FECACA;
    font-weight: 600;
    padding: 8px 16px;
}

QPushButton#DangerButton:hover {
    background-color: #FEE2E2;
    border-color: #FCA5A5;
}

QPushButton#DangerButton:disabled {
    background-color: #F8FAFC;
    color: #CBD5E1;
    border-color: #E2E8F0;
}

QPushButton#ToggleButton {
    background-color: transparent;
    border: none;
    color: #334155;
    font-weight: 600;
    text-align: left;
    padding: 4px 2px;
}

QPushButton#ToggleButton:hover {
    color: #1D4ED8;
}

QPushButton#SmallButton {
    padding: 4px 10px;
    font-size: 12px;
    min-height: 16px;
}

QProgressBar {
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    background-color: #E2E8F0;
    text-align: center;
    color: #0F172A;
    font-weight: 600;
    font-size: 11.5px;
    min-height: 18px;
    max-height: 18px;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}

QTableWidget {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    gridline-color: #F1F5F9;
    selection-background-color: #EFF6FF;
    selection-color: #0F172A;
    outline: 0;
}

QHeaderView::section {
    background-color: #F8FAFC;
    color: #475569;
    border: none;
    border-bottom: 1px solid #E2E8F0;
    padding: 6px 8px;
    font-weight: 600;
    font-size: 12px;
}

QPlainTextEdit#TechLog {
    background-color: #0F172A;
    color: #E2E8F0;
    border: 1px solid #1E293B;
    border-radius: 7px;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 11.5px;
    padding: 6px;
}

QScrollBar:vertical {
    border: none;
    background: #F1F5F9;
    width: 9px;
    margin: 0px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #94A3B8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QSlider::groove:horizontal {
    border: none;
    height: 5px;
    background: #CBD5E1;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #2563EB;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #FFFFFF;
    border: 2px solid #2563EB;
    width: 10px;
    height: 10px;
    margin: -5px 0;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #EFF6FF;
}
"""


def make_card(parent: QWidget | None = None) -> QFrame:
    """Create a white rounded card container."""
    card = QFrame(parent)
    card.setObjectName("Card")
    return card


class CollapsibleSection(QFrame):
    """A clean expandable/collapsible card section."""

    toggled = Signal(bool)

    def __init__(self, title: str, expanded: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._title = title
        self._expanded = expanded

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 8, 12, 10)
        outer.setSpacing(8)

        self.toggle_btn = QPushButton()
        self.toggle_btn.setObjectName("ToggleButton")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self.toggle)
        outer.addWidget(self.toggle_btn)

        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background-color: transparent;")
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(2, 2, 2, 2)
        self.content_layout.setSpacing(8)
        outer.addWidget(self.content_widget)

        self.set_expanded(expanded)

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        arrow = "▾" if expanded else "▸"
        self.toggle_btn.setText(f"{arrow}  {self._title}")
        self.content_widget.setVisible(expanded)
        self.toggled.emit(expanded)

    def is_expanded(self) -> bool:
        return self._expanded


class TechnicalLogSection(QWidget):
    """Expandable technical log panel with Copy and Clear buttons."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)

        self.toggle_btn = QPushButton("▸  Показать технический лог")
        self.toggle_btn.setObjectName("ToggleButton")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self.toggle)
        header.addWidget(self.toggle_btn)

        header.addStretch()

        self.copy_btn = QPushButton("Копировать")
        self.copy_btn.setObjectName("SmallButton")
        self.copy_btn.clicked.connect(self._copy_log)
        self.copy_btn.setVisible(False)
        header.addWidget(self.copy_btn)

        self.clear_btn = QPushButton("Очистить")
        self.clear_btn.setObjectName("SmallButton")
        self.clear_btn.clicked.connect(self.clear)
        self.clear_btn.setVisible(False)
        header.addWidget(self.clear_btn)

        layout.addLayout(header)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("TechLog")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(1500)
        self.log_view.setFixedHeight(130)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.log_view.setVisible(False)
        layout.addWidget(self.log_view)

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        if expanded:
            self.toggle_btn.setText("▾  Скрыть технический лог")
        else:
            self.toggle_btn.setText("▸  Показать технический лог")
        self.log_view.setVisible(expanded)
        self.copy_btn.setVisible(expanded)
        self.clear_btn.setVisible(expanded)

    def append_line(self, text: str) -> None:
        self.log_view.appendPlainText(text)
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def clear(self) -> None:
        self.log_view.clear()

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self.log_view.toPlainText())
