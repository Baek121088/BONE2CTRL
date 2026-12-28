# -*- coding: utf-8 -*-
"""Qt helpers: color themes, wheel-safe inputs and undo-friendly slider rows.

Two themes:
  max  - 3ds Max style dark UI: rollout header bars, flat grey buttons, dark spinner
         fields and the Max selection blue for primary/checked/selected states.
  maya - minimal styling; Maya's own Qt palette drives every widget.
"""

import os

from maya import cmds
from .qt_compat import QtCore, QtWidgets, qt_enum

THEMES = (("max", "3ds Max (dark)"), ("maya", "Maya default"))
DEFAULT_THEME = "max"

# 3ds Max dark UI palette
MAX = {
    "bg": "#444444",          # command panel
    "bg_dark": "#3a3a3a",     # side menu, tab bar
    "rollout": "#4b4b4b",     # rollout body
    "rollout_hdr": "#5d5d5d", # rollout title bar
    "line": "#2b2b2b",        # outlines
    "field": "#2f2f2f",       # spinner / edit fields
    "btn": "#595959",
    "btn_top": "#626262",
    "btn_hover": "#6b6b6b",
    "btn_down": "#3f3f3f",
    "text": "#dddddd",
    "text_dim": "#a2a2a2",
    "text_off": "#7a7a7a",
    "accent": "#5a9bd6",      # Max selection blue
    "accent_hi": "#6fabe0",
    "accent_lo": "#4a86bd",
    "ok": "#93d39b",
    "warn": "#e8c66a",
    "danger": "#ff8f86",
}

# Shared object-name rules (labels, badges, special buttons)
_BASE_MAYA = """
QLabel#Title { font-size: 14px; font-weight: bold; }
QLabel#Subtle { color: #9a9a9a; }
QLabel#BadgeOk { color: #8fd19e; font-weight: bold; }
QLabel#BadgeWarn { color: #e3c472; font-weight: bold; }
QPushButton#Primary { background-color: #5285a6; color: #ffffff; font-weight: bold; }
QPushButton#Primary:hover { background-color: #5d93b6; }
QPushButton#Primary:pressed { background-color: #44718f; }
QPushButton#Danger { color: #f08c8c; }
QPushButton#Primary:disabled, QPushButton#Danger:disabled { background-color: #4e4e4e; color: #858585; }
QLabel#BetaBadge { background-color: #5285a6; color: #ffffff; font-weight: bold; border-radius: 3px; padding: 1px 7px; }
QLabel#ExperimentalTag { background-color: #7a5a1c; color: #ffd479; font-weight: bold; border-radius: 3px; padding: 1px 7px; }
QPushButton[accent="true"] { background-color: #5285a6; color: #ffffff; font-weight: bold; }
QFrame#PickerBar QPushButton { background-color: #5d5d5d; border: 1px solid #2b2b2b; border-radius: 2px; padding: 3px 6px; }
QFrame#PickerBar QPushButton:hover { background-color: #6b6b6b; }
QFrame#PickerBar QPushButton:pressed { background-color: #3f3f3f; }
QFrame#PickerBar QPushButton#Primary { background-color: #5285a6; color: #ffffff; }
QFrame#PickerBar QPushButton#Primary:hover { background-color: #5d93b6; }
"""

_MAX_QSS = """
QWidget { color: %(text)s; }
QDialog, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget, QTabWidget > QWidget { background-color: %(bg)s; }
QWidget:disabled { color: %(text_off)s; }
QToolTip { background-color: #2a2a2a; color: %(text)s; border: 1px solid %(accent)s; padding: 4px; }

/* Rollouts (group boxes): full-width title bar like the Max command panel */
QGroupBox {
    background-color: %(rollout)s;
    border: 1px solid %(line)s;
    border-top: 22px solid %(rollout_hdr)s;
    border-radius: 0px;
    margin-top: 0px;
    padding: 6px 6px 6px 6px;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: border;
    subcontrol-position: top center;
    padding: 3px 8px 0px 8px;
    color: #eeeeee;
    background-color: transparent;
}
QGroupBox QLabel, QGroupBox QCheckBox, QGroupBox QRadioButton { font-weight: normal; }

/* Buttons */
QPushButton, QToolButton {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %(btn_top)s, stop:1 %(btn)s);
    border: 1px solid %(line)s;
    border-radius: 2px;
    padding: 3px 10px;
    color: %(text)s;
    font-weight: normal;
}
QPushButton:hover, QToolButton:hover { background-color: %(btn_hover)s; border-color: #262626; }
QPushButton:pressed, QToolButton:pressed { background-color: %(btn_down)s; }
QPushButton:checked, QToolButton:checked { background-color: %(accent)s; color: #ffffff; border-color: %(accent_lo)s; }
QPushButton:disabled, QToolButton:disabled { background-color: #4e4e4e; color: %(text_off)s; border-color: #3a3a3a; }
QPushButton#Primary { background-color: %(accent)s; color: #ffffff; font-weight: bold; border: 1px solid %(accent_lo)s; }
QPushButton#Primary:hover { background-color: %(accent_hi)s; }
QPushButton#Primary:pressed { background-color: %(accent_lo)s; }
QPushButton#Danger { color: %(danger)s; }
QPushButton#Danger:hover { background-color: #6a4b4b; }
QPushButton#Primary:disabled, QPushButton#Danger:disabled { background-color: #4e4e4e; color: %(text_off)s; border-color: #3a3a3a; }

/* Spinner / edit fields */
QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox, QComboBox {
    background-color: %(field)s;
    border: 1px solid %(line)s;
    border-radius: 1px;
    padding: 2px 4px;
    color: %(text)s;
    selection-background-color: %(accent)s;
    selection-color: #ffffff;
    font-weight: normal;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QAbstractSpinBox:focus, QComboBox:focus { border: 1px solid %(accent)s; }
QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled { background-color: #3b3b3b; color: %(text_off)s; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {
    subcontrol-origin: border; width: 14px; background-color: #505050; border-left: 1px solid %(line)s;
}
QAbstractSpinBox::up-button { subcontrol-position: top right; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background-color: %(accent)s; }
QAbstractSpinBox::up-arrow { image: url(%(icon_up)s); width: 7px; height: 5px; }
QAbstractSpinBox::down-arrow { image: url(%(icon_down)s); width: 7px; height: 5px; }
QComboBox[ask="true"] { border: 1px solid #e0a040; color: #ffc870; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 16px; background-color: #505050; border-left: 1px solid %(line)s; }
QComboBox::down-arrow { image: url(%(icon_down)s); width: 8px; height: 5px; }
QComboBox QAbstractItemView { background-color: #363636; border: 1px solid %(line)s; selection-background-color: %(accent)s; selection-color: #ffffff; outline: 0; }

/* Check boxes / radio buttons */
QCheckBox, QRadioButton { spacing: 6px; background: transparent; }
QCheckBox::indicator, QRadioButton::indicator { width: 12px; height: 12px; background-color: %(field)s; border: 1px solid #222222; }
QRadioButton::indicator { border-radius: 7px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: %(accent)s; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked { background-color: %(accent)s; border-color: %(accent_lo)s; }
QCheckBox::indicator:checked { image: url(%(icon_check)s); }
QCheckBox::indicator:disabled { background-color: #3b3b3b; }

/* Sliders */
QSlider::groove:horizontal { height: 4px; background-color: %(field)s; border: 1px solid %(line)s; border-radius: 2px; }
QSlider::sub-page:horizontal { background-color: %(accent_lo)s; border-radius: 2px; }
QSlider::handle:horizontal { width: 10px; margin: -6px 0px; background-color: #c8c8c8; border: 1px solid %(line)s; border-radius: 2px; }
QSlider::handle:horizontal:hover { background-color: #ffffff; }
QSlider::sub-page:horizontal:disabled { background-color: #4e4e4e; }
QSlider::handle:horizontal:disabled { background-color: #6e6e6e; }

/* Lists, tables, trees */
QListWidget, QListView, QTreeView, QTableView, QTreeWidget, QTableWidget {
    background-color: #393939; alternate-background-color: #3f3f3f; border: 1px solid %(line)s;
    selection-background-color: %(accent)s; selection-color: #ffffff; outline: 0;
}
QHeaderView::section { background-color: %(rollout_hdr)s; color: %(text)s; border: none; border-right: 1px solid %(line)s; padding: 3px 6px; }

/* Tabs */
QTabWidget::pane { border: 1px solid %(line)s; top: -1px; background-color: %(bg)s; }
QTabBar::tab { background-color: %(bg_dark)s; color: %(text_dim)s; border: 1px solid %(line)s; padding: 4px 12px; margin-right: 1px; }
QTabBar::tab:selected { background-color: %(bg)s; color: #ffffff; border-bottom-color: %(bg)s; border-top: 2px solid %(accent)s; }
QTabBar::tab:hover:!selected { color: %(text)s; background-color: #4a4a4a; }

/* Scroll bars */
QScrollBar:vertical { background-color: %(bg_dark)s; width: 12px; margin: 0px; border: none; }
QScrollBar:horizontal { background-color: %(bg_dark)s; height: 12px; margin: 0px; border: none; }
QScrollBar::handle:vertical { background-color: #606060; min-height: 24px; border-radius: 3px; margin: 2px; }
QScrollBar::handle:horizontal { background-color: #606060; min-width: 24px; border-radius: 3px; margin: 2px; }
QScrollBar::handle:hover { background-color: #747474; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }

QProgressBar { background-color: %(field)s; border: 1px solid %(line)s; text-align: center; color: %(text)s; }
QProgressBar::chunk { background-color: %(accent)s; }
QMenu { background-color: #3a3a3a; border: 1px solid %(line)s; }
QMenu::item:selected { background-color: %(accent)s; color: #ffffff; }
QFrame[frameShape="4"], QFrame[frameShape="5"] { color: %(line)s; }

/* Object-name rules */
QLabel { background: transparent; }
QLabel#Title { font-size: 14px; font-weight: bold; color: #f0f0f0; }
QLabel#Subtle { color: %(text_dim)s; font-weight: normal; }
QLabel#BadgeOk { color: %(ok)s; font-weight: bold; }
QLabel#BadgeWarn { color: %(warn)s; font-weight: bold; }
QFrame#TextureAlert { background-color: #5c4413; border: 1px solid #b98a2c; border-radius: 3px; }
QFrame#TextureAlert QLabel { color: #ffe0a0; font-weight: bold; }

/* BONE2CTRL: beta badge, experimental tag, embedded Picker / Overlap */
QLabel#BetaBadge { background-color: %(accent)s; color: #ffffff; font-weight: bold; font-size: 11px;
                   border-radius: 3px; padding: 1px 7px; }
QLabel#ExperimentalTag { background-color: #7a5a1c; color: #ffd479; font-weight: bold; font-size: 11px;
                         border: 1px solid #a57a26; border-radius: 3px; padding: 1px 7px; }
QMenuBar { background-color: %(bg_dark)s; color: %(text)s; border-bottom: 1px solid %(line)s; }
QMenuBar::item { background: transparent; padding: 3px 9px; }
QMenuBar::item:selected { background-color: %(accent)s; color: #ffffff; }
QMenu::item { padding: 4px 22px 4px 12px; }
QMenu::separator { height: 1px; background: %(line)s; margin: 3px 6px; }
QStatusBar { background-color: %(bg_dark)s; color: %(text_dim)s; border-top: 1px solid %(line)s; }
QFrame#PickerBar { background-color: %(rollout_hdr)s; border: none; border-bottom: 1px solid %(line)s; }
QFrame#PickerStrip { background-color: %(bg_dark)s; border: none; border-bottom: 1px solid %(line)s; }
QFrame#PickerBar QPushButton, QFrame#PickerStrip QPushButton { padding: 2px 4px; }
QPushButton[accent="true"] { background-color: %(accent)s; color: #ffffff; font-weight: bold; border: 1px solid %(accent_lo)s; }
QPushButton[accent="true"]:hover { background-color: %(accent_hi)s; }
QPushButton[danger="true"] { color: %(danger)s; }
QLabel[muted="true"] { color: %(text_dim)s; }
"""

# Page / navigation rules
_PAGE_MAYA = """
QLabel#PageTitle { font-size: 17px; font-weight: bold; }
QLabel#StepNum { background-color: #5285a6; color: #ffffff; font-weight: bold;
                 border-radius: 10px; min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px; }
QLabel#StepTitle { font-weight: bold; }
QLabel#SubHead { font-weight: bold; color: #b9d3e6; }
QFrame#SubLine { background-color: #4a4a4a; border: none; }
QListWidget#Nav { border: none; background-color: palette(base); outline: 0; }
QListWidget#Nav::item { padding: 6px 8px; border-radius: 3px; }
QListWidget#Nav::item:selected { background-color: #5285a6; color: #ffffff; }
QFrame#Advanced { border: 1px solid #4a4a4a; border-radius: 4px; }
QFrame#StepCard { border: 1px solid #454545; border-radius: 4px; }
QToolButton#AdvToggle { border: none; font-weight: bold; color: #c8c8c8; }
QLabel#StatusBar { color: #9a9a9a; }
"""

_PAGE_MAX = """
QLabel#PageTitle { font-size: 17px; font-weight: bold; color: #f2f2f2;
                   border-bottom: 2px solid %(accent)s; padding-bottom: 3px; }
QLabel#StepNum { background-color: %(accent)s; color: #ffffff; font-weight: bold; border-radius: 2px;
                 min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px; }
QLabel#StepTitle { font-weight: bold; color: #f0f0f0; }
QLabel#SubHead { font-weight: bold; color: #9cc8ec; }
QFrame#SubLine { background-color: %(line)s; border: none; }
QListWidget#Nav { border: 1px solid %(line)s; background-color: %(bg_dark)s; outline: 0; }
QListWidget#Nav::item { padding: 5px 8px; border: none; color: %(text)s; }
QListWidget#Nav::item:hover { background-color: #4a4a4a; }
QListWidget#Nav::item:selected { background-color: %(accent)s; color: #ffffff; }
QFrame#Advanced { background-color: #444444; border: 1px solid %(line)s; border-radius: 0px; }
QFrame#StepCard { background-color: #515151; border: 1px solid %(line)s; border-left: 3px solid %(accent)s; border-radius: 0px; }
QToolButton#AdvToggle { background-color: #555555; border: none; border-bottom: 1px solid %(line)s;
                        font-weight: bold; color: #e6e6e6; padding: 3px 4px; text-align: left; }
QToolButton#AdvToggle:hover { background-color: #606060; }
QToolButton#AdvToggle:checked { background-color: #555555; color: #ffffff; }
QLabel#StatusBar { background-color: %(bg_dark)s; border: 1px solid %(line)s; padding: 3px 6px; color: %(text_dim)s; }
"""

# Back-compat: the plain Maya rules (old name)
STYLE = _BASE_MAYA


def normalize_theme(theme):
    return theme if theme in dict(THEMES) else DEFAULT_THEME


def stylesheet(theme=DEFAULT_THEME, page=True):
    """Full Qt style sheet for a theme. page=True adds the toolbox page/menu rules."""
    if normalize_theme(theme) == "maya":
        return _BASE_MAYA + (_PAGE_MAYA if page else "")
    vals = dict(MAX)
    vals.update(_icon_paths())
    return _MAX_QSS % vals + (_PAGE_MAX % vals if page else "")


def _icon_paths():
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "theme_icons").replace(os.sep, "/")
    return {"icon_" + n: '"{}/{}.svg"'.format(base, f) for n, f in
            (("up", "arrow_up"), ("down", "arrow_down"), ("check", "check"))}


def nav_header_color(theme=DEFAULT_THEME):
    # Full-contrast section titles (they used to be painted as disabled items).
    return "#9cc8f0" if normalize_theme(theme) == "max" else "#c8c8c8"


BUTTON_HEIGHT = 26


def rgb_to_css(rgb):
    return "rgb({},{},{})".format(*[int(round(max(0.0, min(1.0, c)) * 255)) for c in rgb])


# ---------------------------------------------------------------------------
# Undo suspension shared by every slider drag
# ---------------------------------------------------------------------------
_UNDO = {"suspended": False}


def suspend_undo():
    """Stop recording undo (without flushing the queue) for the duration of a drag."""
    if not _UNDO["suspended"]:
        cmds.undoInfo(stateWithoutFlush=False)
        _UNDO["suspended"] = True


def resume_undo():
    """Always safe to call: turns undo recording back on if a drag left it off."""
    if _UNDO["suspended"]:
        _UNDO["suspended"] = False
        try:
            cmds.undoInfo(stateWithoutFlush=True)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Wheel-safe widgets (wheel scrolls the page, never edits a value)
# ---------------------------------------------------------------------------
def _forward_wheel_to_scroll_area(widget, event):
    cur = widget.parentWidget()
    while cur is not None:
        if isinstance(cur, QtWidgets.QAbstractScrollArea):
            vbar = cur.verticalScrollBar()
            if vbar is not None and vbar.maximum() > vbar.minimum():
                QtWidgets.QApplication.sendEvent(vbar, event)
                event.accept()
                return True
        cur = cur.parentWidget()
    event.ignore()
    return False


class NoWheelEventFilter(QtCore.QObject):
    def eventFilter(self, obj, event):
        if event.type() == qt_enum(QtCore.QEvent, "Type", "Wheel") and isinstance(obj, QtWidgets.QWidget):
            _forward_wheel_to_scroll_area(obj, event)
            return True
        return super().eventFilter(obj, event)


# Plain single-inheritance subclasses (Python mixins on Qt classes are fragile in PySide).
class NoWheelSlider(QtWidgets.QSlider):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))

    def wheelEvent(self, event):
        _forward_wheel_to_scroll_area(self, event)


def _pass_undo_keys_to_maya(widget, event):
    """Spin boxes must not eat Ctrl+Z / Ctrl+Y for their own text undo: BONE2CTRL (and Maya)
    use those keys for scene undo, which also puts the value back (see ui_undo)."""
    if event.type() == qt_enum(QtCore.QEvent, "Type", "ShortcutOverride"):
        from .ui_undo import is_undo_redo_key

        if is_undo_redo_key(event):
            event.ignore()
            return True
    return False


class NoWheelDoubleSpinBox(QtWidgets.QDoubleSpinBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))

    def wheelEvent(self, event):
        _forward_wheel_to_scroll_area(self, event)

    def event(self, event):
        if _pass_undo_keys_to_maya(self, event):
            return False
        return super().event(event)


class NoWheelSpinBox(QtWidgets.QSpinBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))

    def wheelEvent(self, event):
        _forward_wheel_to_scroll_area(self, event)

    def event(self, event):
        if _pass_undo_keys_to_maya(self, event):
            return False
        return super().event(event)


class NoWheelComboBox(QtWidgets.QComboBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))
        # Long item labels must not widen the whole tab (no horizontal scrolling).
        self.setSizeAdjustPolicy(qt_enum(QtWidgets.QComboBox, "SizeAdjustPolicy", "AdjustToMinimumContentsLengthWithIcon"))
        self.setMinimumContentsLength(6)

    def wheelEvent(self, event):
        _forward_wheel_to_scroll_area(self, event)


_PLAIN_WHEEL_TYPES = (QtWidgets.QSlider, QtWidgets.QDial, QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox)
_SAFE_TYPES = (NoWheelSlider, NoWheelDoubleSpinBox, NoWheelSpinBox, NoWheelComboBox)


def disable_wheel_recursive(root_widget, wheel_filter):
    """Make sure no stock slider/spinbox/combo inside root_widget edits values on wheel."""
    for w in root_widget.findChildren(QtWidgets.QWidget):
        if isinstance(w, _PLAIN_WHEEL_TYPES) and not isinstance(w, _SAFE_TYPES):
            w.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))
            w.removeEventFilter(wheel_filter)
            w.installEventFilter(wheel_filter)


# ---------------------------------------------------------------------------
# Slider + spinbox row: one drag = ONE undo step, and Ctrl+Z / Ctrl+Y move the slider too
# ---------------------------------------------------------------------------
class FloatSliderRow(QtWidgets.QWidget):
    """Horizontal slider paired with a spinbox.

    `valueChanged(float)` fires live while dragging so the viewport updates in real
    time, but undo is suspended during the drag. On release the scene is put back to
    the start value (unrecorded) and the final value is applied once with undo on, so
    the whole drag is a single Ctrl+Z.

    BONE2CTRL: every committed change (drag release, typed value, click on the groove) is
    also recorded with ui_undo.record(), so Ctrl+Z / Ctrl+Y put the slider back to the
    value that matches the scene.
    """

    valueChanged = QtCore.Signal(float)

    def __init__(self, minimum=0.0, maximum=10.0, value=1.0, step=0.1, decimals=2,
                 scale_factor=100, parent=None):
        super().__init__(parent)
        self._min = float(minimum)
        self._max = float(maximum)
        self._scale = int(scale_factor)
        self._drag_start = None
        self._committed = float(value)

        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.slider = NoWheelSlider(qt_enum(QtCore.Qt, "Orientation", "Horizontal"))
        self.slider.setRange(int(round(self._min * self._scale)), int(round(self._max * self._scale)))
        self.spin = NoWheelDoubleSpinBox()
        self.spin.setRange(self._min, self._max)
        self.spin.setDecimals(decimals)
        self.spin.setSingleStep(step)
        self.spin.setFixedWidth(70)
        self.spin.setKeyboardTracking(False)  # typed values apply on Enter, not per keystroke

        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)

        self.slider.valueChanged.connect(self._on_slider)
        self.slider.sliderPressed.connect(self._on_press)
        self.slider.sliderReleased.connect(self._on_release)
        self.spin.valueChanged.connect(self._on_spin)
        self.setValue(value, silent=True)

    # -- undo bookkeeping -----------------------------------------------------------
    def _commit(self, new_value):
        """Apply `new_value` as one recorded undo step (scene change + slider value)."""
        from .ui_undo import UndoChunk, record

        old = self._committed
        with UndoChunk("BONE2CTRL slider"):
            self.valueChanged.emit(new_value)
            record(self, old, new_value)
        self._committed = new_value

    def _kallos_restore(self, value):
        """Ctrl+Z / Ctrl+Y: Maya already restored the scene, only show the value."""
        self._drag_start = None
        self.setValue(value, silent=True)

    # -- drag handling ------------------------------------------------------------
    def _on_press(self):
        resume_undo()  # recover from any previously interrupted drag
        self._drag_start = self.value()
        suspend_undo()

    def _on_release(self):
        start, self._drag_start = self._drag_start, None
        final = self.value()
        changed = start is not None and abs(final - start) > 1e-9
        try:
            if changed:
                self.valueChanged.emit(start)  # restore start state, unrecorded
        finally:
            resume_undo()
        if changed:
            self._committed = start
            self._commit(final)  # one recorded change

    def hideEvent(self, event):
        if self._drag_start is not None:
            self._drag_start = None
            resume_undo()
        super().hideEvent(event)

    # -- value sync -----------------------------------------------------------------
    def _on_slider(self, iv):
        fv = iv / float(self._scale)
        self.spin.blockSignals(True)
        self.spin.setValue(fv)
        self.spin.blockSignals(False)
        if self._drag_start is not None or self.slider.isSliderDown():
            self.valueChanged.emit(fv)  # live preview while dragging (undo suspended)
        else:
            self._commit(fv)            # click on the groove / keyboard step

    def _on_spin(self, fv):
        self.slider.blockSignals(True)
        self.slider.setValue(max(self.slider.minimum(), min(self.slider.maximum(), int(round(fv * self._scale)))))
        self.slider.blockSignals(False)
        self._commit(float(fv))

    def value(self):
        return float(self.spin.value())

    def setValue(self, fv, silent=False):
        fv = float(fv)
        old = self._committed
        self.spin.blockSignals(True)
        self.slider.blockSignals(True)
        self.spin.setValue(fv)
        self.slider.setValue(max(self.slider.minimum(), min(self.slider.maximum(), int(round(fv * self._scale)))))
        self.spin.blockSignals(False)
        self.slider.blockSignals(False)
        self._committed = self.value()
        if not silent:
            self._committed = old
            self._commit(self.value())
