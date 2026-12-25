"""Semantic face slots, pose libraries and native blendshape mixing."""

import json
import re
import unicodedata
from pathlib import Path

from maya import cmds as c

from . import brow_layout
from . import facial_ai as ai
from . import facial_rig as face
from . import finger_roll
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


def mapping(bs):
    plan = ai.load_plan(bs)
    rows = []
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


def fixed(shown, roles, animated, profile, x, y, mouth, side_of):
    """Keep the same primary handles, then use spare slots within each anatomical region."""
    slots = {}
    used = set()
    for t in shown:
        slots.setdefault(roles[t], t)

    def take(*keys):
        for k in keys:
            t = slots.get(k)
            if t and t not in used:
                used.add(t)
                return t

    def spare(region, side="C", preferred=()):
        choices = [
            t
            for t in shown
            if t not in used
            and ai.ROLE_INFO[roles[t]][1] == region
            and (side == "C" or side_of(t) in (side, "C"))
        ]
        if not choices:
            return None

        def order(t):
            return (side != "C" and side_of(t) != side, roles[t] not in preferred, t not in animated)

        t = min(choices, key=order)
        used.add(t)
        return t

    def box(keys):
        out = {}
        for axis, role in zip(("neg_y", "pos_y", "pos_x", "neg_x"), keys):
            t = slots.get(role)
            opposite = out.get("neg_y" if axis == "pos_y" else "pos_x")
            if t and t not in used and not (opposite in animated and t in animated):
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
    brow = brow_layout.arrange(shown, roles, x, y, used)
    temples = []
    under = []
    for dx, role in ((-8.6, "PupilSmall"), (4, "PupilBig")):
        t = take(role)
        if t:
            under.append((t, x + dx, y - 3.4, 0, 4.6))
    for side, sign in (("R", -1), ("L", 1)):
        if not any(item[0] == side for item in look):
            t = spare("Eye", side, ("LowerLid", "EyeWide_" + side))
            if t:
                temples.append((t, x + sign * 21.5, y + 5.05, -90, 4.5))
        for dx in (-17.5, -8.6) if sign < 0 else (12.9, 4):
            if any(item[1] == x + dx for item in under):
                continue
            t = spare("Eye", side)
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
    for (dx, dy, angle, length, k), t in zip(cheek_slots, primary):
        t = t or spare("NoseCheek", "R" if dx < 0 else "L")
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
    for (sign, dy, angle, _), t in zip(corner_slots, primary):
        side = "R" if sign < 0 else "L"
        t = t or spare("Mouth", side, ("LipUp_" + side if dy > 0 else "LipDown_" + side, "Dimple_" + side))
        if t:
            corners.append((t, x + sign * 10.5, mouth + dy, angle, 4.6))
    chin = chin or take("JawForward", "TongueOut") or spare("Mouth") or spare("TeethTongue")
    for (dx, dy, _), t in zip(lower_slots, secondary):
        side = "R" if dx < 0 else "L"
        t = t or spare("Mouth", side) or spare("TeethTongue", side)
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


def mix(master, attrs, roles, sources, handles):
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
    central = [slots[k] for k in ("Blink", "EyeSmile", "EyeHalf") if k in slots]
    limit = add(1, mul(clamp(add(*central) if central else both), -1))
    for t, p in attrs.items():
        role = roles[t]
        out = p
        if slots[role] != p:
            continue
        if role.endswith(("_L", "_R")):
            other = slots.get(role[:-1] + ("R" if role.endswith("L") else "L"))
            if other:
                maximum = add(p, clamp(add(other, mul(p, -1))))
                out = add(p, mul(sym, add(maximum, mul(p, -1))))
        if role in ("Wink_L", "Wink_R", "Wink2_L", "Wink2_R", "EyeSquint_L", "EyeSquint_R"):
            out = clamp(out, 0, limit)
            if "Blink" not in slots and role.startswith("Wink_"):
                out = clamp(add(out, both))
        if role in list(VOWELS):
            out = mul(raw[role], weight, True)
        if role in ("A", "JawOpen"):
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
        c.setAttr(cond + ".colorIfTrue", 0.25, 1, 0.48)
        c.setAttr(cond + ".colorIfFalse", 1, 0.74, 0.16)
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
    masters = c.ls("*.rtRoles", o=True, l=True) or []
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
        masters = c.ls("*.rtRoles", o=True, l=True) or []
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
