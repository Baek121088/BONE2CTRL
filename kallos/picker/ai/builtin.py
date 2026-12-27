"""The built-in AI of the picker: finds out which controller belongs into which slot, on this computer only.

It looks at a rig the way a rigger does and adds up what it sees, for every controller and every slot:

    name       what the words say (lexicon.py), in the naming habits of many rigs and languages
    drives     which joint the controller moves, and how: FK, IK handle, pole vector, switch (rig_reader.py)
    place      where it is on the body, measured on the character's own skeleton (skeleton.py)
    order      finger, spine and arm chains are read as a whole, left and right have to agree
    memory     buttons that were assigned by hand before (learning.py)

Then all slots are filled together, so that one controller is used once and the total is best. A slot stays empty
when nothing fits well enough: a wrong button is worse than a missing one. No internet, no API key, no Maya calls.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from kallos.picker.ai import extras, lexicon
from kallos.picker.ai.learning import HINT
from kallos.picker.ai.skeleton import Body, dist, dot, sub, unit

THRESHOLD = 3.5
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
TOES = ("big", "index", "middle", "ring", "pinky")
_SPINE = ("spine_low", "spine_mid", "spine_up", "spine_top")  # from below
_FK_PARTS = {"shoulder_fk": "upperarm", "elbow_fk": "forearm", "wrist_fk": "hand", "thigh_fk": "thigh",
             "knee_fk": "calf", "ankle_fk": "foot", "toe_fk": "toe", "clavicle": "clavicle"}
_PIVOTS = {"heel": "heel", "ball": "ball", "toe_tip": "toetip", "bank_in": "bankin", "bank_out": "bankout"}
_ARM = ("upperarm", "forearm", "hand")
_LEG = ("thigh", "calf", "foot")
_SWITCH_ATTR = re.compile(r"fk_?ik|ik_?fk|ik_?blend|fk_?blend|^ik$|^fk$|ikfk", re.I)
_BLANK = (0.0, 0.0, 0.0)


class Spec:
    """What a slot is asking for."""

    __slots__ = ("slot_id", "kind", "part", "side", "finger", "no", "limb")

    def __init__(self, slot_id: str, kind: str, part: str = "", side: str = "", finger: str = "", no: int = 0,
                 limb: str = "") -> None:
        self.slot_id = slot_id
        self.kind = kind  # fk | ik | pole | switch | pivot | wiggle | finger | toe | palm | head | neck | neck_02
        # | spine | cog | hip | root | exact
        self.part = part
        self.side = side
        self.finger = finger
        self.no = no
        self.limb = limb


def spec_of(slot: Any) -> Optional[Spec]:
    """Read a preset slot. Slots of the user's own presets are read by their label and hints."""
    sid = slot.slot_id
    if sid.startswith(extras.SLOT_PREFIX):
        return Spec(sid, "exact", sid[len(extras.SLOT_PREFIX):])
    base, side = sid, ""
    if sid[-2:] in ("_l", "_r"):
        base, side = sid[:-2], sid[-1]
    if not side:
        if base in ("head", "neck", "neck_02", "cog", "hip", "root"):
            return Spec(sid, base, base)
        if base == "chest" or base in _SPINE:
            return Spec(sid, "spine", base)
    else:
        if base in _FK_PARTS:
            part = _FK_PARTS[base]
            return Spec(sid, "fk", part, side, limb="leg" if part in _LEG + ("toe",) else "arm")
        for limb, end in (("arm", "hand"), ("leg", "foot")):
            if base == limb + "_ik":
                return Spec(sid, "ik", end, side, limb=limb)
            if base == limb + "_pv":
                return Spec(sid, "pole", "forearm" if limb == "arm" else "calf", side, limb=limb)
            if base == limb + "_switch":
                return Spec(sid, "switch", "", side, limb=limb)
        if base == "toe_ik":
            return Spec(sid, "wiggle", "toe", side, limb="leg")
        if base in _PIVOTS:
            return Spec(sid, "pivot", _PIVOTS[base], side, limb="leg")
        if base == "palm":
            return Spec(sid, "palm", "hand", side, limb="arm")
        m = re.match(r"^(%s)_0?(\d)$" % "|".join(FINGERS), base)
        if m:
            return Spec(sid, "finger", "finger", side, m.group(1), int(m.group(2)), "arm")
        m = re.match(r"^toe_(%s)_0?(\d)$" % "|".join(TOES), base)
        if m:
            return Spec(sid, "toe", "toe", side, m.group(1), int(m.group(2)), "leg")
    for text in [getattr(slot, "label", "")] + list(getattr(slot, "hints", []) or []) + [sid]:
        found = _spec_from_words(sid, text, side or {"left": "l", "right": "r"}.get(getattr(slot, "side", ""), ""))
        if found is not None:
            return found
    return None


def _spec_from_words(sid: str, text: str, side: str) -> Optional[Spec]:
    info = lexicon.read(text or "")
    lexicon.settle([info])
    if info.foreign or info.tweak or info.unknown:
        return None
    side = info.side if info.side in ("l", "r") else side
    part = info.main
    limb = info.limb or ("arm" if part in _ARM else "leg" if part in _LEG + ("toe",) else "")
    if not side:
        if part in ("head", "neck", "cog", "root"):
            return Spec(sid, part, part)
        if part == "pelvis":
            return Spec(sid, "hip", "hip")
        if part == "chest":
            return Spec(sid, "spine", "chest")
        return None
    if "pole" in info.modes and limb:
        return Spec(sid, "pole", "forearm" if limb == "arm" else "calf", side, limb=limb)
    if "switch" in info.modes and limb:
        return Spec(sid, "switch", "", side, limb=limb)
    if info.pivots:
        key = max(sorted(info.pivots), key=lambda k: info.pivots[k])
        return Spec(sid, "wiggle", "toe", side, limb="leg") if key == "toewiggle" else \
            Spec(sid, "pivot", key, side, limb="leg")
    if part == "finger" and info.finger and info.chain_no:
        return Spec(sid, "finger", "finger", side, info.finger, info.chain_no, "arm")
    if info.palm:
        return Spec(sid, "palm", "hand", side, limb="arm")
    if "ik" in info.modes and limb and (not part or part in ("hand", "foot", "upperarm", "thigh")):
        return Spec(sid, "ik", "hand" if limb == "arm" else "foot", side, limb=limb)
    if part in ("clavicle", "toe") + _ARM + _LEG:
        return Spec(sid, "fk", part, side, limb=limb or "arm")
    return None


class Ctl:
    """One controller with everything known about it."""

    __slots__ = ("i", "data", "name", "info", "side", "pos", "mid", "size", "moves", "ik", "pole", "switch",
                 "below", "depth", "shadow", "up", "rolls", "inner", "nearest", "other", "main_role", "usable", "exact", "switch_attr", "sided_by")

    def __init__(self, i: int, data: Dict[str, Any], info: lexicon.Name) -> None:
        self.i = i
        self.data = data
        self.name = data["name"]
        self.info = info
        self.side = ""
        self.sided_by = ""
        self.pos = tuple(data["pos"])
        self.mid = tuple(data["mid"])
        self.size = max(data["size"]) if data.get("size") else 0.0
        self.moves: Dict[Tuple[str, str, str], float] = {}  # {role: how surely it turns or moves that joint}
        self.ik: Dict[Tuple[str, str], float] = {}          # {(hand | foot | toe, side): ...}
        self.pole: Dict[Tuple[str, str], float] = {}        # {(arm | leg, side): ...}
        self.switch: Dict[Tuple[str, str], float] = {}
        self.below = 0
        self.depth = 0
        self.other = 0.0                                    # it drives joints that are no body part
        self.main_role: Optional[Tuple[str, str, str]] = None
        self.usable = True
        self.shadow = False
        self.up = -1
        self.rolls: Dict[str, float] = {}                   # {side: how surely it rolls the foot's IK handle}
        self.inner = False                                  # a second handle below a control at the same place
        self.exact = ""                                     # slot id written on the control by BONE2CTRL
        self.switch_attr = any(_SWITCH_ATTR.search(a) for a in data.get("attrs", ()))


class Pick:
    """Why a slot got its controller."""

    __slots__ = ("name", "score", "confidence", "why")

    def __init__(self, name: str, score: float, confidence: float, why: List[str]) -> None:
        self.name = name
        self.score = score
        self.confidence = confidence
        self.why = why


class Assignment:
    """Answer of the AI."""

    def __init__(self) -> None:
        self.slots: Dict[str, List[str]] = {}
        self.picks: Dict[str, Pick] = {}
        self.empty: List[str] = []       # slots nothing fits
        self.unread: List[str] = []      # slots of a user preset whose meaning is not clear
        self.learned: List[str] = []     # slots filled from the user's own corrections
        self.extras: List[Dict[str, Any]] = []  # controls worth a button that have no slot
        self.controls = 0
        self.hidden: Dict[str, str] = {}  # slots whose control is hidden by an IK / FK switch
        self.veiled: set = set()  # filled slots whose control such a switch hides at the moment

    @property
    def uncertain(self) -> List[str]:
        return [s for s, p in self.picks.items() if p.confidence < 0.7]

    @property
    def confidence(self) -> float:
        rows = [p.confidence for p in self.picks.values()]
        return sum(rows) / len(rows) if rows else 0.0


class _Solver:
    def __init__(self, evidence: Dict[str, Any], specs: List[Spec], include_hidden: bool, memory: Any,
                 use_metadata: bool) -> None:
        self.ev = evidence
        self.specs = specs
        self.body = Body(evidence)
        self.h = self.body.height
        # A rig whose solver plug-in is missing has its controls in a heap: then places mean nothing
        spots: Dict[Any, int] = {}
        shown = [c for c in evidence["controls"] if c["vis"]]
        for c in shown:
            key = tuple(round(v, 3) for v in c["pos"])
            spots[key] = spots.get(key, 0) + 1
        self.heap = len(shown) >= 12 and max(spots.values()) > 0.3 * len(shown)
        if self.heap:
            self.h = 0.0
        self.score: Dict[Tuple[int, str], float] = {}
        self.why: Dict[Tuple[int, str], Dict[str, float]] = {}
        rows = evidence["controls"]
        names = [c["name"] for c in rows]
        drop = lexicon.title_words(names)
        infos = [lexicon.read(n, drop) for n in names]
        lexicon.settle(infos)
        self.ctls = [Ctl(i, c, info) for i, (c, info) in enumerate(zip(rows, infos))]
        self.include_hidden = include_hidden
        self.memory = memory
        self._usable()
        self._tree()
        self._drives()
        self._limb_numbers()
        self._sides()
        self._heights()
        if use_metadata:
            self._metadata()

    # ---- reading the controllers ----

    def _usable(self) -> None:
        seen = set()
        # Dozens of hidden controls side by side are a layer of sculpting details, not an IK or FK limb
        crowd: Dict[int, int] = {}
        parents = {c.data.get("parent", -1) for c in self.ctls}
        for c in self.ctls:
            if not c.data["vis"] and c.i not in parents:
                key = c.data.get("parent", -1)
                crowd[key] = crowd.get(key, 0) + 1
        for c in sorted(self.ctls, key=lambda c: not c.data["vis"]):
            d = c.data
            shown = d["vis"] or (d.get("why") == "switch" and (
                c.i in parents or d.get("parent", -1) < 0 or crowd.get(d["parent"], 0) < 30
                or c.info.modes & {"ik", "fk", "pole"} and not c.info.tweak))
            # A curve without a free channel and without own attributes is a drawing, not a controller
            inert = d.get("ref") or (not d.get("free") and not d.get("attrs") and not c.switch_attr)
            c.usable = bool(shown and not inert and c.name not in seen)
            # Hidden by an IK / FK switch: it still owns its slot, so that no other control is put there,
            # but it only gets a button when hidden controls are asked for
            c.shadow = c.usable and not d["vis"] and not self.include_hidden
            if c.usable:
                seen.add(c.name)
        # The line between a knee and its pole vector has free channels but does nothing
        for c in self.ctls:
            if c.info.foreign and set(c.info.tokens) & {"guide", "line", "guides", "label", "labels"}:
                c.usable = False

    def _tree(self) -> None:
        """Who carries whom: the parents in the scene, and constraints where a control lies loose or right
        below the control of the whole rig."""
        kids: Dict[int, int] = {}
        for c in self.ctls:
            up = c.data.get("parent", -1)
            guard = 0
            while up >= 0 and guard < 200:
                kids[up] = kids.get(up, 0) + 1
                up = self.ctls[up].data.get("parent", -1)
                guard += 1
        wide = max(12, 0.3 * len(self.ctls))
        for c in self.ctls:
            c.up = c.data.get("parent", -1)
            lead = c.data.get("lead", c.up)
            if lead != c.up and lead >= 0 and (c.up < 0 or kids.get(c.up, 0) >= wide) and \
                    self.ctls[lead].data.get("free"):
                c.up = lead
        for c in self.ctls:  # constraints can run in a circle
            seen, k = {c.i}, c
            while k.up >= 0:
                if k.up in seen:
                    k.up = k.data.get("parent", -1) if k.up != k.data.get("parent", -1) else -1
                    break
                seen.add(k.up)
                k = self.ctls[k.up]
        for c in self.ctls:
            for p in self._above(c):
                p.below += 1
                c.depth += 1

    def _above(self, c: Ctl) -> List[Ctl]:
        """The controls that carry this one, nearest first."""
        out, seen = [], {c.i}
        while c.up >= 0 and c.up not in seen:
            seen.add(c.up)
            c = self.ctls[c.up]
            out.append(c)
        return out

    def _under(self, c: Ctl, other: Ctl) -> bool:
        return any(p is other for p in self._above(c))

    def _drives(self) -> None:
        body, h = self.body, self.h or 1.0
        rows = self.ev["drives"]
        nearest: Dict[Tuple[int, str], float] = {}

        def group(kind):
            return "r" if kind in ("r", "own") else kind

        for ci, ji, kind, cost in rows:
            if not self.ctls[ci].data.get("free") and kind != "switch":
                continue
            key = (ji, group(kind))
            if cost < nearest.get(key, 1e9):
                nearest[key] = cost
        starts: Dict[int, List[int]] = {}
        for s, e in self.ev.get("handles", ()):
            starts.setdefault(s, []).append(e)
        reach: Dict[Tuple[str, str, int], Dict[int, float]] = {}
        best_known: Dict[int, float] = {}
        best_other: Dict[int, float] = {}
        for ci, ji, kind, cost in rows:
            c = self.ctls[ci]
            role = body.roles.get(ji)
            if not c.data.get("free") and kind != "switch":
                kind = "switch"
                strong = 0.7
            else:
                strong = math.exp(-(cost - nearest[(ji, group(kind))]) / 1.2)
            away = 0.0 if self.heap else min(dist(c.pos, body.now[ji]), dist(c.mid, body.now[ji])) / h
            near = math.exp(-(away / 0.12) ** 2)
            if role is None:
                if kind in ("r", "own", "t"):
                    best_other[ci] = max(best_other.get(ci, 0.0), strong * near)
                continue
            strong *= 0.4 + 0.6 * role.sure
            if kind in ("r", "own", "t", "spline"):
                worth = strong * near * (1.0 if kind in ("r", "own") else 0.75 if kind == "t" else 0.5)
                if worth > c.moves.get(role.key, 0.0):
                    c.moves[role.key] = worth
                best_known[ci] = max(best_known.get(ci, 0.0), worth)
            elif kind == "ik":
                for e in starts.get(ji, ()):
                    end = body.roles.get(e)
                    part = end.part if end is not None else ""
                    if part not in ("hand", "foot", "toe"):
                        # The end joint has no telling name: an arm handle ends at the hand
                        part = {"upperarm": "hand", "forearm": "hand", "thigh": "foot", "calf": "foot",
                                "foot": "toe"}.get(role.part, "")
                    if part:
                        table = reach.setdefault((part, role.side, e), {})
                        table[ci] = max(table.get(ci, 0.0), strong)
            elif kind == "pv":
                limb = "arm" if role.part in _ARM else "leg" if role.part in _LEG else ""
                if limb:
                    c.pole[(limb, role.side)] = max(c.pole.get((limb, role.side), 0.0), strong)
            elif kind == "switch":
                limb = "arm" if role.part in _ARM else "leg" if role.part in _LEG else ""
                if limb:
                    c.switch[(limb, role.side)] = c.switch.get((limb, role.side), 0.0) + strong
        # The handle of a reverse foot is moved by the roll controls first, and by the foot control that carries them
        for (part, side, e), table in reach.items():
            if part == "foot":
                for ci, strong in table.items():
                    self.ctls[ci].rolls[side] = max(self.ctls[ci].rolls.get(side, 0.0), strong)
            for ci, strong in list(table.items()):
                for p in self._above(self.ctls[ci]):
                    if "t" in p.data["free"] and strong > table.get(p.i, 0.0):
                        table[p.i] = strong
            for ci, strong in table.items():
                c = self.ctls[ci]
                away = 0.0 if self.heap else min(dist(c.pos, body.now[e]), dist(c.mid, body.now[e])) / h
                worth = strong * math.exp(-(away / 0.10) ** 2)
                if worth > c.ik.get((part, side), 0.0):
                    c.ik[(part, side)] = worth
        # A control with a second handle inside (wrist_ctrl > wrist_sub_ctrl) moves what the inner one moves
        for c in sorted(self.ctls, key=lambda c: -c.depth):
            p = self.ctls[c.up] if c.up >= 0 else None
            if p is None or not c.data.get("free") or not p.data.get("free") or self.h <= 0 or \
                    dist(p.pos, c.pos) > 0.004 * self.h or not set(c.data["free"]) <= set(p.data["free"]):
                continue
            c.inner = True
            for mine, outer in ((c.moves, p.moves), (c.ik, p.ik), (c.pole, p.pole)):
                for key, worth in mine.items():
                    outer[key] = max(outer.get(key, 0.0), 0.97 * worth)
            best_known[p.i] = max(best_known.get(p.i, 0.0), best_known.get(c.i, 0.0))
        for c in self.ctls:
            if c.moves:
                c.main_role = max(sorted(c.moves), key=lambda k: c.moves[k])
            c.other = max(0.0, best_other.get(c.i, 0.0) - best_known.get(c.i, 0.0))

    def _limb_numbers(self) -> None:
        """arm_fk1, arm_fk2, arm_fk3 are the upper arm, the forearm and the hand."""
        groups: Dict[Tuple, List[Ctl]] = {}
        for c in self.ctls:
            n = c.info
            if n.limb and n.chain_no is not None and not n.tweak and not n.foreign and not n.pivots and \
                    not n.modes & {"ik", "pole", "switch"} and (not n.parts or max(n.parts.values()) <= 0.6):
                groups.setdefault((n.side, n.limb, "fk" in n.modes), []).append(c)
        for (_s, limb, _fk), rows in groups.items():
            numbers = sorted({c.info.chain_no for c in rows})
            if len(numbers) < 2 or len(numbers) != len(rows):
                continue
            chain = _ARM if limb == "arm" else _LEG + ("toe",)
            for c in rows:
                k = numbers.index(c.info.chain_no)
                c.info.parts = {chain[k]: 0.95} if k < len(chain) else {}
            if limb == "leg" and len(rows) >= 3:
                # The foot has a chain of its own below a complete leg: those are the toes (mGear)
                for c in self.ctls:
                    n = c.info
                    if n.side == _s and n.main == "foot" and "fk" in n.modes and "foot" in n.tokens and n.numbers:
                        n.parts = {"toe": max(0.6, 0.9 - 0.06 * n.numbers[-1])}  # the first one bends them all

    def _sides(self) -> None:
        for c in self.ctls:
            if c.info.side in ("l", "r"):
                c.side, c.sided_by = c.info.side, "name"
                continue
            if self.heap:
                c.side, c.sided_by = "c", "place"
                continue
            sums = {"l": 0.0, "r": 0.0}
            for table in (c.moves, c.ik, c.pole, c.switch):
                for key, worth in table.items():
                    if key[1]:
                        sums[key[1]] = max(sums[key[1]], worth)
            best = max("lr", key=lambda k: sums[k])
            value = sums[best]
            # A chest or an options control reaches both sides and belongs to neither
            if value < 0.35 or min(sums.values()) > 0.4 * value:
                best = ""
            if best and c.main_role and not c.main_role[1] and c.moves[c.main_role] >= value:
                best = ""
            place = self.body.side_of(c.mid)
            if best and place == "c" and not (c.main_role and c.main_role[0] in ("toe", "foot", "hand", "finger")
                                              and c.main_role[1] == best and c.moves[c.main_role] > 0.6):
                best = ""  # feet that stand close together have their big toes in the middle
            if not best and place != "c" and c.main_role and not c.main_role[1] and c.moves[c.main_role] > 0.3 and \
                    c.main_role[0] in ("cog", "pelvis", "spine", "chest", "neck", "head"):
                place = "c"  # it moves the trunk: the character leans or stands off the middle
            c.side, c.sided_by = (best, "drives") if best else (place, "place")

    def _heights(self) -> None:
        up = self.body.up
        rows = [dot(p, up) for (i, p) in enumerate(self.body.now) if i in self.body.roles]
        if len(rows) < 6:
            rows = [dot(c.pos, up) for c in self.ctls if c.usable]
        self.floor = min(rows) if rows else 0.0
        self.top = max(rows) if rows else 1.0
        self.tall = max(self.top - self.floor, 1e-9)

    def _level(self, point) -> float:
        if self.heap:
            return 0.0
        return (dot(point, self.body.up) - self.floor) / self.tall

    # ---- marks BONE2CTRL leaves on its own controls ----

    def _metadata(self) -> None:
        by_leaf: Dict[str, List[Ctl]] = {}
        for c in self.ctls:
            by_leaf.setdefault(c.name, []).append(c)

        def leaf(path):
            found = by_leaf.get(path.strip().split("|")[-1].rsplit(":", 1)[-1], [])
            return found[0] if len(found) == 1 else None

        def side_of_limb(c, meta):
            word = lexicon.read(meta.get("rtLimbName", "") or meta.get("rtFkIkMember", ""))
            return word.side if word.side in ("l", "r") else c.side

        def mark(c, slot):
            if c is not None and not c.exact:
                c.exact = slot

        for c in self.ctls:
            meta = c.data.get("meta") or {}
            if not meta:
                continue
            if "rtFkIkSwitch" in meta and meta.get("rtKind") in ("arm", "leg"):
                limb, s = meta["rtKind"], side_of_limb(c, meta)
                if s not in ("l", "r"):
                    continue
                mark(c, "%s_switch_%s" % (limb, s))
                mark(leaf(meta.get("rtIkCtrl", "")), "%s_ik_%s" % (limb, s))
                mark(leaf(meta.get("rtPvCtrl", "")), "%s_pv_%s" % (limb, s))
                order = ("shoulder_fk", "elbow_fk", "wrist_fk") if limb == "arm" else \
                    ("thigh_fk", "knee_fk", "ankle_fk", "toe_fk")
                for path, slot in zip([p for p in meta.get("rtFkCtrls", "").split(",") if p], order):
                    mark(leaf(path), "%s_%s" % (slot, s))
            elif "rtSpineSwitch" in meta or meta.get("rtKind") == "spine":
                mark(leaf(meta.get("rtSpineHips", "")), "cog")
                mark(leaf(meta.get("rtSpinePelvis", "")), "hip")
                mark(leaf(meta.get("rtSpineHeadCtrl", "")), "head")
                mark(leaf(meta.get("rtSpineNeckCtrl", "")), "neck")
                mark(leaf(meta.get("rtSpineChestIk", "")), "chest")
                mark(leaf(meta.get("rtSpineMidIk", "")), "spine_mid")
            elif "rtFootPivot" in meta:
                s = side_of_limb(c, meta)
                slot = {"Heel": "heel", "ToeTip": "toe_tip", "BankIn": "bank_in", "BankOut": "bank_out", "Ball": "ball",
                        "ToeWiggle": "toe_ik"}.get(meta["rtFootPivot"])
                if slot and s in ("l", "r"):
                    mark(c, "%s_%s" % (slot, s))
            elif "rtFingerRoll" in meta and c.side in ("l", "r"):
                mark(c, "palm_" + c.side)
            elif meta.get("rtControlRole") == "Main":
                mark(c, "root")

    # ---- scoring ----

    def add(self, c: Ctl, slot: str, value: float, why: str = "") -> None:
        key = (c.i, slot)
        self.score[key] = self.score.get(key, 0.0) + value
        if why and value > 0:
            table = self.why.setdefault(key, {})
            table[why] = table.get(why, 0.0) + value

    def _near(self, c: Ctl, role: Tuple[str, str, str], width: float) -> float:
        p = self.body.at.get(role)
        if p is None or not self.h:
            return 0.0
        return math.exp(-(min(dist(c.pos, p), dist(c.mid, p)) / (width * self.h)) ** 2)

    def _base(self, c: Ctl, spec: Spec) -> Optional[float]:
        """What counts for every slot: the side, and whether this is a minor control."""
        info = c.info
        total = 0.0
        if spec.side:
            if c.side != spec.side:
                return None
            total += 0.5 if c.sided_by == "name" else -0.3
        elif c.side in ("l", "r") and c.sided_by != "place":
            return None
        elif c.side in ("l", "r") and spec.kind != "root":
            total -= 2.0
        total -= min(3, max(info.tweak, bool(info.toe))) * 7.0  # a single toe has buttons of its own
        total -= min(2, info.foreign) * 9.0
        total -= 0.4 * min(4, info.unknown)
        if c.data["vis"]:
            total += 0.6
        return total

    def _named_other(self, info: lexicon.Name) -> bool:
        return bool(info.parts or info.finger or info.pivots or info.palm)

    def _limb_word(self, info: lexicon.Name) -> str:
        if info.limb:
            return info.limb
        part = info.main
        if part in _ARM + ("finger",):
            return "arm"
        if part in _LEG + ("toe",):
            return "leg"
        return ""

    def _fk(self, c: Ctl, s: Spec) -> None:
        base = self._base(c, s)
        if base is None:
            return
        info, slot = c.info, s.slot_id
        modes = info.modes
        self.add(c, slot, base)
        w = info.parts.get(s.part, 0.0)
        if w:
            self.add(c, slot, 5.0 * w - (0.8 if s.part == "toe" and "fk" not in modes else 0.0), "name")
        elif self._named_other(info) or info.limb:
            self.add(c, slot, -5.0)
        if info.limb and info.limb != s.limb:
            self.add(c, slot, -8.0)
        if "fk" in modes:
            self.add(c, slot, 1.5, "name")
        elif modes:
            self.add(c, slot, -6.0)
        elif (s.limb, s.side) in self.fk_named and s.part != "clavicle":
            self.add(c, slot, -4.0)  # the FK controls of this limb say so in their names, this one does not
        elif s.part == "toe" and not self._below_fk_foot(c, s.side):
            self.add(c, slot, -3.0)  # one toe control for IK and FK
        if info.palm or info.pivots:
            self.add(c, slot, -3.0)
        here = c.moves.get((s.part, s.side, ""), 0.0)
        self.add(c, slot, 4.5 * here, "drives")
        if c.main_role and c.main_role[0] != s.part:
            self.add(c, slot, -3.0 * max(0.0, c.moves[c.main_role] - here))
        self.add(c, slot, -2.5 * c.other)
        self.add(c, slot, 1.5 * self._near(c, (s.part, s.side, ""), 0.05), "place")
        if "fk" not in modes:
            end = "hand" if s.limb == "arm" else "foot"
            hung = self._hung(c, s.part, s.side)
            self.add(c, slot, 0.0 if hung else -4.0 * c.ik.get((end, s.side), 0.0))
            if not info.known:
                self.add(c, slot, 1.5 if hung else 0.0, "order")
                self.add(c, slot, 1.5 if (s.part, s.side) in self._carries(c) else 0.0, "order")
                self.add(c, slot, (-0.8 if "s" in c.data["free"] else 0.0) - (1.5 if c.inner else 0.0))
            self.add(c, slot, -4.0 * c.pole.get((s.limb, s.side), 0.0) * (0.0 if here > 0.5 else 1.0))
        if "r" not in c.data["free"]:
            self.add(c, slot, -3.0)
        if s.part in ("foot", "hand") and not modes and "t" in c.data["free"] and here < 0.3 and self.h and \
                not self._has_fk(s.limb, s.side, c):
            self.add(c, slot, -3.0)  # a lone foot control on a leg without FK controls is placed, not turned

    def _has_fk(self, limb: str, side: str, but: Ctl) -> bool:
        chain = _ARM[1:] if limb == "arm" else _LEG[:2]
        for k in self.ctls:
            if k is but or k.side != side or not k.usable:
                continue
            if k.info.main in chain and not k.info.modes & {"ik", "pole"} or k.main_role and k.main_role[0] in chain:
                return True
        return False

    def _hung(self, c: Ctl, part: str, side: str) -> bool:
        """It hangs on the control of the bone before: a forearm control on the upper arm control."""
        chain = _ARM if part in _ARM else _LEG + ("toe",)
        if part not in chain[1:]:
            return False
        before = chain[chain.index(part) - 1]
        return any(p.moves.get((before, side, ""), 0.0) > 0.5 and p.main_role and p.main_role[0] == before
                   for p in self._above(c)[:3])

    def _carries(self, c: Ctl) -> set:
        """(part, side) of the bones whose next bone hangs on this control."""
        if not hasattr(self, "_carried"):
            self._carried = {}
            for k in self.ctls:
                if k.main_role and k.main_role[1]:
                    for chain in (_ARM, _LEG):
                        if k.main_role[0] in chain[1:]:
                            before = chain[chain.index(k.main_role[0]) - 1]
                            for p in self._above(k)[:3]:
                                self._carried.setdefault(p.i, set()).add((before, k.main_role[1]))
        return self._carried.get(c.i, set())

    def _below_fk_foot(self, c: Ctl, side: str) -> bool:
        return any(p.ik.get(("foot", side), 0.0) < 0.25 and p.moves.get(("foot", side, ""), 0.0) > 0.4
                   for p in self._above(c))

    def _below_ik_foot(self, c: Ctl, side: str) -> bool:
        return any(p.ik.get(("foot", side), 0.0) > 0.25 and "t" in p.data["free"] and p.below < 0.3 * len(self.ctls)
                   for p in self._above(c))

    def _ik(self, c: Ctl, s: Spec) -> None:
        base = self._base(c, s)
        if base is None:
            return
        info, slot, modes = c.info, s.slot_id, c.info.modes
        self.add(c, slot, base)
        w = info.parts.get(s.part, 0.0)
        limb = self._limb_word(info)
        if info.pivots or info.palm or info.finger:
            self.add(c, slot, -6.0)
        elif w:
            self.add(c, slot, 4.0 * w, "name")
        elif info.limb == s.limb and "ik" in modes and (not info.parts or info.parts.get("toe") is None and
                                                       info.main in ("upperarm", "thigh")):
            self.add(c, slot, 4.0, "name")
        elif self._named_other(info) or limb and limb != s.limb:
            self.add(c, slot, -5.0)
        if "ik" in modes and "switch" not in modes:
            self.add(c, slot, 2.5, "name")
        if modes & {"fk", "pole", "switch"}:
            self.add(c, slot, -7.0)
        ik = c.ik.get((s.part, s.side), 0.0)
        self.add(c, slot, 3.5 * ik, "drives")
        self.add(c, slot, 1.0 * c.moves.get((s.part, s.side, ""), 0.0), "drives")
        self.add(c, slot, 1.5 * self._near(c, (s.part, s.side, ""), 0.06), "place")
        if "t" not in c.data["free"]:
            self.add(c, slot, -5.0)
        if ik < 0.2 and "ik" not in modes:
            self.add(c, slot, -1.5)
        # Heel, ball and tip controls hang below the real foot control and move the same handle
        if "ik" not in modes:
            if any(p.ik.get((s.part, s.side), 0.0) > 0.25 and "t" in p.data["free"] and p.below < 0.3 * len(self.ctls)
                   for p in self._above(c)[:6]):
                self.add(c, slot, -3.0)
            elif not info.known and ik > 0.4:
                self.add(c, slot, 1.5, "order")  # the outermost control of the handle
        if not info.known and self._hung(c, s.part, s.side):
            self.add(c, slot, -3.0)

    def _pole(self, c: Ctl, s: Spec) -> None:
        base = self._base(c, s)
        if base is None:
            return
        info, slot, modes = c.info, s.slot_id, c.info.modes
        self.add(c, slot, base)
        limb = self._limb_word(info)
        if "pole" in modes:
            self.add(c, slot, 4.5, "name")
        elif info.parts.get(s.part) and "ik" in modes:
            self.add(c, slot, 3.5, "name")
        elif self._named_other(info) or modes:
            self.add(c, slot, -5.0)
        if limb:
            self.add(c, slot, 1.5 if limb == s.limb else -8.0, "name")
        if modes & {"fk", "switch"}:
            self.add(c, slot, -6.0)
        self.add(c, slot, 5.0 * c.pole.get((s.limb, s.side), 0.0), "drives")
        if "t" not in c.data["free"]:
            self.add(c, slot, -5.0)
        joint = self.body.at.get((s.part, s.side, ""))
        if joint is not None and self.h:
            away = dist(c.pos, joint) / self.h
            self.add(c, slot, 1.0 if 0.06 < away < 0.9 else -1.5, "place")

    def _switch(self, c: Ctl, s: Spec) -> None:
        base = self._base(c, s)
        if base is None:
            return
        info, slot, modes = c.info, s.slot_id, c.info.modes
        self.add(c, slot, base)
        limb = self._limb_word(info)
        if "switch" in modes:
            self.add(c, slot, 4.0, "name")
        elif modes or info.pivots or info.palm or info.finger:
            self.add(c, slot, -5.0)
        elif info.parts and max(info.parts.values()) > 0.6:
            self.add(c, slot, -3.0)
        if limb:
            self.add(c, slot, 1.5 if limb == s.limb else -8.0, "name")
        elif info.main in ("spine", "head", "neck", "chest", "cog", "pelvis", "root"):
            self.add(c, slot, -8.0)
        works = min(1.0, c.switch.get((s.limb, s.side), 0.0) / 1.5)
        self.add(c, slot, 2.0 * works, "drives")
        if c.switch_attr:
            self.add(c, slot, 2.0 if works or limb else 0.5, "drives")
            if works > 0.9 and info.limb == s.limb and "switch" not in modes:
                self.add(c, slot, 2.5, "drives")
        elif "switch" not in modes:
            self.add(c, slot, -2.0)
        if c.data["free"]:
            self.add(c, slot, -1.0)
        else:
            self.add(c, slot, 0.8, "drives")
        if c.main_role and c.data["free"] and "switch" not in modes:
            self.add(c, slot, -2.5 * c.moves[c.main_role])
        # Beside its own limb, not the other one
        if not limb and self.h:
            mine = [self.body.at.get((p, s.side, "")) for p in (_ARM if s.limb == "arm" else _LEG)]
            yours = [self.body.at.get((p, s.side, "")) for p in (_LEG if s.limb == "arm" else _ARM)]
            a = min([dist(c.pos, p) for p in mine if p] or [0.0])
            b = min([dist(c.pos, p) for p in yours if p] or [0.0])
            self.add(c, slot, 0.8 if a < b else -2.0, "place")

    # ---- foot ----

    def _foot_frame(self, side: str):
        if not hasattr(self, "_frames"):
            self._frames = {}
        if side not in self._frames:
            a, b = self.body.at.get(("foot", side, "")), self.body.at.get(("toe", side, ""))
            frame = None
            if a and b and self.h:
                up = self.body.up
                v = sub(b, a)
                flat = sub(v, tuple(up[i] * dot(v, up) for i in range(3)))
                size = math.sqrt(dot(flat, flat))
                if size > 0.02 * self.h:
                    f = unit(flat)
                    out = self.body.left if side == "l" else tuple(-x for x in self.body.left)
                    out = unit(sub(out, tuple(f[i] * dot(out, f) for i in range(3))))
                    frame = (a, f, out, size)
            self._frames[side] = frame
        return self._frames[side]

    def _foot_place(self, c: Ctl, side: str):
        """(along the foot: 0 ankle, 1 ball; to the outside; height) of a control, or None."""
        frame = self._foot_frame(side)
        if frame is None:
            return None
        a, f, out, size = frame
        d = sub(c.pos, a)
        return dot(d, f) / size, dot(d, out) / size, dot(d, self.body.up) / size

    def _on_foot(self, c: Ctl, side: str) -> bool:
        p = self._foot_place(c, side)
        return p is not None and -1.6 < p[0] < 3.2 and abs(p[1]) < 1.8 and p[2] < 0.6

    def _toe_words(self) -> None:
        """Two "toe" controls: the one at the tip that also turns the foot is the tip pivot, the one at the ball bends the toes."""
        for side in "lr":
            tips, balls = [], []
            for c in self.ctls:
                n = c.info
                if not c.usable or c.side != side or not (n.parts.get("toe") or "toetip" in n.pivots) or n.tweak or n.foreign \
                        or n.modes - {"ik"} or not self._on_foot(c, side):
                    continue
                along = self._foot_place(c, side)[0]
                foot = c.ik.get(("foot", side), 0.0)
                if along > 1.15 and foot > 0.2 and c.below:
                    tips.append(c)
                elif 0.7 < along <= 1.15 and foot < 0.1 and c.ik.get(("toe", side), 0.0) > 0.4:
                    balls.append(c)
            if len(tips) == 1 and len(balls) == 1 and "toetip" not in tips[0].info.pivots:
                tips[0].info.pivots, balls[0].info.pivots = {"toetip": 1.0}, {"toewiggle": 1.0}

    def _pivot(self, c: Ctl, s: Spec) -> None:
        base = self._base(c, s)
        if base is None:
            return
        info, slot, modes = c.info, s.slot_id, c.info.modes
        want = "toewiggle" if s.kind == "wiggle" else s.part
        # "rollToe" is a normal word here, not a minor control
        self.add(c, slot, base)
        w = info.pivots.get(want, 0.0)
        toe = info.parts.get("toe", 0.0)
        named = True
        if w:
            self.add(c, slot, 5.0 * w, "name")
        elif s.kind == "wiggle" and toe and not info.pivots:
            self.add(c, slot, 4.2 * toe + (0.8 if "ik" in modes else 0.0), "name")
        elif info.pivots or info.parts or info.limb or modes or info.palm or info.finger:
            self.add(c, slot, -5.0)
        else:
            named = False
        if modes & {"fk", "pole", "switch"}:
            self.add(c, slot, -6.0)
        place = self._foot_place(c, s.side)
        if place is None:
            return
        if not self._on_foot(c, s.side):
            self.add(c, slot, -2.0 if named else -6.0)
            return
        along, aside, _high = place
        fits = {"heel": along < 0.05, "toetip": along > 1.15 and abs(aside) < 0.6, "ball": 0.6 < along < 1.35 and abs(aside) < 0.45,
                "toewiggle": 0.6 < along < (1.6 if named else 1.25) and abs(aside) < 0.45,
                "bankin": -0.2 < along < 1.6 and aside < -0.3, "bankout": -0.2 < along < 1.6 and aside > 0.3}[want]
        clash = {"heel": along > 0.5, "toetip": along < 0.7, "ball": along < 0.1 or along > 2.2, "toewiggle": along < 0.1,
                 "bankin": aside > 0.25, "bankout": aside < -0.25}[want]
        # A name that leaves several readings open ("toeRoll") is settled by the place
        self.add(c, slot, 2.2 if fits else -2.5 if clash else 0.0, "place")
        toes = c.ik.get(("toe", s.side), 0.0) + c.moves.get(("toe", s.side, ""), 0.0)
        foot = c.ik.get(("foot", s.side), 0.0)
        rolls = c.rolls.get(s.side, 0.0) > 0.3  # the ball roll lifts the heel, the toe wiggle leaves the foot alone
        if want == "toewiggle":
            self.add(c, slot, 3.0 * min(1.0, toes) - (4.0 if (rolls or c.below) and not named else 0.0), "drives")
        elif want == "ball" and not w:
            self.add(c, slot, 1.0 if rolls else -3.0, "drives")
        if not named and foot > 0.4 and "t" in c.data["free"]:
            self.add(c, slot, -4.0)  # the foot control itself
        if not named:
            # Without a name it has to hang below the foot control
            hangs = self._below_ik_foot(c, s.side)
            self.add(c, slot, 2.4 if hangs and c.data["free"] else -3.0, "drives")

    # ---- hand ----

    def _palm(self, c: Ctl, s: Spec) -> None:
        base = self._base(c, s)
        if base is None:
            return
        info, slot = c.info, s.slot_id
        self.add(c, slot, base)
        near = self._near(c, ("hand", s.side, ""), 0.08)
        hand = c.moves.get(("hand", s.side, ""), 0.0)
        fingers = {k[2] for k, v in c.moves.items() if k[0] == "finger" and k[1] == s.side and v > 0.5}
        if info.palm:
            self.add(c, slot, 5.0, "name")
            if self.h and not fingers and self._near(c, ("hand", s.side, ""), 0.16) < 0.3:
                self.add(c, slot, -4.0)
        elif info.main == "hand" and not info.modes and not info.limb:
            self.add(c, slot, 1.2, "name")
            if len(fingers) >= 3 and hand < 0.3:
                self.add(c, slot, 4.0, "drives")
        elif info.whole and "master" in info.tokens and sum(
                1 for k in self.ctls if k.usable and k.side == c.side and k.info.whole and "master" in k.info.tokens) == 1:
            self.add(c, slot, 5.0, "name")  # finger_master, the only one of this hand
        elif info.known:
            self.add(c, slot, -6.0)
        if info.modes & {"ik", "pole", "switch"}:
            self.add(c, slot, -5.0)
        self.add(c, slot, 1.2 * self._near(c, ("hand", s.side, ""), 0.08), "place")
        if not info.known and len(fingers) >= 3 and hand < 0.3:
            self.add(c, slot, 5.0, "drives")
        # A hand master without a name: beside the hand, with a list of finger attributes
        if not info.known and self._near(c, ("hand", s.side, ""), 0.08) > 0.5:
            words = sum(1 for a in c.data.get("attrs", ()) if lexicon.read(a).finger or
                        set(lexicon.split(a)) & {"curl", "spread", "fist", "grip", "relax", "cup"})
            self.add(c, slot, 3.2 if words >= 3 else -1.0, "drives")

    def _finger_units(self) -> Dict[Tuple[str, str], List[Ctl]]:
        """{(side, finger): its controls from the hand outwards}"""
        groups: Dict[Tuple[str, str], List[Ctl]] = {}
        numbered: Dict[str, Dict[int, List[Ctl]]] = {}
        counted = set()
        for c in self.ctls:
            if not c.usable or c.side not in ("l", "r"):
                continue
            n = c.info
            if n.foreign or n.tweak or n.palm or n.whole or "switch" in n.modes or "pole" in n.modes:
                continue
            if n.finger:
                groups.setdefault((c.side, n.finger), []).append(c)
                if len(n.numbers) > 1:
                    counted.add((c.side, n.finger))
            elif n.fing_no is not None:
                numbered.setdefault(c.side, {}).setdefault(n.fing_no, []).append(c)
            elif not n.known and c.main_role and c.main_role[0] == "finger" and c.moves[c.main_role] > 0.45 and \
                    len({k[2] for k, v in c.moves.items() if k[0] == "finger" and v > 0.5}) < 3:
                finger = c.main_role[2]
                if finger:
                    groups.setdefault((c.side, finger), []).append(c)
        # Finger_01 beside Finger_01_01, Finger_01_02 ... is the control of the whole finger
        for key in counted:
            groups[key] = [c for c in groups[key] if len(c.info.numbers) > 1]
        for table in numbered.values():
            if sum(1 for rows in table.values() for c in rows if len(c.info.numbers) > 1) >= 4:
                for k in list(table):
                    table[k] = [c for c in table[k] if len(c.info.numbers) > 1]
                    if not table[k]:
                        del table[k]
        for side, table in numbered.items():
            free = [f for f in FINGERS if (side, f) not in groups]
            keys = sorted(table)
            # 3ds Max counts the thumb as finger 0
            if "thumb" in free and len(keys) < 5:
                by_joint = {table[k][0].main_role[2] for k in keys if table[k][0].main_role}
                if "thumb" not in by_joint and len(keys) <= 4 and keys and keys[0] != 0:
                    free.remove("thumb")
            for k, finger in zip(keys, free):
                groups[(side, finger)] = table[k]
        out = {}
        hand_at = {s: self.body.at.get(("hand", s, "")) for s in "lr"}
        for (side, finger), rows in groups.items():
            shown = [c for c in rows if c.data["vis"]]
            if len(shown) >= 3:
                rows = shown  # a hidden fourth one is the unused tip
            fk = [c for c in rows if "fk" in c.info.modes]
            if fk and len(fk) < len(rows):
                rows = fk
            else:
                plain = [c for c in rows if "ik" not in c.info.modes]
                rows = plain or rows
            # A number only counts beside a finger word: ctrl_0123 has no order
            numbers = [c.info.chain_no if c.info.chain_no is not None and "finger" in c.info.parts else -1 for c in rows]
            origin = hand_at[side]
            if len(set(numbers)) == len(rows):
                rows = [c for _n, c in sorted(zip(numbers, rows), key=lambda t: t[0])]
            elif len({c.depth for c in rows}) == len(rows):
                rows.sort(key=lambda c: c.depth)
            elif origin is not None:
                rows.sort(key=lambda c: (dist(c.pos, origin), c.depth))
            else:
                rows.sort(key=lambda c: (c.depth, c.name))
            out[(side, finger)] = rows
        return out

    def _fingers(self, specs: List[Spec]) -> None:
        want = {(s.side, s.finger, s.no): s.slot_id for s in specs if s.kind == "finger"}
        if not want:
            return
        units = self._finger_units()
        for (side, finger), rows in units.items():
            n = len(rows)
            numbers = [c.info.chain_no if "finger" in c.info.parts else None for c in rows]
            skip = 0
            if rows[0].info.level == 0 and (finger != "thumb" or n >= 4):
                skip = 1
            elif n >= 4:
                skip = 1
            if skip and n - skip > 3 and rows[0].info.level != 0:
                skip = 1
            for k, c in enumerate(rows):
                no = k - skip + 1
                slot = want.get((side, finger, no))
                if slot is None:
                    continue
                named = bool(c.info.finger or c.info.fing_no is not None)
                self.add(c, slot, 5.0 if named else 0.0, "name")
                self.add(c, slot, -0.4 * min(4, c.info.unknown) + (0.6 if c.data["vis"] else 0.0))
                here = max([v for key, v in c.moves.items() if key[0] == "finger" and key[2] == finger] or [0.0])
                self.add(c, slot, 4.0 * here, "drives")
                if n == 3 or (n == 4 and skip):
                    self.add(c, slot, 0.8, "order")
                if None not in numbers and all(b - a == 1 for a, b in zip(numbers, numbers[1:])):
                    self.add(c, slot, 0.5, "order")

    # ---- single toes ----

    def _toe_units(self) -> Dict[Tuple[str, str], List[Ctl]]:
        """{(side, toe): its controls from the foot outwards}"""
        out: Dict[Tuple[str, str], List[Ctl]] = {}
        rows = [c for c in self.ctls if c.usable and c.side in ("l", "r") and not c.info.foreign and not c.inner
                and not c.info.modes & {"pole", "switch"}]
        for c in rows:
            if c.info.toe and c.info.tweak <= 1 and not set(c.info.tokens) & {"all", "master", "tweak", "roll", "curl"}:
                out.setdefault((c.side, c.info.toe), []).append(c)
        for side in "lr":
            if any(s == side for s, _t in out):
                continue
            for toe, chain in zip(*self._toes_by_place([c for c in rows if c.side == side], side)):
                out[(side, toe)] = chain
        for key, chain in list(out.items()):
            fk = [c for c in chain if "ik" not in c.info.modes]
            chain = fk or chain
            numbers = [c.info.toe_no for c in chain]
            if None not in numbers and len(set(numbers)) == len(chain):
                chain.sort(key=lambda c: c.info.toe_no)
            else:
                chain.sort(key=lambda c: (c.depth, c.name))
            out[key] = chain
        return out

    def _toes_by_place(self, rows: List[Ctl], side: str):
        """Toes that no word tells apart (toe1_1, ctrl_034): three to five chains side by side at the front of the foot."""
        front = []
        for c in rows:
            n = c.info
            if n.pivots or n.finger or n.palm or n.limb or n.tweak or "ik" in n.modes or n.main not in ("", "toe"):
                continue
            place = self._foot_place(c, side)
            if place is None or not (0.6 < place[0] < 3.0 and abs(place[1]) < 1.4 and place[2] < 0.6):
                continue
            if "r" not in c.data["free"] or n.main != "toe" and not self._moves_foot_end(c, side):
                continue
            front.append(c)
        among = {c.i for c in front}
        chains: Dict[int, List[Ctl]] = {}
        for c in front:
            top = c
            for p in self._above(c):
                if p.i in among:
                    top = p
            chains.setdefault(top.i, []).append(c)
        # The control of all toes carries the single ones
        while len(chains) == 1:
            (first, members), = chains.items()
            rest = [c for c in members if c.i != first]
            if len(rest) < 3:
                return (), ()
            among = {c.i for c in rest}
            chains = {}
            for c in rest:
                top = c
                for p in self._above(c):
                    if p.i in among:
                        top = p
                chains.setdefault(top.i, []).append(c)
            if len(chains) == 1 and len(next(iter(chains.values()))) == len(members):
                return (), ()
        # Single toes are named alike. The control of all toes and the ones of the shoe have names of their own
        alike: Dict[Tuple[str, ...], List[int]] = {}
        for k in chains:
            words = lexicon.mirror_key(self.ctls[k].name)
            alike.setdefault(tuple(w for w in words if not w.isdigit() and len(w) > 1), []).append(k)
        if len(chains) > 3:
            row = max(alike.values(), key=len)
            if len(row) >= 3:
                chains = {k: chains[k] for k in row}
        spread = sorted((self._foot_place(self.ctls[k], side)[1], k) for k in chains)
        if not 3 <= len(spread) <= 5 or any(b[0] - a[0] < 0.04 for a, b in zip(spread, spread[1:])):
            return (), ()
        toes = {3: ("big", "middle", "pinky"), 4: ("big", "index", "middle", "ring")}.get(len(spread), TOES)
        return toes, [chains[k] for _aside, k in spread]

    def _moves_foot_end(self, c: Ctl, side: str) -> bool:
        return bool(c.other > 0.3 or c.moves.get(("toe", side, ""), 0.0) > 0.3)

    def _toes(self, specs: List[Spec]) -> None:
        want = {(s.side, s.finger, s.no): s.slot_id for s in specs if s.kind == "toe"}
        if not want:
            return
        for (side, toe), chain in self._toe_units().items():
            for k, c in enumerate(chain):
                slot = want.get((side, toe, k + 1))
                if slot is None:
                    continue
                named = bool(c.info.toe)
                self.add(c, slot, 5.6 if named else 4.4, "name" if named else "place")
                self.add(c, slot, 0.6 if c.data["vis"] else 0.0)
                self.add(c, slot, 0.8, "order")

    # ---- middle of the body ----

    def _middle(self, specs: List[Spec]) -> None:
        want = {s.part: s for s in specs if s.kind in ("head", "neck", "neck_02", "cog", "hip", "root", "spine")}
        if not want:
            return
        usable = [c for c in self.ctls if c.usable and not c.shadow]
        total = max(1, len(usable))
        body = self.body
        hip = None
        for part in ("cog", "pelvis"):
            if (part, "", "") in body.at:
                hip = self._level(body.at[(part, "", "")])
                break
        if hip is None:
            legs = [body.at.get(("thigh", s, "")) for s in "lr"]
            legs = [self._level(p) for p in legs if p]
            hip = sum(legs) / len(legs) if legs else 0.53
            if not 0.25 < hip < 0.75 and self.h:
                hip = 0.53  # that was a knee or a twist joint
        rooted = [c for c in usable if c.info.parts.get("root", 0) > 0.6 and "root" not in c.info.tokens
                  and not c.info.tweak and not c.info.foreign and c.side not in ("l", "r")]
        wide = sorted((c.size for c in usable), reverse=True)
        big = wide[min(len(wide) - 1, 3)] if wide else 0.0

        if "root" in want:
            s = want["root"]
            for c in usable:
                base = self._base(c, s)
                if base is None:
                    continue
                info = c.info
                w = info.parts.get("root", 0.0)
                if not w and (info.known or info.tweak or info.foreign):
                    continue
                if "t" not in c.data["free"]:
                    continue
                level = self._level(c.pos)
                self.add(c, s.slot_id, base)
                self.add(c, s.slot_id, 4.5 * w - 2.0 * bool(info.modes & {"switch"}), "name")
                self.add(c, s.slot_id, 1.2 if level < 0.12 else -3.5 if level > 0.35 and self.h else 0.0, "place")
                self.add(c, s.slot_id, 2.0 * c.below / total, "order")
                self.add(c, s.slot_id, 0.8 if c.size >= big and big > 0 else -0.8, "place")
                self.add(c, s.slot_id, 1.2 * c.moves.get(("root", "", ""), 0.0), "drives")
                self.add(c, s.slot_id, -0.35 * c.depth)
                if not w and level < 0.12 and c.below > 0.6 * total:
                    self.add(c, s.slot_id, 2.0, "order")
        if "cog" in want:
            s = want["cog"]
            floor = [c for c in usable if c.info.parts.get("root", 0) > 0.6 and not c.info.tweak and not c.info.foreign
                     and self._level(c.pos) < 0.12]
            plain = any(c.info.parts.get("cog", 0) > 0.3 and "pelvis" not in c.info.parts and not c.info.tweak
                        and not c.info.foreign and c.side not in ("l", "r") for c in usable)
            for c in usable:
                base = self._base(c, s)
                if base is None:
                    continue
                info = c.info
                level = self._level(c.pos)
                at_hip = math.exp(-((level - hip) / 0.10) ** 2)
                w = info.parts.get("cog", 0.0)
                if not w and info.parts.get("pelvis"):
                    w = (0.9 if "root" in info.parts else 0.55) * info.parts["pelvis"]  # pelvisMain
                elif not w and "root" in info.tokens and rooted and at_hip > 0.3:
                    w = 0.85  # the floor control has another name, so this "root" is the body control
                elif not w and "root" in info.parts and at_hip > 0.3 and any(self._under(c, k) for k in floor) \
                        and not info.tweak and not info.finger and not self.heap:
                    w = 0.85  # a second root control, at the hips and below the one on the floor
                elif not w and not plain and at_hip > 0.4 and c.below > 0.45 * total and level > 0.25 and \
                        info.main == "spine" and not self.heap:
                    w = 0.9  # "Upper_Body" that carries the arms and the legs
                drive = max(c.moves.get(("cog", "", ""), 0.0), 0.8 * c.moves.get(("pelvis", "", ""), 0.0))
                if not w and "root" in info.parts and "spine" in info.parts and at_hip > 0.5:
                    w = 0.85  # SpineMain
                if not w and not info.known and at_hip > 0.4 and c.below > 0.3 * total and level > 0.25:
                    w = 0.75  # most of the body hangs on it
                if not w and (info.known or drive < 0.3):
                    continue
                self.add(c, s.slot_id, base)
                self.add(c, s.slot_id, 4.5 * w, "name")
                self.add(c, s.slot_id, 1.5 * at_hip if self.h else 0.0, "place")
                self.add(c, s.slot_id, 2.2 * drive, "drives")
                self.add(c, s.slot_id, 0.7 if "t" in c.data["free"] else -2.5)
                self.add(c, s.slot_id, 2.0 * min(1.0, 2.5 * c.below / total), "order")
                self.add(c, s.slot_id, 0.5 if big and c.size >= 0.5 * big else 0.0, "place")
                self.add(c, s.slot_id, -0.15 * c.depth)
                if info.modes & {"switch", "pole"}:
                    self.add(c, s.slot_id, -7.0)
                if info.modes & {"fk", "ik"}:
                    self.add(c, s.slot_id, -1.5)
        for part in ("head", "neck"):
            if part not in want:
                continue
            s = want[part]
            rows = []
            for c in usable:
                base = self._base(c, s)
                if base is None:
                    continue
                info = c.info
                w = info.parts.get(part, 0.0)
                here = c.moves.get((part, "", ""), 0.0)
                if not w and (self._named_other(info) or here < 0.4):
                    continue
                self.add(c, s.slot_id, base)
                self.add(c, s.slot_id, 5.0 * w, "name")
                self.add(c, s.slot_id, 4.0 * here, "drives")
                if c.main_role and c.main_role[0] != part:
                    self.add(c, s.slot_id, -2.0 * max(0.0, c.moves[c.main_role] - here))
                self.add(c, s.slot_id, 1.0 * self._near(c, (part, "", ""), 0.06), "place")
                self.add(c, s.slot_id, -0.7 * len(info.places))
                if info.modes & {"switch", "pole"}:
                    self.add(c, s.slot_id, -7.0)
                if "r" not in c.data["free"]:
                    self.add(c, s.slot_id, -3.0)
                rows.append(c)
            # Of several neck controls the lowest carries the others; the head control carries the face
            if part == "neck":
                rows.sort(key=lambda c: (c.depth, self._level(c.pos)))
                for k, c in enumerate(rows):
                    self.add(c, s.slot_id, -0.8 * min(3, k))
                if "neck_02" in want:
                    self._second_neck(rows, s.slot_id, want["neck_02"].slot_id)
            else:
                most = max([c.below for c in rows] or [0])
                for c in rows:
                    self.add(c, s.slot_id, 0.8 * c.below / most if most else 0.0, "order")
        if "hip" in want:
            self._hip(want, usable, hip, total)
        self._spine(want, usable, hip)

    def _second_neck(self, rows: List[Ctl], first: str, second: str) -> None:
        """A long neck has two controls: the second one is above the first, not beside or inside it."""
        rows = [c for c in rows if not c.inner and self.score[(c.i, first)] > THRESHOLD and c.info.main in ("neck", "")]
        if not rows:
            return
        low = rows[0]
        k = 0
        for c in rows[1:]:
            if "ik" in c.info.modes and "ik" not in low.info.modes or not self.heap and self.h and \
                    dist(c.pos, low.pos) < 0.008 * self.h:
                continue
            if self._level(c.pos) < self._level(low.pos) and not self._under(c, low):
                continue
            self.add(c, second, self.score[(c.i, first)] + 1.6 - 1.2 * k, "name" if c.info.main else "drives")
            k += 1

    def _hip(self, want: Dict[str, Spec], usable: List[Ctl], hip: float, total: int) -> None:
        """The control that turns the hips alone, beside or below the one that moves the whole body.

        Where only one of the two exists it is the body control: the "cog" slot takes it."""
        s = want["hip"]
        rows = []
        for c in usable:
            info = c.info
            base = self._base(c, s)
            if base is None or info.modes & {"switch", "pole"} or c.exact == "cog" or \
                    info.limb or info.finger or info.pivots or info.palm:
                continue
            level = self._level(c.pos)
            at_hip = 1.0 if self.heap else math.exp(-((level - hip) / 0.10) ** 2)
            drive = max(c.moves.get(("pelvis", "", ""), 0.0), 0.8 * c.moves.get(("cog", "", ""), 0.0))
            words = set(info.tokens)
            w = info.parts.get("pelvis", 0.0)
            if "root" in info.parts or words & {"root", "main", "body", "cog", "gravity"}:
                w = 0.0
            elif w < 0.8 and (info.main in ("pelvis", "cog") and info.parts[info.main] < 1.0 or words & {"hips", "hip", "spinehip"}):
                w = 0.85
            if not w and info.main == "spine" and "ik" in info.modes and (info.chain_no or 0) <= 1 and at_hip > 0.6:
                w = 0.55  # the lower end of an IK spine
            if not w and (info.known or info.unknown > 1 or drive < 0.5):
                continue
            rows.append((c, base, w, at_hip, drive))
        for c, base, w, at_hip, drive in rows:
            # Something else has to be the body control
            others = [k for k in usable if k is not c and not k.inner and not self._under(k, c)
                      and (self.score.get((k.i, want["cog"].slot_id), 0.0) if "cog" in want else 0.0) > THRESHOLD]
            if not others and c.exact != "hip":
                continue
            if not self.heap and at_hip < 0.12 and c.exact != "hip":
                continue
            self.add(c, s.slot_id, base)
            self.add(c, s.slot_id, 4.5 * w, "name")
            self.add(c, s.slot_id, 1.2 * at_hip, "place")
            self.add(c, s.slot_id, 2.0 * drive, "drives")
            self.add(c, s.slot_id, 1.0 if any(self._under(c, k) for k in others) else 0.0, "order")
            if not w:
                self.add(c, s.slot_id, 1.0 - 4.0 * c.below / total)
            if not set(c.data["free"]) & {"r", "t"}:
                self.add(c, s.slot_id, -4.0)
            # The spine hangs on the body control, not on the hips
            carries = sum(1 for k in usable if k.info.main in ("chest", "head") and self._under(k, c))
            self.add(c, s.slot_id, -2.5 if carries else 0.0)

    def _spine(self, want: Dict[str, Spec], usable: List[Ctl], hip: float) -> None:
        slots = [want.get(p) for p in ("spine_low", "spine_mid", "chest")]
        long = [want.get(p) for p in _SPINE]
        if not any(slots):
            return
        rows = []
        for c in usable:
            base = self._base(c, Spec("", "spine"))
            if base is None or base < -3.0:
                continue
            info = c.info
            if info.modes & {"switch", "pole"}:
                continue
            w = max(info.parts.get("spine", 0.0), info.parts.get("chest", 0.0))
            if info.parts and (info.main not in ("spine", "chest")):
                w = 0.0
            here = max([v for k, v in c.moves.items() if k[0] in ("spine", "chest")] or [0.0])
            if not w and (info.known or here < 0.35 or (c.main_role and c.main_role[0] not in ("spine", "chest"))):
                continue
            if info.parts.get("cog", 0) > 0.6 or c.exact in ("cog", "hip"):
                continue
            if ("root" in info.parts or c.below > 0.45 * len(usable)) and "cog" in want and \
                    self.score.get((c.i, want["cog"].slot_id), 0.0) > THRESHOLD:
                continue  # SpineMain moves the body
            rows.append((c, base + 4.5 * w, here))
        # Of an IK and an FK spine the one that shows now gets the buttons: the page has no switch for the spine
        rows = [r for r in rows if r[0].data["vis"]] or rows
        if not rows:
            return
        # An IK and an FK set may lie over each other: read each one as its own chain
        sets: Dict[str, List[Tuple[Ctl, float, float]]] = {}
        both = any("ik" in c.info.modes for c, _b, _h in rows) and any("fk" in c.info.modes for c, _b, _h in rows)
        for row in rows:
            m = row[0].info.modes
            key = ("ik" if "ik" in m else "fk" if "fk" in m else "ik") if both else ""
            sets.setdefault(key, []).append(row)
        # Few visible controls of each kind belong to one spine that mixes them
        if both and min(len(r) for r in sets.values()) < 3:
            sets = {"": rows}
        shown = {k: sum(1 for c, _b, _h in v if c.data["vis"]) for k, v in sets.items()}
        for key, chain in sets.items():
            chain.sort(key=lambda r: (round(self._level(r[0].pos), 3), r[0].depth, "chest" in r[0].info.parts,
                                      r[0].info.chain_no or 0, r[0].name))
            # A child at the same place (chestRot below chest) is a second handle of the same bone
            lone = []
            for r in chain:
                if lone and self.h and dist(lone[-1][0].pos, r[0].pos) < 0.005 * self.h and self._under(r[0], lone[-1][0]):
                    continue
                lone.append(r)
            chain = lone
            n = len(chain)
            extra = 0.4 if shown[key] == max(shown.values()) else 0.0
            neck = self.body.at.get(("neck", "", "")) or self.body.at.get(("head", "", ""))
            top = self._level(neck) if neck else 0.85
            named = [k for k, r in enumerate(chain) if "chest" in r[0].info.parts]
            last = named[-1] if named else n - 1
            if n >= 4 and all(long):
                # A long spine: every control has its own button
                order = [k for k in range(n) if k != last]
                turning = [k for k in order if "fk" in chain[k][0].info.modes]
                if len(order) > len(long) and len(turning) >= 3:
                    order = turning
                for k, (c, base, here) in enumerate(chain):
                    if k == last:
                        places = [(want.get("chest"), 3.5 if named else 2.0)]
                    elif k not in order:
                        continue
                    else:
                        at = order.index(k)
                        places = [(s, 2.0 if j == at else 0.4) for j, s in enumerate(long) if abs(j - at) <= 1]
                    for s, value in places:
                        if s is not None:
                            self.add(c, s.slot_id, base + extra, "name" if base > 3 else "")
                            self.add(c, s.slot_id, 3.2 * here, "drives")
                            self.add(c, s.slot_id, value - 1.0, "order")
                continue
            for k, (c, base, here) in enumerate(chain):
                level = (self._level(c.pos) - hip) / max(0.05, top - hip)
                place = [0.0, 0.0, 0.0]
                if n == 1:
                    place = [0.5, 0.5, 2.0] if level > 0.45 else [2.0, 1.0, 0.0]
                elif n == 2:
                    place = [0.0, 0.0, 2.0] if k == 1 else ([2.0, 1.2, 0.0] if level < 0.33 else [1.0, 2.0, 0.0])
                else:
                    if k == n - 1:
                        place[2] = 2.0
                    elif k == 0:
                        place[0] = 2.0
                    else:
                        place[1] = 2.0 - abs(k - (n - 1) / 2.0) * 0.4
                if "chest" in c.info.parts:
                    place[2] += 1.5
                    place[0] -= 2.0
                elif any("chest" in r[0].info.parts for r in chain):
                    place[2] -= 1.5
                if "mid" in c.info.places:
                    place[1] += 1.5
                    place[0] -= 1.0
                    place[2] -= 1.0
                for s, value in zip(slots, place):
                    if s is None:
                        continue
                    if value <= 0.2:
                        continue
                    self.add(c, s.slot_id, base + extra, "name" if base > 3 else "")
                    self.add(c, s.slot_id, 3.2 * here, "drives")
                    self.add(c, s.slot_id, value - 1.0, "order")

    # ---- left and right agree ----

    def _partners(self) -> Dict[int, int]:
        out: Dict[int, int] = {}
        groups: Dict[Tuple[str, ...], List[Ctl]] = {}
        rows = [c for c in self.ctls if c.usable and c.side in ("l", "r")]
        for c in rows:
            if c.sided_by == "name":
                groups.setdefault(lexicon.mirror_key(c.name), []).append(c)
        for pair in groups.values():
            if len(pair) == 2 and pair[0].side != pair[1].side:
                out[pair[0].i], out[pair[1].i] = pair[1].i, pair[0].i
        lone = [c for c in rows if c.i not in out and c.sided_by != "name"]
        now = self.body._now_pairs()
        if lone and now and self.h:
            base, axis = now
            cell = 0.03 * self.h
            for c in lone:
                if c.side != "l":
                    continue
                d = 2 * dot(sub(c.pos, base), axis)
                q = tuple(c.pos[i] - d * axis[i] for i in range(3))
                best, gap = None, cell
                for o in lone:
                    if o.side != "r" or o.i in out or o.data["free"] != c.data["free"]:
                        continue
                    if abs(o.size - c.size) > 0.15 * max(o.size, c.size) + 1e-9:
                        continue
                    g = dist(o.pos, q)
                    # The same kind of joint on the other side decides between controls at one place
                    if c.main_role and o.main_role and (c.main_role[0], c.main_role[2]) != (o.main_role[0], o.main_role[2]):
                        g += 0.5 * cell
                    if o.depth != c.depth:
                        g += 0.5 * cell
                    if g < gap:
                        best, gap = o, g
                if best is not None:
                    out[c.i], out[best.i] = best.i, c.i
        return out

    def _agree(self) -> None:
        partner = self._partners()
        sided = {s.slot_id: s.slot_id[:-1] + ("r" if s.side == "l" else "l") for s in self.specs
                 if s.side and s.slot_id[-2:] == "_" + s.side}
        ids = {s.slot_id for s in self.specs}
        fresh = {}
        for (ci, slot), value in self.score.items():
            other = sided.get(slot)
            p = partner.get(ci)
            if other in ids and p is not None:
                mate = self.score.get((p, other))
                if mate is None:
                    value -= 1.0
                else:
                    value = 0.5 * (value + mate)
            fresh[(ci, slot)] = value
        self.score = fresh

    # ---- all slots together ----

    def _match(self, limit: float) -> Dict[str, int]:
        """Best one-to-one choice. A slot may stay empty at the price of `limit`."""
        rows: Dict[str, List[Tuple[float, int]]] = {}
        for (ci, slot), value in self.score.items():
            if value > limit and self.ctls[ci].usable:
                rows.setdefault(slot, []).append((value, ci))
        for slot in rows:
            rows[slot] = sorted(rows[slot], reverse=True)[:10]
        # Slots that share no candidate do not influence each other: solve small groups
        owner: Dict[int, str] = {}
        parent = {slot: slot for slot in rows}

        def find(k):
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        for slot, cands in rows.items():
            for _v, ci in cands:
                if ci in owner:
                    parent[find(slot)] = find(owner[ci])
                else:
                    owner[ci] = slot
        groups: Dict[str, List[str]] = {}
        for slot in rows:
            groups.setdefault(find(slot), []).append(slot)
        out: Dict[str, int] = {}
        for slots in groups.values():
            slots.sort()
            if len(slots) == 1:
                out[slots[0]] = rows[slots[0]][0][1]
                continue
            cols = sorted({ci for s in slots for _v, ci in rows[s]})
            at = {ci: k for k, ci in enumerate(cols)}
            size = len(cols) + len(slots)
            cost = []
            for r, s in enumerate(slots):
                line = [1e6] * size
                for v, ci in rows[s]:
                    line[at[ci]] = -v
                line[len(cols) + r] = -limit
                cost.append(line)
            for r, col in enumerate(hungarian(cost)):
                if col < len(cols) and cost[r][col] < 1e5:
                    out[slots[r]] = cols[col]
        return out

    def _drop_disorder(self, chosen: Dict[str, int]) -> None:
        """An FK chain runs from the body outwards; a pick that breaks the chain goes, the weaker one first.
        One lone FK pick without the word FK is something else, like a hand guard or a foot twist."""
        for side in ("l", "r"):
            for chain in (("shoulder_fk", "elbow_fk", "wrist_fk"), ("thigh_fk", "knee_fk", "ankle_fk")):
                ids = [p + "_" + side for p in chain]
                have = [s for s in ids if s in chosen]
                if len(have) == 1 and sum(1 for s in self.specs if s.slot_id in ids) == 3 \
                        and "fk" not in self.ctls[chosen[have[0]]].info.modes and not self.ctls[chosen[have[0]]].exact:
                    chosen.pop(have[0])
        for side in ("l", "r"):
            for chain in (("shoulder_fk", "elbow_fk", "wrist_fk"), ("thigh_fk", "knee_fk", "ankle_fk", "toe_fk")):
                ids = ["%s_%s" % (p, side) for p in chain]
                for a in range(len(ids)):
                    for b in range(a + 1, len(ids)):
                        if ids[a] in chosen and ids[b] in chosen:
                            ca, cb = self.ctls[chosen[ids[a]]], self.ctls[chosen[ids[b]]]
                            if self._under(ca, cb):
                                weak = min((ids[a], ids[b]), key=lambda s: self.score[(chosen[s], s)])
                                chosen.pop(weak)

    def _remember(self, ids: set) -> Dict[str, List[Ctl]]:
        """Buttons the user assigned by hand on this rig; what is known from elsewhere only adds points."""
        if self.memory is None:
            return {}
        by_name = {c.name: c for c in self.ctls if c.usable}
        known = self.memory.recall(self.ev.get("marks") or [])
        fixed = {}
        for slot, names in known.items():
            rows = [by_name[n] for n in names if n in by_name]
            # Older versions had no hip button: a hip control was put on "Spine 1"
            if slot == "spine_low" and "hip" in ids and "hip" not in known and rows and \
                    rows[0].info.main == "pelvis":
                slot = "hip"
            if slot in ids and rows:
                fixed[slot] = rows
        for slot, name, points in self.memory.hints(known):
            if slot not in ids or slot in fixed:
                continue
            c = by_name.get(name)
            if points > HINT:  # the other side of this rig: find the partner of the named control
                key = lexicon.mirror_key(name)
                c = next((k for k in self.ctls if k.usable and k.name != name and k.side == slot[-1]
                          and lexicon.mirror_key(k.name) == key), None)
                if c is not None:
                    best = max([v for (_ci, k), v in self.score.items() if k == slot] or [0.0])
                    self.add(c, slot, max(points, best + 1.0 - self.score.get((c.i, slot), 0.0)), "memory")
            elif c is not None and (c.i, slot) in self.score:
                self.add(c, slot, points, "memory")
        used = {c.i for rows in fixed.values() for c in rows}
        for key in [k for k in self.score if k[0] in used or k[1] in fixed]:
            del self.score[key]
        return fixed

    def _fill_gaps(self, chosen: Dict[str, int]) -> None:
        """Shoulder and wrist are known: the one control between them that is named like an elbow is the elbow."""
        specs = {s.slot_id: s for s in self.specs}
        for side in ("l", "r"):
            for chain in (("shoulder_fk", "elbow_fk", "wrist_fk"), ("thigh_fk", "knee_fk", "ankle_fk")):
                first, gap, last = [p + "_" + side for p in chain]
                if first not in chosen or last not in chosen or gap in chosen or gap not in specs:
                    continue
                top, end, taken = self.ctls[chosen[first]], self.ctls[chosen[last]], set(chosen.values())
                rows = [c for c in self.ctls if c.usable and c.i not in taken and not c.exact and not c.info.tweak
                        and c.info.parts.get(specs[gap].part) and self._under(c, top) and self._under(end, c)]
                if len(rows) == 1:
                    key = (rows[0].i, gap)
                    chosen[gap] = rows[0].i
                    self.score[key] = max(self.score.get(key, 0.0), THRESHOLD + 1.0)

    def run(self) -> Assignment:
        out = Assignment()
        out.controls = sum(1 for c in self.ctls if c.usable and not c.shadow)
        self.fk_named = set()
        for limb, chain in (("arm", _ARM), ("leg", _LEG)):
            for side in "lr":
                parts = {c.info.main for c in self.ctls if c.usable and c.side == side and "fk" in c.info.modes
                         and not c.info.tweak and c.info.main in chain}
                if len(parts) >= 2:
                    self.fk_named.add((limb, side))
        rate = {"fk": self._fk, "ik": self._ik, "pole": self._pole, "switch": self._switch, "pivot": self._pivot,
                "wiggle": self._pivot, "palm": self._palm}
        self._toe_words()
        for s in self.specs:
            fn = rate.get(s.kind)
            if fn is None:
                continue
            for c in self.ctls:
                if c.usable:
                    fn(c, s)
        for s in self.specs:
            if s.kind == "exact":  # a button that was made for one controller (extras.py)
                for c in self.ctls:
                    if c.usable and c.name == s.part:
                        self.add(c, s.slot_id, 14.0, "name")
        self._fingers(self.specs)
        self._toes(self.specs)
        self._middle(self.specs)
        self._agree()
        ids = {s.slot_id for s in self.specs}
        for c in self.ctls:
            if c.exact and c.usable:
                for s in ids:
                    if s != c.exact:
                        self.score.pop((c.i, s), None)
                if c.exact in ids:
                    self.score[(c.i, c.exact)] = 14.0
                    self.why[(c.i, c.exact)] = {"mark": 14.0}
        fixed = self._remember(ids)
        chosen = self._match(THRESHOLD)
        self._drop_disorder(chosen)
        self._fill_gaps(chosen)
        # A toe control that works in IK and in FK gets a button in both views
        ids_by_side = {s.slot_id for s in self.specs}
        for side in "lr":
            ik, fk = "toe_ik_" + side, "toe_fk_" + side
            if ik in chosen and fk in ids_by_side and fk not in chosen and "ankle_fk_" + side in chosen:
                c = self.ctls[chosen[ik]]
                if "ik" not in c.info.modes and not c.info.pivots and not self._below_ik_foot(c, side):
                    chosen[fk] = chosen[ik]
                    self.score[(chosen[ik], fk)] = self.score[(chosen[ik], ik)]
                    self.why[(chosen[ik], fk)] = self.why.get((chosen[ik], ik), {})
            elif fk in chosen and ik in ids_by_side and ik not in chosen:
                c = self.ctls[chosen[fk]]
                if "fk" not in c.info.modes and not c.info.pivots and not self._below_fk_foot(c, side):
                    chosen[ik] = chosen[fk]
                    self.score[(chosen[fk], ik)] = self.score[(chosen[fk], fk)]
                    self.why[(chosen[fk], ik)] = self.why.get((chosen[fk], fk), {})
                    if "ankle_fk_" + side not in chosen:
                        del chosen[fk]  # the leg shows only its IK controls
        by_slot: Dict[str, List[float]] = {}
        for (ci, slot), value in self.score.items():
            if chosen.get(slot) != ci and value > 0 and self.ctls[ci].usable and ci not in chosen.values():
                by_slot.setdefault(slot, []).append(value)
        for s in self.specs:
            if s.slot_id in fixed:
                rows = fixed[s.slot_id]
                shown = [c.name for c in rows if not c.shadow]
                if shown:
                    out.picks[s.slot_id] = Pick(shown[0], 20.0, 0.99, ["memory"])
                    out.slots[s.slot_id] = shown
                    out.learned.append(s.slot_id)
                else:
                    out.hidden[s.slot_id] = rows[0].name
                    out.empty.append(s.slot_id)
                continue
            ci = chosen.get(s.slot_id)
            if ci is not None and self.ctls[ci].shadow:
                out.hidden[s.slot_id] = self.ctls[ci].name
                ci = None
            if ci is None:
                out.empty.append(s.slot_id)
                continue
            value = self.score[(ci, s.slot_id)]
            rival = max(by_slot.get(s.slot_id) or [0.0])
            sure = 1.0 / (1.0 + math.exp(-0.75 * (value - THRESHOLD - 0.4)))
            lead = 1.0 / (1.0 + math.exp(-1.6 * (value - rival + 0.3)))
            why = self.why.get((ci, s.slot_id), {})
            order = sorted((k for k in why if why[k] >= 0.7), key=lambda k: -why[k])
            conf = min(0.99, sure * (0.35 + 0.65 * lead))
            out.picks[s.slot_id] = Pick(self.ctls[ci].name, round(value, 2), round(conf, 3), order[:3])
            out.slots[s.slot_id] = [self.ctls[ci].name]
            if not self.ctls[ci].data["vis"]:
                out.veiled.add(s.slot_id)
        taken = {self.ctls[ci].name for ci in chosen.values()} | {c.name for rows in fixed.values() for c in rows}
        out.extras = extras.collect([c for c in self.ctls if c.usable and c.data["vis"] and c.name not in taken],
                                    self.ctls)
        return out


def hungarian(cost: List[List[float]]) -> List[int]:
    """Column of each row in the cheapest one-to-one choice (rows <= columns)."""
    n, m = len(cost), len(cost[0])
    inf = float("inf")
    u, v = [0.0] * (n + 1), [0.0] * (m + 1)
    p, way = [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        least = [inf] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], inf, 0
            line, ui = cost[i0 - 1], u[i0]
            for j in range(1, m + 1):
                if used[j]:
                    continue
                cur = line[j - 1] - ui - v[j]
                if cur < least[j]:
                    least[j] = cur
                    way[j] = j0
                if least[j] < delta:
                    delta = least[j]
                    j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    least[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    out = [-1] * n
    for j in range(1, m + 1):
        if p[j]:
            out[p[j] - 1] = j - 1
    return out


def default_slots() -> List[Any]:
    from kallos.picker.core.presets import build_ik_biped_preset

    return build_ik_biped_preset().slots


def assign(evidence: Dict[str, Any], slots: Optional[Iterable[Any]] = None, include_hidden: bool = False,
           memory: Any = None, use_metadata: bool = True) -> Assignment:
    """Fill the slots of a preset from the evidence of a rig (rig_reader.read_rig)."""
    rows = list(slots) if slots is not None else default_slots()
    specs, unread = [], []
    for s in rows:
        spec = spec_of(s)
        if spec is None:
            unread.append(s.slot_id)
        else:
            specs.append(spec)
    if not evidence.get("controls"):
        out = Assignment()
        out.empty, out.unread = [s.slot_id for s in specs], unread
        return out
    out = _Solver(evidence, specs, include_hidden, memory, use_metadata).run()
    out.unread = unread
    return out
