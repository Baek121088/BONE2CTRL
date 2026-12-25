"""Autodesk Maya 2025 native default palette and minimal stylesheet.

Inside Maya 2025: inherits Maya's built-in Qt6 theme natively and only adds
minimal semantic accents (Bake primary steel-blue, Live Preview indicator,
Maya-style collapsible frame headers).
Outside Maya (standalone tests): reproduces Maya 2025's exact default dark grey
palette (#444444 / #373737 / #5D5D5D / #2B2B2B / #5285A6).
"""

from __future__ import annotations

# BONE2CTRL: tokens follow the toolbox 3ds Max dark palette (ui_style.MAX)
TOKENS = {
    "bg_window": "#444444",
    "bg_surface": "#4b4b4b",
    "bg_frame_header": "#5D5D5D",
    "bg_button": "#5D5D5D",
    "bg_button_hover": "#6B6B6B",
    "bg_button_pressed": "#4A4A4A",
    "bg_input": "#2f2f2f",
    "bg_tab_inactive": "#3a3a3a",
    "border_subtle": "#2B2B2B",
    "border_light": "#555555",
    "border_focus": "#5a9bd6",
    "text_primary": "#dddddd",
    "text_secondary": "#a2a2a2",
    "text_muted": "#8C8C8C",
    "accent_primary": "#5a9bd6",          # Maya's iconic steel-blue selection/highlight
    "accent_primary_hover": "#6fabe0",
    "accent_primary_pressed": "#4a86bd",
    "accent_curve": "#78A9C8",
    "accent_live": "#C99636",             # Muted Maya keyframe/active amber
    "accent_live_hover": "#D9A84A",
    "accent_live_bg": "#594A2A",
    "accent_success": "#63A363",
    "accent_danger": "#B84B4B",
    "accent_danger_hover": "#CC5A5A",
}


def build_stylesheet(in_maya: bool = False) -> str:
    """Return minimal Maya-native QSS (inherits Maya's global style when `in_maya=True`)."""
    t = TOKENS

    # Shared semantic accents & Maya frameLayout-style section headers (safe in both Maya & standalone)
    shared = f"""
    QLabel[role="title"] {{
        font-size: 13px;
        font-weight: 600;
        color: {t['text_primary']};
    }}
    QLabel[role="subtitle"] {{
        font-size: 11px;
        color: {t['text_secondary']};
    }}
    QLabel[role="hint"] {{
        font-size: 11px;
        color: {t['text_secondary']};
    }}
    QLabel[role="badge"] {{
        background-color: {t['bg_input']};
        color: {t['text_secondary']};
        border: 1px solid {t['border_light']};
        border-radius: 2px;
        padding: 1px 5px;
        font-size: 10px;
    }}

    QPushButton[variant="primary"] {{
        background-color: {t['accent_primary']};
        color: #FFFFFF;
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        font-weight: 600;
        min-height: 26px;
        padding: 3px 10px;
    }}
    QPushButton[variant="primary"]:hover {{
        background-color: {t['accent_primary_hover']};
    }}
    QPushButton[variant="primary"]:pressed {{
        background-color: {t['accent_primary_pressed']};
    }}

    QPushButton[variant="live_off"] {{
        background-color: {t['bg_button']};
        color: {t['text_primary']};
        border: 1px solid {t['accent_live']};
        border-radius: 2px;
        font-weight: 600;
        min-height: 26px;
        padding: 3px 8px;
    }}
    QPushButton[variant="live_off"]:hover {{
        background-color: {t['accent_live_bg']};
    }}
    QPushButton[variant="live_on"] {{
        background-color: {t['accent_live']};
        color: #1A1A1A;
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        font-weight: 700;
        min-height: 26px;
        padding: 3px 8px;
    }}
    QPushButton[variant="live_on"]:hover {{
        background-color: {t['accent_live_hover']};
    }}

    QPushButton[variant="chip"] {{
        padding: 2px 6px;
        min-height: 18px;
        font-size: 11px;
        border-radius: 2px;
    }}
    QPushButton[variant="danger"]:hover {{
        background-color: {t['accent_danger']};
        color: #FFFFFF;
    }}

    QFrame[card="true"] {{
        background-color: {t['bg_surface']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
    }}
    QPushButton[mayaFrameHeader="true"] {{
        background-color: {t['bg_frame_header']};
        color: {t['text_primary']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        text-align: left;
        padding: 3px 8px;
        font-weight: 600;
        font-size: 11px;
        min-height: 20px;
    }}
    QPushButton[mayaFrameHeader="true"]:hover {{
        background-color: {t['bg_button_hover']};
    }}
    QPushButton[modePill="true"] {{
        background-color: {t['bg_tab_inactive']};
        color: {t['text_secondary']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        font-weight: 500;
        padding: 3px 6px;
    }}
    QPushButton[modePill="true"]:hover {{
        background-color: {t['bg_button']};
        color: {t['text_primary']};
    }}
    QPushButton[modePill="true"][modeActive="true"] {{
        background-color: {t['accent_primary']};
        color: #FFFFFF;
        border: 1px solid {t['border_subtle']};
        font-weight: 700;
    }}
    QLabel[role="modeHint"] {{
        background-color: {t['bg_input']};
        color: {t['text_secondary']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        padding: 4px 6px;
        font-size: 11px;
    }}
    """

    if in_maya:
        # Let Maya 2025's native Qt6 global theme style every standard widget untouched!
        return shared

    # Standalone fallback replicating Maya 2025's exact default Fusion-dark look
    standalone = f"""
    QWidget#ApexOverlap, QDialog#ApexOverlap, QWidget[scrollPage="true"] {{
        background-color: {t['bg_window']};
        color: {t['text_primary']};
        font-family: "Segoe UI", "Malgun Gothic", sans-serif;
        font-size: 11px;
    }}
    QLabel {{
        color: {t['text_primary']};
        background: transparent;
    }}
    QGroupBox {{
        background-color: {t['bg_surface']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        margin-top: 10px;
        padding: 10px 6px 6px 6px;
        font-weight: 600;
        color: {t['text_primary']};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 8px;
        top: 1px;
        padding: 0 5px;
        background-color: {t['bg_window']};
        color: {t['text_primary']};
    }}
    QTabWidget::pane {{
        border: 1px solid {t['border_subtle']};
        background-color: {t['bg_window']};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: {t['bg_tab_inactive']};
        color: {t['text_secondary']};
        border: 1px solid {t['border_subtle']};
        border-bottom: none;
        border-top-left-radius: 2px;
        border-top-right-radius: 2px;
        padding: 4px 6px;
        margin-right: 1px;
        font-size: 11px;
    }}
    QTabBar::tab:selected {{
        background-color: {t['bg_window']};
        color: {t['text_primary']};
        border-top: 2px solid {t['accent_primary']};
        font-weight: 600;
    }}
    QTabBar::tab:hover:!selected {{
        background-color: #4D4D4D;
        color: {t['text_primary']};
    }}
    QPushButton {{
        background-color: {t['bg_button']};
        color: {t['text_primary']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        padding: 3px 8px;
        min-height: 20px;
    }}
    QPushButton:hover {{
        background-color: {t['bg_button_hover']};
    }}
    QPushButton:pressed {{
        background-color: {t['bg_button_pressed']};
    }}
    QPushButton:disabled {{
        color: {t['text_muted']};
        background-color: #4A4A4A;
    }}
    QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
        background-color: {t['bg_input']};
        color: {t['text_primary']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        padding: 2px 5px;
        min-height: 19px;
    }}
    QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {t['border_focus']};
    }}
    QComboBox QAbstractItemView {{
        background-color: {t['bg_surface']};
        color: {t['text_primary']};
        selection-background-color: {t['accent_primary']};
        border: 1px solid {t['border_subtle']};
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {t['bg_input']};
        border: 1px solid #222222;
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {t['accent_primary']};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: #C8C8C8;
        border: 1px solid #222222;
        width: 10px;
        height: 14px;
        margin: -6px 0;
        border-radius: 2px;
    }}
    QSlider::handle:horizontal:hover {{
        background: #E2E2E2;
    }}
    QCheckBox {{
        spacing: 5px;
        color: {t['text_primary']};
    }}
    QCheckBox::indicator {{
        width: 13px;
        height: 13px;
        border-radius: 2px;
        border: 1px solid #222222;
        background-color: {t['bg_input']};
    }}
    QCheckBox::indicator:checked {{
        background-color: {t['accent_primary']};
        border-color: #222222;
    }}
    QListWidget {{
        background-color: {t['bg_input']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        color: {t['text_primary']};
        padding: 2px;
    }}
    QListWidget::item {{
        padding: 3px 5px;
    }}
    QListWidget::item:selected {{
        background-color: {t['accent_primary']};
        color: #FFFFFF;
    }}
    QProgressBar {{
        background-color: {t['bg_input']};
        border: 1px solid {t['border_subtle']};
        border-radius: 2px;
        height: 6px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background-color: {t['accent_primary']};
    }}
    QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{
        border: none;
        background-color: {t['bg_window']};
    }}
    QScrollBar:vertical {{
        background: {t['bg_surface']};
        width: 10px;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: #606060;
        border-radius: 2px;
        min-height: 22px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #737373;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    """
    return standalone + shared
