"""Where the buttons go when the number of controllers differs from character to character.

    arrange()   spreads the neck, spine and hip buttons over the middle of the body and the toe buttons over the toes,
                and names them by what is there: "Spine" alone, or "Spine 1", "Spine 2" from below
    upgrade()   brings pages of older picker files to the present sections: heel, ball, tip and the side tilts moved
                from the body to the Foot page, and a hip control no longer sits on a "Spine 1" button

The slot ids stay the same for ever: files and the memory of the built-in AI refer to them.
"""

from __future__ import annotations

from typing import Any, Dict, List

FEET = "feet"
PIVOTS = ("heel", "ball", "toe_tip", "bank_in", "bank_out")
TOES = ("big", "index", "middle", "ring", "pinky")
TOE_WORD = {"big": "big", "index": "second", "middle": "middle", "ring": "fourth", "pinky": "little"}
_TOE_TAG = {"big": "B", "index": "I", "middle": "M", "ring": "R", "pinky": "P"}

# Middle line of each toe in pixels of foot_silhouette.png: knuckle, tip, width of the buttons
_TOE_LINE = {
    "big": ((203, 284), (219, 124), 72),
    "index": ((321, 264), (331, 110), 52),
    "middle": ((389, 284), (404, 148), 49),
    "ring": ((443, 320), (461, 198), 45),
    "pinky": ((501, 366), (513, 264), 41),
}

# From below: the control of the hips, the control of the whole body, then the spine up to the chest
_SPINE = ("spine_low", "spine_mid", "spine_up", "spine_top")
_PELVIS_Y, _CHEST_Y = 0.468, 0.264
_ROOM = (0.291, 0.445)  # between the chest button and the hip button, in body_apose.png coords
_NOT_HIP = ("cog", "body", "root", "gravity", "torso", "center", "centre", "waist", "koshi")


def _slots(page: Any) -> Dict[str, Any]:
    return {b.slot_id: b for b in page.buttons if b.slot_id and not getattr(b, "is_custom", False)}


def _is_pelvis(controls: List[str]) -> bool:
    from kallos.picker.ai import lexicon

    info = lexicon.read(controls[0].split("|")[-1].split(":")[-1]) if controls else None
    return info is not None and bool({"pelvis", "cog"} & set(info.parts)) and not set(info.tokens) & set(_NOT_HIP) \
        and info.main in ("pelvis", "cog")


def place_toe(item: Any, no: int, count: int) -> None:
    """Put joint `no` of `count` on its toe."""
    from kallos.picker.core import presets

    toe, side = item.slot_id.split("_")[1], "right" if item.slot_id.endswith("_r") else "left"
    (x0, y0), (x1, y1), wide = _TOE_LINE[toe]
    at = 0.5 if count == 1 else (no - 1) / (count - 1.0)
    margin = 0.14 if count == 2 else 0.0
    at = margin + at * (1.0 - 2 * margin)
    length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    item.x, item.y = presets._foot_xy(x0 + (x1 - x0) * at, y0 + (y1 - y0) * at, side)
    item.width, item.height = presets._foot_size(wide, length * {1: 0.72, 2: 0.56}.get(count, 0.41))
    turn = {"big": 5.0, "index": 3.5, "middle": 6.0, "ring": 8.0, "pinky": 7.0}[toe]
    item.rotation = -turn if side == "right" else turn
    item.label = _TOE_TAG[toe] + (str(no) if count > 1 else "")


def arrange(page: Any) -> None:
    """Spread the buttons of the middle of the body and of the toes evenly over the ones that are there."""
    from kallos.picker.core import presets

    slots = _slots(page)

    def put(b, y, height, width=None, label=None, shape=None, color=None):
        b.x, b.y = presets._body_xy(0.5, y)
        b.height = height
        b.width = width or b.width
        b.label = label or b.label
        b.shape = shape or b.shape
        b.color = color or b.color

    # Neck
    low, high = slots.get("neck"), slots.get("neck_02")
    if low is not None and high is not None:
        put(low, 0.1765, 0.0265, 0.080, "Neck 1")
        put(high, 0.1475, 0.0265, 0.068, "Neck 2")
    elif low is not None or high is not None:
        put(low or high, 0.162, 0.032, 0.074, "Neck")
    # Hip and body control: one alone takes the place of the hips
    cog, hip = slots.get("cog"), slots.get("hip")
    if hip is not None:
        put(hip, _PELVIS_Y, 0.048, 0.144, "Hip", "pelvis_basin", presets.COLOR_CENTER)
    if cog is not None and hip is None:
        put(cog, _PELVIS_Y, 0.048, 0.144, "Hip" if _is_pelvis(cog.controls) else "COG", "pelvis_basin",
            presets.COLOR_CENTER)
    # Spine, evenly between the hips and the chest
    spine = [slots[s] for s in _SPINE if s in slots]
    for k, b in enumerate(spine):
        b.label = "Spine %d" % (k + 1) if len(spine) > 1 else "Spine"
    rows = ([cog] if cog is not None and hip is not None else []) + spine
    if rows:
        top, bottom = _ROOM
        if "chest" not in slots:
            top = 0.245
        step = min(0.062, (bottom - top) / len(rows))
        height = round(min(0.032, step * 0.80), 4)
        start = (top + bottom) / 2 + step * (len(rows) - 1) / 2
        for k, b in enumerate(rows):
            y = start - k * step
            if b is cog:
                put(b, y, height, 0.176, "COG", "cog_belt", presets.COLOR_COG)
            else:
                put(b, y, height, round(0.106 + 0.012 * k / max(1, len(rows) - 1), 4))
    # Toes
    for side in "rl":
        for toe in TOES:
            joints = [slots[s] for s in ("toe_%s_%02d_%s" % (toe, n, side) for n in (1, 2, 3)) if s in slots]
            for k, b in enumerate(joints):
                place_toe(b, k + 1, len(joints))


def _upgrade_items(items: List[Any], hips: bool) -> None:
    """Move the foot pivots to the Foot page, in the shape they have there. Buttons and slots alike."""
    from kallos.picker.core import presets

    new = {s.slot_id: s for s in presets._foot_pivot_slots()}
    for b in items:
        s = new.get(b.slot_id or "")
        if s is None or getattr(b, "is_custom", False) or b.section != "body":
            continue
        b.section, b.x, b.y, b.width, b.height = s.section, s.x, s.y, s.width, s.height
        b.shape, b.rotation, b.limb_group, b.limb_mode = s.shape, s.rotation, "", "both"
    if not hips:
        return
    by_id = {b.slot_id: b for b in items if b.slot_id and not b.is_custom}
    low = by_id.get("spine_low")
    if low is not None and "hip" not in by_id and _is_pelvis(low.controls):
        low.slot_id, low.button_id = "hip", "slot_hip"
        low.tooltip = next(s.description for s in presets._shared_torso_head_slots() if s.slot_id == "hip")
        by_id["hip"] = by_id.pop("spine_low")
        by_id["hip"].label = "Hip"


_OLD_Y = {"chest": 0.264, "spine_mid": 0.338, "spine_low": 0.400, "cog": 0.468, "neck": 0.162}


def upgrade(page: Any) -> Any:
    """A page of an older picker file: add the Foot page and move its buttons there. Does nothing to a present one."""
    if any(s.section_id == FEET for s in page.sections) or not any(s.section_id == "hands" for s in page.sections):
        return page
    from kallos.picker.core import presets

    slots = _slots(page)
    # Only a middle that the user has not moved by hand is spread again
    tidy = all(abs(slots[k].y - presets._body_xy(0.5, y)[1]) < 0.002 and abs(slots[k].x - 0.5) < 0.002
               for k, y in _OLD_Y.items() if k in slots)
    _add_section(page)
    _upgrade_items(page.buttons, True)
    page.auto_filled = page.auto_filled or len(slots) >= 10
    if tidy:
        arrange(page)
    return page


def upgrade_preset(preset: Any) -> Any:
    """The same for a preset the user saved with an older version."""
    if any(s.section_id == FEET for s in preset.sections) or not any(s.section_id == "hands" for s in preset.sections):
        return preset
    _add_section(preset)
    _upgrade_items(preset.slots, False)
    return preset


def _add_section(owner: Any) -> None:
    from kallos.picker.core import presets

    at = 1 + max(i for i, s in enumerate(owner.sections) if s.section_id == "hands")
    owner.sections = owner.sections[:at] + [s for s in presets._biped_sections() if s.section_id == FEET] + \
        owner.sections[at:]
    if owner.background_layers:
        owner.background_layers = owner.background_layers + [
            layer for layer in presets._biped_background_layers() if layer.section == FEET]
