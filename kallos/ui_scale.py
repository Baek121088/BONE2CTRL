# -*- coding: utf-8 -*-
"""Size of the window on screens of any density.

Maya draws everything in real pixels and enlarges only its own widgets by the scale of Windows. Sizes in pixels, as in our style
sheets and layouts, stayed as they were: on a 13-inch tablet with 200 % the window was half as large as it should be. So all
code gives its sizes in pixels at 100 %, and fit() enlarges a finished tree of widgets in place. It remembers the size at
100 %, so that the window can move to another screen and back. Code that sets a size later, while the window is open, uses px()."""

import contextlib
import re

from . import settings
from .qt_compat import QtCore, QtGui, QtWidgets, is_valid, qt_enum

STEPS = (75, 90, 100, 110, 125, 140, 150, 175, 200, 225, 250, 275, 300, 350)  # percent
_MARK = "kallosScale"
_BIG = 500000  # Qt's "no limit" is 16777215, in layouts 524287
_state = {"factor": 1.0, "dpi": 1.0, "maya": 1.0}
families = None  # function: fonts for the language of the window (ui_window.py)


def factor():
    return _state["factor"]


def px(value):
    """Pixels at 100 % -> pixels now."""
    return int(round(value * _state["factor"]))


@contextlib.contextmanager
def raw():
    """While a part of the window is built: px() gives sizes at 100 %, and fit() enlarges the finished part."""
    before, _state["factor"] = _state["factor"], 1.0
    try:
        yield
    finally:
        _state["factor"] = before


def css(text, times=None, points=None):
    """A style sheet with all its pixels enlarged. Thin lines stay thin."""
    f = _state["factor"] if times is None else times
    p = f / _state["dpi"] if points is None else points  # Qt enlarges points by the scale of Windows itself

    def one(m):
        n, unit = float(m.group(1)), m.group(2)
        if unit == "pt":
            return "{:g}pt".format(round(n * p, 2))
        if abs(n) == 1:
            return "{}{}px".format("-" if n < 0 else "", max(1, int(f)))
        return "{}px".format(int(round(n * f)))
    if f == 1 and p == 1:
        return text
    return re.sub(r"(-?\d+(?:\.\d+)?)(px|pt)\b", one, text)


# -- which scale ------------------------------------------------------------------------------------------
def screen_of(widget):
    """The screen a window is on, by its place. (A screen taken from the handle of a window is gone in PySide together with
    the handle.) For a window that is not open yet: the one Maya is on."""
    app = QtWidgets.QApplication
    window = widget.window() if widget is not None else None
    if window is None or not window.isVisible():
        window = next((w for w in app.topLevelWidgets() if w.objectName() == "MayaWindow"), None)
    if window is not None and hasattr(app, "screenAt"):
        found = app.screenAt(window.frameGeometry().center())
        if found is not None:
            return found
    return app.primaryScreen()


def key(screen):
    size = screen.size()
    return "{} {}x{}".format(screen.name(), size.width(), size.height())


def windows_scale(screen):
    """1.0 at 100 %, 2.0 at 200 %. Where Qt enlarges the whole window itself this is 1.0 too."""
    return min(5.0, max(1.0, screen.logicalDotsPerInch() / 96.0))


def maya_scale(screen):
    """How much Maya enlarged its own font. It does so once, when it starts, and keeps it on every other screen."""
    try:
        from maya import cmds
        value = float(cmds.mayaDpiSetting(query=True, realScaleValue=True))
        if .5 <= value <= 6:
            return value
    except Exception:
        pass  # no window (tests), or a system without this setting
    return windows_scale(screen)


def automatic(screen):
    """Factor for a screen without a choice of the user."""
    base = windows_scale(screen)
    size, inch = screen.size(), screen.physicalSize()
    more = 1.0
    if inch.width() > 0 and inch.height() > 0 and size.height() and \
            abs(size.width() / float(size.height()) / (inch.width() / inch.height()) - 1) < .06:
        dense = size.width() / (inch.width() / 25.4) / base  # 109 on a 27-inch QHD screen, where 100 % looks right
        more = min(1.2, max(1.0, (dense / 109.0) ** .5))
    elif base >= 1.5:
        more = 1.15  # a streamed screen reports a size that is not true; it is shown on something small as a rule
    return round(base * more * 20) / 20.0


def wanted(screen):
    chosen = (settings.get("ui_scale") or {}).get(key(screen))
    return chosen / 100.0 if chosen else automatic(screen)


def choose(screen, percent):
    """The user's own scale for this screen; None goes back to the automatic one."""
    known = dict(settings.get("ui_scale") or {})
    known.pop(key(screen), None)
    if percent:
        known[key(screen)] = int(percent)
    settings.set_value("ui_scale", known)


def step(screen, up):
    """The next larger or smaller scale."""
    now = int(round(wanted(screen) * 100))
    rows = [p for p in STEPS if p > now + 2] if up else [p for p in STEPS if p < now - 2]
    return (rows[0] if up else rows[-1]) if rows else now


def now():
    """Everything the sizes depend on."""
    return tuple(_state[k] for k in ("factor", "dpi", "maya"))


def use(screen, least=None):
    """Makes the scale of this screen the current one. `least`: the smallest window (width, height), which has to fit in."""
    f, room = wanted(screen), screen.availableGeometry()
    if least:
        f = min(f, max(1.0, min(room.width() * .96 / least[0], room.height() * .92 / least[1])))
    _state.update(factor=f, dpi=windows_scale(screen), maya=maya_scale(screen))
    return f


# -- enlarging what is there --------------------------------------------------------------------------------
def _known(obj):
    data = obj.property(_MARK)
    return dict(data) if isinstance(data, dict) else {}


class _Change(object):
    """One widget or layout: what each of its sizes is at 100 %, and what it was set to last."""

    def __init__(self, obj, new):
        self.obj, self.new, self.old = obj, new, _known(obj)
        self.was, self.now = self.old.get("factor", 1.0), {"factor": new}

    def __call__(self, name, value, put, usual=None):
        base, last = self.old.get(name, (None, None))
        if base is None or value != last:
            if usual is not None and value == usual:
                return  # the style's own, which Maya has enlarged already
            base = value / self.was if base is not None or self.was != 1.0 else float(value)
        size = int(round(base * self.new))
        if size != value:
            put(size)
        self.now[name] = [base, size]

    def done(self):
        if self.now != self.old:
            self.obj.setProperty(_MARK, self.now)


def set_sheet(widget, text):
    """setStyleSheet() for a text with pixels at 100 %."""
    known, new = _known(widget), css(text)
    known.update(sheet=[text, new])
    known.setdefault("factor", 1.0)
    widget.setProperty(_MARK, known)
    if widget.styleSheet() != new:
        widget.setStyleSheet(new)


def rows(header, height):
    header.setDefaultSectionSize(height)
    header.setProperty("kallosRows", height)


def column(table, index, width):
    table.setColumnWidth(index, width)
    table.setProperty("kallosColumns", dict(table.property("kallosColumns") or {}, **{str(index): width}))


def _layout(lay, f, style):
    ch = _Change(lay, f)
    m = lay.contentsMargins()
    now = [m.left(), m.top(), m.right(), m.bottom()]
    metric = lambda n: style.pixelMetric(qt_enum(QtWidgets.QStyle, "PixelMetric", "PM_Layout" + n))
    usual = [metric(n + "Margin") for n in ("Left", "Top", "Right", "Bottom")]
    if any(now) and (now != usual or "l" in ch.old):
        new = list(now)
        for i, n in enumerate("ltrb"):
            ch(n, now[i], lambda v, i=i: new.__setitem__(i, v))
        if new != now:
            lay.setContentsMargins(*new)
    if isinstance(lay, (QtWidgets.QGridLayout, QtWidgets.QFormLayout)):
        ch("h", max(0, lay.horizontalSpacing()), lay.setHorizontalSpacing, metric("HorizontalSpacing"))
        ch("v", max(0, lay.verticalSpacing()), lay.setVerticalSpacing, metric("VerticalSpacing"))
    elif lay.spacing() > 0:
        ch("s", lay.spacing(), lay.setSpacing, metric("HorizontalSpacing"))
    for i in range(lay.count()):
        item = lay.itemAt(i)
        gap = item.spacerItem()
        if gap is None:
            continue
        hint = gap.sizeHint()
        wide, high = [hint.width()], [hint.height()]
        if any(wide + high):
            ch("w%d" % i, wide[0], lambda v: wide.__setitem__(0, v))
            ch("t%d" % i, high[0], lambda v: high.__setitem__(0, v))
            policy = gap.sizePolicy()
            gap.changeSize(wide[0], high[0], policy.horizontalPolicy(), policy.verticalPolicy())
            lay.invalidate()
    ch.done()


def _widget(w, f):
    ch = _Change(w, f)
    fixed = set(bytes(n).decode() for n in w.dynamicPropertyNames())
    for name, value, put, limit in (("minw", w.minimumWidth(), w.setMinimumWidth, "minimumWidth"),
                                    ("minh", w.minimumHeight(), w.setMinimumHeight, "minimumHeight"),
                                    ("maxw", w.maximumWidth(), w.setMaximumWidth, ""), ("maxh", w.maximumHeight(), w.setMaximumHeight, "")):
        if isinstance(w, QtWidgets.QScrollBar):
            break  # its size comes from the style sheet
        if 0 < value < _BIG and "_q_stylesheet_" + name not in fixed:  # else the style sheet has set it, enlarged
            ch(name, value, put)
    text = w.styleSheet()
    if text:
        base, last = ch.old.get("sheet", (None, None))
        base = text if text != last else base
        new = css(base, f)
        ch.now["sheet"] = [base, new]
        if new != text:
            w.setStyleSheet(new)
    font, own, more = w.font(), w.testAttribute(qt_enum(QtCore.Qt, "WidgetAttribute", "WA_SetFont")), f / _state["maya"]
    usual = QtWidgets.QApplication.font(w)
    if "plain" in ch.old or abs(more - 1) > .01 and (not own or font.family() == usual.family()):
        # (Qt itself sets the usual font on a widget when a style sheet changes, so it may look like one of its own.)
        # Text in the font of Maya, which Maya has enlarged already. Only the size is set: family and weight stay,
        # and what a style sheet says about the size still counts.
        size = QtGui.QFontInfo(usual).pixelSize()
        same = ch.old.get("plain", QtGui.QFontInfo(font).pixelSize() == size)
        if same or not own or "plain" in ch.old:
            plain = QtGui.QFont()
            if abs(more - 1) > .01:
                if same:
                    plain.setPixelSize(max(6, int(round(size * more))))
                if families and hasattr(plain, "setFamilies"):
                    plain.setFamilies(families())  # Maya's font has no Korean or Japanese letters: bold ones came out thin
                ch.now["plain"] = same
            w.setFont(plain)
    elif own and font.pointSizeF() > 0 and ("points" in ch.old or abs(f / _state["dpi"] - 1) > .01):
        base, last = ch.old.get("points", (None, None))
        base = base if last is not None and abs(font.pointSizeF() - last) < .05 else font.pointSizeF()
        new = round(base * f / _state["dpi"], 2)
        if abs(new - font.pointSizeF()) > .05:
            font.setPointSizeF(new)
            w.setFont(font)
        ch.now["points"] = [base, new]
    if isinstance(w, QtWidgets.QListView):
        icon, grid = w.iconSize(), w.gridSize()
        for name, size, put in (("icon", icon, w.setIconSize), ("grid", grid, w.setGridSize)):
            if size.width() > 0:
                new = [size.width(), size.height()]
                ch(name + "w", new[0], lambda v, n=new: n.__setitem__(0, v))
                ch(name + "h", new[1], lambda v, n=new: n.__setitem__(1, v))
                if new != [size.width(), size.height()]:
                    put(QtCore.QSize(*new))
        if w.spacing() > 0:
            ch("gap", w.spacing(), w.setSpacing)
    height, columns = w.property("kallosRows"), w.property("kallosColumns")
    if height:
        w.setDefaultSectionSize(int(round(height * f)))
    for index, width in (columns or {}).items():
        w.setColumnWidth(int(index), int(round(width * f)))
    ch.done()


def fit(root):
    """Enlarges a widget and all in it to the current scale. Does nothing when they have it already."""
    f = _state["factor"]
    widgets = [root] + root.findChildren(QtWidgets.QWidget)
    if now() == (1.0, 1.0, 1.0) and not any(_known(w).get("factor", 1.0) != 1.0 for w in widgets):
        return root
    shown = root.updatesEnabled()
    root.setUpdatesEnabled(False)
    try:
        for w in widgets:
            if is_valid(w):
                _widget(w, f)
        # The inner ones first: one without a spacing of its own answers with that of the layout around it.
        for lay in reversed(([root.layout()] if root.layout() is not None else []) + root.findChildren(QtWidgets.QLayout)):
            owner = lay.parentWidget() or root
            _layout(lay, f, owner.style())
    finally:
        root.setUpdatesEnabled(shown)
    return root


def dialog(window):
    """For a window of its own, at the end of its __init__."""
    if not (window.parentWidget() is not None and window.parentWidget().window().property(_MARK)):
        use(screen_of(window))
    size = window.size()
    asked = window.testAttribute(qt_enum(QtCore.Qt, "WidgetAttribute", "WA_Resized"))
    fit(window)
    if asked and factor() != 1.0:
        room = screen_of(window).availableGeometry()
        window.resize(min(px(size.width()), int(room.width() * .96)), min(px(size.height()), int(room.height() * .92)))
    return window


class Watcher(QtCore.QObject):
    """Has the window look at its screen again when it was moved, or when the user comes back to it: in the meantime another
    screen or a tablet may have been connected."""

    changed = QtCore.Signal()

    def __init__(self, window):
        super(Watcher, self).__init__(window)
        self.window = window
        self.kinds = [qt_enum(QtCore.QEvent, "Type", n) for n in ("Show", "Move", "WindowActivate")]
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._look)
        window.installEventFilter(self)

    def _look(self):
        if QtWidgets.QApplication.mouseButtons() != qt_enum(QtCore.Qt, "MouseButton", "NoButton"):
            self.timer.start()  # still being dragged
        elif self.window.isVisible() and not self.window.isMinimized():
            self.changed.emit()

    def eventFilter(self, obj, event):
        if obj is self.window and event.type() in self.kinds:
            self.timer.start()
        return False
