"""Semantic face slots, pose libraries and native blendshape mixing."""

import json
import re
import unicodedata
from pathlib import Path

from maya import cmds as c

from . import brow_layout
from . import face_plan
from . import facial_ai as ai
from . import facial_rig as face
from . import finger_roll
from . import side_colors
from .motion import meta, tag

PROFILES = ["MMD Anime", "ARKit", "VRM", "Custom", "Classic"]
VOWELS = "AIUEO"
ALIASES = {
    "angrybrow": "BrowAngry",
    "sadbrow": "BrowSad",
    "happybrow": "BrowJoy",
    "browinup": "BrowUp",
    "wideeye": "EyeWide",
    "lidup": "EyeWide",
    "calmeye": "EyeHalf",
    "frown": "CornerDown",
    "mouthfrown": "CornerDown",
    "cornerdown": "CornerDown",
    "lipseal": "MouthUp",
    "mouthopen": "JawOpen",
    "openmouth": "JawOpen",
    "pucker": "MouthNarrow",
    "funnel": "MouthNarrow",
    "pupilsizebig": "PupilBig",
    "hitomishou": "PupilSmall",
    "hitomidai": "PupilBig",
    "pupils": "PupilSmall",
    "まばたき": "Blink",
    "笑い": "EyeSmile",
    "じと目": "EyeHalf",
    "ウィンク": "Wink_L",
    "ウィンク右": "Wink_R",
    "ウィンク左": "Wink_L",
    "ウィンク2": "Wink2_L",
    "ウィンク2右": "Wink2_R",
    "びっくり": "EyeWide",
    "なごみ": "EyeHalf",
    "照れ": "Blush",
    "にやり": "MouthSmile",
    "にっこり": "MouthSmile",
    "上": "BrowUp",
    "下": "BrowDown",
    "uinku": "Wink_L",
    "uinkumigi": "Wink_R",
    "uinku2": "Wink2_L",
    "uinku2migi": "Wink2_R",
    "jitome": "EyeHalf",
    "nagomi": "EyeHalf",
    "bikkuri": "EyeWide",
    "wink": "Wink_L",
    "怒り": "BrowAngry",
    "にこり": "BrowJoy",
    "真面目": "BrowSerious",
    "困る": "BrowSad",
    "赤面": "Blush",
    "mabataki": "Blink",
    "warai": "EyeSmile",
    "jawopen": "JawOpen",
    "mouthpucker": "MouthNarrow",
    "mouthfunnel": "MouthNarrow",
    "browinnerup": "BrowUp",
    "mouthclose": "MouthUp",
    "aa": "A",
    "ih": "I",
    "ou": "U",
    "ee": "E",
    "oh": "O",
    "あ": "A",
    "い": "I",
    "う": "U",
    "え": "E",
    "お": "O",
}
for side in "LR":
    for name, role in [
        ("eyeblink", "Wink"),
        ("eyesquint", "EyeSquint"),
        ("cheeksquint", "CheekSquint"),
        ("cornerup", "Smile"),
        ("cornerdn", "Frown"),
        ("cornerdown", "Frown"),
        ("eyelookup", "LookUp"),
        ("eyelookdown", "LookDown"),
        ("eyelookout", "LookOut"),
        ("eyelookin", "LookIn"),
        ("mouthstretch", "Stretch"),
        ("mouthsmile", "Smile"),
        ("mouthfrown", "Frown"),
        ("browouterup", "BrowUp"),
        ("blink", "Wink"),
    ]:
        ALIASES[name + side.lower()] = role + "_" + side


def norm(x):
    return re.sub(
        r"[\s_.-]", "", unicodedata.normalize("NFKC", x).lower().replace("left", "l").replace("right", "r")
    )


EFFECT_WORDS = (
    "tears",
    "namida",
    "涙",
    "눈물",
    "tearful",
    "nohighlight",
    "hairaitokeshi",
    "ハイライト消",
    "stareye",
    "hearteye",
    "heartpupil",
    "しいたけ",
    "星目",
    "ぐるぐる",
    "hau",
    "汗",
    "sweat",
    "땀",
)
EXTRAS = {
    "Brow": "BrowExtra",
    "Eye": "EyeExtra",
    "Mouth": "MouthExtra",
    "NoseCheek": "NoseExtra",
    "TeethTongue": "TeethExtra",
}
FACE_REGIONS = {
    "Brow": "BROWS",
    "Eye": "EYES",
    "Mouth": "LIPS / JAW",
    "NoseCheek": "CHEEKS / NOSE",
    "TeethTongue": "TEETH / TONGUE",
}


def guess(t, jp, label, region=""):
    brow = brow_layout.infer(t, jp, label, region)
    if brow:
        return brow
    for x in (jp, t, label):
        k = norm(x)
        if not k:
            continue
        if k in ("上", "下") and region != "Brow":
            continue
        if k in ALIASES:
            return ALIASES[k]
        if k in ("widel", "wider"):
            return ("EyeWide_" if region == "Eye" else "Stretch_") + k[-1].upper()
        if k == "smile" and region != "Eye":
            return "MouthSmile"
        for role, reg, side, lbl, _ in ai.ROLES:
            if k == norm(role) or (lbl and k == norm(lbl)):
                return role
    keys = [norm(x) for x in (jp, t, label)]
    if any(re.fullmatch(r"[aiueo]\d+", k) for k in keys):
        return "Speech"
    if any(k in EFFECT_WORDS or k.startswith(("tears", "nohighlight", "涙", "ハイライト消")) for k in keys):
        return "Effect"
    if any(
        k in ("omega", "omegaopen", "catmouth", "mouthtri", "mouthbox", "mouthcaret", "henoji", "neko")
        for k in keys
    ):
        return "MouthExtra"
    if region == "Other":
        for key, reg in [
            ("eyelid", "Eye"),
            ("eyelash", "Eye"),
            ("eyeball", "Eye"),
            ("lip", "Mouth"),
            ("頬", "NoseCheek"),
            ("まぶた", "Eye"),
            ("表情眉", "Brow"),
            ("눈꺼풀", "Eye"),
        ]:
            if any(key in k for k in keys):
                return EXTRAS[reg]
    return EXTRAS.get(region, "Other")


def seats(nodes, plan=None, busy=(), only=None):
    """{morph: face_plan.Seat}: role, part, side and label from the measured movement, the saved layout and the name."""
    from . import face_scene

    info = face_scene._info(nodes)
    found = [r for r in face_scene.readings(nodes) if only is None or r.name in only]
    guesses = {}
    for r in found:
        given = info.get(r.name, {})
        jp, panel = given.get("jp", ""), ai.PANELS.get(given.get("panel"), given.get("panel", ""))
        guesses[r.name] = guess(r.name, jp, face.friendly_morph_label(r.name, jp_hint=jp),
                                face.infer_morph_region(r.name, jp_hint=jp, panel_hint=panel))
    return face_plan.seats(found, guesses, ai.ROLE_INFO, plan, busy)


def place(shown, table, busy, profile, screen_left, frame, mouth):
    """(controls around the head drawing, controls inside it). `frame` = (width, top, bottom) of the head frame,
    `mouth` the height of the mouth from the centre of the head."""
    roles = {n: s.role for n, s in table.items()}
    singles = {c.names[0] for c in face_plan.controls(shown, table, busy) if c.kind == "slider"}
    twin = {a: b for a, b in face_plan.mirrors(table).items() if table[a].shown and table[b].shown}

    def inside(x, y):
        return fixed(shown, roles, busy, profile, x, y, y + mouth, lambda t: table[t].side, singles,
                     lambda t: table[t].label, twin)

    rest = {t for _title, items in inside(0, 0)[11] for t in items}
    around = face_plan.arrange([t for t in shown if t in rest], table, busy, frame[0], frame[1], frame[2], screen_left)
    return around, inside(around["cx"], around["cy"])


def mapping(bs):
    plan = ai.load_plan(bs)
    rows = []
    if profile(bs) != "Classic":
        table = seats(ai._bs_list(bs), plan)
        for t, jp, panel, _, label in ai.collect_morphs(bs):
            rows.append((t, jp, table[t].role, face.infer_morph_region(t, jp_hint=jp, panel_hint=panel)))
        return rows
    for t, jp, panel, _, label in ai.collect_morphs(bs):
        region = face.infer_morph_region(t, jp_hint=jp, panel_hint=panel)
        role = brow_layout.resolve(plan.get(t, {}), guess(t, jp, label, region))
        rows.append((t, jp, role, region))
    return rows


def prioritized(targets, roles, plan, profile, animated, limit):
    # Count unique roles before their variants. Never let a long FX list bury speech.
    def rank(t):
        r = roles[t]
        if t in plan and r not in ("Other", "Effect"):
            return 0
        if r in list(VOWELS) + ["JawOpen", "Blink", "Wink_L", "Wink_R", "EyeSmile", "EyeWide"]:
            return 1
        if r.startswith("Brow") and r not in EXTRAS.values() and not r.startswith("BrowExtra"):
            return 2
        if r == "Effect":
            return 8
        if r == "Other":
            if norm(t) in ("happy", "sad", "angry", "relaxed", "surprised", "neutral", "joy", "sorrow"):
                return 2
            return 7
        if t in animated or profile == "ARKit" and r.startswith("Look"):
            return 2
        if r in EXTRAS.values():
            return 5
        return 3

    ordered = sorted((t for t in targets if roles[t] != "skip"), key=rank)
    unique = set()

    def priority(t):
        role = roles[t]
        repeat = role in unique and role not in EXTRAS.values()
        unique.add(role)
        return max(4, rank(t)) if repeat else rank(t)

    return sorted(ordered, key=priority)[: max(1, int(limit))]


def profile(bs):
    return meta(ai.plan_host(bs), "rtBoardProfile", "MMD Anime")


def fixed(shown, roles, animated, profile, x, y, mouth, side_of, loose=None, caption=None, twin=None):
    """Keep the same primary handles, then use spare slots within each anatomical region.

    `loose`: only these may fill a spare slot (single sliders of the measured layout). `twin` {morph: the one of the
    other side}: such a pair fills two mirrored slots or none."""
    slots = {}
    used = set()
    twin = twin or {}
    promised = {}
    for t in shown:
        slots.setdefault(roles[t], t)

    def take(*keys):
        for k in keys:
            t = slots.get(k)
            if t and t not in used:
                used.add(t)
                return t

    def spare(region, side="C", preferred=(), own=False, across=None):
        """`across`: name of the mirrored slot when it is free too."""
        def fits(t):
            return t not in used and (loose is None or t in loose) and ai.ROLE_INFO[roles[t]][1] == region

        choices = [
            t
            for t in shown
            if fits(t)
            and (side == "C" or side_of(t) in ((side,) if own else (side, "C")))
            and (t not in twin or across and fits(twin[t]))
        ]
        if not choices:
            return None

        def order(t):
            return (side != "C" and side_of(t) != side, roles[t] not in preferred, t not in animated)

        t = min(choices, key=order)
        used.add(t)
        if t in twin:
            promised[across] = twin[t]
            used.add(twin[t])
        return t

    def box(keys):
        out = {}
        for axis, role in zip(("neg_y", "pos_y", "pos_x", "neg_x"), keys):
            t = slots.get(role)
            opposite = out.get("neg_y" if axis == "pos_y" else "pos_x")
            if t and t not in used and not face_plan.clash(opposite, t, animated):
                out[axis] = take(role)
        return out

    center = box(("Blink", "EyeWide", "EyeSmile", "EyeHalf"))
    eyes = {}
    look = []
    for side, sign in (("R", -1), ("L", 1)):
        eye_x_pair = ("EyeSquint", "Wink2") if sign < 0 else ("Wink2", "EyeSquint")
        eyes[side] = box([k + "_" + side for k in ("Wink", "EyeWide", *eye_x_pair)])
        horizontal = ("LookIn", "LookOut") if sign < 0 else ("LookOut", "LookIn")
        gaze = box([k + "_" + side for k in ("LookDown", "LookUp", *horizontal)])
        if gaze:
            look.append((side, x + sign * 23.3, y + 2.8, gaze))
    lips = box(("JawOpen", "MouthUp", "MouthLeft", "MouthRight"))
    vowels = [take(v) for v in VOWELS]
    brow = brow_layout.arrange(shown, roles, x, y, used, side_of, loose, caption, twin)
    temples = []
    under = []
    # one single control for both eyes must not stand under one of them
    both = [t for t in shown if t in (loose or ()) and t not in used and side_of(t) == "C"
            and ai.ROLE_INFO[roles[t]][1] == "Eye" and roles[t] not in ("PupilSmall", "PupilBig")]
    alone = loose is not None and len(both) < 2
    for dx, role in ((-8.6, "PupilSmall"), (4, "PupilBig")):
        t = take(role)
        if t:
            under.append((t, x + dx, y - 3.4, 0, 4.6))
    gazes = {item[0] for item in look}
    full = {item[1] - x for item in under}
    for side, sign in (("R", -1), ("L", 1)):
        if side not in gazes:
            t = promised.pop("temple", None) or spare("Eye", side, ("LowerLid", "EyeWide_" + side), loose is not None,
                                                      sign < 0 and "L" not in gazes and "temple")
            if t:
                temples.append((t, x + sign * 21.5, y + 5.05, -90, 4.5))
        for right, left in ((-17.5, 12.9), (-8.6, 4)):
            dx = right if sign < 0 else left
            if any(abs(dx - v) < 1e-6 for v in full):
                continue
            t = promised.pop(left, None) or spare(
                "Eye", side, own=alone, across=sign < 0 and not any(abs(left - v) < 1e-6 for v in full) and left)
            if t:
                under.append((t, x + dx, y - 3.4, 0, 4.6))

    nose = []
    cheek_slots = [
        (-6.8, -10.8, 90, 3, "Sneer_R"),
        (6.8, -10.8, 90, 3, "Sneer_L"),
        (-12.6, -9.3, 180, 4.6, "CheekPuff_R"),
        (12.6, -9.3, 0, 4.6, "CheekPuff_L"),
        (-2.3, -9.8, 0, 4.6, "Blush"),
        (-19, -10.8, 180, 4.5, "CheekSquint_R"),
        (19, -10.8, 0, 4.5, "CheekSquint_L"),
    ]
    primary = [take(k) for *_, k in cheek_slots]
    if not primary[4]:
        primary[4] = take("CheekPuff", "Sneer")
    if not primary[0]:
        primary[0] = take("Sneer")
    if not primary[2]:
        primary[2] = take("CheekPuff")
    for i, ((dx, dy, angle, length, k), t) in enumerate(zip(cheek_slots, primary)):
        t = t or promised.pop(k, None) or spare("NoseCheek", "R" if dx < 0 else "L", across=(
            k.endswith("_R") and not primary[i + 1] and cheek_slots[i + 1][4]))
        if t:
            nose.append((t, x + dx, y + dy, angle, length, "tip" if angle == 90 else "above_mid"))

    corners = []
    extra = []
    chin = take("MouthSmile")
    corner_slots = [
        (-1, 1.65, 158, ("Smile_R", "CornerUp")),
        (1, 1.65, 22, ("Smile_L",)),
        (-1, -1.65, -158, ("Frown_R", "CornerDown")),
        (1, -1.65, -22, ("Frown_L",)),
        (-1, 0, 180, ("Stretch_R", "MouthNarrow")),
        (1, 0, 0, ("Stretch_L", "MouthWide")),
    ]
    primary = [take(*k) for *_, k in corner_slots]
    lower_slots = [
        (-24, -26.5, ("CornerUp", "LipUp_R", "MouthNarrow", "Pout")),
        (17, -26.5, ("CornerDown", "LipUp_L", "MouthWide", "MouthDown")),
        (-23, -31, ("M", "LipDown_R")),
        (16, -31, ("Wa", "LipDown_L")),
        (-17, -35, ("Jaw_R", "Pout")),
        (10, -35, ("Jaw_L", "MouthDown")),
    ]
    secondary = [take(*k) for *_, k in lower_slots]
    for i, ((sign, dy, angle, _), t) in enumerate(zip(corner_slots, primary)):
        side = "R" if sign < 0 else "L"
        t = t or promised.pop("corner%d" % i, None) or spare(
            "Mouth", side, ("LipUp_" + side if dy > 0 else "LipDown_" + side, "Dimple_" + side), loose is not None,
            sign < 0 and not primary[i + 1] and "corner%d" % (i + 1))
        if t:
            corners.append((t, x + sign * 10.5, mouth + dy, angle, 4.6))
    chin = chin or take("JawForward", "TongueOut") or spare("Mouth") or spare("TeethTongue")
    for i, ((dx, dy, _), t) in enumerate(zip(lower_slots, secondary)):
        side = "R" if dx < 0 else "L"
        across = dx < 0 and not secondary[i + 1] and "lower%d" % (i + 1)
        t = t or promised.pop("lower%d" % i, None) or spare("Mouth", side, across=across) or spare(
            "TeethTongue", side, across=across)
        if t:
            extra.append((t, x + dx, y + dy, 6.8))

    groups = {}
    for t in shown:
        if t in used:
            continue
        reg = ai.ROLE_INFO[roles[t]][1]
        title = FACE_REGIONS.get(reg, "UNMAPPED")
        if roles[t] == "Effect":
            title = "FX"
        elif norm(t) in ("happy", "angry", "sad", "neutral", "surprised", "relaxed", "joy", "sorrow", "fun"):
            title = "EXPRESSIONS"
        elif roles[t] == "Speech" or reg == "Mouth" and re.search(r"^(?:[aiueo]\d+|viseme|vrcv)", norm(t)):
            title = "SPEECH"
        groups.setdefault(title, []).append(t)
    order = [
        "BROWS",
        "EYES",
        "CHEEKS / NOSE",
        "LIPS / JAW",
        "SPEECH",
        "TEETH / TONGUE",
        "EXPRESSIONS",
        "FX",
        "UNMAPPED",
    ]
    sections = [(k, groups[k]) for k in order if k in groups]
    return (
        brow,
        eyes["R"],
        center,
        eyes["L"],
        temples,
        under,
        nose,
        lips,
        corners,
        vowels,
        chin,
        sections,
        look,
        extra,
    )


def util(kind):
    from .face_board import _tag_util

    return _tag_util(c.createNode(kind, n="kallosFace_" + kind + "#"))


def connect(src, dst):
    if isinstance(src, str):
        c.connectAttr(src, dst)
    else:
        c.setAttr(dst, src)


def add(*inputs):
    n = util("plusMinusAverage")
    for i, p in enumerate(inputs):
        connect(p, n + ".input1D[%d]" % i)
    return n + ".output1D"


def clamp(p, lo=0, hi=1):
    n = util("clamp")
    connect(lo, n + ".minR")
    connect(hi, n + ".maxR")
    connect(p, n + ".inputR")
    return n + ".outputR"


def mul(a, b, divide=False):
    n = util("multiplyDivide")
    c.setAttr(n + ".operation", 2 if divide else 1)
    connect(a, n + ".input1X")
    connect(b, n + ".input2X")
    return n + ".outputX"


def attr(n, k, default=0, high=1, low=0):
    if not c.objExists(n + "." + k):
        c.addAttr(n, ln=k, at="double", dv=default, min=low, max=high, k=True)
    return n + "." + k


SHUTS = ("Blink", "EyeSmile", "EyeHalf")
WINKS = ("Wink_L", "Wink_R", "Wink2_L", "Wink2_R", "EyeSquint_L", "EyeSquint_R")


class Marks(object):
    """How the board that is about to be replaced treats its morphs, read from its connections and not guessed from
    names, so that a new board can treat morphs with keys the same way:
    `mixed` weights that go through mix(), `limited` morphs that give way to closed eyes, `shut` the morphs they give
    way to (None without a limited one), `both` morphs the BothBlink value closes, `limit_both` BothBlink limits too,
    `twins` {morph: the one of the other side} for the symmetry, `groups` morphs of one eye handle that never sum up
    to more than 1 (None without a board)."""

    def __init__(self, master="", nodes=()):
        self.roles, self.mixed, self.limited, self.shut, self.groups = {}, set(), set(), None, None
        self.both, self.limit_both, self.twins, self._drives, self._feeds = set(), False, {}, {}, {}
        if not master:
            return
        try:
            self.roles = json.loads(meta(master, "rtRoles", "{}") or "{}")
        except ValueError:
            pass
        self.master, self.nodes = c.ls(master, l=True)[0], nodes
        for n in c.ls("*.rtFaceRaw", o=True) or []:
            self._read(n)
        if self.roles:
            self.groups = self._groups()

    def _morphs(self, plug):
        """The morphs an output drives."""
        if plug not in self._drives:
            out = set()
            for there in c.listConnections(plug, s=False, d=True, p=True) or []:
                node, _, name = there.partition(".")
                if node in self.nodes:
                    out.add(name)
                elif there.endswith(".input[0]") and c.attributeQuery("rtFaceRaw", node=node, exists=True):
                    out |= self._morphs(node + ".output")
            self._drives[plug] = out
        return self._drives[plug]

    def _sources(self, plug):
        if plug not in self._feeds:
            self._feeds[plug] = c.listConnections(plug, s=True, d=False, p=True) or []
        return self._feeds[plug]

    def _own(self, plug):
        """The name of an attribute of the board's master, else ""."""
        node, _, name = plug.partition(".")
        return name if c.ls(node, l=True) == [self.master] else ""

    def _behind(self, plug):
        """({morphs}, {other attributes of the master}) a value is made of."""
        todo, seen, morphs, others = list(self._sources(plug)), set(), set(), set()
        while todo:
            p = todo.pop()
            node = p.split(".")[0]
            if self._own(p):
                found = self._morphs(p)
                morphs |= found
                if not found:
                    others.add(self._own(p))
            elif node not in seen:
                seen.add(node)
                todo += self._sources(node)
        return morphs, others

    def _read(self, n):
        """One output of mix(): [+ BothBlink] <- [limit] <- [symmetry] <- the value of the handle."""
        mine = self._morphs(n + ".output")
        self.mixed |= mine
        top = (self._sources(n + ".input[1]") or [""])[0].split(".")[0]
        if not top or not mine:
            return
        if c.nodeType(top) == "clamp":
            inner = (self._sources(top + ".inputR") or [""])[0].split(".")[0]
            if inner and c.nodeType(inner) == "plusMinusAverage" and "BothBlink" in [
                    self._own(p) for p in self._sources(inner + ".input1D")]:
                self.both |= mine
                top = (self._sources(inner + ".input1D[0]") or [""])[0].split(".")[0]
        shut = set()
        if top and c.nodeType(top) == "clamp" and self._sources(top + ".maxR"):
            shut, others = self._behind(top + ".maxR")
            self.limited |= mine
            self.shut = (self.shut or set()) | shut
            self.limit_both = self.limit_both or "BothBlink" in others
            morphs, others = self._behind(top + ".inputR")
        else:
            morphs, others = self._behind(n + ".input[1]")
        if "FaceSymmetry" in others and len(morphs - mine) == 1:
            for t in mine:
                self.twins[t] = next(iter(morphs - mine))

    def _groups(self):
        from .face_board import _NORM_PASS_TAG

        found = {}
        for div in c.ls("*." + _NORM_PASS_TAG, o=True) or []:
            total = c.listConnections(div + ".input2X", s=True, d=False) or [""]
            for plug in c.listConnections(div + ".outputX", s=False, d=True, p=True) or []:
                if self._own(plug):
                    found.setdefault(total[0], set()).update(self._morphs(plug) or {self._own(plug)})
        return [g for g in found.values() if len(g) > 1]


def keep_owners(marks, seats, used, keyed, plan=None):
    """The jaw input, the jaw strength, the lip limit and the blink of both eyes act on the owners of some roles.
    While they are in use (`used` roles), a new board leaves these roles with the morphs that had them, and gives them
    to no other morph that has keys (`keyed`)."""
    given = {t: s.role for t, s in seats.items()}
    for role, always in used.items() if marks.roles else ():
        before = next((t for t, r in marks.roles.items() if r == role and t in seats and t in marks.mixed), None)
        now = next((t for t, s in seats.items() if s.role == role), None)
        if now == before or now and seats[now].manual:
            continue
        if before and seats[before].shown:
            if now:
                seats[now].role = seats[before].role
            seats[before].role = role
        elif now and (always or now in keyed):
            seats[now].role = "Speech" if role in VOWELS else "MouthExtra" if role == "JawOpen" else "EyeExtra"
    if any(s.role != given[t] for t, s in seats.items()):
        face_plan._labels(seats, ai.ROLE_INFO, plan or {})


def used_roles(on):
    """{role: True when it may not get an owner, keys or not} for the master values in use."""
    out = {}
    if "LipNormalize" in on:
        out.update(dict.fromkeys(VOWELS, False))
    if "JawGain" in on:
        out.update(A=False, JawOpen=False)
    if "JawInput" in on:
        out.update(A=True, JawOpen=True)
    if "BothBlink" in on:
        out["Blink"] = True
    return out


def loose_morphs(marks, roles, keyed):
    """The board keeps an eye from closing twice: a wink gives way to the morphs that shut both eyes, and morphs on one
    eye handle never sum up to more than 1. A morph with keys (`keyed`, master values in use too) keeps the treatment
    it had on the board before, so a new board never changes an animation:
    "free" no limit, "wink" still gives way, "shut" winks still give way to it; "groups" the keyed morphs that shared
    a handle; "both" the morphs BothBlink closes and "twins" the pairs of the symmetry, None when the board decides."""
    old = marks.roles
    out = {"free": set(), "wink": set(), "shut": set(), "keyed": set(keyed)}
    for t in keyed:
        if t in old and t in roles:
            wink = t in marks.limited
            shut = old[t] in SHUTS if marks.shut is None else t in marks.shut
            if roles[t] in WINKS and not wink or roles[t] in SHUTS and not shut:
                out["free"].add(t)
            if wink and roles[t] not in WINKS:
                out["wink"].add(t)
            if shut and roles[t] not in SHUTS:
                out["shut"].add(t)
    out["groups"] = None if marks.groups is None else [g for g in (set(g) & out["keyed"] for g in marks.groups)
                                                      if len(g) > 1]
    out["both"] = marks.both if old and "BothBlink" in keyed else None
    out["limit_both"] = marks.limit_both
    out["twins"] = marks.twins if old and "FaceSymmetry" in keyed else None
    return out


def split_groups(loose, pads):
    """(names of the handles without the limit, groups to be limited across handles). `pads` {handle: closing morphs}."""
    if not loose or loose["groups"] is None:
        return set(), []
    keyed, groups = loose["keyed"], loose["groups"]
    apart = [g for g in groups if not any(g <= p and p & keyed <= g for p in pads.values())]
    lost = set().union(*apart) if apart else set()
    off = {k for k, p in pads.items() if p & lost or len(p & keyed) > 1 and not any(p & keyed <= g for g in groups)}
    return off, apart


def mix(master, attrs, roles, sources, handles, mirror=None, loose=None):
    slots = {}
    for t in [*handles, *attrs]:
        if t in attrs:
            slots.setdefault(roles[t], attrs[t])
    vowels = [slots[k] for k in VOWELS if k in slots]
    toggle = attr(master, "LipNormalize", 0)
    strength = attr(master, "JawGain", 1, 2)
    both = slots.get("Blink") or attr(master, "BothBlink")
    jaw = attr(master, "JawInput") if "JawOpen" not in slots else None
    sym = attr(master, "FaceSymmetry")
    raw = dict(slots)
    if jaw and "A" in slots:
        raw["A"] = clamp(add(slots["A"], jaw))
    denom = clamp(add(*(raw[v] for v in VOWELS if v in raw)), 1, 5) if vowels else 1
    weight = add(1, mul(toggle, add(denom, -1)))
    loose = loose or {}
    free, held = loose.get("free", ()), loose.get("wink", ())
    central = [p for t, p in attrs.items() if slots[roles[t]] == p and roles[t] in SHUTS and t not in free
               or t in loose.get("shut", ())]
    closed = loose.get("both")  # not None: BothBlink has a value from the board before
    if closed is not None:
        both = attr(master, "BothBlink")
        central += [both] if loose["limit_both"] else []
    elif not central:
        central = [both]
    limit = add(1, mul(clamp(add(*central)), -1)) if central else 1
    for t, p in attrs.items():
        role = roles[t]
        out = p
        if mirror is None and slots[role] != p:
            continue
        if role.endswith(("_L", "_R")) or mirror and t in mirror:
            other = slots.get(role[:-1] + ("R" if role.endswith("L") else "L")) if mirror is None else attrs.get(
                mirror.get(t))
            if other:
                maximum = add(p, clamp(add(other, mul(p, -1))))
                out = add(p, mul(sym, add(maximum, mul(p, -1))))
        if slots[role] != p and t not in held:
            pass
        elif role in WINKS and t not in free or t in held:
            out = clamp(out, 0, limit)
            if t in closed if closed is not None else "Blink" not in slots and role.startswith("Wink_"):
                out = clamp(add(out, both))
        if role in list(VOWELS) and slots[role] == p:
            out = mul(raw[role], weight, True)
        if role in ("A", "JawOpen") and slots[role] == p:
            out = clamp(mul(out, strength))
        if out != p:
            # A separate raw input keeps keying and board rebuild traversal deterministic.
            n = util("blendWeighted")
            c.addAttr(n, ln="rtFaceRaw", at="message")
            c.connectAttr(p, n + ".input[0]")
            c.setAttr(n + ".weight[0]", 0)
            c.connectAttr(out, n + ".input[1]")
            for bs, name in sources[t]:
                c.connectAttr(n + ".output", bs + "." + name, f=True)
    for knob in set(handles.values()):
        if not knob:
            continue
        cond = util("condition")
        c.setAttr(cond + ".operation", 2)
        c.setAttr(cond + ".secondTerm", 0.00001)
        c.connectAttr(add(*(mul(knob + ".t" + a, knob + ".t" + a) for a in "xy")), cond + ".firstTerm")
        name = knob.split("|")[-1].split(":")[-1]
        side = "L" if re.search(r"_L\d*$|EyeL$", name) else "R" if re.search(r"_R\d*$|EyeR$", name) else "C"
        c.setAttr(cond + ".colorIfTrue", 1, 0.45, 0.08)  # in use: a color no side has
        c.setAttr(cond + ".colorIfFalse", *side_colors.SIDE[side])
        for shape in (c.listRelatives(knob, s=True, f=True) or [])[:1]:
            c.setAttr(shape + ".overrideEnabled", 1)
            c.setAttr(shape + ".overrideRGBColors", 1)
            c.connectAttr(cond + ".outColor", shape + ".overrideColorRGB", f=True)
    tag(master, "rtRoles", json.dumps(roles))


def drivers(bs):
    result = {}
    for src in ai._bs_list(bs):
        for t in face.get_blendshape_targets(src):
            if t not in result:
                result[t] = face._resolve_writable_driver(src, t)
    masters = face.board_masters(bs)
    if len(masters) == 1:
        for k in ("BothBlink", "JawInput"):
            if c.objExists(masters[0] + "." + k):
                result[k] = face._resolve_writable_driver(masters[0], k)
        try:
            jb = json.loads(meta(masters[0], "rtJointBrowAttrs", "{}") or "{}")
        except ValueError:
            jb = {}
        for k, attr_name in jb.items():
            if k not in result and c.objExists(masters[0] + "." + attr_name):
                result[k] = face._resolve_writable_driver(masters[0], attr_name)
    return result


def values(bs):
    return {t: max(0, min(1, c.getAttr(p) / s)) for t, (p, s) in drivers(bs).items() if p and s}


def write(bs, weights, key=False):
    # Positive and negative morphs can share one physical axis.
    dst = {}
    for t, (p, s) in drivers(bs).items():
        if t in weights and p and c.getAttr(p, settable=True):
            dst[p] = dst.get(p, 0) + max(0, min(1, float(weights[t]))) * s
    for p, v in dst.items():
        c.setAttr(p, v)
        if key:
            c.setKeyframe(p, v=v)
    return len(dst)


def pose_dir():
    folder = Path(c.internalVar(userPrefDir=True)) / "KallosPoses"
    folder.mkdir(exist_ok=True)
    return folder


HAND = {
    "Fist": {"Fist": 10},
    "V": {"ThumbCurl": 6, "RingCurl": 10, "PinkyCurl": 10, "Spread": 4},
    "Point": {"Fist": 9, "IndexCurl": -9},
    "Heart": {"Fist": 10, "IndexCurl": -5, "ThumbCurl": -6, "Spread": -3},
    "Microphone": {"Fist": 7, "ThumbCurl": -2},
    "Relax": {"Relax": 5},
}


def fingers(n):
    return {
        k: v
        for k, v in finger_roll.keyable_values(n).items()
        if k in ("Fist", "Relax", "Spread") or k.endswith("Curl")
    }


EMOTIONS = {
    "Happy": {"BrowJoy": 0.55, "EyeSmile": 0.7, "MouthSmile": 1, "Smile_L": 0.8, "Smile_R": 0.8},
    "Angry": {"BrowAngry": 1, "EyeHalf": 0.35, "Frown_L": 0.6, "Frown_R": 0.6},
    "Sad": {"BrowSad": 1, "EyeHalf": 0.45, "Frown_L": 0.85, "Frown_R": 0.85},
    "Shy": {"Blush": 1, "BrowSad": 0.4, "MouthSmile": 0.3, "Blink": 0.25},
    "Surprise": {"EyeWide": 1, "EyeWide_L": 1, "EyeWide_R": 1, "BrowUp": 1, "JawOpen": 0.7},
    "Serious": {"BrowSerious": 1, "BrowDown": 0.4, "EyeHalf": 0.35},
}


def library(hand=False, node=None):
    path = pose_dir() / ("hands.json" if hand else "faces.json")
    data = json.loads(path.read_text("utf8")) if path.exists() else {}
    base = HAND if hand else {}
    if not hand and node:
        rows = list(mapping(node))
        masters = face.board_masters(node)
        if len(masters) == 1:
            try:
                m_roles = json.loads(meta(masters[0], "rtRoles", "{}") or "{}")
                jb_attrs = json.loads(meta(masters[0], "rtJointBrowAttrs", "{}") or "{}")
            except ValueError:
                m_roles, jb_attrs = {}, {}
            seen_t = {row[0] for row in rows}
            for k in jb_attrs:
                if k not in seen_t and k in m_roles:
                    rows.append((k, "", m_roles[k], "Brow"))
        for name, template in EMOTIONS.items():
            weights = {t: template[r] for t, jp, r, _ in rows if r in template}
            for t, jp, r, _ in rows:
                if norm(t) == norm(name):
                    weights = {t: 1}
            if weights:
                base[name] = weights
    return path, dict(base, **data)


def save_pose(node, name, hand=False):
    path, data = library(hand)
    if not name.strip():
        raise ValueError("Enter a pose name.")
    data[name] = fingers(node) if hand else values(node)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")
    temp.replace(path)
    if not hand and not c.about(batch=True):
        import hashlib

        thumb = str(pose_dir() / (hashlib.sha1(name.encode()).hexdigest() + ".png"))
        try:
            c.playblast(
                frame=c.currentTime(q=True),
                format="image",
                compression="png",
                completeFilename=thumb,
                viewer=False,
                forceOverwrite=True,
                showOrnaments=False,
                widthHeight=(192, 192),
                percent=100,
            )
        except RuntimeError:
            c.warning("Pose saved without viewport thumbnail.")


def blend(node, hand, a, b, ratio, intensity, keep_lips=False):
    data = library(hand, node)[1]
    start = fingers(node) if hand else values(node)
    out = {k: intensity * ((1 - ratio) * data[a].get(k, 0) + ratio * data[b].get(k, 0)) for k in start}
    if not hand and not set(start).intersection(set(data[a]) | set(data[b])):
        raise ValueError("Pose has no matching morphs on this character.")
    if hand:
        for k, v in out.items():
            c.setAttr(node + "." + k, v)
    else:
        if keep_lips:
            out.pop("JawInput", None)
            for t, _, role, _ in mapping(node):
                if role in list(VOWELS):
                    out.pop(t, None)
        write(node, out)


def gaze_controls(master, left, right):
    span = abs(c.getAttr(left + ".tx") - c.getAttr(right + ".tx"))
    if span < 1e-4:
        from .motion import pos

        span = abs(pos(left)[0] - pos(right)[0])
    focus = attr(master, "Convergence", 0, 1, -1)
    gap = attr(master, "EyeSpacing", 0, 2, -2)
    attr(master, "LidFollow")
    for eye in (left, right):
        off = c.listRelatives(eye, p=True, f=True)[0]
        x = c.getAttr(off + ".tx")
        c.connectAttr(add(x, mul(gap, span * (0.5 if x > 0 else -0.5)), mul(focus, -x)), off + ".tx")
    tag(master, "rtEyeSpan", span)


def gaze_link(master, bs):
    # Use vertical target displacement in the current aim space.
    slots = {role: t for t, _, role, _ in mapping(bs)}
    if not any(r in slots for r in ("EyeWide", "EyeWide_L", "EyeWide_R", "Blink", "Wink_L", "Wink_R")):
        raise ValueError("No eyelid morphs mapped.")
    span = max(0.001, float(meta(master, "rtEyeSpan", "1")))
    dy = mul(mul(master + ".ty", master + ".LidFollow"), 1 / span)
    for roles, sign in [(("EyeWide", "EyeWide_L", "EyeWide_R"), 1), (("Blink", "Wink_L", "Wink_R"), -1)]:
        for role in roles[:1] if roles[0] in slots else roles[1:]:
            if role not in slots:
                continue
            dst = bs + "." + slots[role]
            src = c.connectionInfo(dst, sfd=True)
            if not src or c.objExists(src.split(".")[0] + ".rtLidLinked"):
                continue
            n = util("blendWeighted")
            c.addAttr(n, ln="rtFaceRaw", at="message")
            c.addAttr(n, ln="rtLidLinked", at="message")
            c.connectAttr(src, n + ".input[0]")
            c.setAttr(n + ".weight[0]", 0)
            c.connectAttr(clamp(add(src, clamp(mul(dy, sign)))), n + ".input[1]")
            c.connectAttr(n + ".output", dst, f=True)
