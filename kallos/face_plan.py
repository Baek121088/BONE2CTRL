# -*- coding: utf-8 -*-
"""Where every morph goes on the face board. No Maya in here, so it can be tested on any character.

face_motion says what each morph moves. This module turns that into

  seats()     one Seat per morph: board role, part, side, a short unique label, shown or not (and why not)
  controls()  sliders, two-way sliders and four-way pads: opposites share one, numbered variants share one
  arrange()   rectangles next to the part of the face they move: brows above, eyes and mouth at both
              sides of the head, speech under the chin
"""

import re
from collections import OrderedDict, defaultdict

from .face_names import OPPOSITE, VOWELS

REGION = {"Brow": "Brow", "Eye": "Eye", "Mouth": "Mouth", "Cheek": "NoseCheek", "Teeth": "TeethTongue"}
PART = {v: k for k, v in REGION.items()}
EXTRA = {"Brow": "BrowExtra", "Eye": "EyeExtra", "Mouth": "MouthExtra", "Cheek": "NoseExtra", "Teeth": "TeethExtra"}
# what the words of a name mean on the board. "_" takes the side of the morph.
SAID = {
    "Brow": {"Up": "BrowUp", "Down": "BrowDown", "Angry": "BrowAngry", "Trouble": "BrowSad", "Sad": "BrowSad",
             "Serious": "BrowSerious", "Joy": "BrowJoy", "Smile": "BrowJoy", "Forward": "BrowForward",
             "Up_": "BrowUp_", "Down_": "BrowDown_"},
    "Eye": {"Close": "Blink", "Blink": "Blink", "Half": "EyeHalf", "Surprise": "EyeWide", "Wide": "EyeWide",
            "Stare": "EyeWide", "Pupil Small": "PupilSmall", "Pupil Big": "PupilBig",
            "Close_": "Wink_", "Blink_": "Wink_", "Wink_": "Wink_", "Surprise_": "EyeWide_", "Wide_": "EyeWide_",
            "Stare_": "EyeWide_", "Squint_": "EyeSquint_", "Pupil Up_": "LookUp_", "Pupil Down_": "LookDown_",
            "Pupil In_": "LookIn_", "Pupil Out_": "LookOut_"},
    "Cheek": {"Blush": "Blush", "Puff": "CheekPuff", "Sneer": "Sneer", "Puff_": "CheekPuff_",
              "Sneer_": "Sneer_", "Squint_": "CheekSquint_"},
    "Mouth": {"Open": "JawOpen", "Jaw Open": "JawOpen", "Up": "MouthUp", "Down": "MouthDown", "Left": "MouthLeft",
              "Right": "MouthRight", "Move Left": "MouthLeft", "Move Right": "MouthRight", "Wide": "MouthWide",
              "Narrow": "MouthNarrow", "Smile": "MouthSmile", "Grin": "MouthSmile", "Corner Up": "CornerUp",
              "Corner Down": "CornerDown", "Pout": "Pout", "Wa": "Wa", "Smile_": "Smile_", "Corner Up_": "Smile_",
              "Corner Down_": "Frown_", "Frown_": "Frown_", "Wide_": "Stretch_"},
    "Teeth": {"Tongue Out": "TongueOut", "Tongue": "TongueOut"},
}
# roles that work from movement alone, for characters whose names say nothing
SHOWN_BY_MOVEMENT = {"Brow": {"Up": "BrowUp", "Down": "BrowDown", "Up_": "BrowUp_", "Down_": "BrowDown_"},
                     "Eye": {"Close": "Blink", "Close_": "Wink_"}}
# roles a morph may take although it is one of several numbered variants
CORE = ("Blink", "Wink_L", "Wink_R", "JawOpen") + VOWELS
SOUNDS = frozenset(VOWELS + ("N", "M", "BMP", "FV", "PP", "FF", "TH", "DD", "KK", "CH", "SS", "RR", "Sil"))
LABEL_MAX = 11


class Seat(object):
    """The place of one morph on the board."""

    __slots__ = ("name", "role", "part", "side", "label", "shown", "why", "effect", "manual", "reading")

    def __init__(self, name, reading):
        self.name, self.reading = name, reading
        self.role, self.label, self.why = "Other", "", ""
        self.part = reading.place if reading else ""
        self.side = reading.side if reading else "C"
        self.effect = bool(reading and reading.effect)
        self.shown, self.manual = True, False


def _region_ok(role, seat, info):
    region, side = info[role][1], info[role][2]
    return PART.get(region) == seat.part and (side == seat.side if side in "LR" else seat.side == "C")


def _role_from(table, words, side):
    key = " ".join(words)
    if side == "C":
        return table.get(key)
    found = table.get(key + "_")
    return found + side if found else None


def _choices(seat, guess, info):
    """[(rank, role)], best first."""
    r = seat.reading
    out = []
    if seat.side in ("L", "R") and guess[-2:] in ("_L", "_R"):
        guess = guess[:-1] + seat.side  # some models have the sides of their names the wrong way round
    if guess in info and info[guess][3] is not None and _region_ok(guess, seat, info):
        out.append((2, guess))
    named = r.named
    if named.words or named.sound or named.side and seat.side == "C":
        if named.sound in VOWELS and seat.part == "Mouth" and seat.side == "C":
            out.append((2, named.sound))
        found = _role_from(SAID.get(seat.part, {}), r.words, seat.side)
        if found == "Blink" and "Close" not in r.motion and r.motion:
            found = None
        if r.words == ["Smile"] and seat.part == "Eye" and "Close" in r.motion:
            found = "EyeSmile" if seat.side == "C" else "Wink2_" + seat.side
        if found:
            out.append((3, found))
    else:
        found = _role_from(SHOWN_BY_MOVEMENT.get(seat.part, {}), r.motion, seat.side)
        if found:
            out.append((4, found))
    return [(rank, role) for rank, role in out if role in info]


def seats(readings, guesses, info, saved=None, busy=()):
    """{name: Seat}. `guesses` {name: role from the older name rules}, `info` facial_ai.ROLE_INFO,
    `saved` the layout kept on the blendShape {name: {"role", "label", "manual"}}, `busy` morphs with keys or a value.

    Order of trust: a role the user picked, the measured place, the AI's meaning, the name.
    """
    saved = saved or {}
    out = OrderedDict((r.name, Seat(r.name, r)) for r in readings)
    families = defaultdict(set)
    for r in readings:
        if r.named.variant and (r.named.words or r.named.sound):
            families[(r.place, r.side, r.named.stem)].add(r.named.variant)
    wanted = []
    for order, (name, seat) in enumerate(out.items()):
        r, plan = seat.reading, saved.get(name) or {}
        role = plan.get("role")
        role = role if role in info else None
        if role and plan.get("manual"):
            seat.manual = True
            seat.role = role
            if role == "skip":
                seat.shown, seat.why = False, "chosen"
                continue
            region, side = info[role][1], info[role][2]
            seat.part = PART.get(region, seat.part)
            seat.effect = role == "Effect"
            if side in ("L", "R"):
                seat.side = side
            elif info[role][3] is not None:
                seat.side = "C"
            if info[role][3] is not None:
                wanted.append((0, 0, order, role, name))
            continue
        if r.still or r.body:
            seat.role = "skip"
            seat.shown, seat.why = name in busy, "body" if r.body else "still"
            if seat.shown:
                seat.role = "Other"
            continue
        if role == "skip" and name not in busy:
            seat.role, seat.shown, seat.why = "skip", False, "ai"
            continue
        if r.same and name not in busy and r.same in out and out[r.same].shown:
            seat.role, seat.shown, seat.why = "skip", False, "copy"
            continue
        seat.role = EXTRA.get(seat.part, "Other")
        # an answer like "another eye shape, label Sulk" also says that it is none of the roles its name suggests
        other = role and info[role][3] is None and PART.get(info[role][1]) == seat.part and (
            info[role][2] in ("C", seat.side))
        if seat.side != "C" and seat.role + "_" + seat.side in info:
            seat.role += "_" + seat.side
        if seat.effect:
            seat.role = "Effect"
        elif role == "Speech" and other or not other and r.named.sound and seat.part == "Mouth":
            seat.role = "Speech"
        if seat.effect or other:
            continue
        n = len(families.get((r.place, r.side, r.named.stem), ()))
        choices = _choices(seat, guesses.get(name, ""), info)
        if role and info[role][3] is not None and _region_ok(role, seat, info):
            choices.insert(0, (1, role))
        for rank, found in choices:
            if n >= 3 and found not in CORE and rank > 1:
                continue
            wanted.append((rank, 0 if r.named.variant in ("", "1") else 1, len(name) * 10000 + order, found, name))
    # every specific role once; the others keep the ...Extra role of their part
    taken, placed = set(), set()
    twin = mirrors(out)
    asked = {(name, role) for _rank, _numbered, _order, role, name in wanted}

    def order(item):
        # of two morphs that want a role, the one whose partner fits the same role on the other side
        rank, numbered, place, role, name = item
        across = role[:-1] + {"L": "R", "R": "L"}.get(role[-1], "")
        return rank, numbered, role[-2:] in ("_L", "_R") and (twin.get(name), across) not in asked, place, role

    for _rank, _numbered, _order, role, name in sorted(wanted, key=order):
        if role in taken or name in placed:
            continue
        taken.add(role)
        placed.add(name)
        out[name].role = role
    _labels(out, info, saved)
    return out


def _spelled(seat, everything=False):
    """The morph's own spelling without the part and the side: B_Cheerful_L -> Cheerful."""
    from . import face_names as names

    raw = seat.name.split(":")[-1]
    words = []
    for piece in names._pieces(raw):
        low = piece.lower()
        if piece.isdigit():
            words.append(piece.lstrip("0") or "0")
            continue
        if not re.match(r"[a-z]+$", low) or low in ("l", "r"):
            continue
        entry = names._LATIN.get(low)
        if entry and (entry[0] == "side" or not entry[1]):
            continue
        if not everything and (low in names._NOISE or seat.reading and low == seat.reading.named.prefix):
            continue
        words.append(piece[:3].title() if low in names._NOISE else piece[:1].upper() + piece[1:])
    return "" if all(w.isdigit() for w in words) else "".join(words)


def _labels(out, info, saved):
    """Short ASCII labels, each only once within a part and side."""
    groups = defaultdict(list)
    for seat in out.values():
        text = re.sub(r"[^A-Za-z0-9_\-+]", "", str((saved.get(seat.name) or {}).get("label") or ""))
        text = re.sub(r"_[LR]$", "", text)
        role_label = info[seat.role][3]
        if role_label:
            text = re.sub(r"_[LR]$", "", role_label) if info[seat.role][2] in ("L", "R") else role_label
        seat.label = text or (seat.reading.label if seat.reading else "") or _spelled(seat) or "Morph"
        if seat.effect and seat.side in ("L", "R"):
            seat.label = seat.label[:LABEL_MAX - 2] + "_" + seat.side  # effects of both sides stand together
        if seat.shown:
            groups[("Effect", "") if seat.effect else (seat.part, seat.side)].append(seat)
    for members in groups.values():
        same = defaultdict(list)
        for seat in members:
            same[seat.label[:LABEL_MAX].upper()].append(seat)
        used = {k for k, v in same.items() if len(v) == 1}
        for key, clash in same.items():
            if len(clash) == 1:
                continue
            fixed = [s for s in clash if info[s.role][3] is not None]
            if fixed:  # the label of a role stays; the others are renamed
                used.add(key)
                clash = [s for s in clash if s not in fixed]
            for seat in clash:
                text, n = "", 0
                for found in (_spelled(seat), _spelled(seat, True)):
                    if found and found[:LABEL_MAX].upper() not in used:
                        text = found[:LABEL_MAX]
                        break
                while not text:
                    mark = "" if n == 0 else "_" + (chr(65 + n) if n < 26 else str(n))
                    found = seat.label[:LABEL_MAX - len(mark)] + mark
                    text = "" if found.upper() in used else found
                    n += 1
                seat.label = text
                used.add(text.upper())


# ---------------------------------------------------------------------------
# controls
# ---------------------------------------------------------------------------
class Control(object):
    """One handle. bind: {"pos_x" / "neg_x" / "pos_y" / "neg_y": morph}; a plain slider uses pos_x only."""

    __slots__ = ("kind", "bind", "title", "marks", "part", "side", "x", "y", "pair")

    def __init__(self, kind, bind, title, marks, seat):
        self.kind, self.bind, self.title, self.marks = kind, bind, title, marks
        self.part, self.side = seat.part, seat.side
        self.x = self.y = 0.0
        self.pair = None  # the same number on both sides for controls that mirror one another

    @property
    def names(self):
        return list(self.bind.values())


_AXES = {"Up": "pos_y", "Down": "neg_y", "Left": "pos_x", "Right": "neg_x", "Open": "pos_y", "Close": "neg_y",
         "Wide": "pos_x", "Narrow": "neg_x", "Big": "pos_x", "Small": "neg_x", "Forward": "pos_x", "Back": "neg_x",
         "Thick": "pos_x", "Thin": "neg_x"}
_ACROSS = ("Left", "Right", "In", "Out")
_ORDER = {"pos_y": 0, "neg_y": 1, "pos_x": 2, "neg_x": 3}


def _direction(seat):
    """(direction word, the other words) when the name says a direction."""
    r = seat.reading
    if not r or not (r.named.words or r.named.side):
        return None
    words = [w for w in r.words if w in OPPOSITE]
    if len(words) != 1:
        return None
    return words[0], tuple(w for w in r.words if w != words[0])


def _axis(word, side):
    if word in ("In", "Out"):
        out = "pos_x" if side == "L" else "neg_x"
        return out if word == "Out" else ("neg_x" if out == "pos_x" else "pos_x")
    return _AXES[word]


def clash(one, other, busy):
    """Two morphs that both have keys or a value need an axis each. `busy` {morph: key owner} lets those stay together
    that are played by the same keys already."""
    return one in busy and other in busy and not (isinstance(busy, dict) and busy[one] == busy[other])


def _free(bind, busy):
    return not any(clash(bind.get("pos_" + a), bind.get("neg_" + a), busy) for a in "xy")


def _pair(bind, title, marks, seat):
    """A pad with one axis is a two-way slider."""
    if len(bind) == 2 and set(bind) in ({"pos_x", "neg_x"}, {"pos_y", "neg_y"}):
        turn = {"pos_y": "pos_x", "neg_y": "neg_x"}
        return Control("pair", {turn.get(k, k): v for k, v in bind.items()}, title,
                       {turn.get(k, k): v for k, v in marks.items()}, seat)
    return Control("pad", bind, title, marks, seat)


def controls(names, table, busy=()):
    """Group morphs of one part and side that belong on one handle."""
    out = []
    groups = OrderedDict()
    for n in names:
        s = table[n]
        groups.setdefault((s.part, s.side, s.effect), []).append(n)
    for members in groups.values():
        left = list(members)
        # 1. directions: up, down, left, right of the same thing
        ways = OrderedDict()
        for n in members:
            found = _direction(table[n])
            if found and not table[n].manual and table[n].reading:
                word, rest = found
                sort = "move" if word in ("Up", "Down") + _ACROSS else min(word, OPPOSITE[word])
                slot = ways.setdefault((rest, table[n].reading.named.variant, sort), OrderedDict())
                slot.setdefault(word, n)
        for (rest, variant, _sort), found in ways.items():
            for word in [w for w in found if OPPOSITE[w] not in found]:
                del found[word]
            if not found:
                continue
            seat = table[next(iter(found.values()))]
            parts = [found]
            if {"In", "Out", "Left", "Right"} <= set(found):
                parts = [{k: v for k, v in found.items() if k not in ("In", "Out")},
                         {k: v for k, v in found.items() if k in ("In", "Out")}]
            for part in parts:
                bind = {_axis(w, seat.side): n for w, n in part.items()}
                if not _free(bind, busy):
                    continue
                title = "".join(rest) + variant
                out.append(_pair(bind, title, {_axis(w, seat.side): w for w in part}, seat))
                left = [n for n in left if n not in part.values()]
        # 2. numbered variants of the same expression
        kin = OrderedDict()
        for n in left:
            r = table[n].reading
            if r and (r.named.words or r.named.sound) and not table[n].manual:
                source = re.sub(r"[\d_\W]+", "", n.lower())
                kin.setdefault((r.named.stem, tuple(r.words), source), []).append(n)
        merged = OrderedDict()
        for (stem, words, source), found in kin.items():
            # the unnumbered one belongs to its numbered variants
            merged.setdefault((stem, words), []).append(found)
        for (stem, words), lists in merged.items():
            sets = []
            for found in lists:
                marks = {table[n].reading.named.variant for n in found}
                home = next((s for s in sets if not marks & {table[n].reading.named.variant for n in s}), None)
                if home is None:
                    sets.append(list(found))
                else:
                    home += found
            for found in sets:
                found.sort(key=lambda n: [int(x) if x.isdigit() else 0 for x in
                                          re.split(r"\D+", table[n].reading.named.variant or "0")])
                for i in range(0, len(found), 4):
                    chunk = found[i:i + 4]
                    if len(chunk) < 2:
                        continue
                    seat = table[chunk[0]]
                    bind = _spread(chunk, busy)
                    if bind is None:
                        continue
                    marks = {a: table[n].reading.named.variant or "1" for a, n in bind.items()}
                    out.append(_pair(bind, _title(seat, chunk, table), marks, seat))
                    left = [n for n in left if n not in chunk]
        # 3. morphs without a meaning that move exactly the other way
        for n in list(left):
            r = table[n].reading
            other = r.opposite if r else None
            if n in left and other in left and _mute(r) and _mute(table[other].reading) and not (
                    clash(n, other, busy)):
                first, second = (n, other) if r.words[:1] in (["Left"], ["Up"], ["Wide"], ["Open"]) else (other, n)
                out.append(Control("pair", {"pos_x": first, "neg_x": second}, "",
                                   {"pos_x": table[first].label, "neg_x": table[second].label}, table[n]))
                left = [x for x in left if x not in (n, other)]
        for n in left:
            out.append(Control("slider", {"pos_x": n}, table[n].label, {}, table[n]))
        titles = defaultdict(list)
        for c in out:
            if c.names[0] in members and c.kind != "slider" and c.title:
                titles[c.title.upper()].append(c)
        for found in titles.values():
            for c in found if len(found) > 1 else ():
                own = re.sub(r"\d+", "", _spelled(table[c.names[0]], True))
                c.title = own[:LABEL_MAX] or c.title
    return out


def _mute(r):
    return not (r.named.words or r.named.sound or r.named.side and r.side == "C")


def _spread(chunk, busy):
    """Variants clockwise from the top, or left and right. Two keyed ones never share an axis."""
    axes = ["neg_x", "pos_x"] if len(chunk) == 2 else ["pos_y", "pos_x", "neg_y", "neg_x"][:len(chunk)]
    bind = dict(zip(axes, chunk))
    if _free(bind, busy):
        return bind
    keyed = [n for n in chunk if n in busy]
    if len(chunk) < 3 or len(keyed) != 2:
        return None
    rest = [n for n in chunk if n not in keyed]
    return dict(zip(["pos_y", "pos_x", "neg_y", "neg_x"], keyed + rest))


def _title(seat, chunk, table):
    r = seat.reading
    text = r.label
    if r.named.variant and text.endswith(r.named.variant):
        text = text[:-len(r.named.variant)]
    out = [_spelled(table[n], True) for n in chunk]
    if all(t.startswith("Out") for t in out):
        text = "Out" + text  # output_mouth_Angry01 beside Mouth_Angry01
    return text


# ---------------------------------------------------------------------------
# rectangles
# ---------------------------------------------------------------------------
SLOT_W, ROW_H, HEAD_H = 10.4, 3.55, 2.3
GAP, EDGE = 1.3, 1.1
# height of each part measured from the centre of the head drawing
LEVEL = {"Brow": 17.0, "Eye": 2.0, "Cheek": -9.0, "Mouth": -19.0, "Teeth": -30.0, "Effect": -36.0, "": -38.0}
TITLES = {("Brow", "C"): "BROWS", ("Brow", "S"): "BROW", ("Eye", "C"): "BOTH EYES", ("Eye", "S"): "EYE",
          ("Cheek", "C"): "NOSE / CHEEKS", ("Cheek", "S"): "CHEEK", ("Mouth", "C"): "MOUTH",
          ("Mouth", "S"): "MOUTH", ("Teeth", "C"): "TEETH / TONGUE", ("Teeth", "S"): "TEETH / TONGUE",
          ("Whole", "C"): "WHOLE FACE", ("Whole", "S"): "WHOLE FACE", ("Effect", "C"): "EFFECTS",
          ("Speech", "C"): "SPEECH", ("", "C"): "OTHER", ("", "S"): "OTHER"}


class Block(object):
    """A titled group of controls. (x, y) is its top left corner, y goes up."""

    __slots__ = ("title", "part", "items", "x", "y", "w", "h", "level")

    def __init__(self, title, part, items):
        self.title, self.part, self.items = title, part, items
        self.x = self.y = self.w = self.h = 0.0
        self.level = LEVEL.get(part, 0.0)


def _rows(control):
    return 2 if control.kind == "pad" else 1


def _pack(items, cols):
    """Fill `cols` columns evenly. Returns (rows, [(control, column, row)])."""
    tops = [0] * cols
    out = []
    # those with a partner on the other side first, so that both sides look the same
    for c in sorted(items, key=lambda c: (c.pair is None, -_rows(c), c.pair or 0)):
        col = tops.index(min(tops))
        out.append((c, col, tops[col]))
        tops[col] += _rows(c)
    return max(tops), out


def _set(block, x, y, cols, flip=False):
    """`flip`: the first column is the right one, as in a mirror."""
    rows, found = _pack(block.items, cols)
    block.x, block.y, block.w = x, y, cols * SLOT_W
    block.h = HEAD_H + rows * ROW_H
    for c, col, row in found:
        c.x, c.y = x + (cols - 1 - col if flip else col) * SLOT_W, y - HEAD_H - row * ROW_H


def _height(blocks, cols):
    return sum(HEAD_H + _pack(b.items, cols)[0] * ROW_H + GAP for b in blocks)


def _band(blocks, width, x, y):
    """Blocks beside one another across the board. Returns the height used."""
    room = max(1, int((width + 0.01) / SLOT_W))
    if not blocks:
        return 0.0
    rows = 2 if any(c.kind == "pad" for b in blocks for c in b.items) else 1
    while True:
        cols = []
        for b in blocks:
            n = 1
            while _pack(b.items, n)[0] > rows:
                n += 1
            cols.append(n)
        if sum(cols) <= room:
            break
        rows += 1
    at = x + (width - sum(cols) * SLOT_W) * 0.5
    for b, n in zip(blocks, cols):
        _set(b, at, y, n)
        at += n * SLOT_W
    return HEAD_H + rows * ROW_H + GAP


def arrange(names, table, busy, frame_w, frame_top, frame_bottom, screen_left="R"):
    """Place everything that is not inside the head drawing.

    Returns {"blocks", "wing", "top", "bottom", "width", "height", "cx", "cy"}; coordinates start at the top
    left corner of the whole board.
    """
    groups = defaultdict(list)
    for c in controls(names, table, busy):
        seat = table[c.names[0]]
        if seat.effect:
            groups[("Effect", "C")].append(c)
        elif seat.part == "Mouth" and seat.side == "C" and seat.reading and seat.reading.named.sound:
            groups[("Speech", "C")].append(c)
        else:
            groups[(seat.part, seat.side)].append(c)
    twin = mirrors(table)
    for (part, side), found in groups.items():
        other = {n: c for c in groups.get((part, "L"), ()) for n in c.names} if side == "R" else {}
        for i, c in enumerate(found):
            to = [other[twin[n]] for n in c.names if twin.get(n) in other]
            if to and to[0].pair is None and _rows(to[0]) == _rows(c):
                c.pair = to[0].pair = i
    if screen_left == "L":
        swap = {"pos_x": "neg_x", "neg_x": "pos_x"}
        for found in groups.values():
            for c in found:
                # only real directions follow the mirrored face; numbered variants stay readable
                if c.kind != "slider" and set(c.marks.values()) & {"Left", "Right", "In", "Out"}:
                    c.bind = {swap.get(k, k): v for k, v in c.bind.items()}
                    c.marks = {swap.get(k, k): v for k, v in c.marks.items()}
    right = "L" if screen_left == "R" else "R"
    wings = {screen_left: [], right: []}
    for side, blocks in wings.items():
        for part in ("Brow", "Eye", "Cheek", "Mouth", "Teeth", "Whole", ""):
            found = groups.pop((part, side), None)
            if found:
                blocks.append(Block(TITLES[(part, "S")] + " " + side, part, found))
    # both-sided controls go to the emptier side, a whole expression family stays together
    for part in ("Eye", "Cheek", "Mouth", "Teeth"):
        halves = {screen_left: [], right: []}
        weight = {s: _height(b, 1) for s, b in wings.items()}
        for c in sorted(groups.pop((part, "C"), []), key=lambda c: -_rows(c)):
            s = screen_left if weight[screen_left] <= weight[right] else right
            halves[s].append(c)
            weight[s] += _rows(c) * ROW_H + (HEAD_H if len(halves[s]) == 1 else 0)
        for s, found in halves.items():
            if found:
                wings[s].append(Block(TITLES[(part, "C")], part, found))
    for part in ("Effect", ""):
        found = groups.pop((part, "C"), None)
        if found:
            wings[right].append(Block(TITLES[(part, "C")], part, found))
    top = [Block(TITLES[k], k[0], groups.pop(k)) for k in (("Brow", "C"), ("Whole", "C")) if k in groups]
    bottom = [Block(TITLES[k], k[0], groups.pop(k)) for k in (("Speech", "C"),) if k in groups]
    assert not groups, groups

    frame_h = frame_top - frame_bottom
    cols = 0
    if any(wings.values()):
        cols = 1
        while cols < 5 and _stack(wings[screen_left], wings[right], cols) > frame_h:
            cols += 1
    wing = cols * SLOT_W + 2 * EDGE if cols else 0.0
    width = frame_w + 2 * wing
    high = _band(top, width - 2 * EDGE, EDGE, -EDGE)
    high = high + EDGE if high else 0.0
    cy = -(high + frame_top)
    tall = max(frame_h, _stack(wings[screen_left], wings[right], cols))
    _stack(wings[screen_left], wings[right], cols, EDGE, width - wing + EDGE, -high, tall, cy)
    low = _band(bottom, width - 2 * EDGE, EDGE, -(high + tall))
    height = high + tall + low + 2.4  # the last line is for the titles
    return {"blocks": top + wings[screen_left] + wings[right] + bottom, "wing": wing, "top": high,
            "bottom": height - high - tall, "width": width, "height": height,
            "cx": wing + frame_w * 0.5, "cy": cy}


def _stack(one, two, cols, x_one=0.0, x_two=0.0, y_top=0.0, tall=None, cy=0.0):
    """Both wings, every block as near as possible to the height of its part. The left and the right block of a part
    stand at the same height. Without `tall` nothing is placed and the height both need is returned."""
    def size(block):
        return HEAD_H + _pack(block.items, cols)[0] * ROW_H + GAP

    rows = OrderedDict()
    for wing, blocks in enumerate((one, two)):
        for block in blocks:
            sided = bool(re.search(r" [LR]$", block.title))
            rows.setdefault((-block.level, block.part, not sided, 0 if sided else wing), []).append((wing, block))
    rows = [[(wing, block, size(block)) for wing, block in rows[key]] for key in sorted(rows)]
    at, tops = [y_top, y_top], []
    for row in rows:
        top = min(at[wing] for wing, _b, _h in row)
        if tall is not None:
            top = min([top] + [cy + b.level + h * 0.5 for _w, b, h in row])
        tops.append(top)
        for wing, _b, h in row:
            at[wing] = top - h
    if tall is None:
        return y_top - min(at)
    floor = [y_top - tall] * 2
    for i in range(len(rows) - 1, -1, -1):
        tops[i] = max([tops[i]] + [floor[wing] + h for wing, _b, h in rows[i]])
        for wing, _b, _h in rows[i]:
            floor[wing] = tops[i]
    for row, top in zip(rows, tops):
        for wing, block, _h in row:
            _set(block, x_two if wing else x_one, top, cols, not wing)


def mirrors(table):
    """{left morph: right morph and back}, for symmetry and copying a side."""
    out = {}
    # the same spelling first, then the same meaning: in uinku / uinkumigi only one name tells its side
    for spelling in (True, False):
        found = defaultdict(lambda: defaultdict(list))
        for s in table.values():
            r = s.reading
            if r and s.name not in out and s.side in ("L", "R") and not r.body and (
                    spelling or r.named.words or r.named.unknown):
                key = (s.part, r.named.stem, r.named.variant,
                       re.sub(r"[\W_]+", "", _spelled(s, True)).lower() if spelling else "")
                found[key][s.side].append(s.name)
        for pair in found.values():
            if len(pair["L"]) == 1 == len(pair["R"]) or spelling and pair["L"] and pair["R"]:
                out[pair["L"][0]], out[pair["R"][0]] = pair["R"][0], pair["L"][0]
    return out


def left_out(table):
    """{reason: [names]} of the morphs without a control."""
    out = OrderedDict()
    for s in table.values():
        if not s.shown:
            out.setdefault(s.why, []).append(s.name)
    return out
