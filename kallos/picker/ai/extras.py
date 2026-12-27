"""Buttons for controllers the preset has no slot for: a second hip control, eyes, jaw, tail, props.

They go to a page section of their own, right side of the character on the left like on the body page, in rows
of one kind. Tweaks and other fine details stay out: the picker is for the controls an animator uses all day.
"""

from __future__ import annotations

from typing import Any, Dict, List

from kallos.picker.ai import lexicon

SECTION_ID = "ai_extra"
SLOT_PREFIX = "ai_extra:"
SECTION_ASPECT = 0.80
LIMIT = 57  # 19 rows of three

_FACE = {"eye", "eyes", "eyeball", "eyelid", "lid", "lids", "pupil", "iris", "brow", "brows", "eyebrow", "lash", "nose",
         "nostril", "cheek", "cheeks", "mouth", "lip", "lips", "jaw", "chin", "teeth", "tooth", "tongue", "facial", "face",
         "facectrl", "faceboard", "emotion", "expression", "phoneme", "viseme", "smile", "blink", "lookat", "look", "aim"}
_FACE_MAIN = {"eye", "eyes", "jaw", "tongue", "lookat", "look", "aim", "face", "facial"}
_SOFT = {"hair", "bang", "bangs", "ponytail", "pony", "braid", "ahoge", "sidelock", "skirt", "cloth", "dress", "cape",
         "cloak", "coat", "jacket", "shirt", "tie", "ribbonbow", "strap", "belt", "buckle", "zipper", "zip", "chain",
         "rope", "scarf", "hood", "hat", "cap", "pocket", "button", "pants", "sleeve", "lock"}
_NOT = {"guide", "guides", "label", "labels", "text", "frame", "arrow", "arrows", "line", "grid", "camera", "cam",
        "light", "stage", "curve", "loc", "locator"}
_GROUPS = ("body", "hand", "foot", "face", "add-on", "soft", "other")
_CAP = {"body": 24, "hand": 24, "foot": 12, "face": 18, "add-on": 18, "soft": 12, "other": 12}


def _words(info: lexicon.Name) -> List[str]:
    out: List[str] = []
    for w in info.tokens:
        seg = None if w in lexicon.WORDS else lexicon._segment(w)
        out += seg or [w]
    return out


def _kind(c: Any, words: set) -> str:
    info = c.info
    if words & _FACE:
        return "face"
    if words & _SOFT:
        return "soft"
    if info.foreign:
        return "add-on"
    if info.finger or info.fing_no is not None or info.palm or info.main == "hand":
        return "hand"
    if info.pivots or info.main in ("foot", "toe"):
        return "foot"
    if info.parts or info.limb or info.modes:
        return "body"
    return "other"


def label_of(info: lexicon.Name) -> str:
    """A short name for the button: "L_arm_elbowPin_ctrl" -> "Elbow Pin"."""
    if info.finger:
        return info.finger.title() + ("" if info.chain_no is None else " %d" % info.chain_no)
    keep = []
    for w in info.tokens:
        kind = lexicon.WORDS.get(w, ("", ""))[0]
        if kind == "side" or kind == "noise" and len(info.tokens) > 1:
            continue
        keep.append(w)
    keep = keep or info.tokens or [info.raw]
    if len(" ".join(keep)) > 14 and len(keep) > 2 and lexicon.WORDS.get(keep[0], ("", ""))[0] == "limb":
        keep = keep[1:]
    text = " ".join(w.upper() if w in ("ik", "fk", "pv") else w[:1].upper() + w[1:] for w in keep)
    return text if len(text) <= 15 else text[:14].rstrip() + "…"


def collect(rows: List[Any], everything: List[Any]) -> List[Dict[str, str]]:
    """[{name, label, side, group}] of the controls that deserve a button, the most useful first."""
    found = []
    for c in rows:
        info = c.info
        words = set(_words(info))
        if info.tweak or words & _NOT or c.inner:
            continue
        kind = _kind(c, words)
        up = everything[c.up] if c.up >= 0 else None
        same = up is not None and lexicon.mirror_key(up.name)[:2] == lexicon.mirror_key(c.name)[:2]
        if kind == "soft" and same:
            continue  # the first control of a strand moves the strand
        if kind == "other" and not c.moves and not c.other and not c.below:
            continue
        rank = 0.0
        if kind == "face":
            rank = 0.0 if words & _FACE_MAIN else 1.0
        elif kind == "add-on" and same:
            rank = 1.0
        found.append((_GROUPS.index(kind), rank, c.depth, c.i, kind, c))
    # A pair stays together, also where the list is cut
    first: Dict[Any, Any] = {}
    for t in found:
        key = (t[4], lexicon.mirror_key(t[5].name))
        first[key] = min(first.get(key, t[:4]), t[:4])
    found.sort(key=lambda t: (first[(t[4], lexicon.mirror_key(t[5].name))], t[:4]))
    count: Dict[str, int] = {}
    out: List[Dict[str, str]] = []
    for _g, _r, _d, _i, kind, c in found:
        if count.get(kind, 0) >= _CAP[kind] or len(out) >= LIMIT:
            continue
        count[kind] = count.get(kind, 0) + 1
        side = c.side if c.side in ("l", "r") and c.sided_by != "place" and c.info.side != "c" else "c"
        out.append({"name": c.name, "label": label_of(c.info), "side": side,
                    "group": kind, "pair": " ".join(lexicon.mirror_key(c.name))})
    return out


def attach(page: Any, extras: List[Dict[str, str]]) -> int:
    """Put the buttons on the page, in a section of their own. Returns their number.

    Called after the slots were filled: that step has already taken the AI's earlier buttons away. The section
    also stays while the user has own buttons in it. A preset saved from such a page brings its own buttons."""
    from kallos.picker.core.models import SectionDefinition

    there = [b for b in page.buttons if b.section == SECTION_ID]
    if any((b.slot_id or "").startswith(SLOT_PREFIX) for b in there):
        return 0
    buttons = build_buttons(extras)
    page.buttons = page.buttons + buttons
    if (buttons or there) and all(s.section_id != SECTION_ID for s in page.sections):
        page.sections = page.sections + [SectionDefinition(SECTION_ID, "More", SECTION_ASPECT)]
    return len(buttons)


def build_buttons(extras: List[Dict[str, str]]) -> List[Any]:
    """Picker buttons in three columns: right side, middle, left side. A pair shares its row."""
    from kallos.picker.core import presets
    from kallos.picker.core.models import PickerButtonData

    lanes = {"r": 0.19, "c": 0.50, "l": 0.81}
    colors = {"r": presets.COLOR_RIGHT, "c": presets.COLOR_CENTER, "l": presets.COLOR_LEFT}
    rows: List[Dict[str, Dict[str, str]]] = []
    breaks = set()
    for group in _GROUPS:
        start = len(rows)
        for e in (e for e in extras if e["group"] == group):
            spot = None
            for row in rows[start:]:
                mate = row.get({"l": "r", "r": "l"}.get(e["side"], ""))
                if e["side"] not in row and mate is not None and mate["pair"] == e["pair"]:
                    spot = row
                    break
            if spot is None:
                for row in rows[start:]:
                    if e["side"] == "c" and "c" not in row or e["side"] != "c" and not set(row) & {"l", "r"}:
                        spot = row
                        break
            if spot is None:
                spot = {}
                rows.append(spot)
            spot[e["side"]] = e
        if len(rows) > start and start:
            breaks.add(start)
    if not rows:
        return []
    gap = 0.5
    units = len(rows) + gap * len(breaks)
    step = min(0.058, 0.92 / max(1.0, units))
    y = 0.04 + step / 2
    out = []
    for k, row in enumerate(rows):
        if k in breaks:
            y += gap * step
        for side in ("r", "c", "l"):
            e = row.get(side)
            if e is None:
                continue
            out.append(PickerButtonData(
                button_id="slot_" + SLOT_PREFIX + e["name"], slot_id=SLOT_PREFIX + e["name"], label=e["label"], x=lanes[side], y=round(y, 4), width=0.28,
                height=round(step * 0.78, 4), color=colors[side], shape="rounded_rect", controls=[e["name"]],
                section=SECTION_ID, tooltip=e["name"]))
        y += step
    return out
