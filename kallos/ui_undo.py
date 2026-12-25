# -*- coding: utf-8 -*-
"""Slider and field values that follow Maya's Ctrl+Z / Ctrl+Y.

Maya's undo queue only knows about scene changes, so before KALLOS v0.0.1 a slider
stayed where it was after Ctrl+Z even though the scene went back. Every committed UI
value change is now also written into Maya's undo queue as a tiny undoable command
(`kallosUiValue`, plug-ins/kallos_ui_undo.py). Undo / redo of that command puts the
widget back to its old / new value.

Widgets opt in by implementing `_kallos_restore(value)`. Two restore styles:
  silent  - the scene was already restored by Maya; only the widget display changes.
  live    - the widget also drives tool settings (e.g. Overlap). The value is re-applied
            after the undo finishes, with undo recording off, so the tool state follows.
"""

import copy
import itertools
import os
import sys
import weakref

from maya import cmds

from . import plain_paths

CMD = "kallosUiValue"
PLUGIN_FILE = "kallos_ui_undo.py"
_MAX_RECORDS = 4000

_RECORDS = {}            # token -> (weakref(widget), old, new, live)
_COUNTER = itertools.count(1)
_STATE = {"restoring": False, "plugin": None}


def plugin_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "plug-ins", PLUGIN_FILE)


def ensure_plugin():
    """Load the undo-command plug-in once. Returns False if it cannot be loaded.

    A refusal (Maya's untrusted plug-in warning > Deny) is remembered for the session:
    asking again would reopen that dialog at every slider or button.
    """
    if _STATE["plugin"] is not None:
        return _STATE["plugin"]
    try:
        if not cmds.pluginInfo(PLUGIN_FILE, query=True, loaded=True):
            cmds.loadPlugin(plain_paths.plugin(plugin_path()), quiet=True)
        _STATE["plugin"] = bool(hasattr(cmds, CMD) or cmds.pluginInfo(PLUGIN_FILE, query=True, loaded=True))
        if not _STATE["plugin"]:
            cmds.warning("BONE2CTRL: slider undo tracking is off until Maya is restarted "
                         "(the plug-in was not loaded). Everything else works.")
    except Exception as exc:  # pragma: no cover - only when Maya refuses the plug-in
        cmds.warning("BONE2CTRL: slider undo tracking is off ({})".format(exc))
        _STATE["plugin"] = False
    return _STATE["plugin"]


def is_restoring():
    return _STATE["restoring"]


def record(widget, old, new, live=False):
    """Put one UI value change on Maya's undo queue (call inside the same undo chunk
    as the scene change it caused, if any)."""
    if _STATE["restoring"] or old is None or new is None:
        return
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        if abs(float(old) - float(new)) < 1e-12:
            return
    elif old == new:
        return
    if not cmds.undoInfo(query=True, state=True):
        return  # undo is off (e.g. during a drag): nothing to attach to
    if not ensure_plugin():
        return
    token = next(_COUNTER)
    _RECORDS[token] = (weakref.ref(widget), copy.deepcopy(old), copy.deepcopy(new), bool(live))
    if len(_RECORDS) > _MAX_RECORDS:
        for key in sorted(_RECORDS)[: len(_RECORDS) - _MAX_RECORDS]:
            _RECORDS.pop(key, None)
    try:
        getattr(cmds, CMD)(token)
    except Exception:
        _RECORDS.pop(token, None)


def _restore_live(widget, value):
    from .qt_compat import is_valid

    if not is_valid(widget):
        return
    state = False
    try:
        state = cmds.undoInfo(query=True, state=True)
        if state:
            cmds.undoInfo(stateWithoutFlush=False)  # keep the redo stack intact
    except Exception:
        state = False
    _STATE["restoring"] = True
    try:
        widget._kallos_restore(value)
    except Exception as exc:
        cmds.warning("BONE2CTRL: could not restore a value ({})".format(exc))
    finally:
        _STATE["restoring"] = False
        if state:
            try:
                cmds.undoInfo(stateWithoutFlush=True)
            except Exception:
                pass


def apply(token, which):
    """Called by the plug-in command: which = 'old' (undo) or 'new' (redo)."""
    rec = _RECORDS.get(int(token))
    if rec is None:
        return
    widget = rec[0]()
    if widget is None:
        return
    value = copy.deepcopy(rec[1] if which == "old" else rec[2])
    if rec[3]:
        # Re-apply after Maya has finished the undo / redo (changing the undo state from
        # inside undoIt is not allowed).
        try:
            from .qt_compat import QtCore

            QtCore.QTimer.singleShot(0, lambda w=widget, v=value: _restore_live(w, v))
        except Exception:
            pass
        return
    try:
        from .qt_compat import is_valid

        if not is_valid(widget):
            return
        _STATE["restoring"] = True
        widget._kallos_restore(value)
    except Exception:
        pass
    finally:
        _STATE["restoring"] = False


# The plug-in looks the module up by this name.
sys.modules["kallos_ui_undo_bridge"] = sys.modules[__name__]


class UndoWatcher(object):
    """Calls `fn` shortly after Maya's undo / redo, once for a quick series of them."""

    def __init__(self, parent, fn):
        import maya.api.OpenMaya as om
        from .qt_compat import QtCore

        self._om = om
        self._timer = QtCore.QTimer(parent)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(fn)
        self._ids = [om.MEventMessage.addEventCallback(e, self._hit) for e in ("Undo", "Redo")]

    def _hit(self, *_args):
        try:
            self._timer.start()
        except RuntimeError:
            self.stop()  # the window is gone

    def stop(self):
        ids, self._ids = self._ids, []
        for i in ids:
            self._om.MMessage.removeCallback(i)


class UndoChunk(object):
    """`with UndoChunk('name'):` groups everything inside into one Ctrl+Z."""

    def __init__(self, name="BONE2CTRL"):
        self.name = name
        self.opened = False

    def __enter__(self):
        if cmds.undoInfo(query=True, state=True):
            cmds.undoInfo(openChunk=True, chunkName=self.name)
            self.opened = True
        return self

    def __exit__(self, *_exc):
        if self.opened:
            cmds.undoInfo(closeChunk=True)
        return False


def install_shortcuts(window):
    """Ctrl+Z = undo, Ctrl+Y / Ctrl+Shift+Z = redo while a BONE2CTRL window has focus.

    Text fields keep their own text undo while you are typing; BONE2CTRL spin boxes hand
    Ctrl+Z / Ctrl+Y to Maya (see ui_style.NoWheel*SpinBox)."""
    from .qt_compat import QShortcut, QtCore, QtGui, QtWidgets, qt_enum

    def _finish_typing():
        box = QtWidgets.QApplication.focusWidget()
        if isinstance(box, QtWidgets.QAbstractSpinBox):
            box.interpretText()  # a number that is still being typed is the change to undo

    def _undo():
        _finish_typing()
        try:
            cmds.undo()
        except RuntimeError as exc:
            cmds.warning(str(exc))

    def _redo():
        try:
            cmds.redo()
        except RuntimeError as exc:
            cmds.warning(str(exc))

    shortcuts = []
    for seq, fn in (("Ctrl+Z", _undo), ("Ctrl+Y", _redo), ("Ctrl+Shift+Z", _redo)):
        sc = QShortcut(QtGui.QKeySequence(seq), window)
        sc.setContext(qt_enum(QtCore.Qt, "ShortcutContext", "WindowShortcut"))
        sc.activated.connect(fn)
        shortcuts.append(sc)
    window._kallos_undo_shortcuts = shortcuts
    return shortcuts


def is_undo_redo_key(event):
    from .qt_compat import QtCore, QtGui, qt_enum

    ctrl = bool(event.modifiers() & qt_enum(QtCore.Qt, "KeyboardModifier", "ControlModifier"))
    return (event.matches(qt_enum(QtGui.QKeySequence, "StandardKey", "Undo"))
            or event.matches(qt_enum(QtGui.QKeySequence, "StandardKey", "Redo"))
            or (ctrl and event.key() in (
                qt_enum(QtCore.Qt, "Key", "Key_Z"),
                qt_enum(QtCore.Qt, "Key", "Key_Y"),
            )))
