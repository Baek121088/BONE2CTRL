"""The viewport comes first while the mouse is over it. The picker's window never disappears.

The picker's window floats above Maya, so it covers a part of the viewport, and after a click on a picker button
the hot keys (W, E, R, F, Alt + drag) still go to the picker. With this helper:

    mouse on the viewport   the viewport has the keyboard. When at least half of the picker lies beside Maya, Maya's
                            window also comes in front of it. Otherwise, for example with Maya on the full screen,
                            the picker stays in front: behind Maya it would be gone
    mouse on the picker     the picker is in front again

Windows keeps an owned window above its owner, so the picker has another owner while it is behind.
A few times a second it looks where the mouse is, and only while the picker is open and the mouse has moved.
"""

from __future__ import annotations

import sys
from typing import Any, Callable, Optional

from kallos.qt_compat import QtCore, QtGui, QtWidgets, is_valid, qt_enum

INTERVAL_MS = 90
STEADY = 2  # looks in a row with the mouse on the viewport, so that passing over it changes nothing
SHOWN = 0.5  # share of the picker that has to stay visible when Maya comes in front of it

_TYPING = (QtWidgets.QLineEdit, QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit, QtWidgets.QAbstractSpinBox)


class _Windows:
    """The order of windows. Every call is about position in the pile only: no size, no place, no focus."""

    def __init__(self) -> None:
        import ctypes
        self._c = ctypes
        u = self._u = ctypes.WinDLL("user32")
        # 32-bit Python has only the short names, but Maya is always 64-bit
        u.GetWindowLongPtrW.restype = u.SetWindowLongPtrW.restype = ctypes.c_void_p
        u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        u.GetWindow.restype, u.GetWindow.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_uint]
        u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]

    def owner(self, window: int) -> int:
        return self._u.GetWindowLongPtrW(window, -8) or 0

    def set_owner(self, window: int, owner: int) -> None:
        self._u.SetWindowLongPtrW(window, -8, owner or None)

    def is_above(self, window: int, other: int) -> bool:
        for _ in range(2000):  # the pile can change meanwhile
            other = self._u.GetWindow(other, 3)
            if not other or other == window:
                return bool(other)
        return False

    def put(self, window: int, below: int = 0) -> None:
        """Right behind another window, or on top."""
        self._u.SetWindowPos(window, below or None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200)


def _edges(rect: QtCore.QRect) -> tuple:
    return rect.x(), rect.y(), rect.x() + rect.width(), rect.y() + rect.height()


def _beside(box: tuple, cover: tuple) -> list:
    """The parts of a rectangle that another one leaves free. Both as left, top, right, bottom."""
    left, top, right, bottom = box
    a, b, c, d = max(left, cover[0]), max(top, cover[1]), min(right, cover[2]), min(bottom, cover[3])
    if a >= c or b >= d:
        return [box]
    parts = [(left, top, right, b), (left, d, right, bottom), (left, b, a, d), (c, b, right, d)]
    return [p for p in parts if p[0] < p[2] and p[1] < p[3]]


class ViewportFocus(QtCore.QObject):
    def __init__(self, picker: QtWidgets.QWidget, backend: Any,
                 find_main: Callable[[], Optional[QtWidgets.QWidget]], enabled: bool = True) -> None:
        super().__init__(picker)
        self._picker = picker
        self._backend = backend
        self._find_main = find_main
        self._main = find_main()
        self._enabled = enabled
        self._native = _Windows() if sys.platform == "win32" else None
        self._behind: Optional[QtWidgets.QWidget] = None  # the picker's window while Maya lies in front of it
        self._front: Optional[QtWidgets.QWidget] = None  # the window in front of it
        self._torn: Optional[QtWidgets.QWidget] = None  # a torn off viewport that must not cover the picker
        self._owner = 0
        self._holder: Optional[QtWidgets.QWidget] = None  # never shown, see _send_behind
        self._left = False  # the picker's window has lost the keyboard since it went behind
        self._on_picker = 0
        self._last = None
        self._steady = 0
        self._done = False  # the viewport already has the keyboard, nothing left to do until the mouse leaves it
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(INTERVAL_MS)
        self._timer.timeout.connect(self._look)

    # ---- on and off ----

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.start() if self._enabled and self._picker.isVisible() else self.stop()

    def start(self) -> None:
        """The picker became visible."""
        if self._enabled and self._main is not None and not self._timer.isActive():
            self._steady, self._done, self._last = 0, False, None
            self._timer.start()

    def stop(self) -> None:
        """The picker was closed or another page was opened."""
        self._timer.stop()
        self.to_front()

    @property
    def is_behind(self) -> bool:
        return self._behind is not None

    # ---- where is the mouse ----

    def _look(self) -> None:
        if not is_valid(self._main):
            self._main = self._find_main()  # Python lost its hold on Maya's window, the window itself is still there
            if self._main is None:
                self._timer.stop()
                return
        if self._button_held():
            return  # turning the camera or pulling a control: nothing changes its place, also when the mouse crosses it
        if self._behind is not None:
            if QtWidgets.QApplication.activeWindow() is not self._behind:
                self._left = True
            elif self._left:
                self.to_front()  # chosen with Alt + Tab
                return
            if not is_valid(self._front) or not self._stays_visible(self._behind, self._front):
                self.to_front()  # Maya was moved or made larger and would cover it now
                return
        elif self._torn is not None:
            self._stay_above()
        pos = QtGui.QCursor.pos()
        if pos == self._last and (self._done or self._steady == 0) and not self._on_picker:
            return
        self._last = pos
        under = QtWidgets.QApplication.widgetAt(pos)
        top = under.window() if under is not None else None
        if top is self._picker.window():
            self._steady, self._done = 0, False
            self._on_picker = self._on_picker + 1 if self._behind is not None else 0
            if self._on_picker >= STEADY:  # not when the mouse only passes over the edge
                self.to_front()
            return
        self._on_picker = 0
        if type(top).__module__.startswith("kallos"):
            self._steady = 0  # another window of BONE2CTRL. Maya still names the viewport below it
            return
        if self._busy():
            self._steady = 0
            return
        panel = self._backend.panel_under_mouse() if top is not None else ""
        if not panel:
            self._steady, self._done = 0, False  # on another part of Maya: the windows keep their order
            return
        self._steady += 1
        if self._steady >= STEADY and not self._done:
            self._done = True
            self.show_viewport(panel, under, top)

    @staticmethod
    def _button_held() -> bool:
        return QtWidgets.QApplication.mouseButtons() != qt_enum(QtCore.Qt, "MouseButton", "NoButton")

    def _busy(self) -> bool:
        """A menu or a question, another program, or a half typed name: leave everything as it is."""
        app = QtWidgets.QApplication
        if app.activePopupWidget() is not None or app.activeModalWidget() is not None:
            return True
        if QtGui.QGuiApplication.applicationState() != qt_enum(QtCore.Qt, "ApplicationState", "ApplicationActive"):
            return True
        # Someone who writes in the Script Editor or renames a node keeps the keyboard
        focus, active, mine = app.focusWidget(), app.activeWindow(), self._picker.window()
        if active not in (mine, self._main) or isinstance(focus, _TYPING) and focus.window() is not mine:
            return True
        # The AI window waits for a control that is picked in the viewport
        return any(w.isVisible() and w.isWindow() for w in self._picker.findChildren(QtWidgets.QDialog))

    # ---- front and back ----

    def show_viewport(self, panel: str, view: QtWidgets.QWidget, view_window: QtWidgets.QWidget) -> None:
        # Never ask a widget of Maya for its parentWidget(): PySide then takes it for deleted, here and everywhere else
        window = self._picker.window()
        if window is not view_window and window.isVisible():
            if min(view.width(), view.height()) < 120:
                view = view_window  # an icon of the viewport's own tool bar
            area = QtCore.QRect(view.mapToGlobal(QtCore.QPoint(0, 0)), view.size())
            if self._native is not None and self._behind is None and window.frameGeometry().intersects(area):
                if self._stays_visible(window, view_window):
                    self._send_behind(window, view_window)
                elif view_window is not self._main:
                    self._torn = view_window
        view_window.activateWindow()
        if self._torn is not None:
            self._stay_above()
        self._backend.focus_panel(panel)

    def _stay_above(self) -> None:
        """Maya's own window is always below the picker. A torn off viewport is not: each click brings it up."""
        window, torn = self._picker.window(), self._torn
        if not is_valid(torn) or not torn.isVisible() or not window.isVisible():
            self._torn = None
        elif QtGui.QGuiApplication.applicationState() == qt_enum(QtCore.Qt, "ApplicationState", "ApplicationActive") \
                and not self._native.is_above(int(window.winId()), int(torn.winId())):
            self._native.put(int(window.winId()))

    def _send_behind(self, window: QtWidgets.QWidget, front: QtWidgets.QWidget) -> None:
        if self._holder is None or not is_valid(self._holder):
            self._holder = QtWidgets.QWidget(None, qt_enum(QtCore.Qt, "WindowType", "Tool"))
        mine = int(window.winId())
        self._owner = self._native.owner(mine)
        # Without any owner Windows would add a button to the task bar and take it away each time
        self._native.set_owner(mine, int(self._holder.winId()))
        self._left = False
        self._native.put(mine, below=int(front.winId()))
        self._behind, self._front, self._torn = window, front, None

    def _stays_visible(self, window: QtWidgets.QWidget, front: QtWidgets.QWidget) -> bool:
        """At least half of the picker lies beside Maya, so nobody has to look for it once it is behind."""
        frame = window.frameGeometry()
        seen = [_edges(frame.intersected(area)) for area in self._screens() if frame.intersects(area)]
        for cover in (front, self._main):  # a torn off viewport, and Maya's window, which comes up with the next click
            if is_valid(cover) and cover.isVisible():
                seen = [part for box in seen for part in _beside(box, _edges(cover.frameGeometry()))]
        shown = sum((right - left) * (bottom - top) for left, top, right, bottom in seen)
        return shown >= SHOWN * frame.width() * frame.height()

    @staticmethod
    def _screens() -> list:
        return [screen.availableGeometry() for screen in QtGui.QGuiApplication.screens()]

    def to_front(self) -> None:
        """The usual order: the picker above Maya."""
        self._torn = None
        self._steady, self._done, self._on_picker = 0, False, 0
        window, self._behind, self._front = self._behind, None, None
        if window is None or not is_valid(window):
            return
        mine = int(window.winId())
        self._native.set_owner(mine, self._owner)
        self._native.put(mine)
