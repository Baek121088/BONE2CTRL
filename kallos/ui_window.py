# -*- coding: utf-8 -*-
"""BONE2CTRL window (Maya 2022-2027 / PySide2 & PySide6) - formerly MMD Control Rig Toolbox.

Layout
  left  : step-by-step menu (AI · 1 Prepare · 2 Rig · 3 Finish · 4 Animate)
  right : one page per tool; rarely used options sit in collapsible "Advanced" boxes
  top   : character, character light, Quick Start and Settings (language, help text, safety options, naming)
  bottom: status line

UI rules
- Every user-facing string is English source text passed through i18n.T().
- Every button goes through `_run`, so a scene error is reported in the status bar.
- Page content that reads the scene is refreshed when the page is opened.
- Live sliders record ONE undo step per drag, and Ctrl+Z / Ctrl+Y move the slider back
  and forth with the scene (ui_style.FloatSliderRow + ui_undo).
- Mouse wheel never edits values; it scrolls the page.
"""

import contextlib
import functools
import json
import os

from maya import cmds
import maya.api.OpenMaya as om
import maya.OpenMayaUI as omui
from . import side_colors, ui_scale
from .ui_scale import px
from .qt_compat import (
    QShortcut,
    QtCore,
    QtGui,
    QtWidgets,
    amp,
    enum_int,
    exec_qt,
    maya_version_str,
    qt_enum,
    text_width,
    wrapInstance,
)

from . import (
    arm_follow,
    as_support,
    bone_renamer,
    bone_sense,
    ctrl_library,
    facial_ai,
    face_scene,
    facial_rig,
    finger_roll,
    character,
    foot_guide,
    limb_rig,
    mirror_ctrl,
    orient_fk,
    organizer,
    quick_rig,
    settings,
    spine_rig,
    squash_stretch,
    styler,
)
from .i18n import T, language
from . import char_light, layers, ui_undo
from .mmd_studio import texture_recovery
from .updates import Notice
from .ui_ai import AiPanel
from .ui_icons import IconButton
from .ui_character import CharacterBox
from .ui_state import InputTracker
from .math_utils import SHAPES, resolve_path, short_name
from .ui_style import (
    BUTTON_HEIGHT,
    FloatSliderRow,
    NoWheelComboBox,
    NoWheelDoubleSpinBox,
    NoWheelEventFilter,
    NoWheelSpinBox,
    disable_wheel_recursive,
    nav_header_color,
    resume_undo,
    rgb_to_css,
    stylesheet,
)

WIN_NAME = "kallosWindow"
PRODUCT = "BONE2CTRL"
VERSION = "0.0.8"
VERSION_LABEL = "Release v0.0.8"
_WINDOW = {"ref": None}


# Menu: (section title, [(page key, title, description)])
NAV = (
    ("AI", (
        ("ai", "AI Assistance", "The AI does every step from the model file to the finished rig. You can watch what it does."),
    )),
    ("1  Prepare", (
        ("import", "Import Model", "Bring a PMX / PMD / VRM / UEModel / FBX model into Maya and fix missing textures."),
        ("bones", "Bone Names", "Rename Japanese MMD bones to standard names so every tool can find them."),
    )),
    ("2  Rig", (
        ("quick", "Quick Menu", "Auto-detect and build Spine, Neck, Head, Clavicles, Arms, Legs and Fingers in one click."),
        ("fk", "FK Controls", "Clean up joint axes, then put a control curve on every joint."),
        ("limbs", "Arms & Legs", "IK/FK switching arms and legs with foot roll and finger grip."),
        ("spine", "Spine · Neck & Head", "Waist-to-chest rig plus Neck (circle) and Head (cube) controls."),
        ("mirror", "Mirror", "Copy left-side controls to the right side."),
        ("stretch", "Squash & Stretch", "Pull any part of the body like rubber: it gets longer and thinner, or shorter and thicker."),
        ("face", "Face", "Face board and blendshape (morph) sliders."),
        ("library", "Control Library", "Save your own curve shapes and apply them from a visual preset grid."),
    )),
    ("3  Finish", (
        ("style", "Control Style", "Color, line width and shape of control curves."),
        ("organize", "Organize", "Tidy the Outliner and lock or reset controls."),
    )),
    ("4  Animate", (
        ("picker", "Picker", "Animation picker: click buttons to select controls. AI can lay the buttons out for you."),
        ("overlap", "overlap", "Select a chain, preview secondary motion, then bake to a layer or keys."),
        ("mocap", "Motion Capture", "Send the character to a motion capture tool and bring the motion back onto the controls."),
    )),
    ("5  Export", (
        ("export", "Blender · Unreal", "Send the animated character to Blender or Unreal Engine 5 for rendering. This scene stays as it is."),
    )),
)

# Pages without a line in the menu (opened with a button at the top)
TOP_PAGES = (
    ("home", "Quick Start", "New here? Follow the steps below from top to bottom."),
)

# Pages marked as experimental (badge next to the menu item and on the page)
EXPERIMENTAL = set()

# Pages that fill the whole area themselves (no outer scroll area)
FULL_PAGES = {"picker", "overlap"}

# Quick Start: the usual order for an MMD model
QUICK_STEPS = (
    ("import", "Import the model", "Drop a .pmx file on the Import page and press Import to Maya."),
    ("bones", "Standardize bone names", "Press Auto-suggest names. For names it does not know, use Copy AI prompt. Check the table, then Apply."),
    ("fk", "Create FK controls", "Select the root joint and press Create FK Controls."),
    ("limbs", "Rig arms and legs", "Click Left Leg, Build, and repeat for the other limbs."),
    ("spine", "Rig spine, neck & head", "Press Detect waist, spine & head, then Build (Neck = circle, Head = cube)."),
    ("face", "Add facial controls", "Build the face board from the model's morphs."),
    ("organize", "Organize", "Group everything under one master group."),
    ("picker", "Animate with the picker", "Open Picker, select a control and press Auto Assign: the buttons are made at once."),
)


def maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None


# ---------------------------------------------------------------------------
# Left menu rendering
# ---------------------------------------------------------------------------
_UI_FAMILIES = {
    "ko": ["Malgun Gothic", "맑은 고딕", "Segoe UI", "Noto Sans KR"],
    "ja": ["Yu Gothic UI", "Meiryo UI", "Segoe UI", "Noto Sans JP"],
    "zh": ["Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Noto Sans SC"],
    "en": ["Segoe UI", "Malgun Gothic", "Arial"],
}


ui_scale.families = lambda: list(_UI_FAMILIES.get(language(), _UI_FAMILIES["en"]))


def ui_font(pixel_size=12, weight=None, lang=None):
    """A font with real glyphs for the UI language (no fallback / fake-bold blur)."""
    f = QtGui.QFont()
    families = _UI_FAMILIES.get(lang or language(), _UI_FAMILIES["en"])
    try:
        f.setFamilies(families)
    except AttributeError:
        f.setFamily(families[0])
    f.setPixelSize(int(pixel_size))
    if weight is not None:
        f.setWeight(weight)
    f.setHintingPreference(qt_enum(QtGui.QFont, "HintingPreference", "PreferFullHinting"))
    f.setStyleStrategy(qt_enum(QtGui.QFont, "StyleStrategy", "PreferAntialias"))
    return f


_ROLE_KIND = enum_int(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole")) + 1
_ROLE_BADGE = enum_int(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole")) + 2


class NavDelegate(QtWidgets.QStyledItemDelegate):
    """Draws the menu section titles (Start / Prepare / Rig / Finish / Animate) crisply.

    They used to be disabled list items in a smaller, synthetic-bold font, so Qt painted
    them with the dim 'disabled' color and blurry hangul. Now they are painted directly:
    full-contrast color, a font with native glyphs, and a thin rule under the title."""

    def __init__(self, parent=None, header_color="#8fb9e0"):
        super().__init__(parent)
        self.header_color = QtGui.QColor(header_color)

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        if index.data(_ROLE_KIND) == "section":
            size.setHeight(px(30 if index.row() else 26))
        else:
            size.setHeight(max(size.height(), px(28)))
        return size

    def paint(self, painter, option, index):
        if index.data(_ROLE_KIND) != "section":
            super().paint(painter, option, index)
            badge = index.data(_ROLE_BADGE)
            if badge:
                self._paint_badge(painter, option, badge)
            return
        painter.save()
        painter.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        painter.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "TextAntialiasing"), True)
        r = option.rect.adjusted(px(9), px(2) if index.row() else 0, -px(8), -px(3))
        painter.setFont(ui_font(px(12), qt_enum(QtGui.QFont, "Weight", "Bold")))
        painter.setPen(self.header_color)
        text = index.data(qt_enum(QtCore.Qt, "ItemDataRole", "DisplayRole")) or ""
        painter.drawText(
            r,
            enum_int(
                qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft")
                | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignBottom")
            ),
            text,
        )
        line = QtGui.QColor(self.header_color)
        line.setAlpha(70)
        painter.setPen(QtGui.QPen(line, 1))
        y = option.rect.bottom()
        painter.drawLine(option.rect.left() + px(9), y, option.rect.right() - px(8), y)
        painter.restore()

    def _paint_badge(self, painter, option, text):
        painter.save()
        painter.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        font = ui_font(px(10), qt_enum(QtGui.QFont, "Weight", "DemiBold"))
        painter.setFont(font)
        fm = QtGui.QFontMetrics(font)
        w = text_width(fm, text) + px(10)
        h = fm.height() + 2
        rect = QtCore.QRect(option.rect.right() - w - px(6), option.rect.center().y() - h // 2, w, h)
        painter.setPen(qt_enum(QtCore.Qt, "PenStyle", "NoPen"))
        painter.setBrush(QtGui.QColor("#7a5a1c"))
        painter.drawRoundedRect(rect, px(3), px(3))
        painter.setPen(QtGui.QColor("#ffd479"))
        painter.drawText(rect, enum_int(qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter")), text)
        painter.restore()


class Collapsible(QtWidgets.QFrame):
    """A titled box whose body opens and closes (used for Advanced options)."""

    def __init__(self, title, expanded=False, parent=None):
        super().__init__(parent)
        self.setObjectName("Advanced")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 6)
        lay.setSpacing(6)
        self.toggle = QtWidgets.QToolButton()
        self.toggle.setObjectName("AdvToggle")
        self.toggle.setText(amp(title))
        self.toggle.setCheckable(True)
        self.toggle.setChecked(expanded)
        self.toggle.setToolButtonStyle(qt_enum(QtCore.Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon"))
        self.toggle.setSizePolicy(
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Expanding"),
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
        )
        self.body = QtWidgets.QWidget()
        self.body_layout = QtWidgets.QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(6)
        lay.addWidget(self.toggle)
        lay.addWidget(self.body)
        self.toggle.toggled.connect(self._set_open)
        self._set_open(expanded)

    def _set_open(self, on):
        self.body.setVisible(on)
        self.toggle.setArrowType(
            qt_enum(QtCore.Qt, "ArrowType", "DownArrow")
            if on
            else qt_enum(QtCore.Qt, "ArrowType", "RightArrow")
        )


class TabToWindowFilter(QtCore.QObject):
    """Multi-line text boxes keep Tab for themselves; hand it to the window's shortcut instead."""

    def eventFilter(self, obj, event):
        if (event.type() == qt_enum(QtCore.QEvent, "Type", "ShortcutOverride")
                and event.key() == qt_enum(QtCore.Qt, "Key", "Key_Tab")
                and event.modifiers() == qt_enum(QtCore.Qt, "KeyboardModifier", "NoModifier")):
            event.ignore()
            return True
        return super().eventFilter(obj, event)


class LoadingPopup(QtWidgets.QDialog):
    """Compact modal progress popup shown during slow Maya tasks so the UI never looks frozen."""

    def __init__(self, parent, title, message=""):
        super().__init__(parent)
        self.setObjectName("KallosLoadingPopup")
        self.setWindowTitle(title)
        self.setWindowFlags(
            qt_enum(QtCore.Qt, "WindowType", "Dialog")
            | qt_enum(QtCore.Qt, "WindowType", "CustomizeWindowHint")
            | qt_enum(QtCore.Qt, "WindowType", "WindowTitleHint")
        )
        self.setWindowModality(qt_enum(QtCore.Qt, "WindowModality", "WindowModal"))
        self.setFixedWidth(380)
        self.setFont(ui_font(px(12)))
        if parent is not None:
            self.setStyleSheet(stylesheet(settings.get("theme")))

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        self.title_lbl = QtWidgets.QLabel(title)
        self.title_lbl.setObjectName("StepTitle")
        self.title_lbl.setWordWrap(True)
        lay.addWidget(self.title_lbl)

        self.msg_lbl = QtWidgets.QLabel(message or T("Please wait…"))
        self.msg_lbl.setObjectName("Subtle")
        self.msg_lbl.setWordWrap(True)
        lay.addWidget(self.msg_lbl)

        self.bar = QtWidgets.QProgressBar()
        self.bar.setMinimumHeight(18)
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

        self.hint_lbl = QtWidgets.QLabel(T("Maya is working — this window will close automatically."))
        self.hint_lbl.setObjectName("Subtle")
        self.hint_lbl.setFont(ui_font(px(10)))
        lay.addWidget(self.hint_lbl)
        ui_scale.fit(self)

    def set_progress(self, pct=None, message=None):
        if message is not None:
            self.msg_lbl.setText(str(message))
        if pct is None or pct < 0:
            if self.bar.maximum() != 0:
                self.bar.setRange(0, 0)
                self.bar.setTextVisible(False)
        else:
            if self.bar.maximum() != 100:
                self.bar.setRange(0, 100)
                self.bar.setTextVisible(True)
            self.bar.setValue(max(0, min(100, int(pct))))
        self.repaint()
        QtWidgets.QApplication.processEvents(qt_enum(QtCore.QEventLoop, "ProcessEventsFlag", "ExcludeUserInputEvents"))

    def show_centered(self):
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            geo = parent.frameGeometry()
            pos = geo.center() - self.rect().center()
            self.move(pos)
        self.show()
        self.raise_()
        self.repaint()
        QtWidgets.QApplication.processEvents(qt_enum(QtCore.QEventLoop, "ProcessEventsFlag", "ExcludeUserInputEvents"))


MIN_WIDTH, MIN_HEIGHT = 760, 600
NAV_WIDTH = 188


def _one_character(fn):
    """The tool works on the character at the top of the window, and asks for one when that is unclear."""
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        if character.active():
            return fn(self, *args, **kwargs)
        with character.scope(character.choose(guess=False, people=self.character_box.people())):
            return fn(self, *args, **kwargs)
    return wrapper


def _my_character(fn):
    """The same, but without a chosen character the tool works on the whole scene."""
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        who = None if character.active() else character.meant(self.character_box.people())
        with character.scope(who) if who else contextlib.nullcontext():
            return fn(self, *args, **kwargs)
    return wrapper


class RiggingToolboxWindow(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(WIN_NAME)
        self.setWindowIcon(QtGui.QIcon(os.path.join(os.path.dirname(__file__), "resources", "bone2ctrl_window.png")))
        ver = maya_version_str()
        self.setWindowTitle("{} {} · Maya{}".format(PRODUCT, VERSION_LABEL, (" " + ver) if ver else ""))
        self.setWindowFlags(
            qt_enum(QtCore.Qt, "WindowType", "Window")
            | qt_enum(QtCore.Qt, "WindowType", "WindowTitleHint")
            | qt_enum(QtCore.Qt, "WindowType", "WindowSystemMenuHint")
            | qt_enum(QtCore.Qt, "WindowType", "WindowMinimizeButtonHint")
            | qt_enum(QtCore.Qt, "WindowType", "WindowMaximizeButtonHint")
            | qt_enum(QtCore.Qt, "WindowType", "WindowCloseButtonHint")
        )
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "ClickFocus"))  # a click on empty ground leaves a field
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        self.S = settings.load()
        self.setFont(ui_font(12))
        ui_scale.set_sheet(self, stylesheet(self.S.get("theme")))
        self._wheel_filter = NoWheelEventFilter(self)
        self.colors = {
            "left": side_colors.LEFT,
            "mid": side_colors.CENTER,
            "right": side_colors.RIGHT,
            "styler": side_colors.CENTER,
            "mirror_target": side_colors.RIGHT,
        }
        self._bone_records = []
        self._bones_scanned = False
        self._bone_paths = ()   # the bones that were scanned
        self._bone_owner = ""   # id of their top joint: renaming does not change it
        self._bone_drafts = {}  # new names typed for a character that is not shown right now
        self._bone_renamed = {}  # {name now: name before} of the last rename
        self._names_preset = None  # naming standard of the new names in the bone table
        self._quick_detection = None
        self._facial_sliders = {}
        self._loading_popup = None
        self._loading_depth = 0

        self._embedded = {}
        self._ai_waits = ()  # disabled while the AI works
        self._picker_help = None
        self._inputs = InputTracker(self)
        self._restored_names = None
        self.mmd_studio = None
        self._settled, self._full_size = False, ((900, 880), None)  # size at 100 %, even if the screen had no room for it
        with ui_scale.raw():
            self._build_ui()
        self._place()
        self._scale_watch = ui_scale.Watcher(self)
        self._scale_watch.changed.connect(self._rescale)
        for keys, way in ((("Ctrl+=", "Ctrl++"), 1), (("Ctrl+-",), -1), (("Ctrl+0",), 0)):
            for sequence in keys:
                short = QShortcut(QtGui.QKeySequence(sequence), self)
                short.setContext(qt_enum(QtCore.Qt, "ShortcutContext", "WindowShortcut"))
                short.activated.connect(lambda way=way: self.zoom(way))
        disable_wheel_recursive(self, self._wheel_filter)
        ui_undo.ensure_plugin()
        ui_undo.install_shortcuts(self)
        self._undo_watcher = ui_undo.UndoWatcher(self, self._after_scene_undo)
        tab = QShortcut(QtGui.QKeySequence(qt_enum(QtCore.Qt, "Key", "Key_Tab")), self)
        tab.setContext(qt_enum(QtCore.Qt, "ShortcutContext", "WindowShortcut"))
        tab.setAutoRepeat(False)
        tab.activated.connect(self.toggle_sidebar)
        self._tab_filter = TabToWindowFilter(self)
        for box in self.findChildren(QtWidgets.QPlainTextEdit):
            box.installEventFilter(self._tab_filter)
        QtCore.QTimer.singleShot(0, self._initial_refresh)

    # -- size of the interface ----------------------------------------------------------------------------
    def _place(self):
        """First size, for the screen Maya is on."""
        screen = ui_scale.screen_of(self)
        ui_scale.use(screen, (MIN_WIDTH, MIN_HEIGHT))
        self._dress()
        room = screen.availableGeometry()
        self.resize(min(px(900), int(room.width() * .96)), min(px(880), int(room.height() * .92)))
        self._full_size = (900, 880), self.size()

    def _dress(self):
        self.setFont(ui_font(px(12)))
        self.nav.setFont(ui_font(px(12)))
        ui_scale.set_sheet(self, stylesheet(self.S.get("theme")))
        ui_scale.fit(self)
        self.nav.doItemsLayout()
        self.ai.rescaled()
        if getattr(self, "lib_grid", None) is not None:
            self._run(self._lib_refresh_grid)  # its pictures are drawn in the size they are shown

    def _rescale(self, *_args):
        """The window is on another screen, or the user wants another size."""
        screen, before, state = ui_scale.screen_of(self), ui_scale.factor(), ui_scale.now()
        now = ui_scale.use(screen, (MIN_WIDTH, MIN_HEIGHT))
        if ui_scale.now() == state:
            if not self._settled:  # the first look after opening: now the real widths are known
                self._settled = True
                self._fit_width()
            return
        size, room = self.size(), screen.availableGeometry()
        full, last = self._full_size
        near = 20 * before  # Windows takes the height of the title bar off
        if last is None or abs(last.width() - size.width()) > near or abs(last.height() - size.height()) > near:  # by hand
            full = size.width() / before, size.height() / before
        self._dress()
        if not self.isMaximized():
            self.resize(min(int(full[0] * now), int(room.width() * .96)), min(int(full[1] * now), int(room.height() * .92)))
            self._full_size = full, self.size()
            frame = self.frameGeometry()
            self.move(max(room.left(), min(self.x(), room.right() - frame.width())), max(room.top(), min(self.y(), room.bottom() - frame.height())))
        QtCore.QTimer.singleShot(0, self._fit_width)
        self.update_notice.place()

    def zoom(self, way):
        """Ctrl and + or -: larger or smaller on this screen. Ctrl+0: the size that fits the screen."""
        screen = ui_scale.screen_of(self)
        ui_scale.choose(screen, ui_scale.step(screen, way > 0) if way else None)
        self._rescale()
        self._toast(T("Interface size {} %").format(int(round(ui_scale.factor() * 100))))

    def _initial_refresh(self):
        self._run(self.character_box.sync)
        start = self.S.get("last_page") if self.S.get("remember_page") else None
        self.go(start if start in self._nav_row else "ai")
        char_light.listener = self._sync_light
        self._sync_light()
        self._sync_textures()
        self._fit_width()
        self.update_notice.look()

    def _fit_width(self):
        """Open wide enough for the widest page (depends on the language and the font scale)."""
        need = 0
        for i in range(self.stack.count()):
            area = self.stack.widget(i)
            if isinstance(area, QtWidgets.QScrollArea) and area.widget() is not None:
                for w in area.widget().findChildren(QtWidgets.QWidget):
                    w.ensurePolished()  # a page that was never shown does not know yet what its style sheet adds
                if area.widget().layout() is not None:
                    area.widget().layout().invalidate()
                need = max(need, area.widget().minimumSizeHint().width()
                           + area.verticalScrollBar().sizeHint().width())
        extra = need - self.stack.width()
        if extra <= 0:
            return
        room = ui_scale.screen_of(self).availableGeometry()
        width = self.width() + extra + 4
        if room is not None:
            width = min(width, int(room.width() * 0.95))
            if self.x() + width > room.right():
                self.move(max(room.left(), room.right() - width), self.y())
        self.resize(width, self.height())

    def closeEvent(self, event):
        self.ai.close_down()
        if char_light.listener == self._sync_light:
            char_light.listener = None
        self._stop_texture_alert()
        foot_guide.restore_view()
        watcher = getattr(self, '_ue_scene_repair', None)
        if watcher is not None:
            watcher.close()
        resume_undo()
        self._undo_watcher.stop()
        self.character_box.stop()
        if getattr(self,"studio",None):
            self.studio.close()
        for key, widget in list(self._embedded.items()):
            try:
                widget.close()
            except RuntimeError:
                pass
        panel = getattr(self, "mmd_studio", None)
        worker = getattr(panel, "worker", None) if panel is not None else None
        if worker is not None:
            try:
                worker.wait()
            except RuntimeError:
                pass
        super().closeEvent(event)

    # =========================================================================
    # Layout helpers
    # =========================================================================
    def _btn(self, text, slot, tip="", primary=False, danger=False):
        b = QtWidgets.QPushButton(amp(text))
        b.setMinimumHeight(BUTTON_HEIGHT)
        b.setSizePolicy(
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Expanding"),
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
        )
        if tip:
            b.setToolTip(tip)
        if primary:
            b.setObjectName("Primary")
            b.setMinimumHeight(BUTTON_HEIGHT + 6)
        elif danger:
            b.setObjectName("Danger")
        b.clicked.connect(lambda _=False: self._act(slot))
        return b

    @staticmethod
    def _row(*items, stretches=None):
        lay = QtWidgets.QHBoxLayout()
        lay.setSpacing(6)
        for i, it in enumerate(items):
            st = stretches[i] if stretches else 1
            if isinstance(it, QtWidgets.QLayout):
                lay.addLayout(it, st)
            elif isinstance(it, str):
                lay.addWidget(QtWidgets.QLabel(it), 0)
            else:
                lay.addWidget(it, st)
        return lay

    @staticmethod
    def _grid(widgets, cols):
        g = QtWidgets.QGridLayout()
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(6)
        for i, w in enumerate(widgets):
            g.addWidget(w, i // cols, i % cols)
        for c in range(cols):
            g.setColumnStretch(c, 1)
        return g

    def _group(self, title, help_text=""):
        box = QtWidgets.QGroupBox(amp(title))
        lay = QtWidgets.QVBoxLayout(box)
        lay.setSpacing(6)
        if help_text:
            h = self._help(help_text)
            if h is not None:
                lay.addWidget(h)
        return box, lay

    def _adv(self, title):
        box = Collapsible(title, expanded=bool(self.S.get("expand_advanced")))
        return box, box.body_layout

    @staticmethod
    def _form():
        f = QtWidgets.QFormLayout()
        f.setLabelAlignment(
            qt_enum(QtCore.Qt, "AlignmentFlag", "AlignRight")
            | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter")
        )
        f.setFieldGrowthPolicy(qt_enum(QtWidgets.QFormLayout, "FieldGrowthPolicy", "AllNonFixedFieldsGrow"))
        f.setHorizontalSpacing(8)
        f.setVerticalSpacing(5)
        return f

    @staticmethod
    def _heading(text):
        """A small title inside a group, with a line after it."""
        lbl = QtWidgets.QLabel(text)
        lbl.setObjectName("SubHead")
        line = QtWidgets.QFrame()
        line.setObjectName("SubLine")
        line.setFixedHeight(1)
        lay = QtWidgets.QHBoxLayout()
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(lbl)
        lay.addWidget(line, 1)
        return lay

    @staticmethod
    def _fields(*fields, stretches=None):
        """Fields next to each other, each with its name above it: (name, widget or layout, tooltip)."""
        g = QtWidgets.QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(3)
        for c, (name, item, tip) in enumerate(fields):
            lbl = QtWidgets.QLabel(name)
            g.addWidget(lbl, 0, c)
            if isinstance(item, QtWidgets.QLayout):
                g.addLayout(item, 1, c)
                inside = [item.itemAt(i).widget() for i in range(item.count())]
            else:
                g.addWidget(item, 1, c)
                inside = [item]
            for w in [lbl] + inside:
                if tip and w is not None:
                    w.setToolTip(tip)
            g.setColumnStretch(c, stretches[c] if stretches else 1)
        return g

    @staticmethod
    def _note(text):
        lbl = QtWidgets.QLabel(text)
        lbl.setObjectName("Subtle")
        lbl.setWordWrap(True)
        return lbl

    def _help(self, text):
        """Explanatory text; hidden when 'Show help text' is off in Settings."""
        if not self.S.get("show_help", True):
            return None
        return self._note(text)

    @staticmethod
    def _check(text, checked=False, tip=""):
        c = QtWidgets.QCheckBox(amp(text))
        c.setChecked(checked)
        if tip:
            c.setToolTip(tip)
        return c

    @staticmethod
    def _combo(items):
        cb = NoWheelComboBox()
        for it in items:
            if isinstance(it, tuple):
                cb.addItem(it[1], it[0])
            else:
                cb.addItem(it, it)
        return cb

    @staticmethod
    def _dspin(lo, hi, val, step=0.1, decimals=2, width=None, suffix=""):
        sp = NoWheelDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setDecimals(decimals)
        sp.setSingleStep(step)
        sp.setValue(val)
        if suffix:
            sp.setSuffix(suffix)
        if width:
            sp.setFixedWidth(width)
        return sp

    def _page(self, key, *items):
        """Scrollable page: title + description (help) + groups."""
        title, desc = self._page_meta[key]
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        v.setContentsMargins(10, 8, 10, 10)
        v.setSpacing(10)
        v.addLayout(self._title_row(key, title))
        d = self._help(T(desc))
        if d is not None:
            v.addWidget(d)
        stretch_last = False
        for g in items:
            if g is None:
                continue
            if g == "stretch":
                stretch_last = True
                continue
            if isinstance(g, QtWidgets.QLayout):
                v.addLayout(g)
            else:
                v.addWidget(g)
        if not stretch_last:
            v.addStretch(1)
        area = QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(qt_enum(QtWidgets.QFrame, "Shape", "NoFrame"))
        area.setWidget(w)
        return area

    def _title_row(self, key, title):
        """Page title, with 'Reset to defaults' on the right."""
        th = QtWidgets.QHBoxLayout()
        th.setSpacing(8)
        t = QtWidgets.QLabel(T(title))
        t.setObjectName("PageTitle")
        th.addWidget(t, 1)
        if key in EXPERIMENTAL:
            th.addWidget(self._experimental_tag(), 0, qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"))
        if key not in ("home", "ai"):
            b = QtWidgets.QPushButton("↺  " + T("Reset to defaults"))
            b.setObjectName("ResetPage")
            if key == "picker":
                tip = T("Puts the button opacity, guides and zoom back to their defaults. "
                        "Your picker buttons are not changed.")
            else:
                tip = T("Puts the options on this page back to their defaults. The scene and the rig are not changed. "
                        "Ctrl+Z brings your values back.")
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False: self._run(lambda: self._reset_page(key)))
            th.addWidget(b)
        return th

    def _reset_page(self, key):
        if key in ("picker", "overlap"):
            if key not in self._embedded:
                return
            self._embedded[key].reset_to_defaults()
        else:
            self._inputs.reset(key)
        self.status_lbl.setText(T("{}: options are back to their defaults · Ctrl+Z to undo").format(
            T(self._page_meta[key][0])))

    def _track_page(self, key, page):
        """Undo / redo and defaults for the inputs of a page."""
        if key in ("home", "ai"):
            return  # the fields of the AI are no options of the rig, and an API key is never recorded
        # These show the scene (a rig, a pose, a morph): they are not options of the tool.
        scene = [getattr(self, n, None) for n in (
            "fkik_combo", "br_combo", "finger_combo", "spine_combo", "bs_combo", "fkik_slider", "spine_slider")]
        for name in ("br_sliders", "finger_sliders", "ss_sliders"):
            scene += getattr(self, name, {}).values()
        defaults, no_reset = {}, []
        if key == "import" and self.mmd_studio is not None:
            mmd = self.mmd_studio  # these fields start with the values of the last import
            defaults = {mmd.scale: 1.0, mmd.vrm_scale: 1.0, mmd.cache: ""}
            no_reset = [mmd.path]
        radios = page.findChildren(QtWidgets.QRadioButton)
        if radios:
            self._inputs.track_radios(key, key + ":radios", radios)
        self._inputs.discover(key, page, scene, defaults, no_reset)

    def _after_scene_undo(self):
        """Maya's undo / redo changed the scene: show what it looks like now."""
        self._textures_soon()
        self.character_box.sync_soon()
        if QtWidgets.QApplication.mouseButtons() != qt_enum(QtCore.Qt, "MouseButton", "NoButton"):
            return
        overlap = self._embedded.get("overlap")
        if overlap is not None:
            self._run(overlap.after_scene_undo)
        self._sync_light()
        key = self._page_key()
        fn = {"limbs": self._refresh_fkik_lists, "spine": self._refresh_spine_list,
              "organize": self._refresh_organizer_scan, "face": self._sync_face_after_undo,
              "quick": self._fg_refresh, "stretch": self._fs_refresh}.get(key)
        with self._inputs.quiet(), character.same_people(self._run(self.character_box.people)):
            if fn:
                self._run(fn)
            if key == "bones" or self._restored_names is not None:
                self._run(self._sync_bones_after_undo)

    def _sync_face_after_undo(self):
        bs = self.bs_combo.currentText()
        if bool(bs) != bool(cmds.ls(type="blendShape")) or (bs and not cmds.objExists(bs)):
            self._refresh_facial_ui()
            return
        for t, sr in self._facial_sliders.items():
            sr.setValue(facial_rig.get_morph_weight(bs, t), silent=True)
        self._fac_ai_update_badge()

    def _sync_bones_after_undo(self):
        names, self._restored_names = self._restored_names, None
        if self._bones_scanned and any(not cmds.objExists(r["long"]) for r in self._bone_records):
            self._scan_bones_step1(silent=True)
            self._populate_bone_table(names or {})

    def _table_names(self):
        """{current name: new name} as shown in the bone table."""
        out = {}
        for row in range(self.bone_table.rowCount()):
            old, new = self.bone_table.item(row, 0), self.bone_table.item(row, 2)
            if old and new and new.text():
                out[old.text()] = new.text()
        return out

    def _tracked_names(self):
        """The new names of the table and whose they are, for undo."""
        return {"owner": self._bone_owner, "names": self._table_names()}

    def _restore_table_names(self, tracked):
        if tracked["owner"] != self._bone_owner:
            return  # the table shows another character by now
        self._restored_names = tracked["names"]
        self._populate_bone_table(tracked["names"])

    @staticmethod
    def _experimental_tag():
        tag = QtWidgets.QLabel(T("Experimental"))
        tag.setObjectName("ExperimentalTag")
        tag.setToolTip(T("Experimental feature: results may change in later versions."))
        return tag

    def _full_page(self, key, widget):
        """Page whose content manages its own scrolling (embedded tools)."""
        title, desc = self._page_meta[key]
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        v.setContentsMargins(10, 8, 10, 6)
        v.setSpacing(6)
        v.addLayout(self._title_row(key, title))
        d = self._help(T(desc))
        if d is not None:
            v.addWidget(d)
        v.addWidget(widget, 1)
        if key == "picker":
            self._picker_help = d
        return w

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # In a low window the figure needs the room more than the page description does.
        if self._picker_help is not None:
            self._picker_help.setVisible(self.height() >= 720)

    def _set_badge(self, label, text, ok):
        label.setText(text)
        label.setObjectName("BadgeOk" if ok else "BadgeWarn")
        label.style().unpolish(label)
        label.style().polish(label)

    def _act(self, fn):
        """A button: everything it does (scene and fields) is one Ctrl+Z."""
        with self._inputs.batch():
            return self._run(fn)

    def _run(self, fn):
        try:
            return fn()
        except Exception as e:
            resume_undo()
            err_text = str(e)
            first_line = err_text.splitlines()[0] if err_text else repr(e)
            self.status_lbl.setText(T("Error: {}").format(first_line))
            cmds.warning("BONE2CTRL: {}".format(err_text))
            return None

    def _toast(self, msg):
        self.status_lbl.setText(msg)
        try:
            cmds.inViewMessage(amg=msg, pos="botCenter", fade=True)
        except Exception:
            pass

    def _with_loading(self, title, fn, message=""):
        """Run `fn(progress_cb)` while displaying a centered LoadingPopup (re-entrant safe)."""
        outer = (self._loading_depth == 0)
        self._loading_depth += 1
        if outer:
            popup = LoadingPopup(self, title, message or T("Please wait…"))
            self._loading_popup = popup
            QtWidgets.QApplication.setOverrideCursor(qt_enum(QtCore.Qt, "CursorShape", "WaitCursor"))
            popup.show_centered()
        elif self._loading_popup is not None:
            self._loading_popup.set_progress(None, message or title)

        def _progress(pct=None, msg=None):
            if self._loading_popup is not None:
                self._loading_popup.set_progress(pct, msg)

        try:
            return fn(_progress)
        finally:
            self._loading_depth = max(0, self._loading_depth - 1)
            if outer:
                try:
                    QtWidgets.QApplication.restoreOverrideCursor()
                except Exception:
                    pass
                if self._loading_popup is not None:
                    try:
                        self._loading_popup.close()
                        self._loading_popup.deleteLater()
                    except RuntimeError:
                        pass
                    self._loading_popup = None

    # =========================================================================
    # Root layout
    # =========================================================================
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 6)
        root.setSpacing(6)

        root.addWidget(self._build_texture_alert())

        header = QtWidgets.QWidget()
        head = QtWidgets.QHBoxLayout(header)
        head.setContentsMargins(0, 0, 0, 0)
        t_lbl = QtWidgets.QLabel(PRODUCT)
        t_lbl.setObjectName("Title")
        v_lbl = QtWidgets.QLabel(VERSION_LABEL)
        v_lbl.setObjectName("BetaBadge")
        v_lbl.setToolTip("BONE2CTRL " + VERSION_LABEL)
        head.addWidget(t_lbl)
        head.addWidget(v_lbl)
        head.addSpacing(10)
        head.addWidget(QtWidgets.QLabel(T("Character")))
        self.character_box = CharacterBox(lambda: self._loading_depth > 0)
        head.addWidget(self.character_box, 1)
        head.addStretch(1)
        self.light_btn = QtWidgets.QPushButton()
        self.light_btn.setCheckable(True)
        self.light_btn.setToolTip(T(
            "Character light: the face and the side in shadow stay bright, as in MMD. It works inside the materials, so "
            "no light is added to the scene. Click to switch it on or off for this scene and for the next imports."))
        self.light_btn.clicked.connect(lambda _=False: self._run(self._toggle_light))
        self._ai_waits += (self.light_btn,)
        self.light_btn.setMinimumHeight(BUTTON_HEIGHT)
        head.addWidget(self.light_btn)
        for text, slot, tip in (
            ("?  " + T("Quick Start"), lambda: self.go("home"), T("Step-by-step guide for new users")),
            ("⚙  " + T("Settings"), self._open_settings, T("Language, help text, safety options and naming")),
        ):
            b = QtWidgets.QPushButton(text)
            b.setToolTip(tip)
            b.setMinimumHeight(BUTTON_HEIGHT)
            b.clicked.connect(lambda _=False, _s=slot: self._run(_s))
            head.addWidget(b)
            self._ai_waits += (b,)
        root.addWidget(header)
        self.update_notice = Notice(self, VERSION, header)

        # status label must exist before any page refresh runs
        self.status_lbl = self._note(T("Ready · the mouse wheel never changes values · one slider drag = one undo · Ctrl+Z / Ctrl+Y move sliders too"))
        self.status_lbl.setObjectName("StatusBar")

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(8)
        self.nav = QtWidgets.QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setFixedWidth(NAV_WIDTH)
        self._nav_delegate = NavDelegate(self.nav, nav_header_color(self.S.get("theme")))
        self.nav.setItemDelegate(self._nav_delegate)
        self.nav.setVerticalScrollBarPolicy(qt_enum(QtCore.Qt, "ScrollBarPolicy", "ScrollBarAsNeeded"))
        self.stack = QtWidgets.QStackedWidget()
        body.addWidget(self.nav)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)
        root.addWidget(self.status_lbl)

        builders = {
            "ai": (self._build_ai_page, None),
            "home": (self._build_home_page, None),
            "import": (self._build_mmd_studio_page, None),
            "bones": (self._build_rename_page, self._refresh_rename_tab),
            "fk": (self._build_joint_page, None),
            "quick": (self._build_quick_page, self._fg_refresh),
            "limbs": (self._build_limb_page, self._refresh_fkik_lists),
            "spine": (self._build_spine_page, self._refresh_spine_list),
            "stretch": (self._build_stretch_page, self._fs_refresh),
            "face": (self._build_facial_page, self._refresh_facial_ui),
            "library": (self._build_library_page, None),
            "mirror": (self._build_mirror_page, None),
            "style": (self._build_styler_page, None),
            "organize": (self._build_organizer_page, self._refresh_organizer_scan),
            "picker": (self._build_picker_page, self._open_picker),
            "overlap": (self._build_overlap_page, self._open_overlap),
            "mocap": (self._build_mocap_page, None),
            "export": (self._build_export_page, lambda: self.export_page.refresh()),
        }
        self._page_meta = {}
        for _sec, pages in NAV + (("", TOP_PAGES),):
            for key, title, desc in pages:
                self._page_meta[key] = (title, desc)

        self._page_index = {}   # key -> stack index
        self._nav_row = {}      # key -> nav row
        self._row_key = {}      # nav row -> key
        self._page_refresh = {}
        self._shown = None      # key of the page on screen

        def add_page(key):
            build, refresh = builders[key]
            page = build()
            self._track_page(key, page)
            self._page_index[key] = self.stack.addWidget(page)
            if refresh:
                self._page_refresh[key] = refresh

        for sec, pages in NAV:
            label = T(sec)
            hdr = QtWidgets.QListWidgetItem(label.upper() if label.isascii() else label)
            # Enabled but not selectable: a disabled item is painted dim and blurry.
            hdr.setFlags(qt_enum(QtCore.Qt, "ItemFlag", "ItemIsEnabled"))
            hdr.setData(_ROLE_KIND, "section")
            self.nav.addItem(hdr)
            for key, title, _desc in pages:
                add_page(key)
                item = QtWidgets.QListWidgetItem("   " + T(title))
                item.setToolTip(T(_desc))
                if key in EXPERIMENTAL:
                    item.setData(_ROLE_BADGE, T("Experimental"))
                    item.setToolTip(T(_desc) + "\n" + T("Experimental feature: results may change in later versions."))
                self.nav.addItem(item)
                row = self.nav.count() - 1
                self._nav_row[key] = row
                self._row_key[row] = key
        for key, _title, _desc in TOP_PAGES:
            add_page(key)
        self.nav.currentRowChanged.connect(self._on_nav_changed)
        self.character_box.changed.connect(lambda: self._run(self._character_changed))
        self.character_box.chosen.connect(lambda: self._run(self._character_chosen))

    # =========================================================================
    # Warning at the very top: textures without a file
    # =========================================================================
    _alert_hidden = frozenset()  # (node, path) of the textures whose warning was closed
    _alert_lost = ()

    def _build_texture_alert(self):
        bar = QtWidgets.QFrame()
        bar.setObjectName("TextureAlert")
        row = QtWidgets.QHBoxLayout(bar)
        row.setContentsMargins(10, 5, 6, 5)
        row.setSpacing(6)
        self._alert_lbl = QtWidgets.QLabel()
        self._alert_lbl.setWordWrap(True)
        row.addWidget(self._alert_lbl, 1)
        self._alert_fix = QtWidgets.QPushButton(T("Recover textures"))
        self._alert_fix.setObjectName("Primary")
        self._alert_fix.setToolTip(T("Searches the disks of this computer for the files, also when they were moved, renamed, "
                                     "translated or left in a .zip, and connects them. Your files are not changed."))
        self._alert_fix.clicked.connect(lambda _=False: self._act(self._recover_textures))
        self._alert_folder = QtWidgets.QPushButton(T("Choose folder…"))
        self._alert_folder.setToolTip(T("Search in a folder you choose, for example on a network drive."))
        self._alert_folder.clicked.connect(lambda _=False: self._act(self._recover_textures_in))
        for b in (self._alert_fix, self._alert_folder):
            b.setMinimumHeight(BUTTON_HEIGHT)
            row.addWidget(b)
            self._ai_waits += (b,)
        cross = IconButton("cross", self._hide_texture_alert,
                           T("Hide this warning. It comes back when other textures are missing."), 14)
        cross.setFixedSize(px(26), BUTTON_HEIGHT)
        row.addWidget(cross)
        bar.hide()
        self._alert = bar
        self._alert_tried = ()  # nodes that a search did not find
        self._alert_timer = QtCore.QTimer(self)
        self._alert_timer.setSingleShot(True)
        self._alert_timer.setInterval(250)
        self._alert_timer.timeout.connect(self._sync_textures)
        known = set(om.MEventMessage.getEventNames())
        self._alert_ids = [om.MEventMessage.addEventCallback(e, self._textures_soon)
                           for e in ("SceneOpened", "NewSceneOpened", "SceneImported") if e in known]
        texture_recovery.listener = self._textures_soon
        return bar

    def _textures_soon(self, *_args):
        try:
            self._alert_timer.start()
        except RuntimeError:
            self._stop_texture_alert()  # the window is gone

    def _stop_texture_alert(self):
        ids, self._alert_ids = self._alert_ids, []
        for i in ids:
            om.MMessage.removeCallback(i)
        if texture_recovery.listener == self._textures_soon:
            texture_recovery.listener = None

    def _hide_texture_alert(self):
        """Not again for these textures as long as Maya runs, also not after the window was opened anew."""
        type(self)._alert_hidden = self._alert_hidden | set(self._alert_lost)
        self._alert.hide()

    def _sync_textures(self):
        try:
            lost = texture_recovery.missing()
        except RuntimeError:
            return  # a scene is being loaded: its event comes after this
        self._alert_lost = lost
        self._alert.setVisible(not set(lost) <= self._alert_hidden)
        if not lost:
            self._alert_tried = ()
            return
        names = [os.path.basename(path.replace("\\", "/")) or node for node, path in lost]
        tried = {node for node, _path in lost} <= set(self._alert_tried)
        self._alert_lbl.setText("⚠  " + (
            T("{} textures were not found on this computer. Choose the folder they are in, or export them again.") if tried
            else T("{} textures are missing: their files were moved, renamed or deleted.")).format(len(lost)))
        self._alert_lbl.setToolTip("\n".join(names[:25]) + ("\n…" if len(names) > 25 else ""))

    def _recover_textures_in(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, T("Folder with the textures"))
        if folder:
            self._recover_textures((folder,))

    def _recover_textures(self, roots=()):
        box = QtWidgets.QProgressDialog(T("Searching for the textures…"), T("Stop"), 0, 100, self)
        box.setWindowTitle(T("Recover textures"))
        box.setWindowModality(qt_enum(QtCore.Qt, "WindowModality", "WindowModal"))
        box.setMinimumDuration(400)
        box.setMinimumWidth(px(460))
        box.setAutoReset(False)

        def progress(folder, share):
            box.setValue(int(share * 99))
            box.setLabelText(T("Searching for the textures…") + "\n" + (folder if len(folder) < 64 else "…" + folder[-62:]))
            QtWidgets.QApplication.processEvents()
            return not box.wasCanceled()

        try:
            report = texture_recovery.recover(roots=roots, progress=progress)
        finally:
            box.close()
            box.deleteLater()
        if not report["cancelled"]:
            self._alert_tried = [node for node, _name in report["left"]]
        self._sync_textures()
        text = T("Textures recovered: {} · still missing: {}").format(len(report["fixed"]), len(report["left"]))
        if report["locked"]:
            text += " · " + T("locked: {}").format(len(report["locked"]))
        if report["fixed"]:
            text += " · " + T("Save the scene to keep this.")
        self._toast(text)
        return report

    def _page_key(self):
        return self._shown

    def _character_changed(self):
        """Another character is meant: nothing on screen may still show the old one."""
        self.status_lbl.setText(T("Character: {}").format(self.character_box.currentText()))
        self._qr_sync()
        if self._bones_scanned:
            names = self._table_names()
            if names and self._bone_records:
                self._bone_drafts[self._bone_paths] = names
            self._bone_renamed = {}
            self._clear_bone_table()
        fn = self._page_refresh.get(self._page_key())
        if fn:
            self._run(fn)

    def _character_chosen(self):
        if self._page_key() == "bones" and not self._bone_records:
            self._scan_bones_step1(silent=True)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == qt_enum(QtCore.QEvent, "Type", "ActivationChange") and hasattr(self, "character_box"):
            self.character_box.sync_soon()
            self._sync_light()
            self._textures_soon()

    def go(self, key):
        row = self._nav_row.get(key)
        if row is not None:
            self.nav.setCurrentRow(row)
        elif key in self._page_index:
            # Not in the menu: rest on the first section title, which is never highlighted.
            self.nav.blockSignals(True)
            self.nav.setCurrentRow(0)
            self.nav.blockSignals(False)
            self._show_page(key)

    def _sync_light(self):
        """The button shows what the scene has (after undo, opening a scene, an import ...)."""
        try:
            on = char_light.state()
            self.light_btn.setChecked(on)
            self.light_btn.setText("☀  " + (T("Light on") if on else T("Light off")))
        except RuntimeError:
            pass  # the window is closing, or a scene is being loaded

    def _toggle_light(self):
        on = not char_light.state()
        settings.set_value("character_light", on)
        try:
            count = char_light.turn_on() if on else char_light.turn_off()
        finally:
            self._sync_light()
        if count:
            text = T("Character light on · {} materials") if on else T("Character light off · {} materials")
            self.status_lbl.setText(text.format(count))
        elif char_light.is_locked():
            settings.set_value("character_light", not on)
            self._sync_light()
            self.status_lbl.setText(T("{} is locked by a referenced file. Change it in the rig file itself.").format(
                T("Character light")))
        else:
            self.status_lbl.setText(T("New characters come in with the light. Nothing to change in this scene.") if on
                                    else T("New characters come in without the light. Nothing to change in this scene."))

    def toggle_sidebar(self):
        """Tab: hide / show the menu on the left, on every page."""
        hide = not self.nav.isHidden()
        if hide and self.nav.hasFocus():
            self.stack.setFocus()
        # Without the menu the window may become narrower; pages keep the same minimum room.
        self.setMinimumWidth(px(MIN_WIDTH - NAV_WIDTH if hide else MIN_WIDTH))
        self.nav.setVisible(not hide)
        # Windows can report a slightly smaller size just after this, so settle the width afterwards.
        QtCore.QTimer.singleShot(80, self._settle_width)
        self.status_lbl.setText(T("Menu hidden · press Tab to show it again") if hide
                                else T("Menu shown · press Tab to hide it"))

    def _settle_width(self):
        if self.width() < self.minimumWidth():
            self.resize(self.minimumWidth(), self.height())

    def _on_nav_changed(self, row):
        key = self._row_key.get(row)
        if not key:
            # Section titles cannot be selected: jump to the first page below it.
            nxt = row + 1
            if nxt < self.nav.count() and nxt in self._row_key:
                self.nav.setCurrentRow(nxt)
            return
        self._show_page(key)

    def _show_page(self, key):
        self._shown = key
        self.stack.setCurrentIndex(self._page_index[key])
        if self.S.get("remember_page") and key in self._nav_row:
            settings.set_value("last_page", key)
        self._run(self.character_box.sync)
        fn = self._page_refresh.get(key)
        if fn:
            self._run(fn)

    def _set_nav_count(self, key, count):
        row = self._nav_row.get(key)
        if row is None:
            return
        title = T(self._page_meta[key][0])
        self.nav.item(row).setText("   " + (u"{}  ({})".format(title, count) if count else title))

    def _open_settings(self):
        from .ui_settings import SettingsDialog

        before = self.S["light_shade"], self.S["light_strength"]
        dlg = SettingsDialog(VERSION_LABEL, self)
        if exec_qt(dlg) != qt_enum(QtWidgets.QDialog, "DialogCode", "Accepted"):
            return
        self.S = settings.load()
        if dlg.needs_rebuild:
            QtCore.QTimer.singleShot(0, show)
        else:
            self.apply_theme()
            self._rescale()
            self._toast(T("Settings saved"))
        light = self.S["light_shade"], self.S["light_strength"]
        if light != before:
            char_light.set_values(*light)

    def apply_theme(self, theme=None):
        """Re-style the open window (no rebuild needed)."""
        theme = theme or self.S.get("theme")
        ui_scale.set_sheet(self, stylesheet(theme))
        self._nav_delegate.header_color = QtGui.QColor(nav_header_color(theme))
        self.nav.viewport().update()

    # =========================================================================
    # Page: Quick Start
    # =========================================================================
    def _face_options(self):
        """The options of the Face page for build_facial_gui_board()."""
        return dict(
            max_sliders=self.fac_max_spin.value(),
            placement=self.fac_place_cb.currentData(),
            board_scale=self.fac_scale_sp.value(),
            sync_other_blendshapes=self.fac_sync_bs_chk.isChecked(),
        )

    def _ai_options(self):
        """What the AI builds with: the options set on the other pages."""
        load = dict(scale=1.0, vrm_scale=1.0, split=False, joints=True, morphs=True, material=1, roots=[],
                    cache_dir=None, ascii_cache=True, encoding="cp932", vrm_options=None)
        if self.mmd_studio is not None:
            load.update(self.mmd_studio.import_options())
        return {"import": load, "build": self._qr_options(), "face": self._face_options(),
                "organize": self._org_options()}

    def _ai_busy(self, on):
        """While the AI works, the rest of the window waits. Afterwards every page shows the new scene."""
        for w in (self.nav, self.character_box) + self._ai_waits:
            w.setEnabled(not on)
        if not on:
            self._run(self.character_box.sync)
            self._run(self._qr_sync)
            self._run(self._sync_bones_after_undo)

    def _build_ai_page(self):
        self.ai = AiPanel(self)
        self.ai.busy.connect(self._ai_busy)
        return self.ai

    def _build_home_page(self):
        intro = self._note(T("BONE2CTRL turns an MMD / VRM model into an animation-ready Maya rig. "
                             "Do the steps in order; each one has its own page in the menu on the left. "
                             "Hover over any button to see what it does."))
        g, gl = self._group(T("Rig an MMD model"))
        for i, (key, title, desc) in enumerate(QUICK_STEPS, 1):
            card = QtWidgets.QFrame()
            card.setObjectName("StepCard")
            h = QtWidgets.QHBoxLayout(card)
            h.setContentsMargins(8, 6, 8, 6)
            num = QtWidgets.QLabel(str(i))
            num.setObjectName("StepNum")
            num.setAlignment(qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter"))
            col = QtWidgets.QVBoxLayout()
            col.setSpacing(1)
            tl = QtWidgets.QLabel(T(title))
            tl.setObjectName("StepTitle")
            col.addWidget(tl)
            col.addWidget(self._note(T(desc)))
            go = QtWidgets.QPushButton(T("Open") + "  →")
            go.setMinimumHeight(BUTTON_HEIGHT)
            go.setFixedWidth(110)
            go.clicked.connect(lambda _=False, _k=key: self.go(_k))
            h.addWidget(num)
            h.addLayout(col, 1)
            h.addWidget(go)
            gl.addWidget(card)

        g2, gl2 = self._group(T("Other ways to start"))
        gl2.addLayout(self._row(
            self._note(T("The AI does every step from the model file to the finished rig. You can watch what it does.")),
            self._btn(T("AI Assistance") + "  →", lambda: self.go("ai")), stretches=(3, 1)))
        gl2.addLayout(self._row(
            self._note(T("Already have a skeleton? Auto-detect & build Spine, Neck, Head, Arms, Legs & Fingers in one click.")),
            self._btn(T("Quick Menu") + "  →", lambda: self.go("quick"), primary=True), stretches=(3, 1)))
        gl2.addLayout(self._row(
            self._note(T("Save your favorite custom curve shapes and reuse them anytime from a visual grid.")),
            self._btn(T("Control Library") + "  →", lambda: self.go("library")), stretches=(3, 1)))

        g3, gl3 = self._group(T("Tips"))
        for tip in (
            T("Ctrl+Z undoes any build step, and one slider drag is a single undo."),
            T("Ctrl+Z / Ctrl+Y also move the sliders back and forth with the scene."),
            T("Picker and overlap are in the 4 Animate section of the menu."),
            T("Settings: change the language, hide help text, or turn safety options on and off."),
            T("Options you rarely need are inside the Advanced boxes. Click a box title to open it."),
            T("Errors are shown in the status line at the bottom of the window."),
        ):
            gl3.addWidget(self._note(u"•  " + tip))
        return self._page("home", intro, g, g2, g3)

    # =========================================================================
    # Page: Import (MMD Studio)
    # =========================================================================
    def _build_mmd_studio_page(self):
        self.mmd_studio = None
        try:
            from .mmd_studio.ui import MMDStudioPanel

            self.mmd_studio = MMDStudioPanel(self)
            return self._page("import", self.mmd_studio, "stretch")
        except Exception as exc:
            import traceback

            box, lay = self._group("MMD Studio")
            lay.addWidget(self._note(T("MMD Studio could not be loaded: {}").format(exc)))
            err = QtWidgets.QPlainTextEdit(traceback.format_exc())
            err.setReadOnly(True)
            lay.addWidget(err)
            return self._page("import", box)

    # =========================================================================
    # Pages: Picker (Arugs) and overlap, embedded with the toolbox theme
    # =========================================================================
    def _embed_host(self, key):
        host = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        holder = self._note(T("Loading…"))
        holder.setAlignment(qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter"))
        lay.addWidget(holder, 1)
        host._placeholder = holder
        setattr(self, "_host_" + key, host)
        return self._full_page(key, host)

    @staticmethod
    def _made(factory, host):
        with ui_scale.raw():
            widget = factory(host)
        return ui_scale.fit(widget)

    def _mount(self, key, factory):
        """Create an embedded tool the first time its page is opened (keeps start-up fast
        and registers its Maya callbacks only when used)."""
        if key in self._embedded:
            return self._embedded[key]
        host = getattr(self, "_host_" + key)
        try:
            widget = self._with_loading(
                T("Loading {}").format(T(self._page_meta[key][0])),
                lambda _prog: self._made(factory, host),
                T("Initializing tool interface…"),
            )
        except Exception as exc:
            import traceback

            host._placeholder.setText(T("Could not load this tool: {}").format(exc))
            err = QtWidgets.QPlainTextEdit(traceback.format_exc())
            err.setReadOnly(True)
            host.layout().addWidget(err, 1)
            raise
        host._placeholder.hide()
        host.layout().addWidget(widget, 1)
        disable_wheel_recursive(widget, self._wheel_filter)
        self._embedded[key] = widget
        return widget

    def _build_picker_page(self):
        return self._embed_host("picker")

    def _open_picker(self):
        def factory(host):
            from .picker.ui.main_window import ArugsMainWindow

            win = ArugsMainWindow(parent=host, embedded=True)
            # Same text size as the menu on the left, so the tools leave room for the figure.
            f = ui_font(12)
            fams = (f.families() if hasattr(f, "families") else []) or [f.family()]
            win.setStyleSheet("QWidget {{ font-family: {}; font-size: 12px; }}".format(
                ", ".join('"{}"'.format(n) for n in fams)))
            return win

        self._mount("picker", factory)

    def make_picker(self, joint):
        """Buttons for one character, made by the picker's built-in AI. `joint` is the id or name of one of its nodes."""
        self._open_picker()
        node = (cmds.ls(joint, long=True) or [""])[0] if joint else ""
        return self._embedded["picker"].auto_assign(roots=[node] if node else [], quiet=True, keep_other=True)

    def _build_overlap_page(self):
        return self._embed_host("overlap")

    def _open_overlap(self):
        def factory(host):
            from .motion_ot.embedded import MotionPage
            return MotionPage(host)

        self._mount("overlap", factory)

    # =========================================================================
    # Page: Bone names
    # =========================================================================
    def _build_rename_page(self):
        ext_g, el = self._group(T("1. Rename bones"),
                                T("Scan the scene, let the toolbox suggest names, check the table, then apply."))
        self.bone_status_badge = QtWidgets.QLabel(T("Not scanned yet · press 'Scan bones'"))
        self.bone_status_badge.setObjectName("BadgeWarn")
        el.addWidget(self.bone_status_badge)

        self.rename_preset_combo = self._combo([
            (bone_renamer.PRESET_STANDARD, T("Standard Maya English (for this toolbox)")),
            (bone_renamer.PRESET_ADV_SKEL, T("Advanced Skeleton (biped · NameMatcher)")),
        ])
        self.rename_preset_combo.currentIndexChanged.connect(self._on_rename_preset_changed)
        el.addLayout(self._row(T("Naming standard"), self.rename_preset_combo, stretches=(0, 1)))

        self.as_opt_widget = QtWidgets.QWidget()
        as_lay = QtWidgets.QHBoxLayout(self.as_opt_widget)
        as_lay.setContentsMargins(0, 0, 0, 0)
        as_lay.setSpacing(8)
        self.as_use_namespace = self._check(
            T("Put bones in the NameMatcher: namespace"), True,
            T("Avoids name clashes with the Advanced Skeleton FitSkeleton."))
        self.as_include_secondary = self._check(
            T("Include secondary bones (hair, clothes)"), False,
            T("Off = only the ~60 core bones are sent to AI, which keeps the answer accurate."))
        as_lay.addWidget(self.as_use_namespace)
        as_lay.addWidget(self.as_include_secondary)
        as_lay.addStretch(1)
        self.as_opt_widget.setVisible(False)
        el.addWidget(self.as_opt_widget)

        el.addLayout(self._row(
            self._btn(T("Scan bones"), self._scan_bones_step1),
            self._btn(T("Auto-suggest names"), self._auto_suggest_bone_names,
                      T("Suggests a name for every bone using the naming standard above."), primary=True),
            self._btn(T("Copy AI prompt"), self._copy_ai_bone_prompt,
                      T("An AI can name every bone, also those the dictionary does not know. Copies the request and the "
                        "bone list for the naming standard above: paste it into ChatGPT, Claude, Gemini or any other AI chat."),
                      primary=True),
            self._btn(T("Paste AI answer"), self._paste_ai_bone_answer,
                      T("Copy the whole answer of the AI, then press this. The names go into the table."), primary=True),
            stretches=(2, 3, 3, 3)))

        self.bone_table = QtWidgets.QTableWidget(0, 4)
        self.bone_table.setHorizontalHeaderLabels(
            [T("Current name"), T("Original (.namae)"), T("New name (editable)"), T("Skin")])
        self.bone_table.setMinimumHeight(280)
        ui_scale.rows(self.bone_table.verticalHeader(), 22)
        hdr = self.bone_table.horizontalHeader()
        hdr.setSectionResizeMode(0, qt_enum(QtWidgets.QHeaderView, "ResizeMode", "Stretch"))
        hdr.setSectionResizeMode(1, qt_enum(QtWidgets.QHeaderView, "ResizeMode", "Interactive"))
        hdr.setSectionResizeMode(2, qt_enum(QtWidgets.QHeaderView, "ResizeMode", "Stretch"))
        hdr.setSectionResizeMode(3, qt_enum(QtWidgets.QHeaderView, "ResizeMode", "ResizeToContents"))
        ui_scale.column(self.bone_table, 1, 130)
        el.addWidget(self.bone_table, 1)
        el.addLayout(self._row(
            self._btn(T("Apply new names"), self._apply_bone_renames, primary=True),
            self._btn(T("Restore original names"), self._restore_bone_names, danger=True),
            stretches=(2, 1)))
        el.addLayout(self._row(
            self._btn(
                T("Save Advanced Skeleton NameMatcher preset (1-click)"),
                self._install_as_namematcher_preset,
                T("Automatically finds Advanced Skeleton on this Maya and saves MMD_AdvancedSkeleton.txt into its NameMatcher preset folder."),
            ),
            self._btn(
                T("AS folder…"),
                self._choose_as_namematcher_folder,
                T("Manually select your Advanced Skeleton or NameMatcher folder (remembered for 1-click saves)."),
            ),
            stretches=(3, 1)))

        adv_g, al = self._adv(T("Advanced: AI mapping (JSON) and rename options"))
        al.addWidget(self._note(T("The name list as text. Edit it, or open one from a file, then load it into the table.")))
        self.ai_json_edit = QtWidgets.QPlainTextEdit()
        self.ai_json_edit.setMaximumHeight(90)
        self.ai_json_edit.setPlaceholderText(T('Paste the mapping JSON here, e.g. {"hidariude": "UpperArm_L"}'))
        self.ai_json_edit.setFont(QtGui.QFont("Consolas", 9))
        al.addWidget(self.ai_json_edit)
        al.addLayout(self._grid([
            self._btn(T("JSON → table"), self._load_json_into_table),
            self._btn(T("Open JSON file"), self._import_bone_json_file),
            self._btn(T("Save bone list (JSON)"), self._export_bone_json),
            self._btn(T("Select bone of table row"), self._select_bone_from_table),
        ], 2))
        self.ren_upd_expr = self._check(T("Also update bone names inside expressions"), True)
        self.ren_upd_ctrl = self._check(T("Also rename matching *_ctrl controls"), True)
        al.addLayout(self._row(self.ren_upd_expr, self.ren_upd_ctrl))

        cln_g, cl = self._group(T("2. Clean up duplicate bones (optional)"),
                                T("Removes unskinned duplicate leg/IK bones, merges arm/wrist sub-twists (Part2–4 → Part1) "
                                  "and removes conflicting expressions. Bones with skin weights are always protected."))
        self.cleanup_mode_combo = self._combo([
            (bone_renamer.CLEANUP_MODE_KEEP_SKINNED,
             T("Delete unskinned duplicate bones + conflicting expressions (recommended)")),
            (bone_renamer.CLEANUP_MODE_EXPRESSIONS_ONLY,
             T("Delete conflicting expressions only + reset rotation (repairs twisted arms)")),
            (bone_renamer.CLEANUP_MODE_MERGE_DBONE,
             T("Move D-bone weights to normal bones, then delete D-bones")),
        ])
        cl.addLayout(self._row(T("Method"), self.cleanup_mode_combo, stretches=(0, 1)))
        self.cleanup_twists_chk = self._check(
            T("Merge arm/wrist multi-twist sub-bones (ElbowPart2–4 → ElbowPart1)"), True,
            T("Prevents frozen sub-twist bones next to the wrist when expressions are removed or when using Advanced Skeleton."))
        cl.addWidget(self.cleanup_twists_chk)
        cl.addWidget(self._studio_button("Twist","트위스트 분배 · 미리보기","Twist distribution & preview"))
        self.cleanup_status_badge = QtWidgets.QLabel(T("Not diagnosed yet · skinned bones are protected"))
        self.cleanup_status_badge.setObjectName("Subtle")
        self.cleanup_status_badge.setWordWrap(True)
        cl.addWidget(self.cleanup_status_badge)
        cl.addLayout(self._row(
            self._btn(T("Diagnose"), self._auto_plan_dbone_cleanup,
                      T("Finds unskinned duplicate bones, multi-twist sub-bones and conflicting expressions."), primary=True),
            self._btn(T("Run safe cleanup"), self._apply_dbone_cleanup, T("Ctrl+Z can undo it."), danger=True)))

        cadv_g, cal = self._adv(T("Advanced: cleanup plan (JSON) and AI"))
        cal.addWidget(self._btn(T("Copy AI cleanup prompt"), self._copy_dbone_cleanup_prompt,
                                T("Copies core bones, rotations, skin weights and expressions with a safe-cleanup prompt.")))
        self.cleanup_json_edit = QtWidgets.QPlainTextEdit()
        self.cleanup_json_edit.setMaximumHeight(80)
        self.cleanup_json_edit.setPlaceholderText(T("Diagnose fills this in, or paste an AI answer here."))
        self.cleanup_json_edit.setFont(QtGui.QFont("Consolas", 9))
        cal.addWidget(self.cleanup_json_edit)
        cal.addWidget(self._btn(T("Check plan"), self._preview_dbone_cleanup))

        as_g, asl = self._group(
            T("3. Advanced Skeleton Bridge (1-click prep & wrist fix)"),
            T("Prepares PMX / VRM skeletons cleanly for Advanced Skeleton 5/6 so the wrist never twists or collapses."))
        self.as_consolidate_twists_chk = self._check(
            T("Merge arm/wrist sub-twists (Part2–4 → Part1)"), True,
            T("Transfers forearm/upperarm sub-twist weights cleanly to Part1 with 0% weight loss."))
        self.as_dual_quat_chk = self._check(
            T("Dual Quaternion skinning (replaces PMX SDEF)"), True,
            T("Prevents candy-wrapper volume collapse at the wrist."))
        asl.addLayout(self._row(self.as_consolidate_twists_chk, self.as_dual_quat_chk))
        asl.addWidget(self._btn(
            T("1-Click Prepare for Advanced Skeleton"), self._as_one_click_prepare,
            T("Renames to NameMatcher:, cleans D-bones & expressions, merges wrist sub-twists, fixes bind rotates, sets Dual Quaternion, and updates MMD_AdvancedSkeleton.txt."),
            primary=True))
        asl.addWidget(self._note(
            T("Built-in dictionary covers MMD / VRM / Mixamo / Unreal. For custom bone names, copy the AI prompt below and paste the JSON answer.")))
        asl.addLayout(self._row(
            self._btn(
                T("Copy AI AS prep prompt (any character)"), self._as_copy_ai_prompt,
                T("Copies a modern prompt with this character's bones & expressions so any AI returns a combined rename + cleanup JSON for Advanced Skeleton.")),
            self._btn(
                T("Apply AI JSON & prepare AS"), self._as_apply_ai_prepare,
                T("Applies the pasted AI JSON (rename + cleanup) and runs the full Advanced Skeleton wrist-safe preparation."))))
        self.as_ai_json_edit = QtWidgets.QPlainTextEdit()
        self.as_ai_json_edit.setMaximumHeight(74)
        self.as_ai_json_edit.setFont(QtGui.QFont("Consolas", 9))
        self.as_ai_json_edit.setPlaceholderText(
            T('Paste AI JSON here ({"rename": {...}, "cleanup": {...}} or {"old": "NameMatcher:Wrist_L"})'))
        asl.addWidget(self.as_ai_json_edit)
        asl.addLayout(self._row(
            self._btn(
                T("Check / fix AS FitSkeleton (before Build)"), self._as_fix_fitskeleton,
                T("Run after snapping FitSkeleton via NameMatcher and before clicking Build AdvancedSkeleton. Fixes straight elbows, wrist roll, and twistJoints.")),
            self._btn(
                T("Repair built AS wrist (after Build)"), self._as_repair_built_wrist,
                T("Fixes wrist twisting/squashing on an already-built Advanced Skeleton rig (Quaternion constraints, frozen ElbowPart1, double-translate, Dual Quaternion)."))))
        self.as_report_edit = QtWidgets.QPlainTextEdit()
        self.as_report_edit.setReadOnly(True)
        self.as_report_edit.setMaximumHeight(95)
        self.as_report_edit.setFont(QtGui.QFont("Consolas", 9))
        self.as_report_edit.setPlaceholderText(T("Advanced Skeleton prep & check report appears here."))
        asl.addWidget(self.as_report_edit)

        self._inputs.add("bones", "bones:table", self._tracked_names, self._restore_table_names, reset=False, signal=True)
        self.bone_table.itemChanged.connect(lambda *_: self._inputs.changed())
        for idx_box, box in enumerate((self.ai_json_edit, self.cleanup_json_edit, self.as_ai_json_edit)):
            self._inputs.add("bones", "bones:json{}".format(idx_box), box.toPlainText,
                             box.setPlainText, reset=False)
        return self._page("bones", ext_g, adv_g, cln_g, cadv_g, as_g)

    # =========================================================================
    # Page: FK controls
    # =========================================================================
    def _build_joint_page(self):
        g1, v1 = self._group(T("1. Joint orient"),
                             T("Skip this step if the joint axes are already right. Skin-safe mode keeps the bound mesh intact."))
        self.chk_hier = self._check(T("Include child joints"), True)
        self.chk_skin_safe = self._check(T("Skin-safe mode"), True,
                                         T("Updates bindPreMatrix so a skinned mesh does not deform."))
        v1.addLayout(self._row(self.chk_hier, self.chk_skin_safe))
        v1.addLayout(self._heading(T("Axes")))
        self.prim = self._axis_pair("X", "+")
        self.sec = self._axis_pair("Y", "+")
        self.up = self._axis_pair("Y", "+")
        v1.addLayout(self._fields(
            (T("Aim axis"), self._row(*self.prim, stretches=(3, 2)), T("Points along the bone, to the next joint.")),
            (T("Up axis"), self._row(*self.sec, stretches=(3, 2)), T("Points to the side given by World up.")),
            (T("World up"), self._row(*self.up, stretches=(3, 2)), T("The direction in the scene the up axis turns to."))))
        v1.addSpacing(4)
        v1.addWidget(self._btn(T("Orient joints"), self._orient, primary=True))
        v1.addLayout(self._grid([
            self._btn(T("Show axes"), lambda: self._axis(True)),
            self._btn(T("Hide axes"), lambda: self._axis(False)),
            self._btn(T("Orient to world"), self._orient_world),
        ], 3))
        tw_g, twl = self._adv(T("Advanced: fine-tune rotation"))
        self.tw = [self._dspin(-360.0, 360.0, 0.0, 5.0, 1) for _ in range(3)]
        for sp, ax in zip(self.tw, "XYZ"):
            sp.setPrefix(ax + " ")
        twl.addLayout(self._row(T("Angle"), *self.tw, self._btn("0", self._tw_zero), stretches=(0, 2, 2, 2, 1)))
        twl.addLayout(self._row(self._btn(T("Rotate −"), lambda: self._tweak(-1)),
                                self._btn(T("Rotate +"), lambda: self._tweak(1))))
        v1.addWidget(tw_g)

        g2, v2 = self._group(T("2. Create FK controls"),
                             T("Select the top joint (for example the root) and press Create. "
                               "Controls are colored by side."))
        v2.addLayout(self._heading(T("Look")))
        self.cb_shape = self._combo([(s, T(s)) for s in SHAPES])
        self.cb_normal = self._combo(["X", "Y", "Z"])
        self.cb_normal.setMinimumContentsLength(1)
        self.sp_size = self._dspin(0.01, 100.0, 1.0, 0.1)
        self.sp_fk_width = FloatSliderRow(0.5, 10.0, 2.0, step=0.5, decimals=1, scale_factor=10)
        v2.addLayout(self._fields((T("Shape"), self.cb_shape, ""), (T("Facing"), self.cb_normal, ""),
                                  (T("Size"), self.sp_size, ""), stretches=(2, 1, 1)))
        v2.addLayout(self._fields((T("Line width"), self.sp_fk_width, "")))
        v2.addLayout(self._heading(T("Colors")))
        v2.addLayout(self._fields(*[(label, self._color_button(key), "") for label, key in (
            (T("Left"), "left"), (T("Center"), "mid"), (T("Right"), "right"))]))
        v2.addLayout(self._heading(T("Connection")))
        self.chk_follow = self._check(T("Follow parent joint"), True)
        self.chk_scale = self._check(T("Scale constraint"))
        v2.addLayout(self._row(self.chk_follow, self.chk_scale))
        v2.addSpacing(4)
        v2.addWidget(self._btn(T("Create FK controls"), self._create, primary=True))
        fadv_g, fal = self._adv(T("Advanced: skip rules"))
        self.chk_skip_fkik = self._check(T("Skip joints that belong to an IK/FK rig"), True)
        self.chk_skip_exist = self._check(T("Skip joints that already have a control"), True)
        fal.addLayout(self._row(self.chk_skip_fkik, self.chk_skip_exist))
        self.chk_skip_idle = self._check(T("Skip end joints that move nothing"), True)
        fal.addWidget(self.chk_skip_idle)
        fal.addWidget(self._note(T("Left / right name rules are in Settings → Naming.")))
        v2.addWidget(fadv_g)

        g3, v3 = self._adv(T("Squash & stretch for FK controls (head, chest, tail)"))
        v3.addWidget(self._note(T("Adds SquashStretch (1 = normal, >1 stretch, <1 squash) and VolumeKeep "
                                  "to the selected controls. For arms and legs use the Arms & Legs page.")))
        self.ss_axis_cb = self._combo([("auto", T("Auto (bone direction)")), ("X", "X"), ("Y", "Y"), ("Z", "Z")])
        self.ss_volume_sp = self._dspin(0.0, 1.0, 1.0, 0.1)
        ss_form = self._form()
        ss_form.addRow(T("Stretch axis"), self._row(self.ss_axis_cb, T("Volume keep"), self.ss_volume_sp,
                                                     stretches=(2, 0, 1)))
        v3.addLayout(ss_form)
        v3.addLayout(self._row(
            self._btn(T("Add squash & stretch"), self._ctrl_ss_add, primary=True),
            self._btn(T("Remove"), self._ctrl_ss_remove, danger=True), stretches=(2, 1)))
        return self._page("fk", g1, g2, g3)

    # =========================================================================
    # Page: Quick Menu (1-click full rig + auto-detected fingers)
    # =========================================================================
    def _studio_button(self,page,ko,en):
        from .studio import tr,show
        return self._btn(tr(ko,en)+"  ›",lambda:show(self,page))

    def _build_quick_page(self):
        det_g, dl = self._group(
            T("1. Auto-detect whole character"),
            T("Works directly on any imported character skeleton (MMD / VRM / Mixamo / Unreal / Standard / AS) — no guide joints needed."))
        self.qr_status_badge = QtWidgets.QLabel(T("Not detected yet · press 'Detect whole character'"))
        self.qr_status_badge.setObjectName("BadgeWarn")
        dl.addWidget(self.qr_status_badge)
        dl.addWidget(self._btn(
            T("Detect whole character"), self._qr_detect,
            T("Auto-detects Root, Spine, Neck, Head, Clavicles, Arms, Legs and Left/Right Fingers in one pass."),
            primary=True))

        dl.addWidget(self._studio_button("Quick","진단 (고급)","Diagnostics (advanced)"))
        parts_grid = QtWidgets.QGridLayout()
        parts_grid.setHorizontalSpacing(8)
        parts_grid.setVerticalSpacing(4)

        def _part_row(row_idx, chk_attr, lbl_attr, title, default=True):
            chk = self._check(title, default)
            lbl = self._note("-")
            setattr(self, chk_attr, chk)
            setattr(self, lbl_attr, lbl)
            parts_grid.addWidget(chk, row_idx, 0)
            parts_grid.addWidget(lbl, row_idx, 1)

        _part_row(0, "qr_chk_main", "qr_lbl_main", T("Main root control"))
        _part_row(1, "qr_chk_spine", "qr_lbl_spine", T("Spine (IK/FK + Hips + Pelvis)"))
        _part_row(2, "qr_chk_nh", "qr_lbl_nh", T("Neck (circle) & Head (cube)"))
        _part_row(3, "qr_chk_clav", "qr_lbl_clav", T("Clavicles (L / R)"))
        _part_row(4, "qr_chk_arm_l", "qr_lbl_arm_l", T("Left Arm (IK/FK)"))
        _part_row(5, "qr_chk_arm_r", "qr_lbl_arm_r", T("Right Arm (IK/FK)"))
        _part_row(6, "qr_chk_leg_l", "qr_lbl_leg_l", T("Left Leg (IK/FK + FootRoll)"))
        _part_row(7, "qr_chk_leg_r", "qr_lbl_leg_r", T("Right Leg (IK/FK + FootRoll)"))
        _part_row(8, "qr_chk_fingers", "qr_lbl_fingers", T("Auto-detect finger controls (L / R)"))
        parts_grid.setColumnStretch(0, 0)
        parts_grid.setColumnStretch(1, 1)
        dl.addLayout(parts_grid)

        self.qr_report_edit = QtWidgets.QPlainTextEdit()
        self.qr_report_edit.setReadOnly(True)
        self.qr_report_edit.setMaximumHeight(92)
        self.qr_report_edit.setFont(QtGui.QFont("Consolas", 9))
        self.qr_report_edit.setPlaceholderText(T("Whole-character detection report appears here."))
        dl.addWidget(self.qr_report_edit)

        fg_g, fl = self._group(
            T("Optional: foot guides"),
            T("You can skip this. The heel, toe tip and shoe edges are found automatically. Use it only when a foot rolls "
              "around the wrong spot. The height of the sole is always measured from the mesh."))
        self.fg_status = self._note("")
        fl.addWidget(self.fg_status)
        self.fg_show = self._btn(T("Show foot guides"), self._fg_show,
            T("Shows both shoes from below with an outline and five coloured points. The points only slide along the floor."), primary=True)
        self.fg_view = self._btn(T("Look at the soles"), self._fg_view,
            T("Turns the viewport to look at both soles from below, toes at the top. Press again to go back."))
        fl.addLayout(self._row(self.fg_show, self.fg_view))
        self.fg_steps = self._note(T("Drag a point that does not match the shoe:\n"
            "• Red: toe tip   • Blue: heel, where the sole ends on the floor\n• Purple: inner edge   • Yellow: outer edge\n"
            "• White: where the toes bend   • The selected point turns green"))
        fl.addWidget(self.fg_steps)
        self.fg_l2r = self._btn(T("Copy left foot to right"), lambda: self._fg_edit(foot_guide.copy_side, "L"),
            T("Correct one foot, then copy it to the other one."))
        self.fg_r2l = self._btn(T("Copy right foot to left"), lambda: self._fg_edit(foot_guide.copy_side, "R"),
            T("Correct one foot, then copy it to the other one."))
        fl.addLayout(self._row(self.fg_l2r, self.fg_r2l))
        self.fg_apply = self._btn(T("Apply to the rig"), self._fg_apply,
            T("Only needed when the rig is already built. Before that, 1-Click Build uses the guides by itself."), primary=True)
        self.fg_reset = self._btn(T("Back to automatic"), lambda: self._fg_edit(foot_guide.reset),
            T("Puts every guide back where it was found."))
        self.fg_remove = self._btn(T("Remove guides"), lambda: self._fg_edit(foot_guide.remove),
            T("Deletes the guides without using them."), danger=True)
        fl.addLayout(self._row(self.fg_apply, self.fg_reset, self.fg_remove))

        bld_g, bl = self._group(
            T("2. 1-Click Full Rig Build"),
            T("Builds every checked body part at once in a single Ctrl+Z step, just like Advanced Skeleton."))
        form = self._form()
        self.qr_size_sp = self._dspin(0.1, 5.0, 1.0, 0.1)
        form.addRow(T("Control size"), self.qr_size_sp)
        bl.addLayout(form)

        self.qr_leg_ik = self._check(T("Legs start in IK"), True)
        self.qr_arm_ik = self._check(T("Arms start in IK"), False)
        self.qr_foot_roll = self._check(T("Foot roll (legs)"), True)
        bl.addLayout(self._row(self.qr_leg_ik, self.qr_arm_ik, self.qr_foot_roll))
        self.qr_hand_hips = self._check(T("Hand IK follows the hips"), False,
            T("Adds a FollowHips switch (0..1) to the IK control. You can change or key it at any time."))
        self.qr_foot_hips = self._check(T("Foot IK follows the hips"), False,
            T("Adds a FollowHips switch (0..1) to the IK control. You can change or key it at any time."))
        bl.addLayout(self._row(self.qr_hand_hips, self.qr_foot_hips))
        self.qr_arm_global = self._check(T("FK arms keep their direction (Global)"), False,
            T("The arms do not turn when the body or the shoulder turns. Change or key it any time with "
              "Global (0..1) on the upper arm FK control."))
        self.qr_auto_shoulder = self._check(T("Shoulders move with the arms"), False,
            T("The shoulder rises and swings with the arm, in FK and IK. Change or key it any time with "
              "AutoShoulder on the clavicle control: 0 = off, 1 = normal, 2 = strong."))
        bl.addLayout(self._row(self.qr_arm_global, self.qr_auto_shoulder))

        self.qr_fing_fk = self._check(
            T("Individual finger FK rings"), True,
            T("Creates phalanx-aligned FK ring controls on every auto-detected finger joint."))
        self.qr_fing_roll = self._check(
            T("Master finger roll / grip"), True,
            T("Adds a hand Fist / Relax / Spread / Curl controller layered on top of the finger FK rings."))
        bl.addLayout(self._row(self.qr_fing_fk, self.qr_fing_roll))

        qadv_g, qal = self._adv(T("Advanced: spine, IK space & stretch"))
        self.qr_spine_ik = self._check(T("Start in IK mode"), True)
        self.qr_ss = self._check(T("Squash & stretch"), False)
        self.qr_pvf = self._check(T("Knee/elbow follows the foot/hand"), True)
        qal.addLayout(self._row(self.qr_spine_ik, self.qr_ss, self.qr_pvf))
        self.qr_ik_space = self._combo([
            ("root", T("Character root (recommended)")),
            ("parent", T("Limb parent (follows the pelvis)")),
            ("world", T("World (fixed)")),
        ])
        qal.addLayout(self._row(T("IK follows"), self.qr_ik_space, stretches=(0, 1)))
        bl.addWidget(qadv_g)

        bl.addWidget(self._btn(
            T("1-Click Build Full Rig (All Parts)"), self._qr_build_all,
            T("Auto-detects if needed and builds Main, Spine, Neck, Head, Clavicles, Arms, Legs (+ FootRoll) and Finger controls in one click."),
            primary=True))
        bl.addLayout(self._row(
            self._btn(
                T("Auto-detected finger controls only"), self._qr_build_fingers_only,
                T("Auto-detects Left & Right hands and builds finger FK rings + Finger Roll controllers only.")),
            self._btn(T("Select Main"), self._qr_select_main),
            self._btn(T("Remove Quick Rig"), self._qr_remove, danger=True),
            stretches=(2, 1, 1)))
        sg, sl = self._group(T("3. Skirt Follow"),
            T("Use skinned skirt joints to follow the thighs. Add to an existing rig, even in a pose. This does not simulate cloth."))
        self.qr_skirt = self._check(T("Include Skirt Follow in 1-Click Build"), False)
        sl.addWidget(self.qr_skirt)
        sl.addLayout(self._row(
            self._btn(T("Add / Select Skirt Follow"), self._skirt_add, primary=True),
            self._btn(T("Remove Skirt Follow"), self._skirt_remove, danger=True),
            stretches=(2,1)))
        sl.addWidget(self._note(T("Channel Box · Follow 0–1 · Front / Back / Side · CrossFollow · Adjust per panel (degrees).")))
        self._fg_refresh()
        return self._page("quick", det_g, fg_g, bld_g, sg)

    # =========================================================================
    # Page: Squash & Stretch (free stretch on every part)
    # =========================================================================
    _FS_PARTS = (
        (("spine", "C"), "Spine"), (("neck", "C"), "Neck & head"),
        (("shoulder", "L"), "Left shoulder"), (("shoulder", "R"), "Right shoulder"),
        (("arm", "L"), "Left Arm"), (("arm", "R"), "Right Arm"),
        (("finger", "L"), "Left fingers"), (("finger", "R"), "Right fingers"),
        (("leg", "L"), "Left Leg"), (("leg", "R"), "Right Leg"),
    )

    def _build_stretch_page(self):
        g1, l1 = self._group(
            T("1. Choose what stretches"),
            T("Build the rig first (Quick Menu). Then small coloured balls appear on the parts you choose. "
              "Nothing changes until you pull something."))
        self.fs_status = QtWidgets.QLabel("-")
        self.fs_status.setObjectName("BadgeWarn")
        l1.addWidget(self.fs_status)
        self.fs_chk = {}
        for key, title in self._FS_PARTS:
            self.fs_chk[key] = self._check(T(title), True)
        l1.addLayout(self._grid(list(self.fs_chk.values()), 2))
        l1.addWidget(self._btn(
            T("Add to the checked parts"), lambda: self._fs_add(False),
            T("Parts that already stretch are left as they are."), primary=True))
        l1.addWidget(self._btn(
            T("Add to what I selected"), lambda: self._fs_add(True),
            T("Select any control or bone of a part. Tails, hair and ears work too: select their first bone or control ring.")))

        g2, l2 = self._group(
            T("2. Pull and pose"),
            T("Move a ball, or move the chest, head, hand, foot or finger controls away from the body. "
              "Turn a ball (Y) to twist the part, scale it (X / Z) to make it thicker. All of it can be keyed."))
        self.fs_show = self._btn(T("Hide the balls"), self._fs_toggle)
        l2.addLayout(self._row(
            self.fs_show,
            self._btn(T("Select the balls"), self._fs_select, T("Selects every ball, for example to set a key on all of them."))))
        l2.addWidget(self._btn(
            T("Put the balls back"), self._fs_reset,
            T("The selected balls, or all of them when none is selected. The other controls stay where they are.")))
        adv, al = self._adv(T("Advanced: thickness and ball size"))
        al.addWidget(self._note(T("For the selected balls, or for all of them when none is selected.")))
        form = self._form()
        self.fs_volume = self._dspin(0.0, 2.0, 1.0, 0.1)
        self.fs_volume.setToolTip(T("0 = the width stays the same, 1 = keeps its volume (natural), 2 = exaggerated"))
        form.addRow(T("Volume keep"), self._row(
            self.fs_volume, self._btn(T("Apply"), self._fs_volume_set), stretches=(1, 1)))
        al.addLayout(form)
        al.addLayout(self._row(
            self._btn(T("Smaller balls"), lambda: self._fs_size(0.8)),
            self._btn(T("Bigger balls"), lambda: self._fs_size(1.25))))
        l2.addWidget(adv)

        g3, l3 = self._group(
            T("3. Remove"),
            T("Removes the balls and their keys. The rig, its keys and the skin go back to how they were before."))
        l3.addLayout(self._row(
            self._btn(T("Remove from the checked parts"), lambda: self._fs_remove(False), danger=True),
            self._btn(T("Remove from what I selected"), lambda: self._fs_remove(True), danger=True)))
        l3.addWidget(self._btn(T("Remove all"), lambda: self._fs_remove(None), danger=True))
        return self._page("stretch", g1, g2, g3)

    def _fs_refresh(self):
        """Show which parts of the character can stretch and which already do."""
        from . import stretch_layer

        found, balls = [], False
        try:
            joints = character.choose()
            balls = bool(stretch_layer.handles(joints=joints))
            found = stretch_layer.parts(joints)
            where = character.label(joints) if joints else ""
        except RuntimeError as exc:
            self._set_badge(self.fs_status, str(exc), balls)
        else:
            on = [u for u, active in found if active]
            if not found:
                self._set_badge(self.fs_status, T("No rig found. Build one with the Quick Menu first."), False)
            elif on:
                self._set_badge(self.fs_status, T("{}: {} of {} parts stretch").format(where, len(on), len(found)), True)
            else:
                self._set_badge(self.fs_status, T("{}: nothing stretches yet").format(where), False)
        for key, title in self._FS_PARTS:
            mine = [active for u, active in found if (u.kind, u.side) == key]
            box = self.fs_chk[key]
            box.setEnabled(bool(mine))
            box.setText(amp(T(title) + ("   ● " + T("on") if mine and all(mine) else "")))
        hidden = balls and not stretch_layer.handles_shown(joints)
        self.fs_show.setText(amp(T("Show the balls") if hidden else T("Hide the balls")))

    def _fs_units(self, chosen):
        """Parts for the buttons: True = the selection, False = the check boxes."""
        from . import stretch_layer

        joints = character.choose()
        if chosen:
            units = stretch_layer.picked(joints=joints)
            if not units:
                raise RuntimeError(T("Select a control or a bone of the part first."))
        else:
            found = [u for u, _a in stretch_layer.parts(joints)]
            if not found:
                raise RuntimeError(T("No rig found. Build one with the Quick Menu first."))
            units = [u for u in found if (u.kind, u.side) in self.fs_chk and self.fs_chk[u.kind, u.side].isChecked()]
            if not units:
                raise RuntimeError(T("Check at least one part first."))
        return units, joints

    def _fs_add(self, chosen):
        from . import stretch_layer

        units, joints = self._fs_units(chosen)
        have = {u.key for u, active in stretch_layer.parts(joints) if active}
        new = [u for u in units if u.key not in have]
        if not new:
            self._toast(T("These parts already stretch"))
            return
        self._with_loading(
            T("Adding Squash & Stretch"),
            lambda _prog: stretch_layer.apply(new, joints),
            T("Making the parts stretchable…"))
        self._fs_refresh()
        self._toast(T("{} parts stretch now · pull a coloured ball").format(len(new)))

    def _fs_remove(self, chosen):
        from . import stretch_layer

        if chosen is None:
            joints, units = character.choose(), None
        else:
            units, joints = self._fs_units(chosen)
        n = self._with_loading(
            T("Removing Squash & Stretch"),
            lambda _prog: stretch_layer.remove(units, joints=joints),
            T("Putting the rig back…"))
        self._fs_refresh()
        self._toast(T("Squash & Stretch removed from {} parts").format(n) if n else T("Nothing to remove here"))

    def _fs_balls(self):
        from . import stretch_layer

        joints = character.choose()
        nodes = stretch_layer.handles(True, joints) or stretch_layer.handles(False, joints)
        if not nodes:
            raise RuntimeError(T("Nothing stretches yet. Add it to a part first."))
        return nodes

    def _fs_toggle(self):
        from . import stretch_layer

        self._fs_balls()
        stretch_layer.show_handles(not stretch_layer.handles_shown())
        self._fs_refresh()

    def _fs_select(self):
        from . import stretch_layer

        self._fs_balls()
        cmds.select(stretch_layer.handles(joints=character.choose()), replace=True)

    def _fs_reset(self):
        from . import stretch_layer

        self._toast(T("{} balls are back in place").format(stretch_layer.reset_handles(self._fs_balls())))

    def _fs_size(self, factor):
        from . import stretch_layer

        stretch_layer.size_handles(self._fs_balls(), factor)

    def _fs_volume_set(self):
        from . import stretch_layer

        self._toast(T("Volume keep set on {} balls").format(
            stretch_layer.set_volume(self._fs_balls(), self.fs_volume.value())))

    # -- optional foot guides --
    def _fg_refresh(self):
        foot_guide.refresh_view(self._quick_detection)
        kind = foot_guide.state(self._quick_detection)
        self.fg_status.setText({
            "none": T("Status: press 'Show foot guides' to find the feet."),
            "ready": T("Status: automatic. Nothing to do here."),
            "build": T("Status: guides are on. They are used when you press 1-Click Build."),
            "apply": T("Status: guides are on. Press 'Apply to the rig' when they match the shoes."),
        }[kind])
        on = kind in ("build", "apply")
        self.fg_show.setVisible(not on)
        self.fg_steps.setVisible(on)
        for b in (self.fg_view, self.fg_l2r, self.fg_r2l, self.fg_reset, self.fg_remove):
            b.setVisible(on)
        self.fg_apply.setVisible(kind == "apply")
        self.fg_view.setText(amp(T("Back to my view") if foot_guide.viewing_soles() else T("Look at the soles")))

    def _fg_show(self):
        self._qr_sync()
        det = self._quick_detection
        if det is None or not foot_guide.feet(det):
            self._qr_detect()
            det = self._quick_detection
        foot_guide.create(det)
        try:
            if not foot_guide.viewing_soles():
                foot_guide.view_soles(det)
        except ValueError:
            pass  # no 3D view open: the guides are there anyway
        self._fg_refresh()
        self._toast(T("Both shoes seen from below · drag a coloured point to correct it"))

    def _fg_view(self):
        foot_guide.view_soles(self._quick_detection)
        self._fg_refresh()

    def _fg_edit(self, fn, *args):
        fn(*(args + (self._quick_detection,)))
        self._fg_done()

    def _fg_apply(self):
        foot_guide.apply(self._quick_detection)
        self._fg_done()
        self._toast(T("The feet now roll around the guides"))

    def _fg_done(self):
        self._fg_refresh()

    @_my_character
    def _skirt_add(self):
        from . import skirt_follow
        node = skirt_follow.build()
        count = len(cmds.listAttr(node, string='Adjust_*', userDefined=True) or [])
        self._toast(T("Skirt Follow · {} panels · edit in Channel Box").format(count))

    def _skirt_remove(self):
        from . import skirt_follow
        if cmds.confirmDialog(title=T("Remove Skirt Follow"),
                message=T("Remove the skirt drivers and their adjustment keys?"),
                button=[T("Remove"),T("Cancel")], defaultButton=T("Cancel"),
                cancelButton=T("Cancel"), dismissString=T("Cancel")) == T("Remove"):
            skirt_follow.remove()
            self._toast(T("Skirt Follow removed"))

    # =========================================================================
    # Page: Arms & legs
    # =========================================================================
    def _build_limb_page(self):
        det_g, dl = self._group(T("1. Build an arm or leg"),
                                T("Click a body part to detect its joints automatically, check the fields, then Build."))
        dl.addLayout(self._grid(
            [self._btn(T(p), lambda _p=p: self._fill_limb_preset(_p))
             for p in ("Left Leg", "Right Leg", "Left Arm", "Right Arm")], 4))
        form = self._form()
        self.limb_name_ed = QtWidgets.QLineEdit("LeftLeg")
        self.limb_kind_cb = self._combo([("leg", T("Leg")), ("arm", T("Arm"))])
        self.limb_start_ed = QtWidgets.QLineEdit()
        self.limb_mid_ed = QtWidgets.QLineEdit()
        self.limb_end_ed = QtWidgets.QLineEdit()
        self.limb_ball_ed = QtWidgets.QLineEdit()
        form.addRow(T("Name / type"), self._row(self.limb_name_ed, self.limb_kind_cb, stretches=(3, 1)))
        form.addRow(T("Start"), self._pick_row(self.limb_start_ed, T("Thigh / upper arm")))
        form.addRow(T("Middle"), self._pick_row(self.limb_mid_ed, T("Knee / elbow")))
        form.addRow(T("End"), self._pick_row(self.limb_end_ed, T("Ankle / wrist")))
        form.addRow(T("Ball / toe"), self._pick_row(self.limb_ball_ed, T("Legs only")))
        self.limb_space_cb = self._combo([
            ("root", T("Character root (recommended)")),
            ("parent", T("Limb parent (follows the pelvis)")),
            ("world", T("World (fixed)")),
        ])
        self.limb_space_cb.setToolTip(T("What the IK hand/foot follows. Character root: moving the character "
                                        "carries the feet, rotating the pelvis does not drag them."))
        form.addRow(T("IK follows"), self.limb_space_cb)
        dl.addLayout(form)
        self.limb_ball_chk = self._check(T("Foot roll (legs)"), True)
        self.limb_ss_chk = self._check(T("Squash & stretch"), False,
                                       T("IK auto stretch, soft IK, auto squash, length and volume controls."))
        self.limb_pvf_chk = self._check(T("Knee/elbow follows the foot/hand"), True,
                                        T("Adds a Follow attribute on the pole vector control (legs 1, arms 0)."))
        dl.addLayout(self._row(self.limb_ball_chk, self.limb_ss_chk, self.limb_pvf_chk))
        dl.addWidget(self._btn(T("Build IK/FK rig"), lambda: self._with_kept_keys(self._build_fkik_limb), primary=True))
        badv_g, bal = self._adv(T("Advanced: more build tools"))
        self.limb_ss_auto_chk = self._check(T("Squash & stretch: auto stretch on by default"), True)
        bal.addWidget(self.limb_ss_auto_chk)
        bal.addLayout(self._row(
            self._btn(T("Foot roll only"), lambda: self._with_kept_keys(self._build_ball_roll_only),
                      T("Adds a reverse foot to the End/Ball joints without an IK/FK rig.")),
            self._btn(T("Apply 'IK follows' to all rigs"), self._repair_ik_root_follow,
                      T("Switches every existing limb rig to the IK space chosen above. Poses are kept."))))
        self.limb_hand_hips = self._check(T("Hand IK follows the hips"), False)
        self.limb_foot_hips = self._check(T("Foot IK follows the hips"), False)
        bal.addLayout(self._row(
            self.limb_hand_hips, self.limb_foot_hips,
            self._btn(T("Apply to existing rigs"), self._apply_hips_follow,
                      T("Adds a FollowHips switch (0..1) to the IK control. You can change or key it at any time."))))
        bal.addWidget(self._btn(
            T("Add arm Global and AutoShoulder to existing rigs"), self._add_arm_switches,
            T("Adds Global to the upper arm FK controls and AutoShoulder to the clavicle controls. Both start "
              "at 0, so poses and keys stay as they are.")))
        bal.addWidget(self._note(T("Reuse / take over existing FK controls and disconnect old drivers: "
                                   "Settings → Rig building.")))
        dl.addWidget(badv_g)

        sw_g, sl = self._group(T("2. IK / FK switch"),
                               T("Snap copies the current pose to the other mode before switching, so nothing jumps."))
        self.fkik_combo = NoWheelComboBox()
        self.fkik_combo.currentIndexChanged.connect(lambda *_: self._run(self._on_fkik_combo_changed))
        sl.addLayout(self._row(self.fkik_combo, self._btn(T("Refresh"), self._refresh_fkik_lists),
                               self._btn(T("Select"), self._select_active_switch), stretches=(4, 1, 1)))
        self.fkik_slider = FloatSliderRow(0.0, 1.0, 1.0, step=0.1, decimals=2, scale_factor=100)
        self.fkik_slider.valueChanged.connect(self._on_fkik_slider_changed)
        sl.addLayout(self._row(T("FK 0 ↔ 1 IK"), self.fkik_slider, stretches=(0, 1)))
        sl.addLayout(self._row(self._btn(T("Switch to FK (keep pose)"), self._snap_fk_to_ik),
                               self._btn(T("Switch to IK (keep pose)"), self._snap_ik_to_fk)))

        sl.addWidget(self._studio_button("IK","포즈 전환 · 공간 · Soft IK","Match, space & Soft IK"))
        br_g, bl = self._group(T("3. Foot roll"),
                               T("Each pivot (heel, toe tip, sides, ball, toes) also has its own control on the foot."))
        self.br_combo = NoWheelComboBox()
        self.br_combo.currentIndexChanged.connect(lambda *_: self._run(self._sync_ballroll_sliders))
        bl.addLayout(self._row(self.br_combo, self._btn(T("Select"), self._select_ballroll_ctrl),
                               self._btn(T("Reset"), self._reset_ballroll_attrs), stretches=(4, 1, 1)))
        br_form = self._form()
        self.br_sliders = {}
        for attr, mn, mx in (("FootRoll",-90,120),("FootBank",-90,90),("ToeWiggle",-90,90)):
            sr = FloatSliderRow(mn, mx, 0.0, step=1.0, decimals=1, scale_factor=10)
            sr.valueChanged.connect(lambda val, _a=attr: self._on_ballroll_slider(_a, val))
            self.br_sliders[attr] = sr
            br_form.addRow(attr, sr)
        bl.addLayout(br_form)
        bl.addWidget(self._studio_button("Foot","접지 · 신발 · 피벗","Lock, shoes & pivots"))
        padv_g, pal = self._adv(T("Advanced: foot pivot controls"))
        pal.addWidget(self._note(T("To move a pivot, move its *_offset group.")))
        pal.addLayout(self._grid([
            self._btn(T("Select pivot controls"), self._select_foot_pivots),
            self._btn(T("Show / hide pivots"), self._toggle_foot_pivots),
            self._btn(T("Clean curve shapes (this foot)"), self._restyle_foot_pivots),
            self._btn(T("Clean curve shapes (all feet)"), self._restyle_all_foot_pivots),
        ], 2))
        bl.addWidget(padv_g)

        fr_g, frl = self._group(T("4. Finger roll (grip)"),
                                T("One hand controller closes, relaxes and spreads every finger at once. "
                                  "If you want finger controls, make them first (FK Controls page): "
                                  "the grip is added on top and their channels stay free for keys."))
        frl.addLayout(self._grid([self._btn(T("Left hand"), lambda: self._finger_fill("L")),
                                  self._btn(T("Right hand"), lambda: self._finger_fill("R"))], 2))
        fr_form = self._form()
        self.finger_hand_ed = QtWidgets.QLineEdit()
        fr_form.addRow(T("Hand"), self._pick_row(self.finger_hand_ed, T("Wrist joint (手首 / Hand)")))
        self.finger_size_sp = self._dspin(0.1, 10.0, 1.0, step=0.1, decimals=2)
        fr_form.addRow(T("Controller size"), self.finger_size_sp)
        frl.addLayout(fr_form)
        self.finger_report = QtWidgets.QPlainTextEdit()
        self.finger_report.setReadOnly(True)
        self.finger_report.setMaximumHeight(110)
        self.finger_report.setPlaceholderText(T("Detection results appear here."))
        frl.addWidget(self.finger_report)
        frl.addLayout(self._row(self._btn(T("Detect fingers"), self._finger_detect),
                                self._btn(T("Build finger roll"), self._finger_build, primary=True),
                                stretches=(1, 2)))
        self.finger_combo = NoWheelComboBox()
        self.finger_combo.currentIndexChanged.connect(lambda *_: self._run(self._sync_finger_sliders))
        frl.addLayout(self._row(self.finger_combo, self._btn(T("Select"), self._finger_select),
                                self._btn(T("Reset"), self._finger_reset), stretches=(4, 1, 1)))
        fs_form = self._form()
        self.finger_sliders = {}
        for attr, mn in (("Fist", 0.0), ("Relax", -10.0), ("Spread", -10.0)):
            sr = FloatSliderRow(mn, 10.0, 0.0, step=0.5, decimals=1, scale_factor=10)
            sr.valueChanged.connect(lambda val, _a=attr: self._on_finger_slider(_a, val))
            self.finger_sliders[attr] = sr
            fs_form.addRow(attr, sr)
        frl.addLayout(fs_form)
        frl.addWidget(self._studio_button("Hands","손 포즈","Hand poses"))
        fadv_g, fal = self._adv(T("Advanced: per-finger curl, flip, remove"))
        fc_form = self._form()
        for f in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
            sr = FloatSliderRow(-10.0, 10.0, 0.0, step=0.5, decimals=1, scale_factor=10)
            sr.valueChanged.connect(lambda val, _a=f + "Curl": self._on_finger_slider(_a, val))
            self.finger_sliders[f + "Curl"] = sr
            fc_form.addRow(f + "Curl", sr)
        fal.addLayout(fc_form)
        fal.addWidget(self._note(T("Angles at value 10 (FistAngle, CurlAngle, SpreadAngle, RelaxAngle) are on "
                                   "the controller in the Channel Box.")))
        fal.addLayout(self._row(
            self._btn(T("Flip curl direction"), self._finger_flip,
                      T("Use this if Fist bends the fingers backward.")),
            self._btn(T("Remove"), self._finger_remove, danger=True)))
        frl.addWidget(fadv_g)

        ss_g, ssl = self._adv(T("Squash & stretch (rig selected in step 2)"))
        ssl.addWidget(self._note(T("'Add / upgrade' keeps current values. IK: AutoStretch, StretchMax, Softness, "
                                   "AutoSquash, Upper/LowerLength, Slide · PV: Pin · Switch: VolumeKeep")))
        ssl.addLayout(self._row(
            self._btn(T("Add / upgrade"), self._limb_ss_add),
            self._btn(T("All rigs"), self._limb_ss_add_all),
            self._btn(T("Remove"), self._limb_ss_remove, danger=True)))
        ss_form = self._form()
        self.ss_sliders = {}
        for host, attr, mn, mx, step, dec in (
            ("ik", "AutoStretch", 0.0, 1.0, 0.05, 2), ("ik", "StretchMax", 1.0, 20.0, 0.5, 1),
            ("ik", "Softness", 0.0, 0.3, 0.005, 3), ("ik", "AutoSquash", 0.0, 1.0, 0.05, 2),
            ("ik", "UpperLength", 0.1, 5.0, 0.05, 2), ("ik", "LowerLength", 0.1, 5.0, 0.05, 2),
            ("ik", "Slide", -0.9, 0.9, 0.05, 2), ("pv", "Pin", 0.0, 1.0, 0.05, 2),
            ("sw", "VolumeKeep", 0.0, 1.0, 0.05, 2),
        ):
            sr = FloatSliderRow(mn, mx, 0.0, step=step, decimals=dec, scale_factor=10 ** dec)
            sr.valueChanged.connect(lambda val, _h=host, _a=attr: self._on_limb_attr_slider(_h, _a, val))
            self.ss_sliders[(host, attr)] = sr
            ss_form.addRow(attr, sr)
        ssl.addLayout(ss_form)

        pv_g, pvl = self._adv(T("Knee / elbow follow (rig selected in step 2)"))
        pvl.addWidget(self._note(T("Follow 1 = the knee keeps pointing where the foot points. "
                                   "0 = it stays in IK space. Can be keyed.")))
        self.pvf_slider = FloatSliderRow(0.0, 1.0, 1.0, step=0.05, decimals=2, scale_factor=100)
        self.pvf_slider.valueChanged.connect(lambda val: self._on_limb_attr_slider("pv", "Follow", val))
        self.ss_sliders[("pv", "Follow")] = self.pvf_slider
        pvl.addLayout(self._row(T("Follow"), self.pvf_slider, stretches=(0, 1)))
        pvl.addLayout(self._row(
            self._btn(T("Add"), self._pv_follow_add),
            self._btn(T("All rigs"), self._pv_follow_add_all),
            self._btn(T("Remove"), self._pv_follow_remove, danger=True)))
        return self._page("limbs", det_g, sw_g, br_g, fr_g, ss_g, pv_g)

    # =========================================================================
    # Page: Spine · Neck & Head
    # =========================================================================
    def _build_spine_page(self):
        sp_g, spl = self._group(T("1. Detect and build"),
                                T("Finds waist, spine, chest, neck and head automatically on any skeleton. "
                                  "Builds Spine FK/IK plus Neck (circle) and Head (cube) controls with Follow switches."))
        spl.addWidget(self._btn(T("Detect waist, spine & head"), self._spine_diagnose, primary=True))
        sp_form = self._form()
        self.spine_name_ed = QtWidgets.QLineEdit("Spine")
        self.spine_waist_ed = QtWidgets.QLineEdit()
        self.spine_chest_ed = QtWidgets.QLineEdit()
        self.spine_neck_ed = QtWidgets.QLineEdit()
        self.spine_head_ed = QtWidgets.QLineEdit()
        self.spine_size_sp = self._dspin(0.2, 5.0, 1.0, step=0.1, decimals=2)
        sp_form.addRow(T("Name / size"), self._row(self.spine_name_ed, self.spine_size_sp, stretches=(3, 1)))
        sp_form.addRow(T("Waist"), self._pick_row(self.spine_waist_ed, T("Joint above the spine (腰 / Hips)")))
        sp_form.addRow(T("Chest"), self._pick_row(self.spine_chest_ed, T("Last spine joint (上半身2 / Chest)")))
        sp_form.addRow(T("Neck"), self._pick_row(self.spine_neck_ed, T("Neck joint (首 / Neck · circle control)")))
        sp_form.addRow(T("Head"), self._pick_row(self.spine_head_ed, T("Head joint (頭 / Head · cube control)")))
        spl.addLayout(sp_form)
        self.spine_report = QtWidgets.QPlainTextEdit()
        self.spine_report.setReadOnly(True)
        self.spine_report.setMinimumHeight(110)
        self.spine_report.setFont(QtGui.QFont("Consolas", 9))
        self.spine_report.setPlaceholderText(T("Detection results appear here."))
        spl.addWidget(self.spine_report)
        self.spine_hips_chk = self._check(T("Hips control"), True,
                                          T("Reuses an existing control on the waist, or makes a new one."))
        self.spine_pelvis_chk = self._check(T("Pelvis control"), True,
                                            T("Turns the buttocks and legs only. The upper body stays."))
        self.spine_ik_chk = self._check(T("Start in IK mode"), True)
        self.spine_nh_chk = self._check(
            T("Neck (circle) & Head (cube)"), True,
            T("Builds a circle control on Neck and a cube control on Head, following Chest cleanly in both FK and IK."))
        self.spine_follow_chk = self._check(
            T("Chest also follows hips rotation"), False,
            T("Off (recommended): moving the hips carries the chest, rotating the hips leaves it in place. "
              "Change later with Chest_IK_ctrl.FollowHips."))
        spl.addLayout(self._grid([self.spine_hips_chk, self.spine_pelvis_chk, self.spine_ik_chk, self.spine_nh_chk,
                                  self.spine_follow_chk], 2))
        spl.addLayout(self._row(
            self._btn(T("Build spine, neck & head"), lambda: self._with_kept_keys(self._build_spine), primary=True),
            self._btn(T("Neck & head only"), lambda: self._with_kept_keys(self._build_neck_head_only),
                      T("Builds only the Neck (circle) and Head (cube) controls without rebuilding the spine.")),
            stretches=(2, 1)))

        sw_g, swl = self._group(T("2. IK / FK switch"))
        self.spine_combo = NoWheelComboBox()
        self.spine_combo.currentIndexChanged.connect(lambda *_: self._run(self._sync_spine_slider))
        swl.addLayout(self._row(self.spine_combo, self._btn(T("Refresh"), self._refresh_spine_list),
                                self._btn(T("Select"), self._select_spine_ctrls), stretches=(4, 1, 1)))
        self.spine_slider = FloatSliderRow(0.0, 1.0, 1.0, step=0.1, decimals=2, scale_factor=100)
        self.spine_slider.valueChanged.connect(self._on_spine_slider)
        swl.addLayout(self._row(T("FK 0 ↔ 1 IK"), self.spine_slider, stretches=(0, 1)))
        swl.addLayout(self._row(self._btn(T("Switch to FK (keep pose)"), self._spine_snap_fk_to_ik),
                                self._btn(T("Switch to IK (keep pose)"), self._spine_snap_ik_to_fk)))
        swl.addWidget(self._btn(
            T("Add a Pelvis control to finished rigs"), self._spine_add_pelvis,
            T("For rigs built before this version. Pose and keys stay as they are.")))
        mt_g, mtl = self._adv(T("Advanced: maintenance"))
        mtl.addWidget(self._btn(
            T("Upgrade older spine rigs (chest follows hips movement)"), self._spine_upgrade_all,
            T("Spine rigs made with v3.10.0 left the chest behind when the hips moved. Fixes them in place.")))
        return self._page("spine", sp_g, sw_g, mt_g)

    # =========================================================================
    # Page: Control Library (Visual Grid Preset Manager)
    # =========================================================================
    @staticmethod
    def _render_preset_icon(preset, size=84):
        """Render a crisp 2D vector preview QIcon for a control shape preset."""
        pm = QtGui.QPixmap(size, size)
        pm.fill(qt_enum(QtCore.Qt, "GlobalColor", "transparent"))
        p = QtGui.QPainter(pm)
        p.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        p.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "TextAntialiasing"), True)

        # Card tile background
        rect = QtCore.QRectF(1.5, 1.5, size - 3.0, size - 3.0)
        p.setBrush(QtGui.QColor("#2c2c2c"))
        border_col = QtGui.QColor("#5a9bd6") if not preset.get("builtin") else QtGui.QColor("#3d3d3d")
        p.setPen(QtGui.QPen(border_col, 1.2))
        p.drawRoundedRect(rect, 6.0, 6.0)

        # Subtle center crosshair
        mid = size * 0.5
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 18), 1.0))
        p.drawLine(QtCore.QPointF(10, mid), QtCore.QPointF(size - 10, mid))
        p.drawLine(QtCore.QPointF(mid, 10), QtCore.QPointF(mid, size - 10))

        # Vector curve strokes
        rgb = preset.get("color") or [1.0, 0.85, 0.18]
        col = QtGui.QColor.fromRgbF(
            max(0.0, min(1.0, float(rgb[0]))),
            max(0.0, min(1.0, float(rgb[1]))),
            max(0.0, min(1.0, float(rgb[2]))),
        )
        # Ensure very dark curves stay readable on dark card background
        if col.lightnessF() < 0.30:
            col = col.lighter(170)

        lines = ctrl_library.project_preset_2d(preset, size=size, pad=12)
        glow = QtGui.QColor(col)
        glow.setAlpha(60)
        p.setPen(QtGui.QPen(
            glow, 4.2,
            qt_enum(QtCore.Qt, "PenStyle", "SolidLine"),
            qt_enum(QtCore.Qt, "PenCapStyle", "RoundCap"),
            qt_enum(QtCore.Qt, "PenJoinStyle", "RoundJoin"),
        ))
        for pts in lines:
            poly = QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in pts])
            p.drawPolyline(poly)

        p.setPen(QtGui.QPen(
            col, 1.9,
            qt_enum(QtCore.Qt, "PenStyle", "SolidLine"),
            qt_enum(QtCore.Qt, "PenCapStyle", "RoundCap"),
            qt_enum(QtCore.Qt, "PenJoinStyle", "RoundJoin"),
        ))
        for pts in lines:
            poly = QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in pts])
            p.drawPolyline(poly)

        # Corner badge for user-saved custom presets
        if not preset.get("builtin"):
            p.setPen(QtGui.QColor("#ffd45a"))
            p.setFont(ui_font(size * 11 // 84, qt_enum(QtGui.QFont, "Weight", "Bold")))
            p.drawText(QtCore.QRectF(size * 4 / 84.0, size * 3 / 84.0, size * 18 / 84.0, size * 16 / 84.0), qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft"), "★")

        p.end()
        return QtGui.QIcon(pm)

    def _build_library_page(self):
        # 1. Capture / Save Custom Preset
        cap_g, cl = self._group(
            T("1. Save selected controller to library"),
            T("Select any NURBS curve controller in Maya (including multi-shape curves) and save it to your persistent grid library."))
        self.lib_name_ed = QtWidgets.QLineEdit()
        self.lib_name_ed.setPlaceholderText(T("Preset name, e.g. MyStarCtrl"))
        self.lib_save_cat = self._combo([(c, T(c)) for c in ctrl_library.SAVE_CATEGORIES])
        cl.addLayout(self._row(
            self.lib_name_ed,
            self.lib_save_cat,
            self._btn(T("Save selected shape"), self._lib_save_selected,
                      T("Captures all NURBS shapes, color and line width from the selected controller."),
                      primary=True),
            stretches=(3, 1, 2)))

        # 2. Visual Preset Grid
        grd_g, gl = self._group(
            T("2. Controller Preset Grid"),
            T("Click a preset and press Replace / Create below — or double-click any card to apply right away."))
        self.lib_cat_cb = self._combo([(c, T(c)) for c in ctrl_library.CATEGORIES])
        self.lib_cat_cb.currentIndexChanged.connect(self._lib_refresh_grid)
        self.lib_search_ed = QtWidgets.QLineEdit()
        self.lib_search_ed.setPlaceholderText(T("Search presets…"))
        self.lib_search_ed.textChanged.connect(self._lib_refresh_grid)
        self.lib_count_lbl = self._note("")
        gl.addLayout(self._row(T("Category"), self.lib_cat_cb, self.lib_search_ed, self.lib_count_lbl,
                               stretches=(0, 1, 2, 0)))

        self.lib_grid = QtWidgets.QListWidget()
        self.lib_grid.setViewMode(qt_enum(QtWidgets.QListView, "ViewMode", "IconMode"))
        self.lib_grid.setResizeMode(qt_enum(QtWidgets.QListView, "ResizeMode", "Adjust"))
        self.lib_grid.setMovement(qt_enum(QtWidgets.QListView, "Movement", "Static"))
        self.lib_grid.setWrapping(True)
        self.lib_grid.setSpacing(6)
        self.lib_grid.setIconSize(QtCore.QSize(84, 84))
        self.lib_grid.setGridSize(QtCore.QSize(108, 114))
        self.lib_grid.setMinimumHeight(330)
        self.lib_grid.setUniformItemSizes(True)
        self.lib_grid.setWordWrap(True)
        self.lib_grid.itemDoubleClicked.connect(lambda _it: self._act(self._lib_double_click))
        gl.addWidget(self.lib_grid, 1)

        # Apply options & primary actions
        self.lib_scale_sp = self._dspin(0.1, 10.0, 1.0, step=0.1, decimals=2)
        self.lib_normal_cb = self._combo(["Y", "X", "Z"])
        gl.addLayout(self._row(
            T("Scale"), self.lib_scale_sp, T("Facing"), self.lib_normal_cb,
            stretches=(0, 1, 0, 1)))

        self.lib_use_color = self._check(T("Apply preset color"), False,
                                         T("When replacing a shape, also copy the preset's saved color and line width."))
        self.lib_constrain_jnt = self._check(T("Constrain to selected joint"), True,
                                             T("When creating on a joint, adds an offset group and parentConstraint."))
        self.lib_side_col = self._check(T("Auto side color (L/C/R)"), True,
                                        T("Colors newly created controls blue (left), green (right), or preset color (center)."))
        gl.addLayout(self._row(self.lib_use_color, self.lib_constrain_jnt, self.lib_side_col))

        gl.addLayout(self._row(
            self._btn(T("Replace shape on selected"), self._lib_apply_replace,
                      T("Replaces the curve shape(s) on selected controllers while keeping their constraints, attributes and size."),
                      primary=True),
            self._btn(T("Create new control"), self._lib_apply_create,
                      T("Creates a new controller at the selected joint(s)/transform(s), or at the world origin.")),
            stretches=(1, 1)))

        gl.addLayout(self._grid([
            self._btn(T("Rename custom"), self._lib_rename_preset),
            self._btn(T("Delete custom"), self._lib_delete_preset, danger=True),
            self._btn(T("Export library (.json)"), self._lib_export_presets),
            self._btn(T("Import library (.json)"), self._lib_import_presets),
        ], 4))

        self._lib_presets = []
        self._lib_refresh_grid()
        return self._page("library", cap_g, grd_g, "stretch")

    # =========================================================================
    # Page: Mirror
    # =========================================================================
    def _build_mirror_page(self):
        n_g, nl = self._group(T("1. Left / right names"),
                              T("Name parts that tell the left side from the right. Click a preset or type your own."))
        self.src_edit = QtWidgets.QLineEdit("_L")
        self.tgt_edit = QtWidgets.QLineEdit("_R")
        swap = self._btn("⇄", self._swap_mirror_tokens, T("Swap source and target"))
        swap.setFixedWidth(40)
        swap.setSizePolicy(
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
        )
        nl.addLayout(self._row(T("From"), self.src_edit, swap, T("To"), self.tgt_edit, stretches=(0, 1, 0, 0, 1)))
        nl.addLayout(self._grid([
            self._btn(lbl, lambda _s=s, _t=t: self._set_mirror_tokens(_s, _t))
            for lbl, s, t in (("_L → _R", "_L", "_R"), ("hidari → migi", "hidari", "migi"),
                              ("L_ → R_", "L_", "R_"), ("Left → Right", "Left", "Right"))
        ], 4))
        nl.addWidget(self._btn(T("Create mirrored controls"), self._mir_create, primary=True))
        nl.addWidget(self._btn(T("Mirror shape only (existing controls)"), self._mir_shapes_only))

        o_g, ol = self._adv(T("Advanced: mirror options"))
        f = self._form()
        self.mir_match_mode = self._combo([("auto", T("Auto (prefix / suffix / token)")), ("prefix", T("Prefix only"))])
        self.mir_mode = self._combo([
            ("world_mirror", T("World mirror (true CV mirror, matches target joint)")),
            ("behavior_mirror", T("Behavior mirror (symmetric rotation)")),
            ("preserve_copy", T("Plain copy (keeps local shape)")),
        ])
        self.mir_axis = self._combo([("X", T("YZ plane (X → -X, default)")), ("Y", T("XZ plane (Y → -Y)")),
                                     ("Z", T("XY plane (Z → -Z)"))])
        f.addRow(T("Name match"), self.mir_match_mode)
        f.addRow(T("Behavior"), self.mir_mode)
        f.addRow(T("Mirror plane"), self.mir_axis)
        ol.addLayout(f)
        self.mir_follow = self._check(T("New control follows the target's parent joint"), True)
        self.mir_sel_only = self._check(T("Selected sources only"))
        self.mir_recolor = self._check(T("Recolor mirrored controls"), True)
        self.mir_children = self._check(T("Inspect includes children"))
        ol.addLayout(self._grid([self.mir_follow, self.mir_sel_only, self.mir_recolor, self.mir_children], 2))
        ol.addLayout(self._row(T("Color"), self._color_button("mirror_target"), stretches=(0, 1)))

        a_g, al = self._group(T("2. Check before mirroring"))
        al.addLayout(self._row(self._btn(T("Inspect selected joints"), self._mir_inspect),
                               self._btn(T("Scan all rigs"), self._mir_scan)))
        self.mir_result = QtWidgets.QPlainTextEdit()
        self.mir_result.setReadOnly(True)
        self.mir_result.setMinimumHeight(180)
        self.mir_result.setFont(QtGui.QFont("Consolas", 9))
        al.addWidget(self.mir_result, 1)
        return self._page("mirror", n_g, o_g, a_g, "stretch")

    # =========================================================================
    # Page: Motion capture
    # =========================================================================
    def _build_mocap_page(self):
        e_g, el = self._group(T("1. Character to the capture tool"),
                              T("Writes this character as an FBX for RGBMoCap. The body bones get the Mixamo names it asks for, "
                                "in the file only: bone names, rig and pose in the scene stay as they are."))
        el.addWidget(self._btn(T("Export for RGBMoCap…"), self._mc_export, primary=True))
        el.addWidget(self._note(T("In RGBMoCap, load this FBX as the character, apply the motion and use Export Character "
                                  "(FBX).")))

        i_g, il = self._group(T("2. Motion onto the controls"),
                              T("Reads the motion from that FBX and sets keys on the controls of this character, so you can go "
                                "on editing it by hand. Build the rig in Quick Menu first."))
        self.mc_file = QtWidgets.QLineEdit()
        self.mc_file.setPlaceholderText(T("Motion FBX"))
        browse = self._btn(T("Choose…"), self._mc_choose)
        il.addLayout(self._row(self.mc_file, browse, stretches=(3, 1)))
        self.mc_start = NoWheelSpinBox()
        self.mc_start.setRange(-100000, 1000000)
        self.mc_start.setValue(1)
        f = self._form()
        f.addRow(T("Start frame"), self.mc_start)
        il.addLayout(f)
        self.mc_fingers = self._check(T("Include the fingers"), True, T("Used when the file has finger motion."))
        il.addWidget(self.mc_fingers)
        il.addWidget(self._btn(T("Put the motion on the controls"), self._mc_apply, primary=True))
        il.addWidget(self._note(T("FK and IK both get the motion. FK is exact; in IK, hands and feet are exact and the upper arm "
                                  "may twist a little differently. Keys before and after the motion are kept, and one undo "
                                  "takes it all back.")))
        il.addWidget(self._note(T("Hair, cloth and face are not part of the motion.")))
        return self._page("mocap", e_g, i_g)

    def _mc_export(self):
        from . import mocap

        start = os.path.dirname(self.mc_file.text().strip()) or cmds.workspace(q=True, rootDirectory=True) or ""
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, T("Export for RGBMoCap…"), os.path.join(start, "character.fbx"), "FBX (*.fbx)")
        if not path:
            return
        if not path.lower().endswith(".fbx"):
            path += ".fbx"
        done = self._with_loading(T("Export for RGBMoCap…"), lambda p: mocap.export_character(path, progress=p))
        msg = T("Exported: {}").format(os.path.basename(path))
        if done["added"]:
            msg += " · " + T("helper bones added in the file: {}").format(", ".join(done["added"]))
        self._toast(msg)

    def _mc_choose(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, T("Motion FBX"), os.path.dirname(self.mc_file.text().strip()), "FBX (*.fbx)")
        if path:
            self.mc_file.setText(path)
            from . import mocap
            self._toast(T("Motion in this file: {:.1f} seconds").format(mocap.look(path)["seconds"]))

    def _mc_apply(self):
        from . import mocap

        path = self.mc_file.text().strip().strip('"')
        if not os.path.isfile(path):
            raise RuntimeError(T("Choose the motion FBX first."))
        done = self._with_loading(T("Put the motion on the controls"), lambda p: mocap.apply(
            path, start=self.mc_start.value(), fingers=self.mc_fingers.isChecked(), progress=p))
        msg = T("Motion on {} controls · frames {} to {}").format(done["controls"], done["first"], done["last"])
        if done["missing"]:
            msg += " · " + T("not in the file: {}").format(", ".join(done["missing"]))
        if done["more_layers"]:
            msg += " · " + T("only the first take was used")
        self._toast(msg)

    def _build_export_page(self):
        from .ui_export import ExportPage

        self.export_page = ExportPage(self)
        return self.export_page.page

    # =========================================================================
    # Page: Control style
    # =========================================================================
    def _build_styler_page(self):
        s_g, sl = self._group(T("Apply to"))
        self.scope_sel = QtWidgets.QRadioButton(T("Selected"))
        self.scope_hier = QtWidgets.QRadioButton(T("Selected + children"))
        self.scope_all = QtWidgets.QRadioButton(T("Whole scene"))
        self.scope_sel.setChecked(True)
        self.sty_live = self._check(T("Live preview"), True)
        sl.addLayout(self._row(self.scope_sel, self.scope_hier, self.scope_all, self.sty_live))

        c_g, cl = self._group(T("Color"))
        swatches = []
        for cname, rgb in styler.COLOR_PRESETS:
            b = QtWidgets.QPushButton(T(cname))
            b.setMinimumHeight(BUTTON_HEIGHT)
            lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
            b.setStyleSheet("QPushButton {{ background: {}; color: {}; }}".format(
                rgb_to_css(rgb), "#111" if lum > 0.6 else "#fff"))
            b.clicked.connect(lambda _=False, _rgb=rgb: self._act(lambda: self._on_swatch_clicked(_rgb)))
            swatches.append(b)
        cl.addLayout(self._grid(swatches, 4))
        self.styler_color_btn = self._color_button("styler")
        cl.addLayout(self._row(T("Custom"), self.styler_color_btn,
                               self._btn(T("Color by side (L / C / R)"), self._auto_side_color), stretches=(0, 1, 1)))

        w_g, wl = self._group(T("Line width"))
        self.styler_thick = FloatSliderRow(0.5, 10.0, 2.0, step=0.2, decimals=1, scale_factor=10)
        self.styler_thick.valueChanged.connect(self._on_live_width_changed)
        wl.addWidget(self.styler_thick)
        wl.addLayout(self._row(*[self._btn(lbl, lambda _v=val: self._quick_width(_v))
                                 for lbl, val in ((T("Default"), -1.0), ("1.0", 1.0), ("2.0", 2.0),
                                                  ("3.5", 3.5), ("5.0", 5.0))]))

        q_g, ql = self._group(T("Shape"))
        ql.addLayout(self._row(
            self._btn(T("Edit CVs"), self._enter_cv_mode, primary=True,
                      tip=T("Selects every CV of the controls. Edit with W / E / R.")),
            self._btn(T("Back to object mode"), self._exit_cv_mode), stretches=(2, 1)))
        ql.addLayout(self._row(T("Size"), *[self._btn(lbl, lambda _f=fac: self._scale_cvs(_f))
                                            for lbl, fac in (("−25%", 0.75), ("−10%", 0.9),
                                                             ("+10%", 1.1), ("+25%", 1.25))],
                               stretches=(0, 1, 1, 1, 1)))
        self.sty_rot_axis = self._combo(["X", "Y", "Z"])
        self.sty_rot_axis.setFixedWidth(52)
        ql.addLayout(self._row(T("Rotate"), self.sty_rot_axis,
                               *[self._btn(lbl, lambda _a=ang: self._rotate_cvs(_a))
                                 for lbl, ang in (("−90", -90.0), ("−45", -45.0), ("+45", 45.0),
                                                  ("+90", 90.0), ("180", 180.0))],
                               stretches=(0, 0, 1, 1, 1, 1, 1)))
        self.sty_shape_cb = self._combo([(s, T(s)) for s in SHAPES])
        self.sty_norm_cb = self._combo(["X", "Y", "Z"])
        self.sty_norm_cb.setFixedWidth(52)
        ql.addLayout(self._row(T("Replace with"), self.sty_shape_cb, self.sty_norm_cb,
                               self._btn(T("Replace"), self._replace_shape), stretches=(0, 2, 0, 1)))
        radv_g, ral = self._adv(T("Advanced: custom angle and 'Apply style' button"))
        self.sty_rot_custom = self._dspin(-360.0, 360.0, 15.0, 5.0, 1, suffix="°")
        ral.addLayout(self._row(T("Custom angle"), self.sty_rot_custom,
                                self._btn(T("Rotate"), lambda: self._rotate_cvs(self.sty_rot_custom.value())),
                                stretches=(0, 1, 1)))
        self.sty_use_color = self._check(T("Apply style sets color"), True)
        self.sty_use_width = self._check(T("Apply style sets line width"), True)
        ral.addLayout(self._row(self.sty_use_color, self.sty_use_width))
        ral.addWidget(self._btn(T("Apply style"), self._apply_style,
                                T("Applies the color and line width above in one step (when live preview is off).")))
        return self._page("style", s_g, c_g, w_g, q_g, radv_g)

    # =========================================================================
    # Page: Face
    # =========================================================================
    def _build_facial_page(self):
        top = QtWidgets.QWidget()
        tl = QtWidgets.QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        self.facial_badge = QtWidgets.QLabel(T("Not scanned yet"))
        self.facial_badge.setObjectName("BadgeWarn")
        self.facial_badge.setWordWrap(True)
        refresh = self._btn(T("Refresh"), self._rescan_face)
        refresh.setSizePolicy(
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
        )
        tl.addWidget(self.facial_badge, 1)
        tl.addWidget(refresh)

        b_g, bl = self._group(T("1. Face board"),
                              T("An anatomical head-shaped board with sculpted eyebrows, almond eyes, and lips "
                                "sized to the character's head. Move the yellow knobs to animate."))
        self.fac_place_cb = self._combo([("right_head", T("Right of the head")), ("left_head", T("Left of the head")),
                                         ("above_head", T("Above the head"))])
        self.fac_scale_sp = self._dspin(0.4, 2.5, 1.0, 0.1)
        self.fac_max_spin = NoWheelSpinBox()
        self.fac_max_spin.setRange(0, 400)
        self.fac_max_spin.setValue(0)
        self.fac_max_spin.setSpecialValueText(T("All morphs"))
        self.fac_max_spin.setToolTip(T("The most morphs that get a control. All morphs is recommended."))
        f = self._form()
        f.addRow(T("Placement"), self.fac_place_cb)
        f.addRow(T("Scale / sliders"), self._row(self.fac_scale_sp, self.fac_max_spin))
        bl.addLayout(f)
        bl.addWidget(self._studio_button("Face","매핑 · 표정 · 시선","Mapping, poses & gaze"))
        bl.addWidget(self._btn(T("Build / rebuild face board"), self._build_facial_gui, primary=True))
        bl.addLayout(self._grid([
            self._btn(T("Face board view"), self._open_face_board_view, T("A front camera window showing only the board")),
            self._btn(T("Eye aim control"), self._build_eye_aim),
            self._btn(T("Facial joint controls"), self._build_facial_joints),
        ], 3))
        fadv_g, fal = self._adv(T("Advanced: board options and display"))
        self.fac_sync_bs_chk = self._check(
            T("Drive morphs with the same name on other meshes"), True,
            T("Eyelashes, teeth or brows on separate meshes follow the same morph."))
        self.fac_merge_all_chk = self._check(T("Combine all blendshape nodes into one board"), False)
        fal.addLayout(self._row(self.fac_sync_bs_chk, self.fac_merge_all_chk))
        fal.addLayout(self._row(self._btn(T("Select facial groups"), self._select_facial_controls),
                                self._btn(T("Show / hide facial layer"), self._toggle_facial_layer)))
        bl.addWidget(fadv_g)

        ai_g, al = self._group(T("2. AI layout (most accurate)"),
                               T("Morphs in the wrong place? Let an AI chat decide: copy the prompt, paste it into "
                                 "ChatGPT / Claude / Gemini, paste its JSON answer below, then Apply. The layout is "
                                 "saved on the blendshape node and every rebuild uses it."))
        self.fac_ai_badge = QtWidgets.QLabel(T("No AI layout: the board places morphs by what they move."))
        self.fac_ai_badge.setObjectName("BadgeWarn")
        self.fac_ai_badge.setWordWrap(True)
        al.addWidget(self.fac_ai_badge)
        al.addLayout(self._row(
            self._btn(T("Copy AI prompt"), self._fac_ai_copy_prompt,
                      T("Copies every morph (name, Japanese name, PMX panel) and the list of board roles.")),
            self._btn(T("Paste answer"), self._fac_ai_paste, T("Paste the clipboard into the box below."))))
        self.fac_ai_edit = QtWidgets.QPlainTextEdit()
        self.fac_ai_edit.setPlaceholderText(T('Paste the JSON answer from the AI here, e.g. {"morphs": [{"name": "mabataki", "role": "Blink"}]}'))
        self.fac_ai_edit.setMinimumHeight(90)
        al.addWidget(self.fac_ai_edit)
        self.fac_ai_report = self._note("")
        self.fac_ai_report.setWordWrap(True)
        al.addWidget(self.fac_ai_report)
        al.addLayout(self._row(
            self._btn(T("Check"), self._fac_ai_check, T("Shows what goes where without changing the scene.")),
            self._btn(T("Apply and build board"), self._fac_ai_apply, primary=True), stretches=(1, 2)))
        al.addWidget(self._btn(T("Clear AI layout (back to automatic)"), self._fac_ai_clear, danger=True))

        m_g, ml = self._group(T("3. Morph sliders"))
        self.bs_combo = NoWheelComboBox()
        self.bs_combo.currentTextChanged.connect(lambda *_: self._run(self._rebuild_morph_sliders))
        self.morph_cat_cb = self._combo([("All", T("All")), ("Eye", T("Eyes")), ("Brow", T("Brows")),
                                         ("Mouth", T("Mouth")), ("Other", T("Other"))])
        self.morph_cat_cb.currentIndexChanged.connect(lambda *_: self._run(self._rebuild_morph_sliders))
        self.morph_search = QtWidgets.QLineEdit()
        self.morph_search.setPlaceholderText(T("Search morphs..."))
        self.morph_search.setClearButtonEnabled(True)
        self.morph_search.textChanged.connect(lambda *_: self._run(self._rebuild_morph_sliders))
        ml.addLayout(self._row(self.bs_combo, self.morph_cat_cb, self.morph_search, stretches=(2, 1, 2)))
        ml.addLayout(self._row(
            self._btn(T("Key all"), self._key_all_morphs),
            self._btn(T("Reset all"), self._reset_all_morphs),
            self._btn(T("Mirror L ↔ R"), self._mirror_morphs),
            self._btn(T("Sync"), self._sync_mixer_from_scene)))
        self.morph_scroll = QtWidgets.QScrollArea()
        self.morph_scroll.setWidgetResizable(True)
        self.morph_scroll.setMinimumHeight(260)
        self.morph_container = QtWidgets.QWidget()
        self.morph_layout = QtWidgets.QVBoxLayout(self.morph_container)
        self.morph_layout.setContentsMargins(4, 4, 4, 4)
        self.morph_layout.setSpacing(2)
        self.morph_scroll.setWidget(self.morph_container)
        ml.addWidget(self.morph_scroll, 1)
        self._inputs.add("face", "face:ai", self.fac_ai_edit.toPlainText, self.fac_ai_edit.setPlainText, reset=False)
        return self._page("face", top, b_g, ai_g, m_g, "stretch")

    # =========================================================================
    # Page: Organize
    # =========================================================================
    def _build_organizer_page(self):
        s_g, sl = self._group(T("Outliner status"))
        self.org_summary = QtWidgets.QLabel(T("Scanned automatically when this page opens."))
        self.org_summary.setWordWrap(True)
        sl.addWidget(self.org_summary)
        sl.addWidget(self._btn(T("Scan again"), self._refresh_organizer_scan))

        a_g, al = self._group(T("1. Put all controls under one master group"),
                              T("Group names can be changed in Settings → Naming."))
        self.org_sep_cons = self._check(T("Separate constraints"), True)
        self.org_hide_cons = self._check(T("Hide constraint group"), True)
        self.org_del_empty = self._check(T("Delete empty groups"), True)
        self.org_color_out = self._check(T("Color the Outliner"), True)
        al.addLayout(self._grid([self.org_sep_cons, self.org_hide_cons, self.org_del_empty, self.org_color_out], 2))
        al.addWidget(self._btn(T("Organize all"), self._org_group_all, primary=True))

        y_g, yl = self._group(T("Layers"), T("Splits each character into Body, FK, Facial, Bones and Mesh layers. "
                                              "Building does this by itself."))
        yl.addLayout(self._row(self._btn(T("Split into layers"), self._org_layers, primary=True),
                               self._btn(T("Remove these layers"), self._org_layers_off)))

        g_g, gl = self._group(T("2. Group selected controls"))
        self.org_custom_grp = QtWidgets.QLineEdit("Custom_Controls_grp")
        f = self._form()
        f.addRow(T("Group name"), self.org_custom_grp)
        gl.addLayout(f)
        self.org_move_offset = self._check(T("Move with the _offset parent (channels stay 0)"), True)
        self.org_under_master = self._check(T("Put inside the master group"), True)
        gl.addLayout(self._row(self.org_move_offset, self.org_under_master))
        gl.addWidget(self._btn(T("Group selected controls"), self._org_group_selected))

        u_g, ul = self._group(T("3. Maintenance"))
        ul.addLayout(self._grid([
            self._btn(T("Select all controls"), self._org_select_all),
            self._btn(T("Reset selected to 0"), lambda: self._org_zero("selected")),
            self._btn(T("Reset all to 0"), lambda: self._org_zero("all")),
            self._btn(T("Show controls"), lambda: self._org_vis(True)),
            self._btn(T("Hide controls"), lambda: self._org_vis(False)),
            self._btn(T("Delete empty groups"), self._org_clean_empty),
        ], 3))
        lk_g, lkl = self._adv(T("Advanced: channel locks"))
        lkl.addLayout(self._grid([
            self._btn(T("Lock scale + visibility"), lambda: self._org_lock("lock_scale_vis")),
            self._btn(T("Lock FK (translate + scale + vis)"), lambda: self._org_lock("lock_trs_fk")),
            self._btn(T("Unlock all channels"), lambda: self._org_lock("unlock_all")),
        ], 3))
        ul.addWidget(lk_g)
        return self._page("organize", s_g, y_g, a_g, g_g, u_g)

    # =========================================================================
    # Shared widget helpers
    # =========================================================================
    def _axis_pair(self, axis, sign):
        a = self._combo(["X", "Y", "Z"])
        a.setCurrentText(axis)
        s = self._combo(["+", "-"])
        s.setCurrentText(sign)
        for box in (a, s):
            box.setMinimumContentsLength(1)
        return a, s

    @staticmethod
    def _val(pair):
        return pair[0].currentText(), 1 if pair[1].currentText() == "+" else -1

    def _pick_row(self, line_edit, placeholder=""):
        line_edit.setPlaceholderText(placeholder)
        btn = self._btn(T("Pick"), lambda: self._pick_selected_joint(line_edit),
                        T("Use the joint selected in the viewport"))
        btn.setFixedWidth(60)
        btn.setSizePolicy(
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
        )
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        h.addWidget(line_edit, 1)
        h.addWidget(btn)
        return w

    @staticmethod
    def _pick_selected_joint(line_edit):
        sel = cmds.ls(selection=True, type="joint", long=True) or []
        if not sel:
            raise RuntimeError(T("Select a joint in Maya first."))
        line_edit.setText(sel[0])

    def _color_button(self, key):
        b = QtWidgets.QPushButton()
        b.setMinimumHeight(BUTTON_HEIGHT - 2)
        b.clicked.connect(lambda _=False: self._act(lambda: self._pick_color(key, b)))
        self._paint_btn(b, self.colors[key])

        def put(rgb):
            self.colors[key] = tuple(rgb)
            self._paint_btn(b, self.colors[key])

        page = {"mirror_target": "mirror", "styler": "style"}.get(key, "fk")
        self._inputs.add(page, "color:" + key, lambda: self.colors[key], put)
        return b

    @staticmethod
    def _paint_btn(btn, rgb):
        btn.setStyleSheet("QPushButton {{ background-color: {}; }}".format(rgb_to_css(rgb)))

    def _pick_color(self, key, btn):
        c = QtWidgets.QColorDialog.getColor(QtGui.QColor.fromRgbF(*self.colors[key]), self, T("Select color"))
        if not c.isValid():
            return
        self.colors[key] = (c.redF(), c.greenF(), c.blueF())
        self._paint_btn(btn, self.colors[key])
        if key == "styler" and self.sty_live.isChecked():
            styler.apply_controller_style(self.colors["styler"], self.styler_thick.value(),
                                          self._styler_scope(), apply_color=True, apply_width=False)

    # =========================================================================
    # Tab 1 actions
    # =========================================================================
    def _refresh_rename_tab(self):
        # The first scan is manual: opening the page never makes Maya wait. A list that was
        # shown once follows the character and the scene.
        if not self._bones_scanned:
            return
        if len(self.character_box.people()) > 1 and not character.meant(self.character_box.people()):
            self._clear_bone_table()
        else:
            self._ensure_bones()

    @_one_character
    def _bones_are_old(self):
        return not self._bone_records or self._bone_paths != tuple(character.scan_joints())

    def _clear_bone_table(self):
        self._bone_records, self._bone_paths, self._bone_owner = [], (), ""
        self._populate_bone_table({})
        self._set_badge(self.bone_status_badge, T("Choose a character at the top, then press 'Scan bones'"), False)

    @_one_character
    def _scan_bones_step1(self, silent=False):
        self._bone_records = self._with_loading(
            T("Scanning scene bones"),
            lambda prog: bone_renamer.extract_scene_bones(progress=prog),
            T("Inspecting joints and skin weights…"),
        )
        self._bones_scanned = True
        self._bone_paths = tuple(character.scan_joints())
        self._bone_owner = (cmds.ls(character.top_of(self._bone_paths), uuid=True) or [""])[0] if self._bone_paths else ""
        skinned = sum(1 for r in self._bone_records if r["skinned"])
        text = T("{} bones · {} with skin weights").format(len(self._bone_records), skinned)
        if len(self.character_box.people()) > 1:
            text = "{} · {}".format(character.label(character.scan_joints()), text)
        self._set_badge(self.bone_status_badge, text, bool(self._bone_records))
        self._populate_bone_table(self._bone_drafts.pop(self._bone_paths, {}))
        if not silent:
            self._toast(T("Scanned {} joints ({} skinned)").format(len(self._bone_records), skinned))

    @_one_character
    def _ensure_bones(self):
        if self._bones_are_old():
            names = self._table_names()  # bones were added or removed: names already typed stay
            self._scan_bones_step1(silent=True)
            if names:
                self._populate_bone_table(names)

    def _populate_bone_table(self, mapping):
        with self._inputs.quiet():  # filled by the tool, not typed by the user
            self._fill_bone_table(mapping)

    def _fill_bone_table(self, mapping):
        tbl = self.bone_table
        mapping = bone_renamer.mapping_for(self._bone_records, mapping) if mapping else {}
        tbl.setUpdatesEnabled(False)
        try:
            tbl.setRowCount(len(self._bone_records))
            ro = ~qt_enum(QtCore.Qt, "ItemFlag", "ItemIsEditable")
            green, blue = QtGui.QColor("#7ee2a8"), QtGui.QColor("#7fa9d5")
            for row, r in enumerate(self._bone_records):
                new_name = mapping.get(r["maya_name"], "")
                it0 = QtWidgets.QTableWidgetItem(r["maya_name"])
                it0.setFlags(it0.flags() & ro)
                before = self._bone_renamed.get(r["maya_name"])
                if before:  # just renamed: easy to find in a long list
                    it0.setForeground(green)
                    it0.setToolTip(T("Was: {}").format(before))
                it1 = QtWidgets.QTableWidgetItem(r["namae"])
                it1.setFlags(it1.flags() & ro)
                it2 = QtWidgets.QTableWidgetItem(new_name)
                if new_name:
                    it2.setForeground(green)
                it3 = QtWidgets.QTableWidgetItem("YES" if r["skinned"] else "-")
                it3.setFlags(it3.flags() & ro)
                if r["skinned"]:
                    it3.setForeground(blue)
                for col, it in enumerate((it0, it1, it2, it3)):
                    tbl.setItem(row, col, it)
        finally:
            tbl.setUpdatesEnabled(True)

    def _current_rename_preset(self):
        return self.rename_preset_combo.currentData() or bone_renamer.PRESET_STANDARD

    def _on_rename_preset_changed(self, _index=0):
        is_as = (self._current_rename_preset() == bone_renamer.PRESET_ADV_SKEL)
        self.as_opt_widget.setVisible(is_as)

    def _set_rename_preset(self, preset):
        idx = self.rename_preset_combo.findData(preset)
        if idx >= 0 and self.rename_preset_combo.currentIndex() != idx:
            self.rename_preset_combo.setCurrentIndex(idx)
        self._on_rename_preset_changed()

    @_one_character
    def _auto_suggest_bone_names(self):
        from .autorig import tools as ai_tools

        preset = self._current_rename_preset()
        is_as = (preset == bone_renamer.PRESET_ADV_SKEL)
        use_ns = is_as and self.as_use_namespace.isChecked()

        def _job(prog):
            self._ensure_bones()
            prog(75, T("Matching bone dictionary…"))
            return bone_renamer.generate_standard_mapping(
                self._bone_records,
                preset=preset,
                include_namespace=use_ns,
            )

        mapping = self._with_loading(T("Suggesting bone names"), _job, T("Preparing name suggestions…"))
        self._names_preset = preset
        self._populate_bone_table(mapping)
        self.ai_json_edit.setPlainText(json.dumps(mapping, ensure_ascii=False, indent=2))
        label = "Advanced Skeleton" if is_as else T("Standard")
        text = T("[{}] Suggested names for {} bones. Check the table, then apply.").format(label, len(mapping))
        if bone_sense.by_shape():
            text += "  " + T("The old names say nothing, so the body was read from its shape.")
        asked = bone_renamer.prompt_records(self._bone_records, preset, is_as and self.as_include_secondary.isChecked())
        left = sum(len(rows) for rows in ai_tools._foreign(asked, mapping).values())
        if left:
            text += "  " + T("{} names are not in the dictionary. Press Copy AI prompt to name them with an AI.").format(left)
        self._toast(text)

    @_one_character
    def _copy_ai_bone_prompt(self):
        """The request for the naming standard chosen above the table."""
        preset = self._current_rename_preset()
        is_as = preset == bone_renamer.PRESET_ADV_SKEL

        def _job(prog):
            self._ensure_bones()
            prog(80, T("Building AI prompt…"))
            return bone_renamer.build_ai_prompt_payload(
                self._bone_records,
                preset=preset,
                include_namespace=is_as and self.as_use_namespace.isChecked(),
                include_secondary=is_as and self.as_include_secondary.isChecked(),
            )

        prompt, bone_list = self._with_loading(T("Building AI prompt"), _job, T("Collecting scene bones…"))
        QtWidgets.QApplication.clipboard().setText(prompt)
        self._toast(T("Copied the AI prompt with {} bones. Paste it into any AI chat, copy the whole answer, "
                      "then press Paste AI answer.").format(len(bone_list)))

    @_one_character
    def _paste_ai_bone_answer(self):
        text = QtWidgets.QApplication.clipboard().text()
        if "<input_data>" in text:
            raise RuntimeError(T("The clipboard still holds the prompt. Paste it into an AI chat and copy the answer first."))
        answer, complete = bone_renamer.read_ai_answer(text)
        if not answer:
            raise RuntimeError(T("There is no list of names in the clipboard. Copy the whole answer of the AI, then try again."))
        self._ensure_bones()
        found = bone_renamer.mapping_for(self._bone_records, answer)
        if not found:
            raise RuntimeError(T("None of these {} names belong to this character. Check the character at the top.").format(
                len(answer)))
        # Names already in the table stay (the first half of a long answer, or the dictionary's) unless the AI
        # gave that name to another bone, or they follow the other naming standard.
        preset = self._current_rename_preset()
        names = self._collect_table_mapping() if self._names_preset in (None, preset) else {}
        taken = set(found.values())
        names = {old: new for old, new in names.items() if new not in taken}
        names.update(found)
        self._names_preset = preset
        self._populate_bone_table(names)
        self.ai_json_edit.setPlainText(json.dumps(names, ensure_ascii=False, indent=2))
        message = T("{} of {} names are in the table").format(len(found), len(answer))
        if not complete:
            message += "  " + T("The answer was cut off. Ask the AI to continue, copy that part, then press Paste AI answer again.")
        self._toast(message)

    @_one_character
    def _export_bone_json(self):
        self._ensure_bones()
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save Bone List JSON", "", "JSON (*.json)")
        if not path:
            return
        preset = self._current_rename_preset()
        is_as = (preset == bone_renamer.PRESET_ADV_SKEL)
        prompt, bone_list = bone_renamer.build_ai_prompt_payload(
            self._bone_records,
            preset=preset,
            include_namespace=(is_as and self.as_use_namespace.isChecked()),
            include_secondary=(is_as and self.as_include_secondary.isChecked()),
        )
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"preset": preset, "bones": bone_list, "prompt": prompt}, f, ensure_ascii=False, indent=2)
        self._toast(T("Exported {} bones ({}) to {}").format(len(bone_list), preset, os.path.basename(path)))

    @_one_character
    def _load_json_into_table(self):
        self._ensure_bones()
        mapping = bone_renamer.parse_mapping_json(self.ai_json_edit.toPlainText())
        found = bone_renamer.mapping_for(self._bone_records, mapping)
        if mapping and not found:
            raise RuntimeError(T("None of these {} names belong to this character. Check the character at the top.").format(
                len(mapping)))
        self._populate_bone_table(found)
        self._toast(T("{} of {} names are in the table").format(len(found), len(mapping)))

    def _import_bone_json_file(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open Mapping JSON", "", "JSON (*.json)")
        if not path:
            return
        with open(path, "r", encoding="utf-8") as f:
            self.ai_json_edit.setPlainText(f.read())
        self._load_json_into_table()

    def _select_bone_from_table(self):
        row = self.bone_table.currentRow()
        if row < 0 or row >= len(self._bone_records):
            raise RuntimeError(T("Select a row in the bone table first."))
        name = self._bone_records[row]["long"]
        if cmds.objExists(name):
            cmds.select(name, replace=True)

    def _collect_table_mapping(self):
        mapping = {}
        for row in range(self.bone_table.rowCount()):
            old_it, new_it = self.bone_table.item(row, 0), self.bone_table.item(row, 2)
            if not old_it or not new_it:
                continue
            old, new = old_it.text().strip(), new_it.text().strip()
            if old and new and old != new:
                mapping[old] = new
        return mapping

    @_one_character
    def _apply_bone_renames(self):
        self._ensure_bones()
        mapping = self._collect_table_mapping()
        if not mapping and self.ai_json_edit.toPlainText().strip():
            self._load_json_into_table()  # what gets applied is what the table shows
            mapping = self._collect_table_mapping()
        if not mapping:
            raise RuntimeError(T("Press Auto-suggest names or load an AI JSON first."))
        is_as = (self._current_rename_preset() == bone_renamer.PRESET_ADV_SKEL)
        use_as_ns = is_as and self.as_use_namespace.isChecked()

        def _job(prog):
            prog(30, T("Renaming joints and updating expressions…"))
            r = bone_renamer.apply_bone_mapping(
                mapping,
                update_expressions=self.ren_upd_expr.isChecked(),
                rename_matching_controls=self.ren_upd_ctrl.isChecked(),
                target_namespace=(bone_renamer.DEFAULT_AS_NAMESPACE if use_as_ns else None),
                move_unmapped_to_namespace=use_as_ns,
            )
            if any(v.endswith("_L") for v in r["pairs"].values()):
                self._set_mirror_tokens("_L", "_R")
            prog(75, T("Refreshing bone list…"))
            self._bone_renamed = {new: old for old, new in r["pairs"].items() if new != old}
            self._scan_bones_step1(silent=True)
            return r

        res = self._with_loading(T("Renaming scene bones"), _job, T("Applying bone mapping…"))
        blocked = T(" · {} blocked (referenced/locked)").format(len(res["blocked"])) if res.get("blocked") else ""
        ns_note = " · NameMatcher:" if use_as_ns else ""
        self._toast(T("Renamed {} joints ({} expressions, {} controls){}{}").format(
            res["renamed_joints"], res["updated_expressions"], res["renamed_controls"], ns_note, blocked))

    @_one_character
    def _restore_bone_names(self):
        def _job(prog):
            prog(35, T("Restoring original bone names…"))
            r = bone_renamer.restore_original_bone_names()
            self._bone_renamed = {new: old for old, new in r["pairs"].items() if new != old}
            prog(80, T("Refreshing bone list…"))
            self._scan_bones_step1(silent=True)
            return r

        res = self._with_loading(T("Restoring original bone names"), _job, T("Restoring saved joint names…"))
        self._toast(T("Restored {} original MMD bone names").format(res["renamed_joints"]))

    @_my_character
    def _install_as_namematcher_preset(self):
        saved_custom = settings.get("as_namematcher_dir") or ""
        res = bone_renamer.install_as_namematcher_preset(custom_dir=saved_custom or None)
        if not res["ok"] and res.get("reason") == "not_found":
            start_dir = ""
            try:
                start_dir = cmds.internalVar(userScriptDir=True) or ""
            except Exception:
                pass
            picked = QtWidgets.QFileDialog.getExistingDirectory(
                self,
                T("Select Advanced Skeleton or NameMatcher folder"),
                start_dir,
            )
            if not picked:
                self._toast(T("Advanced Skeleton folder not found · cancelled."))
                return
            resolved = bone_renamer.resolve_as_namematcher_dir(picked)
            settings.set_value("as_namematcher_dir", resolved)
            self.S["as_namematcher_dir"] = resolved
            res = bone_renamer.install_as_namematcher_preset(target_dir=resolved)

        paths = res.get("saved_paths") or []
        if len(paths) == 1:
            self._toast(T("Saved Advanced Skeleton NameMatcher preset: {}").format(paths[0]))
        else:
            self._toast(
                T("Saved {} to {} Advanced Skeleton NameMatcher folders ({})").format(
                    res["preset_name"], len(paths), paths[0]
                )
            )

    @_my_character
    def _choose_as_namematcher_folder(self):
        cur = settings.get("as_namematcher_dir") or ""
        if not cur or not os.path.isdir(cur):
            found = bone_renamer.find_as_namematcher_dirs()
            cur = found[0] if found else (cmds.internalVar(userScriptDir=True) or "")
        picked = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            T("Select Advanced Skeleton or NameMatcher folder"),
            cur,
        )
        if not picked:
            return
        resolved = bone_renamer.resolve_as_namematcher_dir(picked)
        settings.set_value("as_namematcher_dir", resolved)
        self.S["as_namematcher_dir"] = resolved
        res = bone_renamer.install_as_namematcher_preset(target_dir=resolved)
        self._toast(T("Saved Advanced Skeleton NameMatcher preset: {}").format(res["saved_paths"][0]))

    # --- Safe D-Bone Cleanup actions ---
    def _current_cleanup_mode(self):
        return self.cleanup_mode_combo.currentData() or bone_renamer.CLEANUP_MODE_KEEP_SKINNED

    def _update_cleanup_preview_label(self, plan):
        by_name = {r["maya_name"]: r for r in self._bone_records}
        by_sn = {r.get("short_name", r["maya_name"]): r for r in self._bone_records}
        transfers = plan.get("transfer_weights") or {}
        skinned_blocked = []
        for b in plan.get("delete_bones") or []:
            rec = by_name.get(b) or by_sn.get(b)
            if rec and rec.get("skinned") and b not in transfers:
                skinned_blocked.append(b)
        msg = T(
            "To delete: {} bones · {} expressions · reset rotation {} · move weights {} · re-parent children {}"
        ).format(
            len(plan.get("delete_bones") or []),
            len(plan.get("delete_expressions") or []),
            len(plan.get("reset_rotate_bones") or []),
            len(transfers),
            len(plan.get("reparent") or {}),
        )
        if skinned_blocked:
            msg += T(" · ⚠️ {} skinned bones protected ({})").format(
                len(skinned_blocked), ", ".join(skinned_blocked[:4])
            )
        elif plan.get("notes"):
            msg += " · " + plan["notes"]
        self.cleanup_status_badge.setText(msg)

    @_one_character
    def _auto_plan_dbone_cleanup(self):
        mode = self._current_cleanup_mode()

        def _job(prog):
            self._scan_bones_step1(silent=True)
            prog(80, T("Analyzing duplicate bones & expressions…"))
            return bone_renamer.generate_auto_dbone_cleanup_plan(
                self._bone_records,
                mode=mode,
                consolidate_arm_twists=self.cleanup_twists_chk.isChecked(),
            )

        plan = self._with_loading(
            T("Diagnosing duplicate bones & expressions"),
            _job,
            T("Scanning joints, skin weights and expressions…"),
        )
        self.cleanup_json_edit.setPlainText(json.dumps(plan, ensure_ascii=False, indent=2))
        self._update_cleanup_preview_label(plan)
        self._toast(T("Diagnosis done: {} bones · {} expressions to delete · {} rotations to reset").format(
            len(plan["delete_bones"]), len(plan["delete_expressions"]), len(plan.get("reset_rotate_bones") or [])))

    # --- Advanced Skeleton Bridge actions ---
    def _finish_as_prepare(self, res):
        self._set_rename_preset(bone_renamer.PRESET_ADV_SKEL)
        self.as_report_edit.setPlainText("\n".join(res["report"]))
        cln = res["cleanup"]
        missing = res.get("missing_core") or []
        warn = T(" · ⚠ {} unmapped core bones (use AI AS prep)").format(len(missing)) if missing else ""
        self._toast(T("AS ready · renamed {} · deleted {} bones / {} exprs · DQ skins {} · Elbow twists {}{}").format(
            res["renamed_joints"], cln["deleted_bones"], cln["deleted_expressions"],
            res["dq_skins"], res["elbow_twists"], warn))

    @_one_character
    def _as_one_click_prepare(self):
        saved_custom = settings.get("as_namematcher_dir") or ""
        table_map = (
            self._collect_table_mapping()
            if self._current_rename_preset() == bone_renamer.PRESET_ADV_SKEL
            else None
        )

        def _job(prog):
            r = as_support.prepare_for_advanced_skeleton(
                consolidate_twists=self.as_consolidate_twists_chk.isChecked(),
                switch_dual_quat=self.as_dual_quat_chk.isChecked(),
                fix_scale_compensate=True,
                install_preset=True,
                namespace=(bone_renamer.DEFAULT_AS_NAMESPACE if self.as_use_namespace.isChecked() else None),
                custom_as_dir=saved_custom or None,
                custom_mapping=(table_map or None),
                progress=prog,
            )
            prog(98, T("Refreshing bone list…"))
            self._scan_bones_step1(silent=True)
            return r

        res = self._with_loading(
            T("Preparing for Advanced Skeleton"),
            _job,
            T("Scanning skeleton and preparing for Advanced Skeleton…"),
        )
        self._finish_as_prepare(res)

    @_one_character
    def _as_copy_ai_prompt(self):
        def _job(prog):
            self._ensure_bones()
            return as_support.build_as_prep_ai_prompt(
                records=self._bone_records,
                namespace=(bone_renamer.DEFAULT_AS_NAMESPACE if self.as_use_namespace.isChecked() else None),
                include_secondary=self.as_include_secondary.isChecked(),
                progress=prog,
            )

        prompt, data = self._with_loading(
            T("Building AI AS prep prompt"),
            _job,
            T("Collecting bones, skin weights and expressions…"),
        )
        QtWidgets.QApplication.clipboard().setText(prompt)
        self._toast(
            T("Copied AI AS prep prompt ({} bones · {} expressions). Paste the AI's JSON answer below.").format(
                len(data["bones"]), len(data["expressions"])
            )
        )

    @_one_character
    def _as_apply_ai_prepare(self):
        raw_json = self.as_ai_json_edit.toPlainText().strip()
        if not raw_json:
            raise RuntimeError(T("Paste the AI JSON answer first."))
        saved_custom = settings.get("as_namematcher_dir") or ""

        def _job(prog):
            r = as_support.prepare_for_advanced_skeleton_with_ai_json(
                raw_json,
                consolidate_twists=self.as_consolidate_twists_chk.isChecked(),
                switch_dual_quat=self.as_dual_quat_chk.isChecked(),
                fix_scale_compensate=True,
                install_preset=True,
                namespace=(bone_renamer.DEFAULT_AS_NAMESPACE if self.as_use_namespace.isChecked() else None),
                custom_as_dir=saved_custom or None,
                progress=prog,
            )
            prog(98, T("Refreshing bone list…"))
            self._scan_bones_step1(silent=True)
            return r

        res = self._with_loading(
            T("Applying AI JSON & preparing AS"),
            _job,
            T("Parsing AI JSON and preparing for Advanced Skeleton…"),
        )
        self._finish_as_prepare(res)

    def _as_fix_fitskeleton(self):
        res = self._with_loading(
            T("Checking & fixing AS FitSkeleton"),
            lambda prog: as_support.validate_and_fix_as_fitskeleton(
                fix_elbow_bend=True,
                align_wrist_orient=True,
                sync_twist_attrs=True,
                progress=prog,
            ),
            T("Checking FitSkeleton elbows, wrists & twist joints…"),
        )
        self.as_report_edit.setPlainText("\n".join(res["report"]))
        self._toast(T("FitSkeleton checked · elbows {} · wrists {} · twists {}").format(
            len(res["fixed_elbows"]), len(res["fixed_wrists"]), len(res["synced_twists"])))

    def _as_repair_built_wrist(self):
        res = self._with_loading(
            T("Repairing built AS wrist"),
            lambda prog: as_support.repair_built_as_wrist(
                switch_dual_quat=self.as_dual_quat_chk.isChecked(),
                progress=prog,
            ),
            T("Repairing constraints, twists & Dual Quaternion skinning…"),
        )
        self.as_report_edit.setPlainText("\n".join(res["report"]))
        self._toast(T("Built AS wrist repaired · exprs {} · quat {} · twists {} · double-T {} · DQ {}").format(
            res["deleted_expressions"], res["quat_upgraded"], len(res["connected_twists"]),
            len(res["fixed_double_trans"]), res["dq_skins"]))

    @_one_character
    def _copy_dbone_cleanup_prompt(self):
        mode = self._current_cleanup_mode()

        def _job(prog):
            self._scan_bones_step1(silent=True)
            prog(80, T("Building AI cleanup prompt…"))
            return bone_renamer.build_dbone_cleanup_prompt(self._bone_records, mode=mode)

        prompt, data = self._with_loading(
            T("Building AI cleanup prompt"),
            _job,
            T("Collecting bones, skin weights and expressions…"),
        )
        QtWidgets.QApplication.clipboard().setText(prompt)
        self._toast(
            T("Copied the AI cleanup prompt ({} bones · {} expressions). Paste the AI's JSON answer in the box.").format(
                len(data["bones"]), len(data["expressions"])
            )
        )

    @_one_character
    def _preview_dbone_cleanup(self):
        self._ensure_bones()
        plan = bone_renamer.parse_cleanup_plan_json(self.cleanup_json_edit.toPlainText())
        self._update_cleanup_preview_label(plan)
        self._toast(T("Plan checked: {} bones · {} expressions to delete").format(
            len(plan["delete_bones"]), len(plan["delete_expressions"])))

    @_one_character
    def _apply_dbone_cleanup(self):
        plan = bone_renamer.parse_cleanup_plan_json(self.cleanup_json_edit.toPlainText())

        def _job(prog):
            prog(30, T("Transferring weights and cleaning bones & expressions…"))
            r = bone_renamer.apply_dbone_cleanup_plan(plan, allow_delete_skinned=False)
            prog(80, T("Refreshing bone list…"))
            self._scan_bones_step1(silent=True)
            return r

        res = self._with_loading(T("Running safe cleanup"), _job, T("Applying safe cleanup plan…"))
        skip_msg = (
            T(" · {} skipped (skinned)").format(len(res["skipped_skinned"]))
            if res.get("skipped_skinned")
            else ""
        )
        summary = T("Cleanup done: {} bones deleted · {} expressions deleted · {} rotations reset · {} weight moves · {} children kept{}").format(
            res["deleted_bones"],
            res["deleted_expressions"],
            res.get("reset_rotates", 0),
            res["transferred_skins"],
            res["reparented"],
            skip_msg,
        )
        self.cleanup_status_badge.setText(summary)
        self._toast(summary)

    # =========================================================================
    # Tab 2 actions
    # =========================================================================
    def _axis(self, state):
        n = orient_fk.set_axis_display(state, self.chk_hier.isChecked())
        self._toast((T("Local axes on: {} joints") if state else T("Local axes off: {} joints")).format(n))

    def _orient(self):
        res = self._with_loading(
            T("Orienting joints"),
            lambda _prog: orient_fk.orient_joints(
                self._val(self.prim), self._val(self.sec), self._val(self.up),
                self.chk_hier.isChecked(), preserve_skin=self.chk_skin_safe.isChecked(),
            ),
            T("Updating joint orientations and bind matrices…"),
        )
        self._toast(T("Oriented {} joints (skipped {}, skin bindings {})").format(
            res["oriented"], res["skipped"], res["skin_updated"]))

    def _orient_world(self):
        res = self._with_loading(
            T("Orienting joints to world"),
            lambda _prog: orient_fk.orient_to_world(
                self.chk_hier.isChecked(), preserve_skin=self.chk_skin_safe.isChecked()
            ),
            T("Aligning joint axes to world…"),
        )
        self._toast(T("Oriented {} joints to world (skipped {}, skin bindings {})").format(
            res["oriented"], res["skipped"], res["skin_updated"]))

    def _tw_zero(self):
        for sp in self.tw:
            sp.setValue(0.0)

    def _tweak(self, sign):
        res = orient_fk.tweak(self.tw[0].value(), self.tw[1].value(), self.tw[2].value(), sign,
                              preserve_skin=self.chk_skin_safe.isChecked())
        self._toast(T("Tweaked {} joints (skin bindings {})").format(res["oriented"], res["skin_updated"]))

    def _create(self):
        res = self._with_loading(
            T("Creating FK controls"),
            lambda _prog: orient_fk.create_controls(
                self.cb_shape.currentData(), self.cb_normal.currentText(), self.sp_size.value(),
                self.S["left_tokens"], self.S["right_tokens"],
                self.colors["left"], self.colors["mid"], self.colors["right"],
                self.chk_hier.isChecked(), self.chk_follow.isChecked(), self.chk_scale.isChecked(),
                self.sp_fk_width.value(),
                skip_fkik=self.chk_skip_fkik.isChecked(), skip_existing=self.chk_skip_exist.isChecked(),
                skip_idle=self.chk_skip_idle.isChecked(),
            ),
            T("Building NURBS FK curves & constraints…"),
        )
        text = T("Created {} FK controls (skipped {} FK/IK, {} existing)").format(
            res["created"], res["skipped_fkik"], res["skipped_existing"])
        if res["skipped_idle"]:
            text += T(" · {} end joints that move nothing left out").format(res["skipped_idle"])
        self._toast(text)

    def _ctrl_ss_add(self):
        res = squash_stretch.add_squash_stretch(axis=self.ss_axis_cb.currentData(),
                                                volume=self.ss_volume_sp.value())
        msg = "Squash & Stretch added to {} control(s): {}".format(
            len(res["added"]), ", ".join("{}[{}]".format(n, a) for n, a in res["added"][:6]))
        if res["skipped"]:
            msg += T(" · skipped {}").format(len(res["skipped"]))
            cmds.warning("Squash & Stretch skipped: {}".format(res["skipped"]))
        self._toast(msg)

    def _ctrl_ss_remove(self):
        self._toast(T("Removed Squash & Stretch from {} control(s)").format(squash_stretch.remove_squash_stretch()))

    # =========================================================================
    # Tab 3 actions
    # =========================================================================
    def _build_options(self):
        return dict(
            disconnect_existing=bool(self.S["disconnect_existing"]),
            adopt_existing_fk=bool(self.S["adopt_existing_fk"]),
            reuse_existing_fk=bool(self.S["reuse_existing_fk"]),
            ik_space=self.limb_space_cb.currentData(),
            squash_stretch=self.limb_ss_chk.isChecked(),
            auto_stretch_default=1.0 if self.limb_ss_auto_chk.isChecked() else 0.0,
            pv_follow=self.limb_pvf_chk.isChecked(),
        )

    def _fill_limb_preset(self, preset):
        info = limb_rig.detect_mmd_limb(preset)
        if not info:
            raise RuntimeError(T("Could not auto-detect joints for '{}'.").format(preset))
        self.limb_name_ed.setText(preset.replace(" ", ""))
        self.limb_kind_cb.setCurrentIndex(max(self.limb_kind_cb.findData(info["kind"]), 0))
        self.limb_start_ed.setText(info["start"])
        self.limb_mid_ed.setText(info["mid"])
        self.limb_end_ed.setText(info["end"])
        self.limb_ball_ed.setText(info["ball"] or "")
        self.limb_ball_chk.setChecked(info["kind"] == "leg")
        self._toast(T("Detected {}: {} → {} → {}").format(
            T(preset), short_name(info["start"]), short_name(info["mid"]), short_name(info["end"])))

    def _build_fkik_limb(self):
        res = self._with_loading(
            T("Building IK/FK limb rig"),
            lambda _prog: limb_rig.build_fkik_limb(
                start_joint=self.limb_start_ed.text().strip(),
                mid_joint=self.limb_mid_ed.text().strip(),
                end_joint=self.limb_end_ed.text().strip(),
                ball_joint=self.limb_ball_ed.text().strip(),
                limb_name=self.limb_name_ed.text().strip(),
                kind=self.limb_kind_cb.currentData(),
                include_ball_roll=self.limb_ball_chk.isChecked(),
                **self._build_options()
            ),
            T("Creating IK/FK chains, foot roll & constraints…"),
        )
        if self.limb_kind_cb.currentData() == "arm":
            arm_follow.add(res["switch_ctrl"])
        self._refresh_fkik_lists()
        ss = res.get("squash_stretch")
        ss_txt = T("S&S on") if ss else T("S&S off")
        if ss and ss["warnings"]:
            ss_txt += T(" ({} warnings)").format(len(ss["warnings"]))
        if res.get("reused_fk_count"):
            fk_txt = T("reused {} FK controls").format(res["reused_fk_count"])
        elif res["adopted_fk_count"]:
            fk_txt = T("took over {} FK controls").format(res["adopted_fk_count"])
        else:
            fk_txt = T("new FK controls")
        self._toast(T("Built '{}' · {} · foot roll {} · IK follows {} · {}").format(
            short_name(res["root_grp"]), fk_txt, T("yes") if res["has_ball_roll"] else T("no"),
            T({"root": "Character root (recommended)", "parent": "Limb parent (follows the pelvis)",
               "world": "World (fixed)"}.get(res["ik_space"], res["ik_space"])), ss_txt))

    def _repair_ik_root_follow(self):
        space = self.limb_space_cb.currentData()
        rep = limb_rig.repair_ik_root_follow(space=space, replace_existing=True)
        self._toast(T("IK Space '{}': applied {} · already OK {} · skipped {} · errors {}").format(
            space, len(rep["repaired"]), len(rep["already_ok"]), len(rep["skipped"]), len(rep["errors"])))
        if rep["skipped"] or rep["errors"]:
            cmds.warning("IK Space details: {}".format(rep["skipped"] + rep["errors"]))

    def _apply_hips_follow(self):
        done, skipped = limb_rig.add_hips_follow_all(
            arms=self.limb_hand_hips.isChecked(), legs=self.limb_foot_hips.isChecked())
        self._toast(T("FollowHips applied to {} limb(s)").format(done))
        if skipped:
            cmds.warning("FollowHips skipped: {}".format(skipped))

    @_my_character
    def _add_arm_switches(self):
        arms, skipped = arm_follow.add_all()
        if not arms:
            raise RuntimeError(T("No arm rigs found. Build the arms first."))
        if skipped:
            cmds.warning(" / ".join(skipped))
            self._toast(T("Some arm switches could not be added: {}").format(" / ".join(skipped)))
        else:
            self._toast(T("{} arms now have Global and AutoShoulder").format(arms))

    def _build_ball_roll_only(self):
        res = self._with_loading(
            T("Building foot roll rig"),
            lambda _prog: limb_rig.build_standalone_ball_roll(
                ankle_joint=self.limb_end_ed.text().strip(),
                ball_joint=self.limb_ball_ed.text().strip(),
                prefix=self.limb_name_ed.text().strip(),
                disconnect_existing=bool(self.S["disconnect_existing"]),
                adopt_existing_fk=bool(self.S["adopt_existing_fk"]),
            ),
            T("Detecting foot mesh contacts & building pivots…"),
        )
        self._refresh_fkik_lists()
        self._toast(T("Created Standalone Ball Roll '{}'").format(short_name(res["foot_ctrl"])))

    # ---- Spine · Neck & Head -----------------------------------------------
    def _spine_diagnose(self):
        info = self._with_loading(
            T("Detecting spine, neck & head"),
            lambda _prog: spine_rig.detect_spine(),
            T("Scanning spine, neck & head hierarchy…"),
        )
        lines = list(info["report"])
        if info["warnings"]:
            lines.append("")
            lines += ["⚠ " + w for w in info["warnings"]]
        self.spine_report.setPlainText("\n".join(lines) if lines else T("Nothing detected"))
        if info["waist"]:
            self.spine_waist_ed.setText(info["waist"])
        if info["chest"]:
            self.spine_chest_ed.setText(info["chest"])
        self.spine_neck_ed.setText(info["neck"] or "")
        self.spine_head_ed.setText(info.get("head") or "")
        if info["ok"]:
            sel = [info["waist"]] + info["spine"]
            if info.get("neck"):
                sel.append(info["neck"])
            if info.get("head"):
                sel.append(info["head"])
            cmds.select(sel, replace=True)
            nh = []
            if info.get("neck"):
                nh.append(short_name(info["neck"]))
            if info.get("head"):
                nh.append(short_name(info["head"]))
            nh_txt = (" · " + " → ".join(nh)) if nh else ""
            self._toast(T("Spine detected: {} → {} ({} joints){}").format(
                short_name(info["waist"]), short_name(info["chest"]), len(info["spine"]), nh_txt))
        else:
            self._toast(T("Spine not detected · pick Waist and Chest yourself"))

    def _build_spine(self):
        res = self._with_loading(
            T("Building spine, neck & head rig"),
            lambda _prog: spine_rig.build_spine_rig(
                waist=self.spine_waist_ed.text().strip(),
                chest=self.spine_chest_ed.text().strip(),
                neck=self.spine_neck_ed.text().strip(),
                head=self.spine_head_ed.text().strip(),
                name=self.spine_name_ed.text().strip() or "Spine",
                ctrl_size=self.spine_size_sp.value(),
                default_ik=self.spine_ik_chk.isChecked(),
                reuse_existing_fk=bool(self.S["reuse_existing_fk"]),
                make_hips_ctrl=self.spine_hips_chk.isChecked(),
                make_pelvis_ctrl=self.spine_pelvis_chk.isChecked(),
                disconnect_existing=bool(self.S["disconnect_existing"]),
                chest_follow_hips=1.0 if self.spine_follow_chk.isChecked() else None,
                build_neck_head=self.spine_nh_chk.isChecked(),
            ),
            T("Building spline IK/FK spine, circle Neck & cube Head…"),
        )
        self._refresh_spine_list()
        if res["fk_reused"]:
            fk_txt = T("reused {} FK controls").format(res["fk_reused"])
        elif res["fk_adopted"]:
            fk_txt = T("took over {} FK controls").format(res["fk_adopted"])
        else:
            fk_txt = T("new FK controls")
        hips_txt = T("Hips reused") if res["hips_reused"] else (T("Hips created") if res["hips_ctrl"] else T("no Hips"))
        nh_parts = []
        if res.get("neck_ctrl"):
            nh_parts.append(T("Neck (circle)"))
        if res.get("head_ctrl"):
            nh_parts.append(T("Head (cube)"))
        nh_txt = (" · " + " + ".join(nh_parts)) if nh_parts else ""
        built = T("Built '{}' · {} spine joints · {} · {}{}").format(
            short_name(res["root_grp"]), len(res["spine"]), fk_txt, hips_txt, nh_txt)
        if self.spine_pelvis_chk.isChecked() and res["hips_ctrl"] and not res["pelvis_ctrl"]:
            cmds.warning(T(spine_rig.NO_PELVIS))
            built = T(spine_rig.NO_PELVIS)
        self._toast(built)

    def _build_neck_head_only(self):
        res = self._with_loading(
            T("Building neck & head controls"),
            lambda _prog: spine_rig.build_neck_head_rig(
                neck=self.spine_neck_ed.text().strip(),
                head=self.spine_head_ed.text().strip(),
                name="HeadNeck",
                ctrl_size=self.spine_size_sp.value(),
                disconnect_existing=bool(self.S["disconnect_existing"]),
            ),
            T("Creating circle Neck & cube Head controls…"),
        )
        parts = []
        if res.get("neck_ctrl"):
            parts.append(T("Neck (circle)"))
        if res.get("head_ctrl"):
            parts.append(T("Head (cube)"))
        self._toast(T("Built '{}': {}").format(short_name(res["root_grp"]), " + ".join(parts)))

    def _spine_upgrade_all(self):
        done = total = 0
        for sp in spine_rig.list_spine_rigs():
            total += 1
            try:
                done += int(bool(spine_rig.upgrade_spine_chest_space(sp["node"])))
            except Exception as exc:
                cmds.warning("Spine upgrade skipped on {}: {}".format(sp["short"], exc))
        self._toast(T("Upgraded {} spine rig(s) · {} already up to date").format(done, total - done))

    def _spine_add_pelvis(self):
        rigs = self._mine(spine_rig.list_spine_rigs())
        if not rigs:
            raise RuntimeError(T("No spine rig found. Build one first."))
        done = sum(int(spine_rig.add_pelvis_ctrl(sp["node"])) for sp in rigs
                   if not spine_rig.has_pelvis_ctrl(sp["node"]))
        self._toast(T("Pelvis control added to {} rig(s)").format(done) if done
                    else T("This rig already has a Pelvis control."))

    def _refresh_spine_list(self):
        prev = self.spine_combo.currentData()
        self.spine_combo.blockSignals(True)
        self.spine_combo.clear()
        for s in self._mine(spine_rig.list_spine_rigs()):
            self.spine_combo.addItem("{} ({})".format(s["name"], s["short"]), s["node"])
        idx = self.spine_combo.findData(prev) if prev else -1
        if idx >= 0:
            self.spine_combo.setCurrentIndex(idx)
        self.spine_combo.blockSignals(False)
        self._sync_spine_slider()

    def _current_spine(self):
        node = self.spine_combo.currentData()
        if not node or not cmds.objExists(node):
            raise RuntimeError(T("No spine rig (build one or press Refresh)."))
        return node

    def _sync_spine_slider(self):
        node = self.spine_combo.currentData()
        if node and cmds.objExists(node + ".FK_IK_Blend"):
            self.spine_slider.setValue(cmds.getAttr(node + ".FK_IK_Blend"), silent=True)

    def _on_spine_slider(self, val):
        node = self.spine_combo.currentData()
        if node and cmds.objExists(node + ".FK_IK_Blend"):
            self._run(lambda: spine_rig.set_spine_blend(node, val))

    def _select_spine_ctrls(self):
        node = self._current_spine()
        cmds.select([node] + spine_rig.spine_controls(node), replace=True)

    def _spine_snap_fk_to_ik(self):
        spine_rig.snap_spine_fk_to_ik(self._current_spine())
        self._sync_spine_slider()
        self._toast(T("Spine: FK controls matched to the IK pose (FK mode)"))

    def _spine_snap_ik_to_fk(self):
        spine_rig.snap_spine_ik_to_fk(self._current_spine())
        self._sync_spine_slider()
        self._toast(T("Spine: IK controls matched to the FK pose (IK mode)"))

    @staticmethod
    def _mine(rigs):
        """The listed rigs without those of other characters."""
        keep = set(character.only_mine([r["node"] for r in rigs]))
        return [r for r in rigs if r["node"] in keep]

    def _refresh_fkik_lists(self):
        for combo, items in ((self.fkik_combo, [("{} ({})".format(s["limb_name"], s["short"]), s["node"])
                                                for s in self._mine(limb_rig.list_fkik_switches())]),
                             (self.br_combo, [(b["short"], b["node"]) for b in self._mine(limb_rig.list_ball_roll_controls())])):
            prev = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for text, node in items:
                combo.addItem(text, node)
            idx = combo.findData(prev) if prev else -1
            if idx >= 0:
                combo.setCurrentIndex(idx)
            combo.blockSignals(False)
        self._on_fkik_combo_changed()
        self._sync_ballroll_sliders()
        self._refresh_finger_list()
        if hasattr(self, "spine_combo"):
            self._refresh_spine_list()

    def _current_switch(self):
        node = self.fkik_combo.currentData()
        if not node or not cmds.objExists(node):
            raise RuntimeError(T("No FK/IK switch selected (build a limb rig or press Refresh)."))
        return node

    def _on_fkik_combo_changed(self):
        node = self.fkik_combo.currentData()
        if node and cmds.objExists(node + ".FK_IK_Blend"):
            self.fkik_slider.setValue(cmds.getAttr(node + ".FK_IK_Blend"), silent=True)
        self._sync_limb_attr_sliders()

    def _limb_attr_host(self, host):
        node = self.fkik_combo.currentData()
        if not node or not cmds.objExists(node):
            return None
        if host == "sw":
            return node
        meta = {"ik": "rtIkCtrl", "pv": "rtPvCtrl"}[host]
        n = limb_rig._get_meta_attr(node, meta)
        return n if n and cmds.objExists(n) else None

    def _sync_limb_attr_sliders(self):
        for (host, attr), sr in getattr(self, "ss_sliders", {}).items():
            n = self._limb_attr_host(host)
            ok = bool(n) and cmds.attributeQuery(attr, node=n, exists=True)
            sr.setEnabled(ok)
            if ok:
                sr.setValue(cmds.getAttr("{}.{}".format(n, attr)), silent=True)

    def _on_limb_attr_slider(self, host, attr, val):
        n = self._limb_attr_host(host)
        plug = "{}.{}".format(n, attr) if n else ""
        if plug and cmds.objExists(plug):
            try:
                cmds.setAttr(plug, float(val))
            except Exception:
                pass

    def _on_fkik_slider_changed(self, val):
        node = self.fkik_combo.currentData()
        if node and cmds.objExists(node):
            self._run(lambda: limb_rig.set_fkik_blend(node, val))

    def _select_active_switch(self):
        cmds.select(self._current_switch(), replace=True)

    def _snap_fk_to_ik(self):
        from .motion import match
        match(self._current_switch(),False,"Switch")
        self.fkik_slider.setValue(0.0, silent=True)
        self._toast(T("Snapped FK → IK and switched to FK"))

    def _snap_ik_to_fk(self):
        from .motion import match
        match(self._current_switch(),True,"Switch")
        self._sync_ballroll_sliders()
        self.fkik_slider.setValue(1.0, silent=True)
        self._toast(T("Snapped IK → FK and switched to IK"))

    def _sync_ballroll_sliders(self):
        node = self.br_combo.currentData()
        if not node or not cmds.objExists(node):
            return
        for attr, sr in self.br_sliders.items():
            if cmds.attributeQuery(attr, node=node, exists=True):
                sr.setValue(cmds.getAttr("{}.{}".format(node, attr)), silent=True)

    def _on_ballroll_slider(self, attr, val):
        node = self.br_combo.currentData()
        plug = "{}.{}".format(node, attr) if node else ""
        if plug and cmds.objExists(plug):
            try:
                cmds.setAttr(plug, float(val))
            except Exception:
                pass

    def _select_ballroll_ctrl(self):
        node = self.br_combo.currentData()
        if not node or not cmds.objExists(node):
            raise RuntimeError(T("No FootRoll controller found."))
        cmds.select(node, replace=True)

    def _reset_ballroll_attrs(self):
        node = self.br_combo.currentData()
        if not node or not cmds.objExists(node):
            raise RuntimeError(T("No FootRoll controller found."))
        cmds.undoInfo(openChunk=True, chunkName="Reset Foot Roll")
        try:
            from .motion import reset
            reset(node)
            self._sync_ballroll_sliders()
        finally:
            cmds.undoInfo(closeChunk=True)
        self._toast(T("Reset Foot Roll attributes"))

    # ---- finger roll ------------------------------------------------------------
    def _finger_fill(self, side):
        info = limb_rig.detect_mmd_limb("Left Arm" if side == "L" else "Right Arm")
        if not info or not info.get("end"):
            raise RuntimeError(T("Could not auto-detect joints for '{}'.").format(
                T("Left hand") if side == "L" else T("Right hand")))
        self.finger_hand_ed.setText(info["end"])
        self._finger_detect()

    def _finger_detect(self):
        res = finger_roll.detect_fingers(self.finger_hand_ed.text().strip())
        self.finger_report.setPlainText("\n".join(res["report"] + ["⚠ " + w for w in res["warnings"]]))
        if res["ok"]:
            self._toast(T("Fingers detected: {} ({} to drive)").format(len(res["fingers"]), len(res["targets"])))
        else:
            self._toast(res["warnings"][0] if res["warnings"] else T("No fingers found."))
        return res

    def _finger_build(self):
        hand = self.finger_hand_ed.text().strip()
        if not hand:
            res = self._finger_detect()
            hand = res["hand"]
        res = self._with_loading(
            T("Building finger roll rig"),
            lambda _prog: finger_roll.build_finger_roll(hand, size=self.finger_size_sp.value()),
            T("Setting up finger curl, spread & grip controls…"),
        )
        self._refresh_finger_list(select=res["ctrl"])
        self._toast(T("Built finger roll '{}' · {} fingers · {} controls driven · palm side: {}").format(
            short_name(res["ctrl"]), len(res["fingers"]), res["driven"], T(res["method"])))

    def _refresh_finger_list(self, select=None):
        if not hasattr(self, "finger_combo"):
            return
        prev = select or self.finger_combo.currentData()
        self.finger_combo.blockSignals(True)
        self.finger_combo.clear()
        for n in character.only_mine(finger_roll.list_finger_rolls()):
            self.finger_combo.addItem(short_name(n), n)
        idx = self.finger_combo.findData(prev) if prev else -1
        if idx < 0 and prev:
            idx = self.finger_combo.findText(short_name(prev))
        if idx >= 0:
            self.finger_combo.setCurrentIndex(idx)
        self.finger_combo.blockSignals(False)
        self._sync_finger_sliders()

    def _current_finger_roll(self):
        node = self.finger_combo.currentData()
        if not node or not cmds.objExists(node):
            raise RuntimeError(T("No finger roll yet (build one or press Refresh)."))
        return node

    def _sync_finger_sliders(self):
        node = self.finger_combo.currentData()
        for attr, sr in self.finger_sliders.items():
            plug = "{}.{}".format(node, attr) if node else ""
            ok = bool(plug) and cmds.objExists(plug)
            sr.setEnabled(ok)
            sr.setValue(cmds.getAttr(plug) if ok else 0.0, silent=True)

    def _on_finger_slider(self, attr, val):
        node = self.finger_combo.currentData()
        plug = "{}.{}".format(node, attr) if node else ""
        if plug and cmds.objExists(plug):
            try:
                cmds.setAttr(plug, float(val))
            except Exception:
                pass

    def _finger_select(self):
        cmds.select(self._current_finger_roll(), replace=True)

    def _finger_reset(self):
        finger_roll.reset_finger_roll(self._current_finger_roll())
        self._sync_finger_sliders()
        self._toast(T("Finger roll reset"))

    def _finger_flip(self):
        res = finger_roll.flip_finger_roll(self._current_finger_roll())
        self._refresh_finger_list(select=res["ctrl"])
        self._toast(T("Curl direction flipped on {}").format(short_name(res["ctrl"])))

    def _finger_remove(self):
        node = self._current_finger_roll()
        name = short_name(node)
        finger_roll.remove_finger_roll(node)
        self._refresh_finger_list()
        self._toast(T("Finger roll removed: {}").format(name))

    def _limb_ss_add(self):
        res = squash_stretch.add_limb_squash_stretch(
            self._current_switch(), auto_stretch_default=1.0 if self.limb_ss_auto_chk.isChecked() else 0.0)
        warn = T(" · {} warnings").format(len(res["warnings"])) if res["warnings"] else ""
        self._sync_limb_attr_sliders()
        self._toast((T("Squash & stretch upgraded on {}{}") if res.get("upgraded") else T("Squash & stretch added on {}{}")).format(
            short_name(res["switch"]), warn))

    def _limb_ss_remove(self):
        node = self._current_switch()
        squash_stretch.remove_limb_squash_stretch(node)
        self._toast(T("Squash & Stretch removed from {}").format(short_name(node)))

    def _limb_ss_add_all(self):
        added = skipped = 0
        for sw in self._mine(limb_rig.list_fkik_switches()):
            if squash_stretch.limb_squash_stretch_version(sw["node"]) >= 2:
                skipped += 1
                continue
            try:
                squash_stretch.add_limb_squash_stretch(
                    sw["node"], auto_stretch_default=1.0 if self.limb_ss_auto_chk.isChecked() else 0.0)
                added += 1
            except Exception as exc:
                skipped += 1
                cmds.warning("Squash & Stretch skipped on {}: {}".format(sw["short"], exc))
        self._sync_limb_attr_sliders()
        self._toast(T("Squash & Stretch added/upgraded on {} limb(s), already current {}").format(added, skipped))

    def _pv_follow_add(self):
        done = limb_rig.add_pv_follow(self._current_switch())
        self._sync_limb_attr_sliders()
        self._toast(T("Follow added") if done else T("This limb already has Follow"))

    def _pv_follow_add_all(self):
        added = 0
        for sw in self._mine(limb_rig.list_fkik_switches()):
            try:
                added += int(bool(limb_rig.add_pv_follow(sw["node"])))
            except Exception as exc:
                cmds.warning("PV Follow skipped on {}: {}".format(sw["short"], exc))
        self._sync_limb_attr_sliders()
        self._toast(T("PV Follow added to {} limb(s)").format(added))

    def _pv_follow_remove(self):
        done = limb_rig.remove_pv_follow(self._current_switch())
        self._sync_limb_attr_sliders()
        self._toast(T("Follow removed") if done else T("This limb has no Follow"))

    def _foot_pivot_ctrls(self):
        node = self.br_combo.currentData()
        if not node or not cmds.objExists(node):
            raise RuntimeError(T("No FootRoll controller found."))
        ctrls = limb_rig.foot_pivot_controls(node)
        if not ctrls:
            raise RuntimeError(T("This foot has no pivot controls (built before v3.9). Rebuild the limb to get them."))
        return node, ctrls

    def _restyle_foot_pivots(self):
        node, _ = self._foot_pivot_ctrls()
        n = limb_rig.restyle_foot_pivot_controls(node)
        self._toast(T("Restyled {} foot pivot controls on {}").format(n, short_name(node)))

    def _restyle_all_foot_pivots(self):
        feet = done = 0
        for b in self._mine(limb_rig.list_ball_roll_controls()):
            if not limb_rig.foot_pivot_controls(b["node"]):
                continue
            try:
                done += limb_rig.restyle_foot_pivot_controls(b["node"])
                feet += 1
            except Exception as exc:
                cmds.warning("Foot restyle skipped on {}: {}".format(b["short"], exc))
        self._toast(T("Restyled {} pivot controls on {} foot/feet").format(done, feet))

    def _select_foot_pivots(self):
        _, ctrls = self._foot_pivot_ctrls()
        cmds.select(ctrls, replace=True)
        self._toast(T("Selected {} foot pivot controls").format(len(ctrls)))

    def _toggle_foot_pivots(self):
        node, _ = self._foot_pivot_ctrls()
        plug = node + ".PivotControls"
        cmds.setAttr(plug, not cmds.getAttr(plug))
        self._toast(T("Foot pivot controls shown") if cmds.getAttr(plug) else T("Foot pivot controls hidden"))

    # Quick Menu actions ------------------------------------------------------------
    def _qr_update_detection_ui(self, info):
        self._quick_detection = info
        sp = info["spine"]
        top_root = info.get("top_root")
        self.qr_lbl_main.setText(short_name(top_root) if top_root else T("none"))

        if sp.get("ok"):
            self.qr_lbl_spine.setText("{} → {} ({})".format(
                short_name(sp["waist"]), short_name(sp["chest"]), len(sp["spine"])))
        else:
            self.qr_lbl_spine.setText(T("none"))

        nh_parts = []
        if sp.get("neck"):
            nh_parts.append(short_name(sp["neck"]))
        if sp.get("head"):
            nh_parts.append(short_name(sp["head"]))
        self.qr_lbl_nh.setText(" → ".join(nh_parts) if nh_parts else T("none"))

        cl = info["clavicles"]
        if cl["L"] or cl["R"]:
            self.qr_lbl_clav.setText("L: {} · R: {}".format(
                short_name(cl["L"]) if cl["L"] else "-", short_name(cl["R"]) if cl["R"] else "-"))
        else:
            self.qr_lbl_clav.setText(T("none"))

        def _limb_txt(limb):
            if not limb:
                return T("none")
            b = (" → " + short_name(limb["ball"])) if limb.get("ball") else ""
            return "{} → {} → {}{}".format(
                short_name(limb["start"]), short_name(limb["mid"]), short_name(limb["end"]), b)

        self.qr_lbl_arm_l.setText(_limb_txt(info["arms"]["L"]))
        self.qr_lbl_arm_r.setText(_limb_txt(info["arms"]["R"]))
        self.qr_lbl_leg_l.setText(_limb_txt(info["legs"]["L"]))
        self.qr_lbl_leg_r.setText(_limb_txt(info["legs"]["R"]))

        fg = info["fingers"]
        f_parts = []
        if fg["L"]:
            f_parts.append("L: {} ({})".format(fg["L"]["finger_count"], fg["L"]["joint_count"]))
        if fg["R"]:
            f_parts.append("R: {} ({})".format(fg["R"]["finger_count"], fg["R"]["joint_count"]))
        self.qr_lbl_fingers.setText(" · ".join(f_parts) if f_parts else T("none"))

        lines = list(info["report"])
        if info["warnings"]:
            lines.append("")
            lines += ["⚠ " + w for w in info["warnings"]]
        if info["ok"]:
            from .motion import diagnostics
            if "_diagnosed" not in info:
                info["_diagnosed"]=diagnostics(info)
            lines+=info["_diagnosed"]
        self.qr_report_edit.setPlainText("\n".join(lines))

        found_limbs = sum(1 for x in (info["arms"]["L"], info["arms"]["R"], info["legs"]["L"], info["legs"]["R"]) if x)
        found_hands = sum(1 for x in (fg["L"], fg["R"]) if x)
        if info["ok"]:
            self._set_badge(
                self.qr_status_badge,
                T("Detected: Spine {} · Limbs {}/4 · Hands {}/2 · Ready to build").format(
                    T("yes") if sp.get("ok") else T("no"), found_limbs, found_hands
                ),
                True,
            )
        else:
            self._set_badge(self.qr_status_badge, T("No character skeleton detected."), False)

    def _qr_explain(self, exc):
        """Show why nothing was done where the user is looking, then let the status line repeat it."""
        self.qr_report_edit.setPlainText("⚠ {}".format(exc))
        raise exc

    def _qr_sync(self):
        """Forget the last detection when another character is meant by now."""
        det = self._quick_detection
        root = det and det.get("top_root")
        if not root:
            return
        people = self.character_box.people()
        if cmds.objExists(root) and (len(people) < 2 or root in (character.meant(people) or [])):
            return
        self._quick_detection = None
        for name in ("main", "spine", "nh", "clav", "arm_l", "arm_r", "leg_l", "leg_r", "fingers"):
            getattr(self, "qr_lbl_" + name).setText("-")
        self.qr_report_edit.clear()
        self._set_badge(self.qr_status_badge, T("Not detected yet · press 'Detect whole character'"), False)

    def _with_kept_keys(self, build):
        """Part-by-part builds set keys aside too: say so, and how to get them back."""
        before = character.kept_keys()
        build()
        if character.kept_keys() > before:
            self._toast(self.status_lbl.text() + " · " + T(
                "The old keys are kept: delete this rig, then press 'Remove Quick Rig' to get them back."))

    def _qr_keys_ok(self, det):
        """Building sets existing keys aside: say so first."""
        if not det.get("animated"):
            return True
        build = T("Build")
        return cmds.confirmDialog(
            title=T("This character is animated"), icon="warning",
            message=T("{} bones are animated. The new rig does not play this animation.\n"
                      "The animation is kept, and comes back when you press 'Remove Quick Rig'.").format(det["animated"]),
            button=[build, T("Cancel")], defaultButton=build,
            cancelButton=T("Cancel"), dismissString=T("Cancel")) == build

    def _qr_detect(self):
        try:
            info = self._with_loading(
                T("Detecting whole character"),
                lambda prog: quick_rig.detect_quick_rig(progress=prog),
                T("Scanning spine, neck, head, limbs & fingers…"),
            )
        except RuntimeError as exc:
            self._qr_explain(exc)
        self._qr_update_detection_ui(info)
        if info["ok"]:
            self._toast(T("Whole character detected · press '1-Click Build Full Rig' to build."))
        else:
            self._toast(T("No character skeleton detected."))

    def _qr_options(self):
        """The options of the Quick Menu page for build_quick_rig()."""
        return dict(
            build_main=self.qr_chk_main.isChecked(),
            build_skirt=self.qr_skirt.isChecked(),
            build_spine=self.qr_chk_spine.isChecked(),
            build_neck_head=self.qr_chk_nh.isChecked(),
            build_clavicles=self.qr_chk_clav.isChecked(),
            build_left_arm=self.qr_chk_arm_l.isChecked(),
            build_right_arm=self.qr_chk_arm_r.isChecked(),
            build_left_leg=self.qr_chk_leg_l.isChecked(),
            build_right_leg=self.qr_chk_leg_r.isChecked(),
            build_fingers=self.qr_chk_fingers.isChecked(),
            include_finger_fk=self.qr_fing_fk.isChecked(),
            include_finger_roll=self.qr_fing_roll.isChecked(),
            ctrl_size=self.qr_size_sp.value(),
            default_ik_legs=self.qr_leg_ik.isChecked(),
            default_ik_arms=self.qr_arm_ik.isChecked(),
            default_ik_spine=self.qr_spine_ik.isChecked(),
            include_foot_roll=self.qr_foot_roll.isChecked(),
            squash_stretch=self.qr_ss.isChecked(),
            pv_follow=self.qr_pvf.isChecked(),
            ik_space=self.qr_ik_space.currentData(),
            hands_follow_hips=self.qr_hand_hips.isChecked(),
            feet_follow_hips=self.qr_foot_hips.isChecked(),
            arms_keep_world=self.qr_arm_global.isChecked(),
            auto_shoulder=self.qr_auto_shoulder.isChecked(),
            disconnect_existing=bool(self.S["disconnect_existing"]),
            adopt_existing_fk=bool(self.S["adopt_existing_fk"]),
            reuse_existing_fk=bool(self.S["reuse_existing_fk"]),
        )

    def _qr_build_all(self):
        self._qr_sync()
        if self._quick_detection is None:
            self._qr_detect()
        det = self._quick_detection
        det["animated"] = len(character.animated(character.bones_of(det.get("top_root"))))
        foot_guide.check_all(det)
        if not self._qr_keys_ok(det):
            self._toast(T("Nothing was built."))
            return

        def _job(prog):
            if not det.get("_diagnosed"):
                self._qr_update_detection_ui(det)
            return quick_rig.build_quick_rig(
                detection=det, progress=lambda p, m: prog(15 + int(p * 0.85), m), **self._qr_options())

        try:
            res = self._with_loading(
                T("Building full character rig"),
                _job,
                T("Building Main, Spine, Neck, Head, Arms, Legs & Fingers…"),
            )
        except RuntimeError as exc:
            self._qr_explain(exc)
        self._qr_update_detection_ui(det)
        self._refresh_fkik_lists()
        lines = [T("Built: {}").format(" · ".join(res["built_parts"]))]
        if res["warnings"]:
            lines.append("")
            lines += ["⚠ " + w for w in res["warnings"]]
        self.qr_report_edit.setPlainText("\n".join(lines))
        self._fg_done()
        self._toast(T("Quick Rig built: {}").format(" · ".join(res["built_parts"])))

    def _qr_build_fingers_only(self):
        self._qr_sync()
        det = self._quick_detection
        lh = det["fingers"]["L"]["hand"] if (det and det["fingers"]["L"] and cmds.objExists(det["fingers"]["L"]["hand"])) else None
        rh = det["fingers"]["R"]["hand"] if (det and det["fingers"]["R"] and cmds.objExists(det["fingers"]["R"]["hand"])) else None
        res = self._with_loading(
            T("Building auto-detected finger controls"),
            lambda prog: quick_rig.build_auto_finger_controls(
                left_hand=lh,
                right_hand=rh,
                ctrl_size=self.qr_size_sp.value(),
                include_fk=self.qr_fing_fk.isChecked(),
                include_roll=self.qr_fing_roll.isChecked(),
                disconnect_existing=False,
                progress=prog,
            ),
            T("Auto-detecting hands & building finger controls…"),
        )
        self._refresh_finger_list()
        self._toast(T("Built auto-detected fingers: {} FK rings · {} Finger Roll").format(
            res["fk_count"], res["roll_count"]))

    def _qr_select_main(self):
        rigs = quick_rig.list_quick_rigs()
        if not rigs:
            raise RuntimeError(T("No Quick Rig found in the scene."))
        rigs = character.only_mine(rigs)
        if not rigs:
            raise RuntimeError(T("{} has no Quick Rig.").format(character.label(character.meant())))
        mains = []
        for r in rigs:
            m = resolve_path(quick_rig._read(r, "rtQuickRigMain"), r)
            mains.append(m if (m and cmds.objExists(m)) else r)
        cmds.select(mains, replace=True)

    def _qr_remove(self):
        if not quick_rig.list_quick_rigs():
            back = character.restore_drivers()  # the rig group was deleted by hand
            if back:
                self._toast(T("The keys of {} bones are back").format(back))
                return
        n = self._with_loading(
            T("Removing Quick Rig"),
            lambda _prog: quick_rig.remove_quick_rig(),
            T("Removing controls and restoring rest pose…"),
        )
        self._refresh_fkik_lists()
        self._toast(T("Quick Rig removed · {} joints restored to rest").format(n))

    # Control Library actions -------------------------------------------------------
    def _lib_refresh_grid(self):
        cat = self.lib_cat_cb.currentData() or "All"
        query = self.lib_search_ed.text().strip()
        self._lib_presets = ctrl_library.list_all_presets(category=cat, search=query)
        self.lib_grid.clear()
        for p in self._lib_presets:
            label = p.get("name", "Preset")
            it = QtWidgets.QListWidgetItem(self._render_preset_icon(p, px(84)), label)
            it.setData(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole"), p["id"])
            kind = T("Custom") if not p.get("builtin") else T("Built-in")
            it.setToolTip("{} ({} · {})".format(label, T(p.get("category", "Custom")), kind))
            self.lib_grid.addItem(it)
        if self._lib_presets:
            self.lib_grid.setCurrentRow(0)
        custom_cnt = sum(1 for p in self._lib_presets if not p.get("builtin"))
        self.lib_count_lbl.setText(T("{} presets ({} custom)").format(len(self._lib_presets), custom_cnt))

    def _lib_current_preset(self):
        row = self.lib_grid.currentRow()
        if row < 0 or row >= len(self._lib_presets):
            raise RuntimeError(T("Select a controller preset from the grid first."))
        return self._lib_presets[row]

    def _lib_save_selected(self):
        name = self.lib_name_ed.text().strip()
        if not name:
            sel = cmds.ls(selection=True, transforms=True) or []
            if sel:
                name = short_name(sel[0]).replace("_ctrl", "")
                self.lib_name_ed.setText(name)
        cat = self.lib_save_cat.currentData() or "Custom"
        preset, replaced = ctrl_library.capture_selected_preset(name, category=cat)
        self.lib_name_ed.clear()
        self._lib_refresh_grid()
        # Highlight the saved preset
        for i, p in enumerate(self._lib_presets):
            if p["id"] == preset["id"]:
                self.lib_grid.setCurrentRow(i)
                break
        msg = T("Updated custom preset '{}'") if replaced else T("Saved custom preset '{}' to library")
        self._toast(msg.format(preset["name"]))

    def _lib_apply_replace(self):
        preset = self._lib_current_preset()
        n = ctrl_library.apply_preset_replace(
            preset,
            scale=self.lib_scale_sp.value(),
            normal=self.lib_normal_cb.currentText(),
            apply_color=self.lib_use_color.isChecked(),
            apply_width=self.lib_use_color.isChecked(),
        )
        self._toast(T("Applied '{}' shape to {} controller(s)").format(preset["name"], n))

    def _lib_apply_create(self):
        preset = self._lib_current_preset()
        made = ctrl_library.apply_preset_create(
            preset,
            scale=self.lib_scale_sp.value(),
            normal=self.lib_normal_cb.currentText(),
            constrain_joint=self.lib_constrain_jnt.isChecked(),
            use_side_color=self.lib_side_col.isChecked(),
            left_tok=self.S["left_tokens"],
            right_tok=self.S["right_tokens"],
            col_left=self.colors["left"],
            col_mid=self.colors["mid"],
            col_right=self.colors["right"],
        )
        self._toast(T("Created {} '{}' controller(s)").format(len(made), preset["name"]))

    def _lib_double_click(self):
        # Smart double-click: if curve controller(s) are selected -> replace shape; else create new!
        from .math_utils import is_curve_control

        sel = cmds.ls(selection=True, long=True, transforms=True) or []
        if sel and any(is_curve_control(n) for n in sel):
            self._lib_apply_replace()
        else:
            self._lib_apply_create()

    def _lib_rename_preset(self):
        preset = self._lib_current_preset()
        if preset.get("builtin"):
            raise RuntimeError(T("Built-in presets cannot be renamed."))
        new_name, ok = QtWidgets.QInputDialog.getText(
            self, T("Rename preset"), T("New preset name:"), text=preset["name"]
        )
        if not ok or not new_name.strip():
            return
        ctrl_library.rename_user_preset(preset["id"], new_name.strip())
        self._lib_refresh_grid()
        self._toast(T("Renamed preset to '{}'").format(new_name.strip()))

    def _lib_delete_preset(self):
        preset = self._lib_current_preset()
        ctrl_library.delete_user_preset(preset["id"])
        self._lib_refresh_grid()
        self._toast(T("Deleted custom preset '{}'").format(preset["name"]))

    def _lib_export_presets(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, T("Export custom control library"), "kallos_ctrl_presets.json", "JSON (*.json)"
        )
        if not path:
            return
        n = ctrl_library.export_user_presets(path)
        self._toast(T("Exported {} custom preset(s) to {}").format(n, os.path.basename(path)))

    def _lib_import_presets(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, T("Import custom control library"), "", "JSON (*.json)"
        )
        if not path:
            return
        n = ctrl_library.import_user_presets(path)
        self._lib_refresh_grid()
        self._toast(T("Imported {} custom preset(s)").format(n))

    # =========================================================================
    # Tab 4 actions
    # =========================================================================
    def _set_mirror_tokens(self, src, tgt):
        self.src_edit.setText(src)
        self.tgt_edit.setText(tgt)

    def _swap_mirror_tokens(self):
        self._set_mirror_tokens(self.tgt_edit.text(), self.src_edit.text())

    def _prefixes(self):
        s, t = self.src_edit.text().strip(), self.tgt_edit.text().strip()
        if not s or not t:
            raise RuntimeError(T("Enter both source and target tokens."))
        return s, t

    @_my_character
    def _mir_inspect(self):
        src, tgt = self._prefixes()
        diag = mirror_ctrl.inspect_selected_joints(src, tgt, self.mir_children.isChecked(),
                                                   match_mode=self.mir_match_mode.currentData())
        ready = sum(1 for d in diag if d["can_create"])
        lines = ["[Selected Joint Inspection]",
                 "Inspected: {}  |  Ready: {}  |  Issues: {}".format(len(diag), ready, len(diag) - ready), ""]
        for i, info in enumerate(diag, 1):
            lines.append("{}. [{}] {} -> {}".format(i, info["status"], info["source_name"],
                                                    info["target_name"] or "?"))
            lines += ["   [ISSUE] " + x for x in info["issues"]]
            lines += ["   [WARN] " + x for x in info["warnings"]]
        self.mir_result.setPlainText("\n".join(lines))

    @_my_character
    def _mir_scan(self):
        src, tgt = self._prefixes()
        records, gcount = mirror_ctrl.scan_mirror_pairs(src, tgt, match_mode=self.mir_match_mode.currentData(),
                                                        selected_only=self.mir_sel_only.isChecked())
        matched = [r for r in records if r["target_joint"]]
        lines = ["[Scan Result]", "Groups: {}  |  Source Controls: {}  |  Matched: {}  |  Missing: {}".format(
            gcount, len(records), len(matched), len(records) - len(matched)), ""]
        for r in records:
            dst = short_name(r["target_joint"]) if r["target_joint"] else (r["target_name"] or "?")
            lines.append("{} {} -> {}  ({})".format("OK  " if r["target_joint"] else "MISS",
                                                   short_name(r["source_joint"]), dst,
                                                   short_name(r["source_control"])))
        self.mir_result.setPlainText("\n".join(lines))

    @_my_character
    def _mir_create(self):
        src, tgt = self._prefixes()
        mode = self.mir_mode.currentData()
        summary = self._with_loading(
            T("Mirroring controls"),
            lambda _prog: mirror_ctrl.create_mirrored_controls(
                source_prefix=src, target_prefix=tgt,
                follow_target_parent=self.mir_follow.isChecked(),
                mirror_mode=mode, mirror_axis=self.mir_axis.currentData(),
                match_mode=self.mir_match_mode.currentData(),
                selected_only=self.mir_sel_only.isChecked(),
                target_color=self.colors["mirror_target"] if self.mir_recolor.isChecked() else None,
            ),
            T("Creating mirrored controls & constraints…"),
        )
        lines = ["[Mirror Report - Mode: {}]".format(mode),
                 "Created: {}  |  Skipped: {}  |  Errors: {}".format(
                     len(summary["created"]), len(summary["skipped"]), len(summary["failed"])),
                 "Group: {}".format(summary["controls_group"]), ""]
        lines += ["OK    " + item[0] for item in summary["created"]]
        lines += ["SKIP  {} - {}".format(n, r) for n, r in summary["skipped"]]
        lines += ["ERR   {} - {}".format(n, r) for n, r in summary["failed"]]
        self.mir_result.setPlainText("\n".join(lines))
        self._toast(T("Mirrored {} controls ({})").format(len(summary["created"]), mode))

    @_my_character
    def _mir_shapes_only(self):
        src, tgt = self._prefixes()
        res = self._with_loading(
            T("Mirroring control shapes"),
            lambda _prog: mirror_ctrl.mirror_existing_shapes(
                src, tgt, mirror_axis=self.mir_axis.currentData(), match_mode=self.mir_match_mode.currentData(),
                selected_only=self.mir_sel_only.isChecked(),
                target_color=self.colors["mirror_target"] if self.mir_recolor.isChecked() else None,
            ),
            T("Mirroring CV shapes…"),
        )
        self._toast(T("Mirrored shapes on {} existing controls").format(len(res["updated"])))

    # =========================================================================
    # Tab 5 actions
    # =========================================================================
    def _styler_scope(self):
        if self.scope_sel.isChecked():
            return "selected"
        return "hierarchy" if self.scope_hier.isChecked() else "all"

    def _on_live_width_changed(self, value):
        if self.sty_live.isChecked():
            n = self._run(lambda: styler.set_live_line_width(value, scope=self._styler_scope()))
            if n:
                self.status_lbl.setText(T("Line width {:.1f} · {} controls").format(value, n))

    def _quick_width(self, val):
        if val < 0:
            n = styler.set_live_line_width(-1.0, scope=self._styler_scope())
            self._toast(T("Line Width reset to default on {} controllers").format(n))
            return
        if self.sty_live.isChecked():
            self.styler_thick.setValue(val, silent=False)
        else:
            self.styler_thick.setValue(val, silent=True)
            n = styler.set_live_line_width(val, scope=self._styler_scope())
            self._toast(T("Line Width {:.1f} on {} controllers").format(val, n))

    def _on_swatch_clicked(self, rgb):
        self.colors["styler"] = rgb
        self._paint_btn(self.styler_color_btn, rgb)
        if self.sty_live.isChecked():
            n = styler.apply_controller_style(rgb, self.styler_thick.value(), self._styler_scope(),
                                              apply_color=True, apply_width=False)
            self._toast(T("Color applied to {} controllers").format(n))

    def _auto_side_color(self):
        n = styler.auto_color_by_side(scope=self._styler_scope(), col_left=self.colors["left"],
                                      col_mid=self.colors["mid"], col_right=self.colors["right"])
        self._toast(T("Auto-colored {} controllers by side").format(n))

    def _enter_cv_mode(self):
        n = styler.enter_cv_edit_mode(scope=self._styler_scope())
        self._toast(T("CV edit: all CVs of {} controls selected (edit with W / E / R)").format(n))

    def _exit_cv_mode(self):
        self._toast(T("Object mode ({} controls selected)").format(styler.exit_cv_edit_mode()))

    def _scale_cvs(self, factor):
        n = styler.scale_controller_cvs(factor, scope=self._styler_scope())
        self._toast(T("Scaled shape {:.0f}% · {} controllers").format(factor * 100, n))

    def _rotate_cvs(self, angle):
        axis = self.sty_rot_axis.currentText()
        n = styler.rotate_controller_cvs(axis, angle, scope=self._styler_scope())
        self._toast(T("Rotated shape {:+.0f}° ({}) · {} controllers").format(angle, axis, n))

    def _replace_shape(self):
        n = styler.replace_controller_shape(self.sty_shape_cb.currentData(), normal=self.sty_norm_cb.currentText(),
                                            scope=self._styler_scope())
        self._toast(T("Replaced shape on {} controllers").format(n))

    def _apply_style(self):
        n = styler.apply_controller_style(self.colors["styler"], self.styler_thick.value(), self._styler_scope(),
                                          self.sty_use_color.isChecked(), self.sty_use_width.isChecked())
        self._toast(T("Styled {} controllers").format(n))

    # =========================================================================
    # Tab 6 actions
    # =========================================================================
    def _rescan_face(self):
        face_scene.forget()  # measure again: a morph may have been sculpted
        self._refresh_facial_ui()

    def _refresh_facial_ui(self):
        mine = character.meant()
        with character.scope(mine) if mine else contextlib.nullcontext():
            info = facial_rig.inspect_facial_rig()
        fj = info["facial_joints"]
        if info["has_facial"]:
            text = T("Morphs {} · facial joints {} (eyes {}, brows {}, teeth {}, tongue {})").format(
                info["total_morphs"], info["total_facial_joints"], len(fj["eyes"]), len(fj["brows"]),
                len(fj["teeth_jaw"]), len(fj["tongue"]))
        else:
            text = T("No blendshapes or facial joints found.")
        self._set_badge(self.facial_badge, text, info["has_facial"])
        self._set_nav_count("face", info["total_morphs"])

        prev = self.bs_combo.currentText()
        self.bs_combo.blockSignals(True)
        self.bs_combo.clear()
        for bs in info["blendshapes"]:
            self.bs_combo.addItem(bs["node"])
        if prev and self.bs_combo.findText(prev) >= 0:
            self.bs_combo.setCurrentText(prev)
        self.bs_combo.blockSignals(False)
        self._rebuild_morph_sliders()
        self._fac_ai_update_badge()

    def _clear_morph_rows(self):
        while self.morph_layout.count():
            item = self.morph_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.deleteLater()
        self._facial_sliders.clear()

    def _rebuild_morph_sliders(self):
        self.morph_container.setUpdatesEnabled(False)
        try:
            self._clear_morph_rows()
            bs = self.bs_combo.currentText()
            if not bs or not cmds.objExists(bs):
                self.morph_layout.addWidget(self._note(T("No blendshape node.")))
                self.morph_layout.addStretch()
                return
            cat_filter = self.morph_cat_cb.currentData() or "All"
            query = self.morph_search.text().strip().lower()
            info = facial_ai.morph_info(bs) or {}
            shown = 0
            for t in facial_rig.get_blendshape_targets(bs):
                meta = info.get(t, {}) if isinstance(info.get(t), dict) else {}
                jp = meta.get("jp", "")
                panel = facial_ai.PANELS.get(meta.get("panel"), meta.get("panel", ""))
                friendly = facial_rig.friendly_morph_label(t, jp_hint=jp)
                if cat_filter != "All" and facial_rig.classify_morph_name(t, jp_hint=jp, panel_hint=panel) != cat_filter:
                    continue
                if query and query not in t.lower() and query not in friendly.lower() and query not in jp.lower():
                    continue
                self.morph_layout.addWidget(self._morph_row(bs, t, friendly))
                shown += 1
            if not shown:
                self.morph_layout.addWidget(self._note(T("No morphs match the filter.")))
            self.morph_layout.addStretch()
        finally:
            self.morph_container.setUpdatesEnabled(True)

    def _morph_row(self, bs, t, friendly):
        text = "{} ({})".format(friendly, t) if friendly.lower() != t.lower() else t
        row = QtWidgets.QWidget()
        hl = QtWidgets.QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        lbl = QtWidgets.QLabel(text)
        lbl.setFixedWidth(160)
        lbl.setToolTip(text)
        setter = facial_rig.morph_setter(bs, t)
        sr = FloatSliderRow(0.0, 1.0, max(0.0, min(1.0, facial_rig.get_morph_weight(bs, t))),
                            step=0.05, decimals=2, scale_factor=100)
        sr.valueChanged.connect(setter)
        k_btn = QtWidgets.QPushButton("K")
        k_btn.setFixedWidth(26)
        k_btn.setToolTip("Key " + text)
        k_btn.clicked.connect(lambda _=False, _b=bs, _t=t: self._run(lambda: facial_rig.key_morph(_b, _t)))
        z_btn = QtWidgets.QPushButton("0")
        z_btn.setFixedWidth(26)
        z_btn.setToolTip("Reset " + text)
        z_btn.clicked.connect(lambda _=False, _sr=sr: _sr.setValue(0.0, silent=False))
        hl.addWidget(lbl)
        hl.addWidget(sr, 1)
        hl.addWidget(k_btn)
        hl.addWidget(z_btn)
        self._facial_sliders[t] = sr
        return ui_scale.fit(row)

    def _sync_mixer_from_scene(self):
        bs = self.bs_combo.currentText()
        if not bs or not cmds.objExists(bs):
            return
        for t, sr in self._facial_sliders.items():
            sr.setValue(facial_rig.get_morph_weight(bs, t), silent=True)
        self._toast(T("Mixer synced from scene"))

    def _build_eye_aim(self):
        res = self._with_loading(
            T("Building eye aim rig"),
            lambda _prog: facial_rig.build_eye_aim_rig(),
            T("Creating eye aim controls…"),
        )
        self._toast(T("Created Eye Aim: {}").format(short_name(res["master_ctrl"])))

    def _build_facial_gui(self):
        self._fac_sync()
        bs_target = self._fac_target()
        res = self._with_loading(
            T("Building face board"),
            lambda _prog: facial_rig.build_facial_gui_board(bs_target, **self._face_options()),
            T("Creating 2D face board sliders & blendshape links…"),
        )
        self._rebuild_morph_sliders()
        self._fac_ai_update_badge()
        msg = T("Face Board: {} controls for {} morphs · anim kept {}").format(
            res["slider_count"], res["shown"], res.get("restored_animation", 0))
        gone = sum(map(len, res["left_out"].values()))
        if gone:
            msg += T(" · {} morphs without a control: {}").format(gone, ", ".join(
                "{} {}".format(T(facial_rig.LEFT_OUT[why]), len(names)) for why, names in res["left_out"].items()))
        if res.get("joint_brows"):
            msg += T(" · brow joints {}").format(res["joint_brows"])
        if res.get("ai_plan"):
            msg += T(" · AI layout ({} morphs)").format(res["ai_plan"])
        self._toast(msg)

    # ---- AI layout ----------------------------------------------------------------
    def _fac_sync(self):
        """With several characters: show and use the face of the selected one."""
        if len(character.find()) < 2:
            return
        mine = facial_rig.meant_character()
        with character.scope(mine):
            wanted = facial_rig.scene_blendshapes()
        bs = self.bs_combo.currentText()
        if (bs in wanted) if bs else not wanted:
            return
        if character.meant() or not bs or not cmds.objExists(bs):
            self._refresh_facial_ui()

    def _fac_target(self):
        bs = self.bs_combo.currentText()
        if not self.fac_merge_all_chk.isChecked():
            return bs
        return facial_rig.ALL_BS + (bs if len(character.find()) > 1 else "")

    def _fac_ai_target(self, sync=True):
        if sync:
            self._fac_sync()
        target = self._fac_target()
        if not target.startswith(facial_rig.ALL_BS) and (not target or not cmds.objExists(target)):
            raise RuntimeError(T("No blendshape node."))
        return target

    def _fac_ai_update_badge(self):
        if not hasattr(self, "fac_ai_badge"):
            return
        try:
            target = self._fac_ai_target(sync=False)
        except RuntimeError:
            target = None
        plan = facial_ai.load_plan(target) if target else {}
        if plan:
            shown = sum(1 for v in plan.values() if v["role"] != "skip")
            self._set_badge(self.fac_ai_badge, T("AI layout saved on {}: {} morphs ({} sliders). Rebuilds use it.").format(
                short_name(facial_ai.plan_host(target)), len(plan), shown), True)
        else:
            self._set_badge(self.fac_ai_badge, T("No AI layout: the board places morphs by what they move."), False)

    def _fac_ai_copy_prompt(self):
        target = self._fac_ai_target()
        text, count = self._with_loading(
            T("Building facial AI prompt"),
            lambda _prog: (
                facial_ai.build_prompt(target, self.fac_max_spin.value()),
                len(facial_ai.collect_morphs(target)),
            ),
            T("Collecting blendshape morphs…"),
        )
        QtWidgets.QApplication.clipboard().setText(text)
        self._toast(T("Copied the AI prompt ({} morphs). Paste it into an AI chat, then paste the JSON answer below.").format(
            count))

    def _fac_ai_paste(self):
        self.fac_ai_edit.setPlainText(QtWidgets.QApplication.clipboard().text())

    def _fac_ai_check(self):
        target = self._fac_ai_target()
        text = self.fac_ai_edit.toPlainText().strip()
        if not text:
            raise RuntimeError(T("Paste the JSON answer from the AI first."))
        plan, report = facial_ai.parse_plan(text, target)
        self.fac_ai_report.setText("\n".join(facial_ai.report_lines(report)))
        self._toast(T("AI layout checked: {} sliders · {} skipped").format(report["shown"], report["skipped"]))
        return plan

    def _fac_ai_apply(self):
        plan = self._fac_ai_check()
        facial_ai.save_plan(self._fac_ai_target(), plan)
        self._build_facial_gui()

    def _fac_ai_clear(self):
        target = self._fac_ai_target()
        if facial_ai.clear_plan(target):
            self._toast(T("AI layout cleared. Rebuild the board to go back to automatic placement."))
        else:
            self._toast(T("No AI layout: the board places morphs by what they move."))
        self._fac_ai_update_badge()

    def _open_face_board_view(self):
        from . import face_board

        face_board.open_face_board_view()
        self._toast(T("Face Board View opened"))

    def _build_facial_joints(self):
        res = self._with_loading(
            T("Building facial joint controls"),
            lambda _prog: facial_rig.build_facial_joint_controls(),
            T("Creating facial joint controls…"),
        )
        self._toast(T("Created {} facial joint controls (skipped {} existing)").format(
            len(res["controls"]), res.get("skipped_existing", 0)))

    def _select_facial_controls(self):
        self._toast(T("Selected {} facial group(s)").format(facial_rig.select_facial_control_roots()))

    def _toggle_facial_layer(self):
        state = layers.toggle_face()
        self._toast(T("The facial layer does not exist yet") if state is None
                    else (T("Facial layer shown") if state else T("Facial layer hidden")))

    def _key_all_morphs(self):
        self._toast(T("Keyed {} morphs").format(facial_rig.key_all_morphs(self.bs_combo.currentText())))

    def _reset_all_morphs(self):
        n = facial_rig.reset_all_morphs(self.bs_combo.currentText())
        for sr in self._facial_sliders.values():
            sr.setValue(0.0, silent=True)
        self._toast(T("Reset {} morphs").format(n))

    def _mirror_morphs(self):
        n = facial_rig.mirror_lr_morphs(self.bs_combo.currentText())
        self._sync_mixer_from_scene()
        self._toast(T("Mirrored {} L/R morph pair(s)").format(n))

    # =========================================================================
    # Tab 7 actions
    # =========================================================================
    def _refresh_organizer_scan(self):
        s = organizer.scan_rig_organization(self.S["org_master"])
        self.org_summary.setText(
            T("Controls {} · master group {}\nControl groups {} · loose controls {} · constraint groups {}\n"
              "Facial {} · physics {} · empty groups {}").format(
                s["total_controllers"], T("yes") if s["master_exists"] else T("no"),
                len(s["ctrl_groups"]), len(s["standalone_ctrls"]), len(s["cons_groups"]),
                len(s["facial_groups"]), len(s["physics_groups"]), len(s["empty_groups"])))

    def _org_options(self):
        """The options of the Organize page for group_all_controllers()."""
        return dict(
            master_name=self.S["org_master"],
            controls_grp_name=self.S["org_controls"],
            constraints_grp_name=self.S["org_constraints"],
            separate_constraints=self.org_sep_cons.isChecked(),
            hide_constraints=self.org_hide_cons.isChecked(),
            delete_empty=self.org_del_empty.isChecked(),
            color_outliner=self.org_color_out.isChecked(),
        )

    def _org_group_all(self):
        res = self._with_loading(
            T("Organizing rig hierarchy"),
            lambda _prog: organizer.group_all_controllers(**self._org_options()),
            T("Grouping controllers, constraints & cleaning empty nodes…"),
        )
        self._refresh_organizer_scan()
        self._toast(T("Organized into {} (Ctrls {}, Cons {}, Facial {}, Phys {}, Cleaned {})").format(
            short_name(res["master"]), res["moved_controls"], res["moved_constraints"],
            res["moved_facial"], res["moved_physics"], res["deleted_empty"]))

    def _org_group_selected(self):
        res = organizer.group_selected_controllers(
            group_name=self.org_custom_grp.text().strip(),
            move_offset_parent=self.org_move_offset.isChecked(),
            parent_under_master=self.org_under_master.isChecked(),
            master_name=self.S["org_master"],
        )
        self._refresh_organizer_scan()
        self._toast(T("Grouped {} item(s) into '{}'").format(res["moved"], short_name(res["group"])))

    def _org_layers(self):
        made = layers.organize()
        if not made:
            raise RuntimeError(T("No controls found. Build the rig first."))
        self._toast(T("Layers: {}").format(" · ".join(made)))

    def _org_layers_off(self):
        self._toast(T("{} layers removed").format(layers.remove_all()))

    def _org_select_all(self):
        self._toast(T("Selected {} controllers").format(organizer.select_all_controllers()))

    def _org_clean_empty(self):
        n = organizer.cleanup_empty_groups()
        self._refresh_organizer_scan()
        self._toast(T("Deleted {} empty rig group(s)").format(n))

    def _org_zero(self, scope):
        self._toast(T("Zeroed {} controller(s)").format(organizer.zero_controllers(scope=scope)))

    def _org_vis(self, state):
        n = organizer.set_controls_visibility(state)
        self._toast((T("Controls shown: {}") if state else T("Controls hidden: {}")).format(n))

    def _org_lock(self, mode):
        self._toast(T("Channel lock '{}' on {} controller(s)").format(mode, organizer.set_channels_lock(mode)))


def show():
    """Open (or re-open) the toolbox window."""
    resume_undo()
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == WIN_NAME:
            try:
                w.close()
                w.deleteLater()
            except RuntimeError:
                pass  # underlying C++ object already gone
    win = RiggingToolboxWindow(maya_main_window())
    _WINDOW["ref"] = win  # keep a Python reference so Qt never collects a live window
    win.show()
    win.raise_()
    win.activateWindow()
    from .mmd_studio.ue_scene import SceneRepair
    win._ue_scene_repair = SceneRepair()
    win.destroyed.connect(win._ue_scene_repair.close)
    return win
