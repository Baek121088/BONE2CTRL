"""Interactive Section-Aware Picker Canvas with Opacity Control, Zoom, Pan, and F-key Framing."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Set, Tuple

from kallos.qt_compat import (
    QtCore,
    QtGui,
    QtWidgets,
    event_global_pos,
    event_pos,
    enum_int,
    exec_qt,
    qt_enum,
    text_width,
)

from kallos import ui_scale
from kallos.picker.i18n import t

from kallos.picker.core.layout import FEET
from kallos.picker.core.models import (
    BackgroundLayer,
    PickerButtonData,
    PresetDefinition,
    PresetPageData,
    PresetSlotDefinition,
    generate_button_id,
)
from kallos.picker.core.presets import _body_xy, resolve_resource_path
from kallos.picker.ui.shapes import build_shape_path, paint_shape_accent


MIN_ZOOM = 0.55
MAX_ZOOM = 4.50
# Where the text goes when the middle of a shape is not the middle of its box, in parts of the width and height
_TEXT_AT = {"hand_ik_r": (0.0, 0.10), "hand_ik_l": (0.0, 0.10), "toe_arc_l": (-0.17, -0.40), "toe_arc_r": (0.17, -0.40),
            "ball_pad": (0.0, -0.07), "heel_cup": (0.0, 0.08), "foot_edge_l": (-0.10, 0.0), "foot_edge_r": (0.10, 0.0)}


def _fit(font: QtGui.QFont, text: str, width: float) -> QtGui.QFont:
    """A label that is a little too long gets smaller letters rather than an ellipsis."""
    size = font.pixelSize()
    while size > 7 and text_width(QtGui.QFontMetrics(font), text) > width:
        size -= 1
        font.setPixelSize(size)
    return font
_NOTHING = {"hands": "This character has no hand controllers.", FEET: "This character has no controllers of its own for "
            "the heel, ball or toes."}


def _contrast_text_color(bg_hex: str) -> QtGui.QColor:
    """Choose crisp dark or light label text based on button luminance."""
    c = QtGui.QColor(bg_hex)
    if not c.isValid():
        return QtGui.QColor("#FFFFFF")
    luminance = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return QtGui.QColor("#151515") if luminance > 152 else QtGui.QColor("#F8F8F8")


def _clamp(val: float, lo: float = 0.015, hi: float = 0.985) -> float:
    return max(lo, min(hi, val))


def _rotate_point(dx: float, dy: float, angle_deg: float) -> Tuple[float, float]:
    rad = math.radians(angle_deg)
    ca = math.cos(rad)
    sa = math.sin(rad)
    return (dx * ca - dy * sa, dx * sa + dy * ca)


def _ui_font(points: float) -> QtGui.QFont:
    """Font sized in pixels like the shapes it labels, so display scaling does not blow the text up."""
    font = QtGui.QFont("Segoe UI")
    font.setPixelSize(max(8, int(round(points * 96.0 / 72.0 * ui_scale.factor()))))
    return font


class PickerCanvas(QtWidgets.QWidget):
    """Custom Qt canvas supporting Body/Hands sections, live opacity, zoom, pan, and F-key framing."""

    selection_triggered = QtCore.Signal(list, str)  # (controls, mode: replace|toggle|add)
    selection_cleared = QtCore.Signal()
    document_modified = QtCore.Signal()
    custom_button_requested = QtCore.Signal(float, float)  # (norm_x, norm_y)
    edit_button_requested = QtCore.Signal(str)  # button_id
    assign_selection_to_button_requested = QtCore.Signal(str)  # button_id
    assign_selection_to_slot_requested = QtCore.Signal(str)  # slot_id
    entered = QtCore.Signal()  # the mouse came to the picker
    limb_mode_toggle_requested = QtCore.Signal(str)  # limb_group: arm_r|arm_l|leg_r|leg_l
    ai_assign_requested = QtCore.Signal()
    zoom_changed = QtCore.Signal(float)
    status_message = QtCore.Signal(str)

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(qt_enum(QtCore.Qt, "FocusPolicy", "StrongFocus"))
        self.setMouseTracking(True)
        self.setMinimumSize(260, 200)  # the figure scales down with the canvas

        self._page: Optional[PresetPageData] = None
        self._preset_def: Optional[PresetDefinition] = None
        self._active_section: str = "body"
        self._pixmap_cache: Dict[Tuple[str, bool], Optional[QtGui.QPixmap]] = {}

        self._show_template_guides: bool = True
        self._button_opacity: float = 0.90  # 0.15 .. 1.00 (vivid by default, user-adjustable)
        self._selected_button_ids: Set[str] = set()
        self._absent: Set[str] = set()
        self._all_absent = False
        self._hovered_button_id: Optional[str] = None
        self._hovered_slot_id: Optional[str] = None

        # Viewport camera (zoom & pan)
        self._zoom: float = 1.0
        self._pan_x: float = 0.0
        self._pan_y: float = 0.0
        self._panning: bool = False
        self._pan_last_pos: Optional[QtCore.QPointF] = None
        self._alt_zooming: bool = False
        self._alt_zoom_anchor: Optional[QtCore.QPointF] = None
        self._alt_zoom_last_x: float = 0.0

        # Drag state for Ctrl + Left Drag moving buttons
        self._dragging_button_id: Optional[str] = None
        self._drag_offset_norm: Tuple[float, float] = (0.0, 0.0)

        # Marquee box selection state
        self._marquee_origin: Optional[QtCore.QPointF] = None
        self._marquee_rect: Optional[QtCore.QRectF] = None

    # ---- Public API ----

    @property
    def zoom(self) -> float:
        return self._zoom

    @property
    def active_section(self) -> str:
        return self._active_section

    @property
    def button_opacity(self) -> float:
        return self._button_opacity

    def set_button_opacity(self, value: float) -> None:
        clamped = max(0.15, min(1.0, float(value)))
        if abs(clamped - self._button_opacity) > 1e-4:
            self._button_opacity = clamped
            self.update()

    def set_page(
        self,
        page: PresetPageData,
        preset_def: Optional[PresetDefinition] = None,
        section: Optional[str] = None,
    ) -> None:
        self._page = page
        self._preset_def = preset_def
        if section is not None:
            self._active_section = section
        self._selected_button_ids.clear()
        self._hovered_button_id = None
        self._hovered_slot_id = None
        self.update()

    def set_active_section(self, section_id: str, reset_camera: bool = True) -> None:
        if section_id == self._active_section and not reset_camera:
            return
        self._active_section = section_id
        self._hovered_button_id = None
        self._hovered_slot_id = None
        if reset_camera:
            self._zoom = 1.0
            self._pan_x = 0.0
            self._pan_y = 0.0
            self.zoom_changed.emit(self._zoom)
        self.update()

    def set_show_template_guides(self, enabled: bool) -> None:
        self._show_template_guides = bool(enabled)
        self.update()

    def show_template_guides(self) -> bool:
        return self._show_template_guides

    def selected_button_ids(self) -> List[str]:
        return list(self._selected_button_ids)

    def _section_buttons(self) -> List[PickerButtonData]:
        if not self._page:
            return []
        rows = self._page.buttons_for_section(self._active_section)
        if self._absent and not self._all_absent:
            rows = [b for b in rows if b.is_custom or b.button_id not in self._absent]
        return rows

    def set_absent(self, button_ids: Set[str], everything: bool) -> None:
        """Buttons whose controllers are not in the scene: not shown, or all faint when it is another scene."""
        if (button_ids, everything) != (self._absent, self._all_absent):
            self._absent, self._all_absent = set(button_ids), everything
            self.update()

    def _display_label_for_item(
        self, label: str, shape: str, limb_group: str
    ) -> str:
        """Show live 'R IK' / 'R FK' on switch badges based on the limb's current display mode."""
        if shape == "switch_badge" and limb_group and self._page:
            mode = self._page.limb_modes.get(limb_group, "ik").upper()
            side_prefix = "R" if limb_group.endswith("_r") else "L"
            return f"{side_prefix} {mode}"
        return label

    def _display_color_for_item(
        self, color: str, shape: str, limb_group: str
    ) -> str:
        if shape == "switch_badge" and limb_group and self._page:
            mode = self._page.limb_modes.get(limb_group, "ik")
            return "#4D9A72" if mode == "fk" else color
        return color

    def set_selected_buttons_by_controls(self, maya_selected_controls: List[str]) -> Optional[str]:
        """Highlight buttons matching Maya selection; returns section_id of first match if found."""
        if not self._page:
            return None
        bare_selected = {c.split("|")[-1].split(":")[-1] for c in maya_selected_controls}
        matched: Set[str] = set()
        first_section: Optional[str] = None
        for btn in self._page.buttons:
            btn_bare = {c.split("|")[-1].split(":")[-1] for c in btn.controls}
            if btn_bare and (btn_bare & bare_selected):
                matched.add(btn.button_id)
                if first_section is None:
                    first_section = btn.section
        if matched != self._selected_button_ids:
            self._selected_button_ids = matched
            self.update()
        return first_section

    # ---- Camera: Zoom, Pan, Frame Selected (F), Frame All (A) ----

    def reset_view(self) -> None:
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self.zoom_changed.emit(self._zoom)
        self.status_message.emit(t("View reset to 100% (Frame All)."))
        self.update()

    def zoom_at(self, factor: float, anchor_pos: Optional[QtCore.QPointF] = None) -> None:
        new_zoom = max(MIN_ZOOM, min(MAX_ZOOM, self._zoom * factor))
        if abs(new_zoom - self._zoom) < 1e-4:
            return

        base = self.base_rect()
        anchor = anchor_pos if anchor_pos is not None else base.center()
        nx, ny = self._pixel_to_norm_unclamped(anchor)

        self._zoom = new_zoom
        new_w = base.width() * self._zoom
        new_h = base.height() * self._zoom
        self._pan_x = anchor.x() - base.center().x() - (nx - 0.5) * new_w
        self._pan_y = anchor.y() - base.center().y() - (ny - 0.5) * new_h
        self.zoom_changed.emit(self._zoom)
        self.update()

    def frame_selected(self) -> bool:
        """Auto-zoom and center onto currently selected button(s) in active section (F key)."""
        if not self._page or not self._selected_button_ids:
            self.reset_view()
            return False

        selected_btns = [
            b for b in self._section_buttons() if b.button_id in self._selected_button_ids
        ]
        if not selected_btns:
            self.reset_view()
            return False

        min_x = min(b.x - b.width * 0.5 for b in selected_btns)
        max_x = max(b.x + b.width * 0.5 for b in selected_btns)
        min_y = min(b.y - b.height * 0.5 for b in selected_btns)
        max_y = max(b.y + b.height * 0.5 for b in selected_btns)

        cx = (min_x + max_x) * 0.5
        cy = (min_y + max_y) * 0.5

        span_x = max(max_x - min_x, 0.16) * 2.35
        span_y = max(max_y - min_y, 0.16) * 2.35

        target_zoom = min(1.0 / span_x, 1.0 / span_y)
        target_zoom = max(1.25, min(3.40, target_zoom))

        base = self.base_rect()
        self._zoom = target_zoom
        self._pan_x = -(cx - 0.5) * (base.width() * self._zoom)
        self._pan_y = -(cy - 0.5) * (base.height() * self._zoom)
        self.zoom_changed.emit(self._zoom)

        names = ", ".join(b.label for b in selected_btns[:3])
        if len(selected_btns) > 3:
            names += f" (+{len(selected_btns) - 3})"
        self.status_message.emit(
            t("Framed [{names}] at {zoom}% (press A to reset)", names=names, zoom=int(round(self._zoom * 100)))
        )
        self.update()
        return True

    def create_custom_button_at(
        self,
        norm_x: float,
        norm_y: float,
        controls: Optional[List[str]] = None,
        label: Optional[str] = None,
    ) -> Optional[PickerButtonData]:
        if not self._page:
            return None
        clean_controls = [c.split("|")[-1].split(":")[-1] for c in (controls or []) if c.strip()]
        if not label:
            if clean_controls:
                base = clean_controls[0]
                for suffix in ("_ctrl", "_Ctrl", "_CTRL", "_ctl", "_CTL", "Ctrl"):
                    if base.endswith(suffix) and len(base) > len(suffix):
                        base = base[: -len(suffix)]
                        break
                label = base.replace("_", " ")[:14]
            else:
                custom_count = sum(1 for b in self._page.buttons if b.is_custom) + 1
                label = t("Custom {n}", n=custom_count)

        btn = PickerButtonData(
            button_id=generate_button_id("custom"),
            label=label,
            x=_clamp(norm_x),
            y=_clamp(norm_y),
            width=0.095 if self._active_section == "body" else 0.065,
            height=0.038 if self._active_section == "body" else 0.052,
            color="#5a9bd6",
            shape="rounded_rect",
            rotation=0.0,
            controls=clean_controls,
            slot_id=None,
            section=self._active_section,
            is_custom=True,
            tooltip=", ".join(clean_controls) if clean_controls else t("Custom button (double-click to edit)"),
        )
        self._page.buttons.append(btn)
        self._selected_button_ids = {btn.button_id}
        self.document_modified.emit()
        self.update()
        return btn

    def delete_selected_buttons(self) -> int:
        if not self._page or not self._selected_button_ids:
            return 0
        before = len(self._page.buttons)
        self._page.buttons = [
            b for b in self._page.buttons if b.button_id not in self._selected_button_ids
        ]
        removed = before - len(self._page.buttons)
        self._selected_button_ids.clear()
        if removed:
            self.document_modified.emit()
            self.update()
        return removed

    def duplicate_button(self, button_id: str) -> Optional[PickerButtonData]:
        if not self._page:
            return None
        src = self._page.find_button(button_id)
        if not src:
            return None
        dup = PickerButtonData(
            button_id=generate_button_id("custom"),
            label=t("{label} Copy", label=src.label),
            x=_clamp(src.x + 0.03),
            y=_clamp(src.y + 0.03),
            width=src.width,
            height=src.height,
            color=src.color,
            shape=src.shape,
            rotation=src.rotation,
            controls=list(src.controls),
            slot_id=None,
            section=src.section,
            is_custom=True,
            tooltip=src.tooltip,
        )
        self._page.buttons.append(dup)
        self._selected_button_ids = {dup.button_id}
        self.document_modified.emit()
        self.update()
        return dup

    # ---- Background Pixmaps & Coordinate Mapping ----

    def _get_pixmap(self, image_name: str, flip_x: bool = False) -> Optional[QtGui.QPixmap]:
        key = (image_name, flip_x)
        if key in self._pixmap_cache:
            return self._pixmap_cache[key]

        path = resolve_resource_path(image_name)
        if not path or not path.is_file():
            self._pixmap_cache[key] = None
            return None

        pix = QtGui.QPixmap(str(path))
        if pix.isNull():
            self._pixmap_cache[key] = None
            return None

        if flip_x:
            pix = pix.transformed(QtGui.QTransform().scale(-1.0, 1.0))

        self._pixmap_cache[key] = pix
        return pix

    def _active_background_layers(self) -> List[BackgroundLayer]:
        layers: List[BackgroundLayer] = []
        if self._page and self._page.background_layers:
            layers = [l for l in self._page.background_layers if l.section == self._active_section]
        elif self._preset_def and self._preset_def.background_layers:
            layers = [l for l in self._preset_def.background_layers if l.section == self._active_section]

        if layers:
            return layers
        if self._active_section == "body":
            bg_name = self._page.background_image if self._page else "body_apose.png"
            return [BackgroundLayer(image=bg_name, x=0.5, y=0.5, width=1.0, height=1.0, section="body")]
        return []

    def _active_section_aspect(self) -> float:
        if self._page:
            sec = self._page.get_section(self._active_section)
            if sec and sec.canvas_aspect > 0:
                return sec.canvas_aspect
        if self._preset_def:
            sec = self._preset_def.get_section(self._active_section)
            if sec and sec.canvas_aspect > 0:
                return sec.canvas_aspect
        if self._active_section in ("hands", FEET):
            return 1.38
        return 0.80

    def base_rect(self) -> QtCore.QRectF:
        """Unzoomed aspect-ratio-preserved logical canvas rect centered inside widget."""
        margin = 16.0
        avail_w = max(120.0, self.width() - 2 * margin)
        avail_h = max(120.0, self.height() - 2 * margin)
        aspect = self._active_section_aspect()

        if avail_w / avail_h > aspect:
            h = avail_h
            w = h * aspect
        else:
            w = avail_w
            h = w / aspect

        x = (self.width() - w) / 2.0
        y = (self.height() - h) / 2.0
        return QtCore.QRectF(x, y, w, h)

    def image_rect(self) -> QtCore.QRectF:
        base = self.base_rect()
        w = base.width() * self._zoom
        h = base.height() * self._zoom
        cx = base.center().x() + self._pan_x
        cy = base.center().y() + self._pan_y
        return QtCore.QRectF(cx - w * 0.5, cy - h * 0.5, w, h)

    def norm_to_pixel(self, nx: float, ny: float) -> QtCore.QPointF:
        r = self.image_rect()
        return QtCore.QPointF(r.left() + nx * r.width(), r.top() + ny * r.height())

    def _pixel_to_norm_unclamped(self, pos: QtCore.QPointF) -> Tuple[float, float]:
        r = self.image_rect()
        nx = (pos.x() - r.left()) / max(1.0, r.width())
        ny = (pos.y() - r.top()) / max(1.0, r.height())
        return (nx, ny)

    def pixel_to_norm(self, pos: QtCore.QPointF) -> Tuple[float, float]:
        nx, ny = self._pixel_to_norm_unclamped(pos)
        return (_clamp(nx), _clamp(ny))

    def _item_pixel_metrics(
        self, x: float, y: float, width: float, height: float, shape: str
    ) -> Tuple[QtCore.QPointF, float, float]:
        r = self.image_rect()
        min_w = 18.0 if shape == "finger_joint" else 26.0
        min_h = 20.0 if shape == "finger_joint" else 18.0
        w = max(min_w, width * r.width())
        h = max(min_h, height * r.height())
        cx = r.left() + x * r.width()
        cy = r.top() + y * r.height()
        return (QtCore.QPointF(cx, cy), w, h)

    def button_rect(self, btn: PickerButtonData) -> QtCore.QRectF:
        center, w, h = self._item_pixel_metrics(btn.x, btn.y, btn.width, btn.height, btn.shape)
        if abs(btn.rotation) < 0.5:
            return QtCore.QRectF(center.x() - w / 2.0, center.y() - h / 2.0, w, h)
        rad = math.radians(btn.rotation)
        ca, sa = abs(math.cos(rad)), abs(math.sin(rad))
        bw = w * ca + h * sa
        bh = w * sa + h * ca
        return QtCore.QRectF(center.x() - bw / 2.0, center.y() - bh / 2.0, bw, bh)

    def slot_rect(self, slot: PresetSlotDefinition) -> QtCore.QRectF:
        center, w, h = self._item_pixel_metrics(slot.x, slot.y, slot.width, slot.height, slot.shape)
        return QtCore.QRectF(center.x() - w / 2.0, center.y() - h / 2.0, w, h)

    def _point_hits_item(
        self,
        pos: QtCore.QPointF,
        x: float,
        y: float,
        width: float,
        height: float,
        shape: str,
        rotation: float,
    ) -> bool:
        center, w, h = self._item_pixel_metrics(x, y, width, height, shape)
        dx = pos.x() - center.x()
        dy = pos.y() - center.y()
        lx, ly = _rotate_point(dx, dy, -rotation)
        pad = 2.5 if shape == "finger_joint" else 1.5
        path = build_shape_path(shape, w + pad * 2, h + pad * 2)
        return path.contains(QtCore.QPointF(lx, ly))

    def _hit_test_button(self, pos: QtCore.QPointF) -> Optional[PickerButtonData]:
        for btn in reversed(self._section_buttons()):
            if self._point_hits_item(
                pos, btn.x, btn.y, btn.width, btn.height, btn.shape, btn.rotation
            ):
                return btn
        return None

    def _guides_on(self) -> bool:
        """Empty slots only show where the user fills them by hand. On a page that was filled from the scene an empty
        slot means that the character has no such controller."""
        return self._show_template_guides and not (self._page is not None and self._page.auto_filled)

    def _unassigned_slots(self) -> List[PresetSlotDefinition]:
        if not self._guides_on() or not self._preset_def or not self._page:
            return []
        used = {b.slot_id for b in self._page.buttons if b.slot_id}
        return [
            s
            for s in self._preset_def.slots
            if s.section == self._active_section
            and not s.optional
            and s.slot_id not in used
            and self._page.is_visible_for_limb_mode(s.limb_group, s.limb_mode)
        ]

    def _hit_test_ghost_slot(self, pos: QtCore.QPointF) -> Optional[PresetSlotDefinition]:
        for slot in reversed(self._unassigned_slots()):
            if self._point_hits_item(
                pos, slot.x, slot.y, slot.width, slot.height, slot.shape, slot.rotation
            ):
                return slot
        return None

    # ---- Painting ----

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        painter.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "SmoothPixmapTransform"), True)

        bg_grad = QtGui.QRadialGradient(
            self.width() * 0.5,
            self.height() * 0.45,
            max(self.width(), self.height()) * 0.72,
        )
        bg_grad.setColorAt(0.0, QtGui.QColor("#3C3C3C"))
        bg_grad.setColorAt(1.0, QtGui.QColor("#282828"))
        painter.fillRect(self.rect(), bg_grad)

        painter.setPen(QtGui.QPen(QtGui.QColor("#222222"), 1))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

        # 1. Silhouette background layers for active section
        self._paint_background_layers(painter)

        # 2. IK rigging guide lines (Body section only)
        if self._active_section == "body":
            self._paint_ik_guides(painter)

        # 3. Unassigned template guide slots (clearly visible, scaled by Opacity slider)
        for slot in self._unassigned_slots():
            self._paint_ghost_slot(painter, slot)

        # 4. Active assigned picker buttons
        for btn in self._section_buttons():
            self._paint_button(painter, btn)

        # 5. Marquee box selection
        if self._marquee_rect is not None:
            painter.save()
            painter.setBrush(QtGui.QColor(82, 133, 166, 48))
            painter.setPen(QtGui.QPen(QtGui.QColor("#78B4DA"), 1.2, qt_enum(QtCore.Qt, "PenStyle", "DashLine")))
            painter.drawRect(self._marquee_rect)
            painter.restore()

        if self._page:
            self._paint_nothing(painter)
            self._paint_hud_badges(painter)

        painter.end()

    def _paint_nothing(self, painter: QtGui.QPainter) -> None:
        """A page that the scene has nothing for says so, instead of being a silent picture."""
        text = _NOTHING.get(self._active_section)
        if not text or not self._page.auto_filled or self._section_buttons():
            return
        painter.save()
        painter.setFont(_ui_font(9))
        fm = QtGui.QFontMetrics(painter.font())
        w = min(self.width() - 40.0, text_width(fm, t(text)) + 32.0)
        box = QtCore.QRectF((self.width() - w) / 2, self.height() / 2 - 22, w, 44)
        painter.setBrush(QtGui.QColor(30, 30, 30, 225))
        painter.setPen(QtGui.QPen(QtGui.QColor("#525252"), 1))
        painter.drawRoundedRect(box, 6, 6)
        painter.setPen(QtGui.QColor("#D8D8D8"))
        flags = enum_int(qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter")) | \
            enum_int(qt_enum(QtCore.Qt, "TextFlag", "TextWordWrap"))
        painter.drawText(box.adjusted(10, 2, -10, -2), flags, t(text))
        painter.restore()

    def _paint_background_layers(self, painter: QtGui.QPainter) -> None:
        canvas_r = self.image_rect()
        for layer in self._active_background_layers():
            lw = layer.width * canvas_r.width()
            lh = layer.height * canvas_r.height()
            lx = canvas_r.left() + layer.x * canvas_r.width() - lw * 0.5
            ly = canvas_r.top() + layer.y * canvas_r.height() - lh * 0.5
            target_rect = QtCore.QRectF(lx, ly, lw, lh)

            if layer.label:
                pad_x = 12.0 * self._zoom
                pad_top = 12.0 * self._zoom
                pad_bot = 28.0 * self._zoom
                panel_rect = target_rect.adjusted(-pad_x, -pad_top, pad_x, pad_bot)
                painter.save()
                painter.setBrush(QtGui.QColor(28, 28, 28, 125))
                painter.setPen(QtGui.QPen(QtGui.QColor(95, 95, 95, 95), 1.0))
                painter.drawRoundedRect(panel_rect, 10.0 * self._zoom, 10.0 * self._zoom)
                painter.restore()

            pix = self._get_pixmap(layer.image, flip_x=layer.flip_x)
            if pix and not pix.isNull():
                painter.save()
                painter.setOpacity(layer.opacity)
                painter.drawPixmap(target_rect.toRect(), pix)
                painter.restore()

            if layer.label:
                painter.save()
                font = _ui_font(max(8, int(round(9 * min(1.5, self._zoom)))))
                font.setWeight(qt_enum(QtGui.QFont, "Weight", "DemiBold"))
                painter.setFont(font)
                painter.setPen(QtGui.QColor("#B8B8B8"))
                cap_rect = QtCore.QRectF(lx, target_rect.bottom() + 4 * self._zoom, lw, 20 * self._zoom)
                painter.drawText(cap_rect, qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter"), t(layer.label))
                painter.restore()

    def _paint_ik_guides(self, painter: QtGui.QPainter) -> None:
        """Draw IK rigging guide lines for assigned buttons OR unassigned IK guide slots."""
        if not self._page:
            return

        # Collect positions only for limbs currently in IK display mode
        pos_by_slot: Dict[str, Tuple[float, float]] = {}
        if self._guides_on() and self._preset_def:
            for slot in self._preset_def.slots:
                if (
                    slot.section == "body"
                    and slot.limb_mode == "ik"
                    and self._page.is_visible_for_limb_mode(slot.limb_group, slot.limb_mode)
                ):
                    pos_by_slot[slot.slot_id] = (slot.x, slot.y)
        for btn in self._section_buttons():
            if btn.slot_id and btn.limb_mode == "ik":
                pos_by_slot[btn.slot_id] = (btn.x, btn.y)

        if not any(k in pos_by_slot for k in ("arm_ik_r", "arm_ik_l", "leg_ik_r", "leg_ik_l")):
            return

        sh_r = self.norm_to_pixel(*_body_xy(0.345, 0.245))
        el_r = self.norm_to_pixel(*_body_xy(0.238, 0.348))
        sh_l = self.norm_to_pixel(*_body_xy(0.655, 0.245))
        el_l = self.norm_to_pixel(*_body_xy(0.762, 0.348))

        hp_r = self.norm_to_pixel(*_body_xy(0.422, 0.515))
        kn_r = self.norm_to_pixel(*_body_xy(0.386, 0.715))
        hp_l = self.norm_to_pixel(*_body_xy(0.578, 0.515))
        kn_l = self.norm_to_pixel(*_body_xy(0.614, 0.715))

        op = self._button_opacity
        painter.save()
        chain_pen_r = QtGui.QPen(QtGui.QColor(69, 176, 90, int(130 * op)), 1.6)
        chain_pen_l = QtGui.QPen(QtGui.QColor(78, 154, 229, int(130 * op)), 1.6)
        pv_pen_r = QtGui.QPen(QtGui.QColor(240, 140, 91, int(170 * op)), 1.3, qt_enum(QtCore.Qt, "PenStyle", "DashLine"))
        pv_pen_l = QtGui.QPen(QtGui.QColor(86, 199, 217, int(170 * op)), 1.3, qt_enum(QtCore.Qt, "PenStyle", "DashLine"))

        joint_r = 3.2 * min(1.5, self._zoom)

        def draw_chain(p0: QtCore.QPointF, mid: QtCore.QPointF, end_xy: Tuple[float, float], pen: QtGui.QPen, col: str) -> None:
            p2 = self.norm_to_pixel(*end_xy)
            painter.setPen(pen)
            painter.drawLine(p0, mid)
            painter.drawLine(mid, p2)
            jc = QtGui.QColor(col)
            jc.setAlpha(int(230 * op))
            painter.setBrush(jc)
            painter.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30, int(220 * op)), 1.0))
            painter.drawEllipse(p0, joint_r * 0.85, joint_r * 0.85)
            painter.drawEllipse(mid, joint_r, joint_r)

        def draw_pv_line(pv_xy: Tuple[float, float], joint_pt: QtCore.QPointF, pen: QtGui.QPen) -> None:
            painter.setPen(pen)
            painter.drawLine(self.norm_to_pixel(*pv_xy), joint_pt)

        if "arm_ik_r" in pos_by_slot:
            draw_chain(sh_r, el_r, pos_by_slot["arm_ik_r"], chain_pen_r, "#45B05A")
        if "arm_ik_l" in pos_by_slot:
            draw_chain(sh_l, el_l, pos_by_slot["arm_ik_l"], chain_pen_l, "#4E9AE5")
        if "leg_ik_r" in pos_by_slot:
            draw_chain(hp_r, kn_r, pos_by_slot["leg_ik_r"], chain_pen_r, "#45B05A")
        if "leg_ik_l" in pos_by_slot:
            draw_chain(hp_l, kn_l, pos_by_slot["leg_ik_l"], chain_pen_l, "#4E9AE5")

        if "arm_pv_r" in pos_by_slot:
            draw_pv_line(pos_by_slot["arm_pv_r"], el_r, pv_pen_r)
        if "arm_pv_l" in pos_by_slot:
            draw_pv_line(pos_by_slot["arm_pv_l"], el_l, pv_pen_l)
        if "leg_pv_r" in pos_by_slot:
            draw_pv_line(pos_by_slot["leg_pv_r"], kn_r, pv_pen_r)
        if "leg_pv_l" in pos_by_slot:
            draw_pv_line(pos_by_slot["leg_pv_l"], kn_l, pv_pen_l)

        painter.restore()

    def _paint_hud_badges(self, painter: QtGui.QPainter) -> None:
        assert self._page is not None
        painter.save()
        font = _ui_font(8)
        font.setWeight(qt_enum(QtGui.QFont, "Weight", "DemiBold"))
        painter.setFont(font)
        fm = QtGui.QFontMetrics(font)

        sec_obj = self._page.get_section(self._active_section)
        sec_label = t(sec_obj.label) if sec_obj else t(self._active_section.capitalize())
        sec_count = len(self._section_buttons())

        left_text = t("{page} · {section}  ({count} assigned)", page=t(self._page.name), section=sec_label, count=sec_count)
        zoom_text = t("Zoom: {zoom}%", zoom=int(round(self._zoom * 100)))
        rw = text_width(fm, zoom_text) + 18
        badge_h = max(22, fm.height() + 4)
        # The left badge is shortened rather than running into the zoom badge
        left_text = fm.elidedText(
            left_text, qt_enum(QtCore.Qt, "TextElideMode", "ElideRight"), max(20, int(self.width() - rw - 12 * 3 - 18))
        )
        lw = text_width(fm, left_text) + 18
        l_badge = QtCore.QRectF(12, 10, lw, badge_h)
        painter.setBrush(QtGui.QColor(30, 30, 30, 200))
        painter.setPen(QtGui.QPen(QtGui.QColor("#525252"), 1))
        painter.drawRoundedRect(l_badge, 5, 5)
        painter.setPen(QtGui.QColor("#E0E0E0"))
        painter.drawText(l_badge, qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter"), left_text)

        r_badge = QtCore.QRectF(self.width() - rw - 12, 10, rw, badge_h)
        painter.setBrush(QtGui.QColor(30, 30, 30, 200))
        painter.setPen(
            QtGui.QPen(QtGui.QColor("#5a9bd6" if abs(self._zoom - 1.0) > 0.02 else "#525252"), 1)
        )
        painter.drawRoundedRect(r_badge, 5, 5)
        painter.setPen(QtGui.QColor("#E0E0E0"))
        painter.drawText(r_badge, qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter"), zoom_text)
        painter.restore()

    def _paint_ghost_slot(self, painter: QtGui.QPainter, slot: PresetSlotDefinition) -> None:
        """Render unassigned preset slot clearly (vivid enough to read easily, scaled by Opacity slider)."""
        center, w, h = self._item_pixel_metrics(slot.x, slot.y, slot.width, slot.height, slot.shape)
        hovered = slot.slot_id == self._hovered_slot_id
        path = build_shape_path(slot.shape, w, h)

        op = self._button_opacity
        disp_color = self._display_color_for_item(slot.color, slot.shape, slot.limb_group)
        disp_label = self._display_label_for_item(slot.label, slot.shape, slot.limb_group)
        base = QtGui.QColor(disp_color)
        fill_alpha = min(255, int(round((205 if hovered else 150) * op)))
        border_alpha = min(255, int(round((250 if hovered else 215) * op)))
        text_alpha = min(255, int(round((255 if hovered else 235) * op)))

        painter.save()
        painter.translate(center)
        if abs(slot.rotation) > 0.1:
            painter.rotate(slot.rotation)

        top_col = base.lighter(112)
        bot_col = base.darker(118)
        top_col.setAlpha(fill_alpha)
        bot_col.setAlpha(fill_alpha)
        grad = QtGui.QLinearGradient(0.0, -h * 0.5, 0.0, h * 0.5)
        grad.setColorAt(0.0, top_col)
        grad.setColorAt(1.0, bot_col)
        painter.setBrush(grad)

        border = base.lighter(135) if hovered else base.darker(145)
        border.setAlpha(border_alpha)
        painter.setPen(QtGui.QPen(border, 1.25, qt_enum(QtCore.Qt, "PenStyle", "DashLine")))
        painter.drawPath(path)

        paint_shape_accent(painter, slot.shape, w, h, QtGui.QColor(255, 255, 255, int(75 * op)))

        if abs(slot.rotation) > 0.1:
            painter.rotate(-slot.rotation)
        is_finger = slot.shape == "finger_joint"
        scale_boost = min(1.5, max(0.9, self._zoom ** 0.55))
        base_pt = 7.2 if is_finger else (7.0 if min(w, h) < 26 else 7.8)
        font = _ui_font(max(6, int(round(base_pt * scale_boost))))
        font.setWeight(qt_enum(QtGui.QFont, "Weight", "DemiBold"))
        text_w = max(w, h * 0.95) if (abs(slot.rotation) > 25 and not is_finger) else max(w, 24.0)
        painter.setFont(_fit(font, disp_label, text_w - 2))

        text_col = _contrast_text_color(base.name()) if fill_alpha > 110 else QtGui.QColor("#F0F0F0")
        text_col.setAlpha(text_alpha)
        painter.setPen(text_col)
        dx, dy = _TEXT_AT.get(slot.shape, (0.0, 0.0))
        painter.drawText(
            QtCore.QRectF(-text_w * 0.5 + dx * w, -h * 0.5 + dy * h, text_w, h),
            qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            disp_label,
        )
        painter.restore()

    def _paint_button(self, painter: QtGui.QPainter, btn: PickerButtonData) -> None:
        center, w, h = self._item_pixel_metrics(btn.x, btn.y, btn.width, btn.height, btn.shape)
        is_selected = btn.button_id in self._selected_button_ids
        is_hovered = btn.button_id == self._hovered_button_id
        is_dragging = btn.button_id == self._dragging_button_id

        disp_color = self._display_color_for_item(btn.color, btn.shape, btn.limb_group)
        disp_label = self._display_label_for_item(btn.label, btn.shape, btn.limb_group)
        base_color = QtGui.QColor(disp_color)
        if not base_color.isValid():
            base_color = QtGui.QColor("#5a9bd6")

        if is_dragging:
            top_col = base_color.lighter(132)
            bot_col = base_color.lighter(108)
        elif is_hovered:
            top_col = base_color.lighter(122)
            bot_col = base_color.lighter(100)
        else:
            top_col = base_color.lighter(110)
            bot_col = base_color.darker(114)

        op = self._button_opacity * (0.35 if btn.button_id in self._absent else 1.0)
        base_alpha = int(round(255 * op))
        alpha = min(255, base_alpha + 25) if (is_selected or is_hovered or is_dragging) else base_alpha
        top_col.setAlpha(alpha)
        bot_col.setAlpha(alpha)

        path = build_shape_path(btn.shape, w, h)

        # 1. Soft drop shadow
        painter.save()
        painter.translate(center.x(), center.y() + 1.6)
        if abs(btn.rotation) > 0.1:
            painter.rotate(btn.rotation)
        painter.setBrush(QtGui.QColor(0, 0, 0, int(80 * op)))
        painter.setPen(qt_enum(QtCore.Qt, "PenStyle", "NoPen"))
        painter.drawPath(path)
        painter.restore()

        # 2. Sculpted vector shape with vertical Maya bevel gradient
        painter.save()
        painter.translate(center)
        if abs(btn.rotation) > 0.1:
            painter.rotate(btn.rotation)

        grad = QtGui.QLinearGradient(0.0, -h * 0.5, 0.0, h * 0.5)
        grad.setColorAt(0.0, top_col)
        grad.setColorAt(1.0, bot_col)
        painter.setBrush(grad)

        if is_selected:
            painter.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF"), 2.4))
        elif is_hovered:
            painter.setPen(QtGui.QPen(QtGui.QColor("#F2F2F2"), 1.35))
        else:
            border_col = base_color.darker(175)
            border_col.setAlpha(min(255, int(round(245 * op))))
            painter.setPen(QtGui.QPen(border_col, 1.15))
        painter.drawPath(path)

        accent = QtGui.QColor(255, 255, 255, int((120 if is_selected else 80) * op))
        paint_shape_accent(painter, btn.shape, w, h, accent)

        painter.save()
        painter.setClipPath(path)
        painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, int(52 * op)), 1.15))
        painter.setBrush(qt_enum(QtCore.Qt, "BrushStyle", "NoBrush"))
        painter.drawPath(path.translated(0.0, 0.9))
        painter.restore()

        # 3. Upright crisp label text
        if abs(btn.rotation) > 0.1:
            painter.rotate(-btn.rotation)

        is_finger = btn.shape == "finger_joint"
        scale_boost = min(1.5, max(0.9, self._zoom ** 0.55))
        base_pt = 7.4 if is_finger else (7.0 if min(w, h) < 26 else 8.0)
        font = _ui_font(max(6, int(round(base_pt * scale_boost))))
        font.setWeight(qt_enum(QtGui.QFont, "Weight", "DemiBold"))
        label_box_w = max(w, h * 0.95) if (abs(btn.rotation) > 25 and not is_finger) else max(w, 24.0)
        painter.setFont(_fit(font, disp_label, label_box_w - 2))
        text_col = _contrast_text_color(base_color.name()) if alpha > 125 else QtGui.QColor("#F5F5F5")
        text_col.setAlpha(min(255, int(round(255 * max(0.55, op)))))
        painter.setPen(text_col)

        elided = QtGui.QFontMetrics(font).elidedText(
            disp_label, qt_enum(QtCore.Qt, "TextElideMode", "ElideRight"), int(label_box_w - 2)
        )
        dx, dy = _TEXT_AT.get(btn.shape, (0.0, 0.0))
        painter.drawText(
            QtCore.QRectF(-label_box_w * 0.5 + dx * w, -h * 0.5 + dy * h, label_box_w, h),
            qt_enum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            elided,
        )

        if not btn.controls:
            dot = QtCore.QRectF(w * 0.28, -h * 0.36, 4.5, 4.5)
            painter.setBrush(QtGui.QColor("#FF9800"))
            painter.setPen(qt_enum(QtCore.Qt, "PenStyle", "NoPen"))
            painter.drawEllipse(dot)

        painter.restore()

    # ---- Mouse, Wheel & Keyboard events ----

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.15 if delta > 0 else (1.0 / 1.15)
        self.zoom_at(factor, anchor_pos=event_pos(event))
        event.accept()

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        pos = event_pos(event)
        mods = event.modifiers()
        btn_kind = event.button()
        is_ctrl = bool(mods & qt_enum(QtCore.Qt, "KeyboardModifier", "ControlModifier"))
        is_alt = bool(mods & qt_enum(QtCore.Qt, "KeyboardModifier", "AltModifier"))
        is_shift = bool(mods & qt_enum(QtCore.Qt, "KeyboardModifier", "ShiftModifier"))

        if btn_kind == qt_enum(QtCore.Qt, "MouseButton", "MiddleButton"):
            self._panning = True
            self._pan_last_pos = pos
            self.setCursor(qt_enum(QtCore.Qt, "CursorShape", "ClosedHandCursor"))
            event.accept()
            return

        if btn_kind == qt_enum(QtCore.Qt, "MouseButton", "RightButton") and is_alt:
            self._alt_zooming = True
            self._alt_zoom_anchor = pos
            self._alt_zoom_last_x = pos.x()
            self.setCursor(qt_enum(QtCore.Qt, "CursorShape", "SizeHorCursor"))
            event.accept()
            return

        if btn_kind == qt_enum(QtCore.Qt, "MouseButton", "LeftButton"):
            if is_ctrl and is_alt:
                nx, ny = self.pixel_to_norm(pos)
                self.custom_button_requested.emit(nx, ny)
                event.accept()
                return

            hit_btn = self._hit_test_button(pos)

            # Alt + Left Click on a switch badge (or ghost switch slot) toggles that limb IK <-> FK
            if is_alt and not is_ctrl:
                if hit_btn is not None and hit_btn.shape == "switch_badge" and hit_btn.limb_group:
                    self.limb_mode_toggle_requested.emit(hit_btn.limb_group)
                    event.accept()
                    return
                hit_slot = self._hit_test_ghost_slot(pos)
                if hit_slot is not None and hit_slot.shape == "switch_badge" and hit_slot.limb_group:
                    self.limb_mode_toggle_requested.emit(hit_slot.limb_group)
                    event.accept()
                    return

            if is_ctrl and hit_btn is not None:
                self._dragging_button_id = hit_btn.button_id
                self._selected_button_ids = {hit_btn.button_id}
                nx, ny = self.pixel_to_norm(pos)
                self._drag_offset_norm = (hit_btn.x - nx, hit_btn.y - ny)
                self.setCursor(qt_enum(QtCore.Qt, "CursorShape", "ClosedHandCursor"))
                self.status_message.emit(t("Moving '{label}' — release to place", label=hit_btn.label))
                self.update()
                event.accept()
                return

            if hit_btn is not None:
                if is_shift:
                    if hit_btn.button_id in self._selected_button_ids:
                        self._selected_button_ids.remove(hit_btn.button_id)
                    else:
                        self._selected_button_ids.add(hit_btn.button_id)
                    mode = "toggle"
                else:
                    self._selected_button_ids = {hit_btn.button_id}
                    mode = "replace"
                self.update()
                if hit_btn.controls:
                    self.selection_triggered.emit(list(hit_btn.controls), mode)
                else:
                    self.status_message.emit(
                        t("'{label}' has no Maya controls assigned yet (double-click to edit).", label=hit_btn.label)
                    )
                event.accept()
                return

            if not is_shift:
                self._selected_button_ids.clear()
                self.selection_cleared.emit()
            self._marquee_origin = pos
            self._marquee_rect = QtCore.QRectF(pos, pos)
            self.update()
            event.accept()
            return

        super().mousePressEvent(event)

    def enterEvent(self, event) -> None:
        self.entered.emit()
        super().enterEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        pos = event_pos(event)

        if self._panning and self._pan_last_pos is not None:
            delta = pos - self._pan_last_pos
            self._pan_x += delta.x()
            self._pan_y += delta.y()
            self._pan_last_pos = pos
            self.update()
            event.accept()
            return

        if self._alt_zooming and self._alt_zoom_anchor is not None:
            dx = pos.x() - self._alt_zoom_last_x
            self._alt_zoom_last_x = pos.x()
            if abs(dx) > 0.2:
                self.zoom_at(math.exp(dx * 0.008), anchor_pos=self._alt_zoom_anchor)
            event.accept()
            return

        if self._dragging_button_id is not None and self._page is not None:
            btn = self._page.find_button(self._dragging_button_id)
            if btn is not None:
                nx, ny = self.pixel_to_norm(pos)
                btn.x = _clamp(nx + self._drag_offset_norm[0])
                btn.y = _clamp(ny + self._drag_offset_norm[1])
                self.update()
            event.accept()
            return

        if self._marquee_origin is not None:
            self._marquee_rect = QtCore.QRectF(self._marquee_origin, pos).normalized()
            self.update()
            event.accept()
            return

        hit_btn = self._hit_test_button(pos)
        new_hover_btn = hit_btn.button_id if hit_btn else None
        new_hover_slot = None
        if hit_btn is None:
            slot = self._hit_test_ghost_slot(pos)
            new_hover_slot = slot.slot_id if slot else None
            if slot is not None:
                self.setToolTip(
                    t("Preset Slot: {label}\n{description}\nUse Auto Assign, or Right-Click to assign Maya selection manually.",
                      label=slot.label, description=slot.description)
                )
            else:
                self.setToolTip("")
        else:
            ctrl_summary = ", ".join(hit_btn.controls) if hit_btn.controls else t("(Unassigned)")
            if hit_btn.button_id in self._absent:
                ctrl_summary += "  " + t("(not in this scene)")
            self.setToolTip(
                t("{label}\nControls: {controls}\nF: Frame Zoom | Ctrl+Drag: Move | Double-Click: Edit | Right-Click: Menu",
                  label=hit_btn.label, controls=ctrl_summary)
            )

        if new_hover_btn != self._hovered_button_id or new_hover_slot != self._hovered_slot_id:
            self._hovered_button_id = new_hover_btn
            self._hovered_slot_id = new_hover_slot
            self.update()

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == qt_enum(QtCore.Qt, "MouseButton", "MiddleButton") and self._panning:
            self._panning = False
            self._pan_last_pos = None
            self.unsetCursor()
            event.accept()
            return

        if event.button() == qt_enum(QtCore.Qt, "MouseButton", "RightButton") and self._alt_zooming:
            self._alt_zooming = False
            self._alt_zoom_anchor = None
            self.unsetCursor()
            event.accept()
            return

        if event.button() == qt_enum(QtCore.Qt, "MouseButton", "LeftButton"):
            if self._dragging_button_id is not None:
                moved_btn = self._page.find_button(self._dragging_button_id) if self._page else None
                self._dragging_button_id = None
                self.unsetCursor()
                self.document_modified.emit()
                if moved_btn:
                    self.status_message.emit(
                        t("Moved '{label}' to ({x}, {y})", label=moved_btn.label,
                          x=f"{moved_btn.x:.2f}", y=f"{moved_btn.y:.2f}")
                    )
                self.update()
                event.accept()
                return

            if self._marquee_rect is not None:
                rect = self._marquee_rect
                self._marquee_origin = None
                self._marquee_rect = None
                if self._page and (rect.width() > 4 or rect.height() > 4):
                    is_shift = bool(event.modifiers() & qt_enum(QtCore.Qt, "KeyboardModifier", "ShiftModifier"))
                    if not is_shift:
                        self._selected_button_ids.clear()
                    all_controls: List[str] = []
                    for btn in self._section_buttons():
                        if rect.intersects(self.button_rect(btn)):
                            self._selected_button_ids.add(btn.button_id)
                            for c in btn.controls:
                                if c not in all_controls:
                                    all_controls.append(c)
                    if all_controls:
                        self.selection_triggered.emit(all_controls, "add" if is_shift else "replace")
                self.update()
                event.accept()
                return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == qt_enum(QtCore.Qt, "MouseButton", "LeftButton"):
            hit_btn = self._hit_test_button(event_pos(event))
            if hit_btn is not None:
                self.edit_button_requested.emit(hit_btn.button_id)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event: QtGui.QContextMenuEvent) -> None:
        if self._alt_zooming or (event.modifiers() & qt_enum(QtCore.Qt, "KeyboardModifier", "AltModifier")):
            event.accept()
            return

        pos = QtCore.QPointF(event.pos())
        hit_btn = self._hit_test_button(pos)
        menu = QtWidgets.QMenu(self)

        if hit_btn is not None:
            self._selected_button_ids = {hit_btn.button_id}
            self.update()

            act_select = menu.addAction(t("Select '{label}' in Maya", label=hit_btn.label))
            act_frame = menu.addAction(t("Frame / Zoom Selected  (F)"))
            act_toggle_limb = None
            if hit_btn.limb_group:
                cur_mode = (self._page.limb_modes.get(hit_btn.limb_group, "ik") if self._page else "ik").upper()
                next_mode = "FK" if cur_mode == "IK" else "IK"
                act_toggle_limb = menu.addAction(
                    t("Switch Limb Display: {cur} -> {next}", cur=cur_mode, next=next_mode)
                )
            act_assign = menu.addAction(t("Assign Current Maya Selection"))
            menu.addSeparator()
            act_edit = menu.addAction(t("Edit Button..."))
            act_dup = menu.addAction(t("Duplicate Button"))
            act_del = menu.addAction(t("Delete Button"))

            chosen = exec_qt(menu, event_global_pos(event))
            if chosen == act_select and hit_btn.controls:
                self.selection_triggered.emit(list(hit_btn.controls), "replace")
            elif chosen == act_frame:
                self.frame_selected()
            elif act_toggle_limb is not None and chosen == act_toggle_limb:
                self.limb_mode_toggle_requested.emit(hit_btn.limb_group)
            elif chosen == act_assign:
                self.assign_selection_to_button_requested.emit(hit_btn.button_id)
            elif chosen == act_edit:
                self.edit_button_requested.emit(hit_btn.button_id)
            elif chosen == act_dup:
                self.duplicate_button(hit_btn.button_id)
            elif chosen == act_del:
                self.delete_selected_buttons()
            return

        hit_slot = self._hit_test_ghost_slot(pos)
        act_slot_assign = None
        act_slot_toggle = None
        if hit_slot is not None:
            if hit_slot.limb_group:
                cur_mode = (self._page.limb_modes.get(hit_slot.limb_group, "ik") if self._page else "ik").upper()
                next_mode = "FK" if cur_mode == "IK" else "IK"
                act_slot_toggle = menu.addAction(
                    t("Switch Limb Display: {cur} -> {next}", cur=cur_mode, next=next_mode)
                )
            act_slot_assign = menu.addAction(
                t("Assign Maya Selection to Slot '{label}'", label=hit_slot.label)
            )
            menu.addSeparator()

        act_create = menu.addAction(t("Create Custom Button Here  (Ctrl+Alt+Click)"))
        act_ai = menu.addAction(t("Auto Assign"))
        menu.addSeparator()
        act_reset_view = menu.addAction(t("Reset Zoom / Frame All  (A)"))
        act_guides = menu.addAction(t("Show Unassigned Preset Guides"))
        act_guides.setCheckable(True)
        act_guides.setChecked(self._guides_on())

        chosen = exec_qt(menu, event_global_pos(event))
        if act_slot_toggle is not None and chosen == act_slot_toggle:
            self.limb_mode_toggle_requested.emit(hit_slot.limb_group)
        elif act_slot_assign is not None and chosen == act_slot_assign:
            self.assign_selection_to_slot_requested.emit(hit_slot.slot_id)
        elif chosen == act_create:
            nx, ny = self.pixel_to_norm(pos)
            self.custom_button_requested.emit(nx, ny)
        elif chosen == act_ai:
            self.ai_assign_requested.emit()
        elif chosen == act_reset_view:
            self.reset_view()
        elif chosen == act_guides:
            if act_guides.isChecked() and self._page is not None:
                self._page.auto_filled = False
            self.set_show_template_guides(act_guides.isChecked())

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        key = event.key()
        if key == qt_enum(QtCore.Qt, "Key", "Key_F"):
            self.frame_selected()
            event.accept()
            return
        if key == qt_enum(QtCore.Qt, "Key", "Key_A"):
            self.reset_view()
            event.accept()
            return
        if key in (qt_enum(QtCore.Qt, "Key", "Key_Plus"), qt_enum(QtCore.Qt, "Key", "Key_Equal")):
            self.zoom_at(1.2)
            event.accept()
            return
        if key == qt_enum(QtCore.Qt, "Key", "Key_Minus"):
            self.zoom_at(1.0 / 1.2)
            event.accept()
            return
        if key in (qt_enum(QtCore.Qt, "Key", "Key_Delete"), qt_enum(QtCore.Qt, "Key", "Key_Backspace")):
            removed = self.delete_selected_buttons()
            if removed:
                self.status_message.emit(f"Deleted {removed} picker button(s).")
            event.accept()
            return
        super().keyPressEvent(event)
