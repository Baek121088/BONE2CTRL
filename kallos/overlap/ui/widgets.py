"""Maya 2022-2027 native-styled PySide2/PySide6 widgets with strict mouse-wheel protection.

All numeric inputs (Slider, SpinBox, DoubleSpinBox) and ComboBoxes ignore wheel
events so scrolling the mouse wheel anywhere over the UI smoothly scrolls the
parent QScrollArea without ever accidentally changing parameter values.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from ...qt_compat import QtCore, QtGui, QtWidgets, event_pos, qt_enum

from ..core.math_utils import FalloffRamp
from .theme import TOKENS


# ---------------------------------------------------------------------------
# Wheel-Safe Input Controls (Wheel ALWAYS scrolls UI, NEVER edits values!)
# ---------------------------------------------------------------------------


try:  # BONE2CTRL: slider values follow Maya's Ctrl+Z / Ctrl+Y
    from ... import ui_undo as _kallos_undo
    from ... import ui_style as _kallos_style
except Exception:  # standalone use outside BONE2CTRL
    _kallos_undo = None
    _kallos_style = None

class NoWheelEventFilter(QtCore.QObject):
    """Blocks mouse wheel edits on numeric/combo controls and forwards scroll to parent QScrollArea."""

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if event.type() == qt_enum(QtCore.QEvent, "Type", "Wheel"):
            event.ignore()
            if isinstance(watched, QtWidgets.QWidget):
                p = watched.parentWidget()
                while p is not None:
                    if isinstance(p, QtWidgets.QScrollArea):
                        QtWidgets.QApplication.sendEvent(p.viewport(), event)
                        break
                    p = p.parentWidget()
            return True
        return super().eventFilter(watched, event)


class NoWheelSlider(QtWidgets.QSlider):
    def __init__(self, orientation: QtCore.Qt.Orientation, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(orientation, parent)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        event.ignore()


class NoWheelSpinBox(QtWidgets.QSpinBox):
    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        event.ignore()

    def event(self, event: QtCore.QEvent) -> bool:
        if _kallos_style is not None and _kallos_style._pass_undo_keys_to_maya(self, event):
            return False
        return super().event(event)


class NoWheelDoubleSpinBox(QtWidgets.QDoubleSpinBox):
    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        event.ignore()

    def event(self, event: QtCore.QEvent) -> bool:
        if _kallos_style is not None and _kallos_style._pass_undo_keys_to_maya(self, event):
            return False
        return super().event(event)


class NoWheelComboBox(QtWidgets.QComboBox):
    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        event.ignore()


def install_no_wheel_guard(root: QtWidgets.QWidget) -> NoWheelEventFilter:
    """Install wheel protection recursively on every slider/spinbox/combobox under `root`."""
    flt = NoWheelEventFilter(root)
    types_to_guard = (
        QtWidgets.QAbstractSlider,
        QtWidgets.QAbstractSpinBox,
        QtWidgets.QComboBox,
    )
    for child in root.findChildren(QtWidgets.QWidget):
        # Never block QScrollBar itself (QScrollBar inherits QAbstractSlider!)
        if isinstance(child, QtWidgets.QScrollBar):
            continue
        if isinstance(child, types_to_guard):
            child.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))
            child.installEventFilter(flt)
    return flt


# ---------------------------------------------------------------------------
# Maya-Native Collapsible Frame Box & Mode Selector
# ---------------------------------------------------------------------------

class MayaFrameBox(QtWidgets.QWidget):
    """Authentic Maya `frameLayout`-style collapsible section bar."""

    def __init__(
        self,
        title: str = "",
        collapsed: bool = False,
        parent: Optional[QtWidgets.QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._collapsed = collapsed

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header_btn = QtWidgets.QPushButton(self)
        self.header_btn.setProperty("mayaFrameHeader", True)
        self.header_btn.setCheckable(True)
        self.header_btn.setChecked(not collapsed)
        self.header_btn.clicked.connect(self._on_toggled)

        self.body_frame = QtWidgets.QFrame(self)
        self.body_frame.setProperty("card", True)
        self.body_layout = QtWidgets.QVBoxLayout(self.body_frame)
        self.body_layout.setContentsMargins(6, 5, 6, 5)
        self.body_layout.setSpacing(4)
        self.body_frame.setVisible(not collapsed)

        outer.addWidget(self.header_btn)
        outer.addWidget(self.body_frame)
        self.setTitle(title)

    def setTitle(self, title: str) -> None:
        self._title = title
        arrow = "▼" if not self._collapsed else "▶"
        self.header_btn.setText(f"{arrow}  {title}")

    def setCollapsed(self, collapsed: bool) -> None:
        self._collapsed = bool(collapsed)
        self.header_btn.setChecked(not self._collapsed)
        self.body_frame.setVisible(not self._collapsed)
        self.setTitle(self._title)

    def _on_toggled(self, checked: bool) -> None:
        self._collapsed = not checked
        self.body_frame.setVisible(checked)
        self.setTitle(self._title)


class ModeSelectorBar(QtWidgets.QWidget):
    """Friendly segmented mode switcher (Overlap / Physics / Key Offset)."""

    modeChanged = QtCore.Signal(str)

    def __init__(self, keys: Sequence[str], parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._keys = list(keys)
        self._current = self._keys[0] if self._keys else ""
        self._buttons: Dict[str, QtWidgets.QPushButton] = {}
        self._group = QtWidgets.QButtonGroup(self)
        self._group.setExclusive(True)

        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)

        for key in self._keys:
            btn = QtWidgets.QPushButton(key, self)
            btn.setCheckable(True)
            btn.setProperty("modePill", True)
            btn.setMinimumHeight(26)
            btn.clicked.connect(lambda _=False, k=key: self._select(k, emit=True))
            self._group.addButton(btn)
            self._buttons[key] = btn
            lay.addWidget(btn, 1)

        if self._current:
            self._select(self._current, emit=False)

    def set_labels(self, label_map: Dict[str, str], tooltip_map: Optional[Dict[str, str]] = None) -> None:
        for k, btn in self._buttons.items():
            if k in label_map:
                btn.setText(label_map[k])
            if tooltip_map and k in tooltip_map:
                btn.setToolTip(tooltip_map[k])

    def current_mode(self) -> str:
        return self._current

    def set_mode(self, key: str, emit: bool = False) -> None:
        if key in self._buttons:
            self._select(key, emit=emit)

    def _select(self, key: str, emit: bool) -> None:
        self._current = key
        for k, btn in self._buttons.items():
            active = k == key
            btn.setChecked(active)
            btn.setProperty("modeActive", active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if emit:
            self.modeChanged.emit(key)


# ---------------------------------------------------------------------------
# Classic Maya Attribute-Editor Slider Row (Wheel-Safe!)
# ---------------------------------------------------------------------------

class SliderSpinRow(QtWidgets.QWidget):
    """Maya Attribute Editor row: right-aligned label + wheel-safe spinbox + wheel-safe slider."""

    valueChanged = QtCore.Signal(float)

    def __init__(
        self,
        label: str,
        minimum: float,
        maximum: float,
        default: float,
        step: float = 0.01,
        decimals: int = 2,
        is_int: bool = False,
        tooltip: str = "",
        parent: Optional[QtWidgets.QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._min = float(minimum)
        self._max = float(maximum)
        self._default = float(default)
        self._is_int = is_int
        self._slider_scale = 1 if is_int else int(round(1.0 / max(step, 1e-4)))
        self._slider_scale = max(1, min(1000, self._slider_scale))
        self._updating = False
        self._drag_start: Optional[float] = None
        self._committed = float(default)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 1, 0, 1)
        layout.setSpacing(5)

        self.label = QtWidgets.QLabel(label, self)
        self.label.setAlignment(
            qt_enum(QtCore.Qt, "AlignmentFlag", "AlignRight")
            | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter")
        )
        self.label.setFixedWidth(104)
        self.label.installEventFilter(self)

        if is_int:
            self.spin: QtWidgets.QAbstractSpinBox = NoWheelSpinBox(self)
            self.spin.setRange(int(self._min), int(self._max))
            self.spin.setSingleStep(max(1, int(step)))
            self.spin.valueChanged.connect(self._on_spin_changed)
        else:
            self.spin = NoWheelDoubleSpinBox(self)
            self.spin.setRange(self._min, self._max)
            self.spin.setDecimals(decimals)
            self.spin.setSingleStep(step)
            self.spin.valueChanged.connect(self._on_spin_changed)

        self.spin.setButtonSymbols(qt_enum(QtWidgets.QAbstractSpinBox, "ButtonSymbols", "NoButtons"))
        self.spin.setFixedWidth(48)
        self.spin.setKeyboardTracking(False)  # a typed number is one undo step, not one per key

        self.slider = NoWheelSlider(qt_enum(QtCore.Qt, "Orientation", "Horizontal"), self)
        self.slider.setRange(int(round(self._min * self._slider_scale)), int(round(self._max * self._slider_scale)))
        self.slider.setMinimumWidth(60)
        self.slider.setSizePolicy(
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Expanding"),
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
        )
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.slider.sliderPressed.connect(self._on_slider_pressed)
        self.slider.sliderReleased.connect(self._on_slider_released)

        layout.addWidget(self.label)
        layout.addWidget(self.spin)
        layout.addWidget(self.slider, 1)

        self.set_tooltip(tooltip)
        self.set_value(default, emit=False)

    def set_tooltip(self, tip: str) -> None:
        base = f"{tip}\n(더블클릭: 기본값 {self._default} 복원)" if tip else f"더블클릭: 기본값 {self._default} 복원"
        self.label.setToolTip(base)
        self.slider.setToolTip(tip)
        self.spin.setToolTip(tip)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if watched is self.label and event.type() == qt_enum(QtCore.QEvent, "Type", "MouseButtonDblClick"):
            self.set_value(self._default, emit=False)
            self._commit(self.value())
            return True
        return super().eventFilter(watched, event)

    def set_label(self, text: str) -> None:
        self.label.setText(text)

    def value(self) -> float:
        return float(self.spin.value())

    def set_value(self, val: float, emit: bool = False) -> None:
        clamped = max(self._min, min(self._max, float(val)))
        self._updating = True
        try:
            if self._is_int:
                self.spin.setValue(int(round(clamped)))
            else:
                self.spin.setValue(clamped)
            self.slider.setValue(int(round(clamped * self._slider_scale)))
        finally:
            self._updating = False
        self._committed = self.value()
        if emit:
            self.valueChanged.emit(self.value())

    # -- BONE2CTRL undo / redo -------------------------------------------------------
    def _commit(self, new_value: float) -> None:
        """Emit the value as ONE Maya undo step that also restores this slider."""
        old = self._committed
        self._committed = float(new_value)
        if _kallos_undo is None:
            self.valueChanged.emit(float(new_value))
            return
        with _kallos_undo.UndoChunk("BONE2CTRL Overlap slider"):
            self.valueChanged.emit(float(new_value))
            _kallos_undo.record(self, old, new_value)

    def _kallos_restore(self, value: float) -> None:
        # Maya has already reverted a running preview; the signal only updates the linked slider
        self._drag_start = None
        self.set_value(value, emit=True)

    def _on_slider_pressed(self) -> None:
        if _kallos_style is not None:
            _kallos_style.resume_undo()
            self._drag_start = self.value()
            _kallos_style.suspend_undo()

    def _on_slider_released(self) -> None:
        start, self._drag_start = self._drag_start, None
        if start is None:
            return
        final = self.value()
        changed = abs(final - start) > 1e-9
        try:
            if changed:
                self.set_value(start, emit=True)  # put the tool back to the start value, unrecorded
        finally:
            _kallos_style.resume_undo()
        if changed:
            self.set_value(final)
            self._committed = start
            self._commit(final)

    def hideEvent(self, event) -> None:
        if self._drag_start is not None and _kallos_style is not None:
            self._drag_start = None
            _kallos_style.resume_undo()
        super().hideEvent(event)

    def _on_slider_changed(self, raw: int) -> None:
        if self._updating:
            return
        val = float(raw) / float(self._slider_scale)
        self._updating = True
        try:
            if self._is_int:
                self.spin.setValue(int(round(val)))
            else:
                self.spin.setValue(val)
        finally:
            self._updating = False
        if self._drag_start is not None or self.slider.isSliderDown():
            self.valueChanged.emit(self.value())  # live while dragging (undo suspended)
        else:
            self._commit(self.value())

    def _on_spin_changed(self, val) -> None:
        if self._updating:
            return
        fval = float(val)
        self._updating = True
        try:
            self.slider.setValue(int(round(fval * self._slider_scale)))
        finally:
            self._updating = False
        self._commit(fval)


# ---------------------------------------------------------------------------
# Maya Attribute-Editor Ramp Widget
# ---------------------------------------------------------------------------

class FalloffRampWidget(QtWidgets.QWidget):
    """Maya Attribute-Editor-style interactive Ramp widget (Root 0 -> Tip 1)."""

    rampChanged = QtCore.Signal(list)

    def __init__(
        self,
        points: Optional[Sequence[Sequence[float]]] = None,
        parent: Optional[QtWidgets.QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumHeight(96)
        self.setMaximumHeight(124)
        self.setMouseTracking(True)
        self.setCursor(qt_enum(QtCore.Qt, "CursorShape", "CrossCursor"))

        self._pad_l = 12
        self._pad_r = 12
        self._pad_t = 9
        self._pad_b = 18

        self._points: List[List[float]] = []
        self._drag_idx: int = -1
        self._hover_idx: int = -1
        self._drag_start: Optional[List[List[float]]] = None
        self.set_points(points or [[0.0, 0.35], [0.35, 0.52], [0.7, 0.80], [1.0, 1.0]], emit=False)

    def points(self) -> List[List[float]]:
        return [[round(p[0], 4), round(p[1], 4)] for p in self._points]

    def set_points(self, pts: Sequence[Sequence[float]], emit: bool = True) -> None:
        cleaned = sorted(
            [[max(0.0, min(1.0, float(p[0]))), max(0.0, min(1.0, float(p[1])))] for p in pts if len(p) >= 2],
            key=lambda p: p[0],
        )
        if len(cleaned) < 2:
            cleaned = [[0.0, 0.35], [1.0, 1.0]]
        cleaned[0][0] = 0.0
        cleaned[-1][0] = 1.0
        self._points = cleaned
        self._drag_idx = -1
        self.update()
        if emit:
            self.rampChanged.emit(self.points())

    # -- BONE2CTRL undo / redo -------------------------------------------------------
    def commit_points(self, pts: Sequence[Sequence[float]], old: Optional[List[List[float]]] = None) -> None:
        """Show `pts` as ONE Maya undo step that also restores the curve."""
        old = self.points() if old is None else old
        self.set_points(pts, emit=False)
        if _kallos_undo is None:
            self.rampChanged.emit(self.points())
            return
        with _kallos_undo.UndoChunk("BONE2CTRL Overlap falloff curve"):
            self.rampChanged.emit(self.points())
            _kallos_undo.record(self, old, self.points())

    def _kallos_restore(self, pts: Sequence[Sequence[float]]) -> None:
        self.set_points(pts, emit=True)

    def _begin_drag(self) -> None:
        self._drag_start = self.points()
        if _kallos_style is not None:
            _kallos_style.resume_undo()
            _kallos_style.suspend_undo()

    def _end_drag(self) -> None:
        """The whole drag (with the point it may have added) is one undo step."""
        start, self._drag_start = self._drag_start, None
        if start is None:
            return
        final = self.points()
        try:
            if final != start:
                self.set_points(start, emit=True)  # back to the start, unrecorded
        finally:
            if _kallos_style is not None:
                _kallos_style.resume_undo()
        if final != start:
            self.commit_points(final, start)

    def hideEvent(self, event) -> None:
        self._end_drag()
        super().hideEvent(event)

    def _canvas_rect(self) -> QtCore.QRectF:
        w = max(20.0, float(self.width() - self._pad_l - self._pad_r))
        h = max(20.0, float(self.height() - self._pad_t - self._pad_b))
        return QtCore.QRectF(float(self._pad_l), float(self._pad_t), w, h)

    def _uv_to_px(self, u: float, v: float) -> QtCore.QPointF:
        r = self._canvas_rect()
        return QtCore.QPointF(r.left() + u * r.width(), r.bottom() - v * r.height())

    def _px_to_uv(self, pos: QtCore.QPointF) -> Tuple[float, float]:
        r = self._canvas_rect()
        u = max(0.0, min(1.0, (pos.x() - r.left()) / max(1.0, r.width())))
        v = max(0.0, min(1.0, (r.bottom() - pos.y()) / max(1.0, r.height())))
        return u, v

    def _hit_test(self, pos: QtCore.QPointF, radius_px: float = 10.0) -> int:
        best_idx = -1
        best_d2 = radius_px * radius_px
        for idx, (u, v) in enumerate(self._points):
            pt = self._uv_to_px(u, v)
            dx = pt.x() - pos.x()
            dy = pt.y() - pos.y()
            d2 = dx * dx + dy * dy
            if d2 <= best_d2:
                best_d2 = d2
                best_idx = idx
        return best_idx

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        # Let scroll wheel scroll the panel cleanly
        event.ignore()

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        pos = event_pos(event)
        hit = self._hit_test(pos)

        if event.button() == qt_enum(QtCore.Qt, "MouseButton", "RightButton"):
            if 0 < hit < len(self._points) - 1:
                self._end_drag()
                self._hover_idx = -1
                self.commit_points([p for i, p in enumerate(self.points()) if i != hit])
            return

        if event.button() == qt_enum(QtCore.Qt, "MouseButton", "LeftButton"):
            self._begin_drag()
            if hit != -1:
                self._drag_idx = hit
            else:
                u, v = self._px_to_uv(pos)
                u = max(0.02, min(0.98, u))
                self._points.append([u, v])
                self._points.sort(key=lambda p: p[0])
                self._drag_idx = next(
                    i for i, p in enumerate(self._points) if abs(p[0] - u) < 1e-6 and abs(p[1] - v) < 1e-6
                )
                self.rampChanged.emit(self.points())
            self.update()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        pos = event_pos(event)
        if self._drag_idx != -1:
            u, v = self._px_to_uv(pos)
            if self._drag_idx == 0:
                u = 0.0
            elif self._drag_idx == len(self._points) - 1:
                u = 1.0
            else:
                left_x = self._points[self._drag_idx - 1][0] + 0.02
                right_x = self._points[self._drag_idx + 1][0] - 0.02
                u = max(left_x, min(right_x, u))
            self._points[self._drag_idx] = [u, v]
            self.update()
            self.rampChanged.emit(self.points())
        else:
            hit = self._hit_test(pos)
            if hit != self._hover_idx:
                self._hover_idx = hit
                self.setCursor(
                    qt_enum(QtCore.Qt, "CursorShape", "OpenHandCursor")
                    if hit != -1
                    else qt_enum(QtCore.Qt, "CursorShape", "CrossCursor")
                )
                self.update()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() != qt_enum(QtCore.Qt, "MouseButton", "LeftButton"):
            return
        self._drag_idx = -1
        self._end_drag()
        self.update()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)

        rect = self.rect()
        canvas = self._canvas_rect()

        painter.setPen(QtGui.QPen(QtGui.QColor("#222222"), 1.0))
        painter.setBrush(QtGui.QColor(TOKENS["bg_input"]))
        painter.drawRect(rect.adjusted(0, 0, -1, -1))

        grid_pen = QtGui.QPen(QtGui.QColor("#3A3A3A"), 1.0)
        painter.setPen(grid_pen)
        for step in (0.25, 0.5, 0.75):
            gx = canvas.left() + canvas.width() * step
            gy = canvas.top() + canvas.height() * step
            painter.drawLine(QtCore.QPointF(gx, canvas.top()), QtCore.QPointF(gx, canvas.bottom()))
            painter.drawLine(QtCore.QPointF(canvas.left(), gy), QtCore.QPointF(canvas.right(), gy))

        painter.setPen(QtGui.QColor(TOKENS["text_muted"]))
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)
        painter.drawText(
            QtCore.QRectF(canvas.left(), canvas.bottom() + 2, 60, 14),
            qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft")
            | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            "Root (0.0)",
        )
        painter.drawText(
            QtCore.QRectF(canvas.right() - 60, canvas.bottom() + 2, 60, 14),
            qt_enum(QtCore.Qt, "AlignmentFlag", "AlignRight")
            | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            "Tip (1.0)",
        )

        ramp = FalloffRamp([(p[0], p[1]) for p in self._points])
        samples = 64
        curve_path = QtGui.QPainterPath()
        fill_path = QtGui.QPainterPath()

        p0 = self._uv_to_px(0.0, ramp.evaluate(0.0))
        curve_path.moveTo(p0)
        fill_path.moveTo(QtCore.QPointF(canvas.left(), canvas.bottom()))
        fill_path.lineTo(p0)

        for i in range(1, samples + 1):
            u = i / float(samples)
            pt = self._uv_to_px(u, ramp.evaluate(u))
            curve_path.lineTo(pt)
            fill_path.lineTo(pt)

        fill_path.lineTo(QtCore.QPointF(canvas.right(), canvas.bottom()))
        fill_path.closeSubpath()

        painter.fillPath(fill_path, QtGui.QColor(82, 133, 166, 75))
        painter.setPen(QtGui.QPen(QtGui.QColor(TOKENS["accent_curve"]), 1.8))
        painter.setBrush(qt_enum(QtCore.Qt, "BrushStyle", "NoBrush"))
        painter.drawPath(curve_path)

        for idx, (u, v) in enumerate(self._points):
            pt = self._uv_to_px(u, v)
            active = idx == self._drag_idx or idx == self._hover_idx
            r = 4.6 if active else 3.6
            painter.setPen(QtGui.QPen(QtGui.QColor("#1A1A1A"), 1.3))
            painter.setBrush(
                QtGui.QColor(TOKENS["accent_live"]) if active else QtGui.QColor("#DFDFDF")
            )
            painter.drawEllipse(pt, r, r)

        if self._drag_idx != -1:
            u, v = self._points[self._drag_idx]
            painter.setPen(QtGui.QColor(TOKENS["text_primary"]))
            painter.drawText(
                QtCore.QRectF(canvas.left() + 4, canvas.top() + 2, 120, 15),
                qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft")
                | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                f"pos={u:.2f}  val={v:.2f}",
            )


class WrapLabel(QtWidgets.QLabel):
    """A word-wrapped label that always gets the height its lines need, also inside nested boxes."""

    def __init__(self, text: str = "", parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)

    def setText(self, text: str) -> None:
        super().setText(text)
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        height = max(0, self.heightForWidth(self.width()))
        if height != self.minimumHeight():
            self.setMinimumHeight(height)


class StatusBanner(QtWidgets.QFrame):
    """Maya-style compact status bar with progress bar."""

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("card", True)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(3)

        top = QtWidgets.QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)

        self.icon_label = QtWidgets.QLabel("●", self)
        self.icon_label.setFixedWidth(12)
        self.text_label = WrapLabel("", self)

        top.addWidget(self.icon_label)
        top.addWidget(self.text_label, 1)

        self.progress = QtWidgets.QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)

        layout.addLayout(top)
        layout.addWidget(self.progress)

    def set_status(self, message: str, level: str = "info") -> None:
        styles = {
            "info": ("●", TOKENS["accent_primary"]),
            "success": ("✓", TOKENS["accent_success"]),
            "live": ("▶", TOKENS["accent_live"]),
            "error": ("✕", TOKENS["accent_danger"]),
        }
        glyph, color = styles.get(level, styles["info"])
        self.icon_label.setText(glyph)
        self.icon_label.setStyleSheet(f"color: {color}; font-weight: 700;")
        self.text_label.setText(message)

    def set_progress(self, fraction: Optional[float]) -> None:
        if fraction is None:
            self.progress.setVisible(False)
            self.progress.setValue(0)
        else:
            self.progress.setVisible(True)
            self.progress.setValue(max(0, min(100, int(round(fraction * 100.0)))))
            QtWidgets.QApplication.processEvents()
