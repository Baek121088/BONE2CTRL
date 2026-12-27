"""Maya 2025 native dark Qt styling with subtly rounded button corners."""

from __future__ import annotations


MAYA_ARUGS_QSS = """
QMainWindow, QDialog {
    background-color: #444444;
    color: #E2E2E2;
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 9pt;
}

QLabel {
    color: #E2E2E2;
    background: transparent;
}

QMenuBar {
    background-color: #3A3A3A;
    color: #E2E2E2;
    border-bottom: 1px solid #2A2A2A;
    padding: 2px 4px;
}

QMenuBar::item {
    background: transparent;
    padding: 4px 10px;
    border-radius: 4px;
}

QMenuBar::item:selected {
    background-color: #5285A6;
    color: #FFFFFF;
}

QMenu {
    background-color: #3C3C3C;
    color: #E5E5E5;
    border: 1px solid #262626;
    padding: 4px;
}

QMenu::item {
    padding: 5px 24px 5px 14px;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: #5285A6;
    color: #FFFFFF;
}

QMenu::separator {
    height: 1px;
    background: #2C2C2C;
    margin: 4px 8px;
}

QToolBar {
    background-color: #3E3E3E;
    border-bottom: 1px solid #2C2C2C;
    spacing: 6px;
    padding: 4px 6px;
}

QPushButton {
    background-color: #555555;
    color: #EAEAEA;
    border: 1px solid #303030;
    border-radius: 5px;
    padding: 5px 11px;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #626262;
    border-color: #707070;
}

QPushButton:pressed {
    background-color: #3E3E3E;
}

QPushButton:disabled {
    background-color: #484848;
    color: #888888;
    border-color: #3A3A3A;
}

QPushButton[accent="true"] {
    background-color: #5285A6;
    color: #FFFFFF;
    border: 1px solid #3C6682;
    font-weight: 600;
}

QPushButton[accent="true"]:hover {
    background-color: #5F96BA;
}

QPushButton[accent="true"]:pressed {
    background-color: #426D8A;
}

QPushButton[danger="true"] {
    background-color: #8C4545;
    color: #FFFFFF;
    border: 1px solid #693232;
}

QPushButton[danger="true"]:hover {
    background-color: #A35252;
}

QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {
    background-color: #2B2B2B;
    color: #E6E6E6;
    border: 1px solid #555555;
    border-radius: 4px;
    padding: 4px 6px;
    selection-background-color: #5285A6;
}

QComboBox:focus, QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #5285A6;
}

QComboBox::drop-down {
    border: none;
    width: 20px;
}

QComboBox QAbstractItemView {
    background-color: #2E2E2E;
    color: #E6E6E6;
    border: 1px solid #222222;
    selection-background-color: #5285A6;
}

QTabWidget::pane {
    border: 1px solid #2D2D2D;
    border-radius: 4px;
    background-color: #3D3D3D;
    top: -1px;
}

QTabBar::tab {
    background-color: #363636;
    color: #CCCCCC;
    border: 1px solid #2B2B2B;
    border-bottom: none;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    padding: 6px 14px;
    margin-right: 2px;
}

QTabBar::tab:selected {
    background-color: #5285A6;
    color: #FFFFFF;
    font-weight: 600;
}

QTabBar::tab:hover:!selected {
    background-color: #4A4A4A;
}

QGroupBox {
    border: 1px solid #303030;
    border-radius: 5px;
    margin-top: 10px;
    padding-top: 8px;
    font-weight: 600;
    color: #DCDCDC;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}

QStatusBar {
    background-color: #363636;
    color: #C8C8C8;
    border-top: 1px solid #292929;
}

QLabel[muted="true"] {
    color: #A8A8A8;
}

QCheckBox {
    spacing: 6px;
    color: #E2E2E2;
}

QTreeWidget {
    background-color: #393939;
    alternate-background-color: #3F3F3F;
    color: #E2E2E2;
    border: 1px solid #2B2B2B;
}

QHeaderView::section {
    background-color: #4A4A4A;
    color: #E2E2E2;
    border: none;
    border-right: 1px solid #2B2B2B;
    padding: 3px 6px;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #2B2B2B;
    border: 1px solid #525252;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #5285A6;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #DCDCDC;
    border: 1px solid #2A2A2A;
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 6px;
}

QSlider::handle:horizontal:hover {
    background: #FFFFFF;
}
"""
