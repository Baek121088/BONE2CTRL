# -*- coding: utf-8 -*-
"""Unified Qt compatibility layer for Maya 2022-2027 (PySide2 / Qt5 and PySide6 / Qt6).

- Maya 2022, 2023, 2024 use PySide2 (Qt 5.15) + shiboken2.
- Maya 2025, 2026, 2027 use PySide6 (Qt 6.x)  + shiboken6.
"""

import re

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    import shiboken6 as shiboken
    from shiboken6 import wrapInstance
    IS_QT6 = True
    QT_BINDING = "PySide6"
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets
    import shiboken2 as shiboken
    from shiboken2 import wrapInstance
    IS_QT6 = False
    QT_BINDING = "PySide2"

# Classes that moved from QtWidgets (Qt5) to QtGui (Qt6).
QAction = getattr(QtGui, "QAction", None) or QtWidgets.QAction
QActionGroup = getattr(QtGui, "QActionGroup", None) or QtWidgets.QActionGroup
QShortcut = getattr(QtGui, "QShortcut", None) or QtWidgets.QShortcut


def is_valid(obj):
    """Return True if a Qt/Shiboken wrapper still points to a live C++ object."""
    if obj is None:
        return False
    try:
        return bool(shiboken.isValid(obj))
    except Exception:
        return True


def qt_enum(cls, scope, member):
    """Resolve a Qt enum cleanly across PySide6 (scoped) and PySide2 (unscoped).

    Example:
        qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter")
        qt_enum(QtGui.QFont, "Weight", "Bold")
    """
    scoped = getattr(cls, scope, None)
    if scoped is not None:
        val = getattr(scoped, member, None)
        if val is not None:
            return val
    return getattr(cls, member)


def enum_int(val):
    """Convert a Qt enum or flag to plain int across PySide2, PySide6 6.5, and PySide6 6.8+."""
    return int(val.value) if hasattr(val, "value") else int(val)


def no_orientations():
    """Return an empty Qt::Orientations flag value across PySide2 (Qt5) and PySide6 (Qt6)."""
    if IS_QT6:
        return QtCore.Qt.Orientation(0)
    orientations = getattr(QtCore.Qt, "Orientations", None)
    if orientations is not None:
        return orientations()
    return QtCore.Qt.Orientation(0)


def exec_qt(obj, *args):
    """Invoke QDialog/QMenu/QApplication exec() (Qt6) or exec_() (Qt5)."""
    if IS_QT6:
        return obj.exec(*args)
    fn = getattr(obj, "exec_", None)
    if fn is not None:
        return fn(*args)
    return obj.exec(*args)


def event_pos(event):
    """Return local event position as QPointF across Qt5 and Qt6 mouse/wheel events."""
    fn = getattr(event, "position", None)
    if fn is not None:
        return fn()
    fn = getattr(event, "localPos", None)
    if fn is not None:
        return fn()
    fn = getattr(event, "posF", None)
    if fn is not None:
        return fn()
    return QtCore.QPointF(event.pos())


def event_global_pos(event):
    """Return global event position as QPoint across Qt5 and Qt6 mouse/context/help events."""
    fn = getattr(event, "globalPosition", None)
    if fn is not None:
        return fn().toPoint()
    return event.globalPos()


def text_width(font_metrics, text):
    """Return advance width of text in pixels across Qt5 and Qt6 QFontMetrics."""
    fn = getattr(font_metrics, "horizontalAdvance", None)
    if fn is not None:
        return fn(text)
    return font_metrics.width(text)


def maya_version_str():
    """Return the active Maya year version (e.g. '2022', '2025', '2027') or '' outside Maya."""
    try:
        from maya import cmds
        raw = str(cmds.about(version=True) or "")
        m = re.search(r"\b(20\d{2})\b", raw)
        return m.group(1) if m else raw.strip()
    except Exception:
        return ""


def maya_runtime_label():
    """Return a clean human-readable runtime label such as 'Autodesk Maya 2024 (PySide2)'."""
    ver = maya_version_str()
    if ver:
        return "Autodesk Maya {} ({})".format(ver, QT_BINDING)
    return "Autodesk Maya ({})".format(QT_BINDING)


def amp(text):
    """Text for buttons, check boxes, group titles and tabs: show '&' instead of letting Qt
    swallow it as a keyboard mnemonic."""
    return text.replace("&", "&&") if text else text
