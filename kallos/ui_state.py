# -*- coding: utf-8 -*-
"""Every input of a page: undo / redo and 'Reset to defaults'.

ui_undo puts ONE value change on Maya's undo queue. InputTracker does that for whole
groups of inputs (check boxes, lists, number and text fields, colors, captured nodes ...):

  - an input the user changes is recorded together with the scene change it causes;
  - `with tracker.batch():` around a button makes everything the button does (scene and
    fields) one Ctrl+Z;
  - `reset(page)` puts the inputs of one page back to their defaults, also as one Ctrl+Z.

Undo puts the inputs back without running their scene actions again: those were recorded
in the same undo step, so Maya has already reverted them.
"""

from contextlib import contextmanager

from .qt_compat import QtCore, QtWidgets

from . import ui_undo


class _Input(object):
    __slots__ = ("page", "get", "put", "default", "reset", "signal")

    def __init__(self, page, get, put, default, reset, signal):
        self.page, self.get, self.put = page, get, put
        self.default, self.reset, self.signal = default, reset, signal


class InputTracker(QtCore.QObject):
    def __init__(self, parent=None, on_restore=None):
        super().__init__(parent)
        self._inputs = {}
        self._last = {}
        self._depth = 0
        self._muted = 0
        self._on_restore = on_restore

    # -- registration ---------------------------------------------------------------
    def add(self, page, key, get, put, default=None, reset=True, signal=False):
        """signal=True: `changed()` is called for this input when the user edits it.
        The others are only recorded by batch()."""
        self._inputs[key] = _Input(page, get, put, get() if default is None else default, reset, signal)
        if signal:
            self._last[key] = get()

    def track(self, page, key, w, after=None, default=None, reset=True):
        """Register a standard Qt input. `after()` runs inside the undo step of a change."""
        W = QtWidgets

        def hit(*_args):
            self.changed(after)

        if isinstance(w, W.QComboBox):
            self.add(page, key, w.currentIndex, w.setCurrentIndex, default, reset, True)
            w.currentIndexChanged.connect(hit)
        elif isinstance(w, W.QAbstractButton):
            self.add(page, key, w.isChecked, w.setChecked, default, reset, True)
            w.toggled.connect(hit)
        elif isinstance(w, W.QAbstractSpinBox):
            w.setKeyboardTracking(False)  # a typed number is one change, not one per key
            self.add(page, key, w.value, w.setValue, default, reset, True)
            w.valueChanged.connect(hit)
        elif isinstance(w, W.QLineEdit):
            self.add(page, key, w.text, w.setText, default, reset, True)
            w.editingFinished.connect(hit)

            def set_by_code(text):
                if not w.isModified() and not self._depth:
                    self._last[key] = text

            w.textChanged.connect(set_by_code)
        else:
            raise TypeError(type(w).__name__)

    def track_radios(self, page, key, radios):
        def index():
            return next((i for i, r in enumerate(radios) if r.isChecked()), 0)

        self.add(page, key, index, lambda i: radios[i].setChecked(True), signal=True)
        for r in radios:
            r.toggled.connect(lambda on: self.changed() if on else None)

    def discover(self, page, root, skip=(), defaults=None, no_reset=()):
        """Register every input below `root`, except the widgets in `skip`."""
        from .ui_style import FloatSliderRow

        W = QtWidgets
        defaults = defaults or {}
        kinds = (FloatSliderRow, W.QComboBox, W.QCheckBox, W.QAbstractSpinBox, W.QLineEdit)
        for i, w in enumerate(root.findChildren(W.QWidget)):
            if not isinstance(w, kinds) or w in skip or (isinstance(w, W.QLineEdit) and w.isReadOnly()):
                continue
            p, inner = w.parentWidget(), False
            while p is not None and p is not root and not inner:
                inner = isinstance(p, kinds)  # the editor inside a spin box, slider row or list
                p = p.parentWidget()
            if inner:
                continue
            key, default, reset = "{}:{}".format(page, i), defaults.get(w), w not in no_reset
            if isinstance(w, FloatSliderRow):  # records its own drags
                self.add(page, key, w.value, lambda v, _w=w: _w.setValue(v, silent=True), default, reset)
            else:
                self.track(page, key, w, default=default, reset=reset)

    # -- recording --------------------------------------------------------------------
    def _capture(self, signal_only=False):
        return {k: i.get() for k, i in self._inputs.items() if i.signal or not signal_only}

    def _record(self, old, new):
        keys = [k for k in new if k in old and old[k] != new[k]]
        if keys:
            ui_undo.record(self, {k: old[k] for k in keys}, {k: new[k] for k in keys})
        self._last.update({k: v for k, v in new.items() if self._inputs[k].signal})

    def changed(self, after=None):
        """The user changed an input: one undo step with the scene change of `after()`."""
        if self._muted or ui_undo.is_restoring():
            return
        if self._depth:
            if after:
                after()
            return
        self._depth += 1
        try:
            with ui_undo.UndoChunk("BONE2CTRL input"):
                try:
                    if after:
                        after()
                finally:
                    self._record(dict(self._last), self._capture(True))
        finally:
            self._depth -= 1

    @contextmanager
    def batch(self, name="BONE2CTRL"):
        """Everything inside (scene + inputs) is one Ctrl+Z."""
        if self._depth:
            yield
            return
        old = self._capture()
        self._depth += 1
        try:
            with ui_undo.UndoChunk(name):
                try:
                    yield
                finally:
                    self._record(old, self._capture())
        finally:
            self._depth -= 1

    @contextmanager
    def quiet(self):
        """Values set by the tool itself (scene scan, start-up): not an undo step."""
        self._muted += 1
        try:
            yield
        finally:
            self._muted -= 1
            if not self._depth:
                self._last.update(self._capture(True))

    # -- restoring ---------------------------------------------------------------------
    def _kallos_restore(self, values):
        with self.quiet():
            for key, value in values.items():
                if key in self._inputs:
                    self._inputs[key].put(value)
        if self._on_restore:
            QtCore.QTimer.singleShot(0, self._on_restore)

    def reset(self, page, after=None):
        """Put the inputs of `page` back to their defaults. The scene is not touched,
        except by `after()` (e.g. a running preview that has to follow)."""
        with self.batch("BONE2CTRL reset to defaults"):
            with self.quiet():
                for i in self._inputs.values():
                    if i.page == page and i.reset and i.get() != i.default:
                        i.put(i.default)
            if after:
                after()
