"""Data models for Arugs Picker documents (.argus), presets, sections, background layers, and buttons."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import uuid


ARGUS_FORMAT_ID = "arugs_picker"
ARGUS_SCHEMA_VERSION = 1


def generate_button_id(prefix: str = "btn") -> str:
    """Create a short unique identifier for a picker button."""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@dataclass
class SectionDefinition:
    """Named canvas section tab (e.g., Body, Hands, future Face)."""

    section_id: str
    label: str
    canvas_aspect: float = 0.80

    def to_dict(self) -> Dict[str, Any]:
        return {
            "section_id": self.section_id,
            "label": self.label,
            "canvas_aspect": round(self.canvas_aspect, 4),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SectionDefinition":
        return cls(
            section_id=str(data.get("section_id", "body")),
            label=str(data.get("label", "Body")),
            canvas_aspect=float(data.get("canvas_aspect", 0.80)),
        )


@dataclass
class BackgroundLayer:
    """Positioned silhouette / reference image drawn inside a specific section."""

    image: str
    x: float = 0.5       # Normalized center X (0.0 - 1.0)
    y: float = 0.5       # Normalized center Y (0.0 - 1.0)
    width: float = 1.0   # Normalized width relative to section canvas rect
    height: float = 1.0  # Normalized height relative to section canvas rect
    flip_x: bool = False
    opacity: float = 0.92
    label: str = ""
    section: str = "body"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "image": self.image,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "height": round(self.height, 4),
            "flip_x": bool(self.flip_x),
            "opacity": round(self.opacity, 3),
            "label": self.label,
            "section": self.section,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BackgroundLayer":
        return cls(
            image=str(data.get("image", "body_apose.png")),
            x=float(data.get("x", 0.5)),
            y=float(data.get("y", 0.5)),
            width=float(data.get("width", 1.0)),
            height=float(data.get("height", 1.0)),
            flip_x=bool(data.get("flip_x", False)),
            opacity=float(data.get("opacity", 0.92)),
            label=str(data.get("label", "")),
            section=str(data.get("section", "body")),
        )


@dataclass
class PresetSlotDefinition:
    """Anatomical slot definition inside a preset template."""

    slot_id: str
    label: str
    description: str
    x: float  # Normalized center X (0.0 - 1.0) relative to its section canvas rect
    y: float  # Normalized center Y (0.0 - 1.0) relative to its section canvas rect
    width: float = 0.085
    height: float = 0.036
    color: str = "#E8C44A"
    shape: str = "rounded_rect"
    rotation: float = 0.0
    side: str = "center"  # "center" | "left" | "right"
    category: str = "core"  # "core" | "ik" | "fk" | "pole_vector" | "switch" | "finger"
    section: str = "body"  # "body" | "hands" | custom
    limb_group: str = ""  # "" | "arm_r" | "arm_l" | "leg_r" | "leg_l"
    limb_mode: str = "both"  # "both" | "ik" | "fk"
    hints: List[str] = field(default_factory=list)
    optional: bool = False  # Only some characters have it (single toes, a second neck): never shown empty

    def to_dict(self) -> Dict[str, Any]:
        return {
            "slot_id": self.slot_id,
            "label": self.label,
            "description": self.description,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "height": round(self.height, 4),
            "color": self.color,
            "shape": self.shape,
            "rotation": round(self.rotation, 2),
            "side": self.side,
            "category": self.category,
            "section": self.section,
            "limb_group": self.limb_group,
            "limb_mode": self.limb_mode,
            "hints": list(self.hints),
            "optional": bool(self.optional),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PresetSlotDefinition":
        return cls(
            slot_id=str(data["slot_id"]),
            label=str(data.get("label", data["slot_id"])),
            description=str(data.get("description", "")),
            x=float(data.get("x", 0.5)),
            y=float(data.get("y", 0.5)),
            width=float(data.get("width", 0.085)),
            height=float(data.get("height", 0.036)),
            color=str(data.get("color", "#E8C44A")),
            shape=str(data.get("shape", "rounded_rect")),
            rotation=float(data.get("rotation", 0.0)),
            side=str(data.get("side", "center")),
            category=str(data.get("category", "core")),
            section=str(data.get("section", "body")),
            limb_group=str(data.get("limb_group", "")),
            limb_mode=str(data.get("limb_mode", "both")),
            hints=[str(h) for h in data.get("hints", [])],
            optional=bool(data.get("optional", False)),
        )


@dataclass
class PickerButtonData:
    """A single interactive button placed on a section of the picker canvas."""

    button_id: str
    label: str
    x: float  # Normalized center X (0.0 - 1.0)
    y: float  # Normalized center Y (0.0 - 1.0)
    width: float = 0.085
    height: float = 0.036
    color: str = "#5285A6"
    shape: str = "rounded_rect"
    rotation: float = 0.0
    controls: List[str] = field(default_factory=list)
    slot_id: Optional[str] = None
    section: str = "body"
    limb_group: str = ""
    limb_mode: str = "both"
    is_custom: bool = False
    tooltip: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "button_id": self.button_id,
            "label": self.label,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "height": round(self.height, 4),
            "color": self.color,
            "shape": self.shape,
            "rotation": round(self.rotation, 2),
            "controls": list(self.controls),
            "slot_id": self.slot_id,
            "section": self.section,
            "limb_group": self.limb_group,
            "limb_mode": self.limb_mode,
            "is_custom": bool(self.is_custom),
            "tooltip": self.tooltip,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PickerButtonData":
        raw_controls = data.get("controls", [])
        if isinstance(raw_controls, str):
            raw_controls = [raw_controls] if raw_controls else []
        return cls(
            button_id=str(data.get("button_id") or generate_button_id()),
            label=str(data.get("label", "CTRL")),
            x=float(data.get("x", 0.5)),
            y=float(data.get("y", 0.5)),
            width=float(data.get("width", 0.085)),
            height=float(data.get("height", 0.036)),
            color=str(data.get("color", "#5285A6")),
            shape=str(data.get("shape", "rounded_rect")),
            rotation=float(data.get("rotation", 0.0)),
            controls=[str(c) for c in raw_controls if str(c).strip()],
            slot_id=data.get("slot_id"),
            section=str(data.get("section", "body")),
            limb_group=str(data.get("limb_group", "")),
            limb_mode=str(data.get("limb_mode", "both")),
            is_custom=bool(data.get("is_custom", False)),
            tooltip=str(data.get("tooltip", "")),
        )

    @classmethod
    def from_slot(
        cls,
        slot: PresetSlotDefinition,
        controls: Optional[List[str]] = None,
    ) -> "PickerButtonData":
        return cls(
            button_id=f"slot_{slot.slot_id}",
            label=slot.label,
            x=slot.x,
            y=slot.y,
            width=slot.width,
            height=slot.height,
            color=slot.color,
            shape=slot.shape,
            rotation=slot.rotation,
            controls=list(controls or []),
            slot_id=slot.slot_id,
            section=slot.section,
            limb_group=slot.limb_group,
            limb_mode=slot.limb_mode,
            is_custom=False,
            tooltip=slot.description,
        )


@dataclass
class PresetDefinition:
    """Reusable preset template (e.g., IK Biped, FK Biped, custom future presets)."""

    preset_id: str
    name: str
    description: str
    background_image: str = "body_apose.png"
    canvas_aspect: float = 0.80
    sections: List[SectionDefinition] = field(default_factory=list)
    background_layers: List[BackgroundLayer] = field(default_factory=list)
    default_limb_modes: Dict[str, str] = field(default_factory=dict)
    slots: List[PresetSlotDefinition] = field(default_factory=list)
    builtin: bool = False

    def get_slot(self, slot_id: str) -> Optional[PresetSlotDefinition]:
        for slot in self.slots:
            if slot.slot_id == slot_id:
                return slot
        return None

    def get_section(self, section_id: str) -> Optional[SectionDefinition]:
        for sec in self.sections:
            if sec.section_id == section_id:
                return sec
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "preset_id": self.preset_id,
            "name": self.name,
            "description": self.description,
            "background_image": self.background_image,
            "canvas_aspect": round(self.canvas_aspect, 4),
            "sections": [s.to_dict() for s in self.sections],
            "background_layers": [layer.to_dict() for layer in self.background_layers],
            "default_limb_modes": dict(self.default_limb_modes),
            "slots": [s.to_dict() for s in self.slots],
            "builtin": self.builtin,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PresetDefinition":
        return cls(
            preset_id=str(data["preset_id"]),
            name=str(data.get("name", data["preset_id"])),
            description=str(data.get("description", "")),
            background_image=str(data.get("background_image", "body_apose.png")),
            canvas_aspect=float(data.get("canvas_aspect", 0.80)),
            sections=[SectionDefinition.from_dict(s) for s in data.get("sections", [])],
            background_layers=[
                BackgroundLayer.from_dict(l) for l in data.get("background_layers", [])
            ],
            default_limb_modes={
                str(k): str(v) for k, v in data.get("default_limb_modes", {}).items()
            },
            slots=[PresetSlotDefinition.from_dict(s) for s in data.get("slots", [])],
            builtin=bool(data.get("builtin", False)),
        )


@dataclass
class PresetPageData:
    """Stored button state for a single preset inside a .argus document."""

    preset_id: str
    name: str
    background_image: str = "body_apose.png"
    canvas_aspect: float = 0.80
    sections: List[SectionDefinition] = field(default_factory=list)
    background_layers: List[BackgroundLayer] = field(default_factory=list)
    limb_modes: Dict[str, str] = field(default_factory=dict)
    buttons: List[PickerButtonData] = field(default_factory=list)
    auto_filled: bool = False  # Filled from the scene: slots without a controller are not drawn

    def find_button(self, button_id: str) -> Optional[PickerButtonData]:
        for btn in self.buttons:
            if btn.button_id == button_id:
                return btn
        return None

    def find_by_slot(self, slot_id: str) -> Optional[PickerButtonData]:
        for btn in self.buttons:
            if btn.slot_id == slot_id:
                return btn
        return None

    def is_visible_for_limb_mode(self, limb_group: str, limb_mode: str) -> bool:
        if not limb_group or limb_mode == "both":
            return True
        active_mode = self.limb_modes.get(limb_group)
        if not active_mode:
            return True
        return active_mode == limb_mode

    def modes_of_limb(self, limb_group: str) -> set:
        """{"ik", "fk"}: the views of a limb that have buttons."""
        return {b.limb_mode for b in self.buttons if b.limb_group == limb_group and b.limb_mode in ("ik", "fk")}

    def buttons_for_section(self, section_id: str) -> List[PickerButtonData]:
        return [
            b
            for b in self.buttons
            if b.section == section_id
            and self.is_visible_for_limb_mode(b.limb_group, b.limb_mode)
        ]

    def get_section(self, section_id: str) -> Optional[SectionDefinition]:
        for sec in self.sections:
            if sec.section_id == section_id:
                return sec
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "preset_id": self.preset_id,
            "name": self.name,
            "background_image": self.background_image,
            "canvas_aspect": round(self.canvas_aspect, 4),
            "sections": [s.to_dict() for s in self.sections],
            "background_layers": [layer.to_dict() for layer in self.background_layers],
            "limb_modes": dict(self.limb_modes),
            "auto_filled": bool(self.auto_filled),
            "buttons": [b.to_dict() for b in self.buttons],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PresetPageData":
        return cls(
            preset_id=str(data["preset_id"]),
            name=str(data.get("name", data["preset_id"])),
            background_image=str(data.get("background_image", "body_apose.png")),
            canvas_aspect=float(data.get("canvas_aspect", 0.80)),
            sections=[SectionDefinition.from_dict(s) for s in data.get("sections", [])],
            background_layers=[
                BackgroundLayer.from_dict(l) for l in data.get("background_layers", [])
            ],
            limb_modes={str(k): str(v) for k, v in data.get("limb_modes", {}).items()},
            buttons=[PickerButtonData.from_dict(b) for b in data.get("buttons", [])],
            auto_filled=bool(data.get("auto_filled", False)),
        )


@dataclass
class PickerDocument:
    """Top-level document saved to and loaded from a .argus file."""

    name: str = "Untitled"
    root_controller: str = ""
    namespace: str = ""
    active_preset: str = "ik_biped"
    active_section: str = "body"
    pages: Dict[str, PresetPageData] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def get_active_page(self) -> PresetPageData:
        if self.active_preset not in self.pages:
            self.pages[self.active_preset] = PresetPageData(
                preset_id=self.active_preset,
                name=self.active_preset.upper(),
            )
        return self.pages[self.active_preset]

    def ensure_page(self, preset: PresetDefinition) -> PresetPageData:
        if preset.preset_id not in self.pages:
            self.pages[preset.preset_id] = PresetPageData(
                preset_id=preset.preset_id,
                name=preset.name,
                background_image=preset.background_image,
                canvas_aspect=preset.canvas_aspect,
                sections=list(preset.sections),
                background_layers=list(preset.background_layers),
                limb_modes=dict(preset.default_limb_modes),
            )
        else:
            page = self.pages[preset.preset_id]
            if not page.sections and preset.sections:
                page.sections = list(preset.sections)
            if not page.background_layers and preset.background_layers:
                page.background_layers = list(preset.background_layers)
                page.canvas_aspect = preset.canvas_aspect
            if not page.limb_modes and preset.default_limb_modes:
                page.limb_modes = dict(preset.default_limb_modes)
        return self.pages[preset.preset_id]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "format": ARGUS_FORMAT_ID,
            "version": ARGUS_SCHEMA_VERSION,
            "name": self.name,
            "root_controller": self.root_controller,
            "namespace": self.namespace,
            "active_preset": self.active_preset,
            "active_section": self.active_section,
            "pages": {k: v.to_dict() for k, v in self.pages.items()},
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PickerDocument":
        fmt = data.get("format")
        if fmt and fmt != ARGUS_FORMAT_ID:
            raise ValueError(f"Unsupported .argus file format: {fmt!r}")
        from kallos.picker.core.layout import upgrade

        pages_raw = data.get("pages", {})
        pages: Dict[str, PresetPageData] = {}
        for key, page_dict in pages_raw.items():
            page_copy = dict(page_dict)
            page_copy.setdefault("preset_id", key)
            pages[key] = upgrade(PresetPageData.from_dict(page_copy))
        active = str(data.get("active_preset", "ik_biped"))
        if pages and active not in pages:
            active = next(iter(pages.keys()))
        return cls(
            name=str(data.get("name", "Untitled")),
            root_controller=str(data.get("root_controller", "")),
            namespace=str(data.get("namespace", "")),
            active_preset=active,
            active_section=str(data.get("active_section", "body")),
            pages=pages,
            metadata=dict(data.get("metadata", {})),
        )
