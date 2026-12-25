"""Brow semantics are independent of display orientation and import order."""

import re
import unicodedata
from collections import defaultdict

ZONES = ("Inner", "Mid", "Outer")
LABEL = {"Inner": "INNER", "Mid": "ARCH", "Outer": "TAIL", "Whole": "BROW"}
# These are extra choices in the existing role picker, not extra UI controls.
ROLES = [
    (
        "Brow" + zone + motion + suffix,
        "Brow",
        side,
        LABEL[zone].title() + motion + suffix,
        f"{which} brow {meaning} {motion.lower() or 'shape'}",
    )
    for zone, meaning in (("Inner", "head near nose"), ("Mid", "central arch"), ("Outer", "tail near temple"))
    for motion in ("Up", "Down", "")
    for side, suffix, which in (("L", "_L", "left"), ("R", "_R", "right"), ("C", "", "both"))
]
ROLES += [("BrowExtra_" + s, "Brow", s, None, "other " + s + " brow shape") for s in "LR"]
EXPRESSION = ("BrowAngry", "BrowSad", "BrowSerious", "BrowJoy", "BrowForward")
TOKENS = {
    "Inner": (
        "inner",
        "inside",
        "medial",
        "inbrow",
        "browin",
        "browinup",
        "browindn",
        "browindown",
        "browhead",
        "browfront",
        "frontbrow",
        "browstart",
        "mayugashira",
        "mayukashira",
        "mayuuchi",
        "meitou",
        "眉頭",
        "眉头",
        "眉内",
        "眉間",
        "眉间",
        "眉心",
        "眉前部",
        "眉根",
        "まゆがしら",
        "안쪽",
        "안눈썹",
        "눈썹안",
        "머리",
        "미간",
        "앞",
    ),
    "Outer": (
        "outer",
        "outside",
        "lateral",
        "tail",
        "outbrow",
        "browout",
        "browoutup",
        "browoutdn",
        "browoutdown",
        "browend",
        "browback",
        "backbrow",
        "mayujiri",
        "mayusoto",
        "meiwei",
        "眉尻",
        "眉尾",
        "眉外",
        "眉後部",
        "眉后部",
        "眉端",
        "眉梢",
        "まゆじり",
        "바깥",
        "꼬리",
        "끝",
        "뒷",
        "뒤",
    ),
    "Mid": (
        "middle",
        "browmid",
        "midbrow",
        "arch",
        "peak",
        "browcenter",
        "mayuyama",
        "meizhong",
        "眉山",
        "眉中",
        "眉峰",
        "눈썹산",
        "중간",
        "가운데",
        "중앙",
    ),
}


def _parts(raw):
    text = unicodedata.normalize("NFKC", raw or "").split(":")[-1]
    text = re.sub("group", "", text, flags=re.I)
    pieces = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower()
    words = re.findall("[a-z]+", pieces)
    k = re.sub(r"[\W_]+", "", pieces)
    markers = set()
    for s, aliases in (
        ("L", ("left", "hidari", "左", "왼", "좌")),
        ("R", ("right", "migi", "右", "오른", "우측")),
    ):
        if (
            any(v in k for v in aliases)
            or s.lower() in words
            or k.startswith((s.lower() + "brow", s.lower() + "eyebrow"))
        ):
            markers.add(s)
    if k.endswith("우") or k.startswith(("우눈썹", "우측")) or text.startswith("우_"):
        markers.add("R")
    if re.search(r"(?:up|down|dn|inner|outer|mid|tail|brow)[lr]\d*$", k):
        markers.add(k.rstrip("0123456789")[-1].upper())
    side = next(iter(markers)) if len(markers) == 1 else ""
    zone = next((z for z, tokens in TOKENS.items() if any(a in k for a in tokens)), "")
    if not zone:
        if "眉毛頭" in k or "眉毛内" in k or "眉毛の頭" in k:
            zone = "Inner"
        elif "眉毛尻" in k or "眉毛外" in k or "眉毛の尻" in k:
            zone = "Outer"
    if not zone:
        for z, opts in (
            ("Inner", ("front", "start", "head", "in")),
            ("Outer", ("back", "end", "out")),
            ("Mid", ("mid", "center")),
        ):
            if any(a in words for a in opts):
                zone = z
                break
    down = (
        any(
            a in k
            for a in (
                "down",
                "lower",
                "drop",
                "depress",
                "browdn",
                "innerdn",
                "outerdn",
                "middn",
                "taildn",
                "shita",
                "sagari",
                "下",
                "压",
                "壓",
                "垂",
                "低",
                "降",
                "落",
                "내림",
                "내리",
                "아래",
                "하강",
            )
        )
        or "dn" in words
    )
    up = (
        any(
            a in k
            for a in (
                "up",
                "raise",
                "lift",
                "elevate",
                "上",
                "抬",
                "挑",
                "扬",
                "揚",
                "提",
                "올림",
                "올리",
                "위",
                "상승",
            )
        )
        or "ue" in words
        or "mayuue" in k
    )
    return side, zone, "Down" if down else "Up" if up else ""


_EMOTION_TOKENS = (
    (
        "BrowAngry",
        (
            "angry",
            "anger",
            "furrow",
            "ikari",
            "okori",
            "怒",
            "皱眉",
            "皺眉",
            "生气",
            "生氣",
            "愤怒",
            "憤怒",
            "吊り",
            "화남",
            "화난",
            "찌푸",
        ),
    ),
    (
        "BrowSad",
        (
            "sad",
            "sorrow",
            "trouble",
            "worry",
            "worried",
            "komaru",
            "komari",
            "kanashi",
            "困",
            "悲",
            "哀",
            "委屈",
            "伤心",
            "傷心",
            "难过",
            "難過",
            "忧郁",
            "憂鬱",
            "八の字",
            "ハの字",
            "슬픔",
            "슬픈",
            "곤란",
        ),
    ),
    (
        "BrowSerious",
        (
            "serious",
            "stern",
            "majime",
            "kiri",
            "真面目",
            "キリ",
            "严肃",
            "嚴肅",
            "认真",
            "認真",
            "진지",
            "엄숙",
        ),
    ),
    (
        "BrowJoy",
        (
            "joy",
            "happy",
            "cheer",
            "smile",
            "nikori",
            "にこり",
            "にっこり",
            "笑い",
            "笑顔",
            "开心",
            "開心",
            "高兴",
            "高興",
            "喜",
            "행복",
            "웃는",
            "기쁨",
        ),
    ),
    (
        "BrowForward",
        (
            "browfwd",
            "browforward",
            "眉前",
            "眉毛前",
            "眉前出し",
        ),
    ),
)


def infer(target, jp, label, region):
    text = (target + " " + (jp or "")).lower()
    if region != "Brow" and not any(
        t in text
        for t in ("brow", "mayu", "眉", "눈썹", "brw_", "まゆ", "マユ", "meimao", "meitou", "meizhong", "meiwei")
    ):
        return None
    if unicodedata.normalize("NFKC", jp or target).strip() in ("前", "眉前", "眉毛前", "眉前出し"):
        return "BrowForward"
    # Explicit PMX side takes precedence over a translated alias.
    fields = [_parts(s) for s in (jp, target, label)]
    side, zone, direction = (next((v for v in group if v), "") for group in zip(*fields))
    suffix = "_" + side if side else ""
    if zone or direction:
        return "Brow" + zone + direction + suffix
    if not side:
        combined = " ".join(unicodedata.normalize("NFKC", s or "").lower() for s in (jp, target, label))
        for emo_role, tokens in _EMOTION_TOKENS:
            if any(tok in combined for tok in tokens):
                return emo_role
    if side:
        return "BrowExtra" + suffix
    return None


def resolve(saved, inferred):
    """Upgrade generic slots from old plans. Always respect explicit user edits."""
    selected = saved.get("role")
    if not selected:
        return inferred
    if saved.get("manual") or selected == "skip" or not inferred.startswith("Brow"):
        return selected
    if not selected.startswith("Brow") and selected != "Other":
        return inferred if inferred.startswith(("BrowInner", "BrowMid", "BrowOuter")) else selected
    if inferred in EXPRESSION:
        return inferred
    if inferred == "BrowExtra":
        return selected

    def parse(role):
        return (
            next((z for z in ZONES if z in role), ""),
            next((d for d in ("Up", "Down") if d in role), ""),
            role[-2:] if role.endswith(("_L", "_R")) else "",
        )

    iz, idr, side = parse(inferred)
    sz, sd, ss = parse(selected)
    if side and not idr and not iz and selected in EXPRESSION:
        return inferred
    if not (iz or idr or side):
        return inferred if selected in ("Other", "BrowExtra") else selected
    body = (iz or sz) + (idr or sd)
    return "Brow" + (body or "Extra") + (side or ss)


def describe(role):
    side = role[-1] if role.endswith(("_L", "_R")) else "C"
    zone = next((z for z in ZONES if z in role), "Whole")
    direction = "Down" if "Down" in role else "Up" if "Up" in role else "Shape"
    return side, zone, direction


def arrange(shown, roles, x, y, used, side_of=None, loose=None, caption=None, twin=None):
    """Reserve a physical region per segment. Never borrow an opposite-side or adjacent slot.

    `loose` one-sided brow shapes (angry, worried ...) stand in the rails that would stay empty, those with a partner
    on the other side (`twin`) at the mirrored place."""
    pools = defaultdict(list)
    actions = []
    for t in sorted(shown, key=lambda s: (s.casefold(), s)):
        r = roles[t]
        if r.startswith("Brow"):
            pools[r].append(t)

    def pick(role):
        return pools[role][0] if pools[role] else None

    def rail(t, dx, base, length, caption, down=False):
        if not t:
            return
        actions.append(
            ("brow", t, x + dx, y + base + (length if down else 0), -90 if down else 90, length, caption)
        )
        used.add(t)

    def pair(prefix, suffix, dx, base, length, caption):
        up = pick(prefix + "Up" + suffix)
        dn = pick(prefix + "Down" + suffix)
        shape = pick(prefix + suffix)
        if not (up or dn or shape):
            return False
        # Keep separate channels for independent or overlapping animation curves.
        gap = (1.02 if dx >= 0 else -1.02) if up and dn else 0
        rail(up, dx - gap, base, length, caption)
        rail(dn, dx + gap, base, length, "" if up else caption, True)
        if not (up or dn):
            rail(shape, dx, base, length, caption)
        return True

    mid = any(role.startswith("BrowMid") and role.endswith(("_L", "_R")) and ts for role, ts in pools.items())
    spots = {(6.1, 13.4), (12.2, 14.1), (18.3, 12.9)}
    for s, sign in (("R", -1), ("L", 1)):
        suffix = "_" + s
        for zone, dist, base in (("Inner", 6.1, 13.4), ("Mid", 12.2, 14.1), ("Outer", 18.3, 12.9)):
            if pair("Brow" + zone, suffix, sign * dist, base, 4.3, LABEL[zone]):
                spots.discard((dist, base))
        if pair("Brow", suffix, sign * (24.2 if mid else 12.2), 12.4 if mid else 14.1, 4.3, "BROW " + s) and not mid:
            spots.discard((12.2, 14.1))
    pair("Brow", "", 0, 13.4, 4.3, "BOTH")
    # Bilateral regional controls share a centered row.
    common = [z for z in ZONES if any(pick("Brow" + z + d) for d in ("", "Up", "Down"))]
    for i, zone in enumerate(common):
        pair(
            "Brow" + zone,
            "",
            (i - (len(common) - 1) / 2) * 6.2,
            27.6 if any(pick(r) for r in EXPRESSION) else 22,
            2.9,
            "BOTH " + LABEL[zone],
        )
    emotions = [role for role in EXPRESSION if pick(role)]
    if loose:
        if pick("BrowUp") or pick("BrowDown") or pick("Brow"):
            spots.discard((6.1, 13.4))
        spots = [(d, b, 4.3) for d, b in sorted(spots)]
        if not emotions and not common:
            spots += [(d, 20.9, 3.4) for d in (4.4, 9.9, 15.4)]
        twin = twin or {}
        free = {s: [t for t in shown if t in loose and t not in used and roles[t] == "BrowExtra_" + s] for s in "RL"}
        both = [t for t in free["R"] if twin.get(t) in free["L"]]
        alone = {s: [t for t in free[s] if t not in twin] for s in "RL"}
        for s, sign, pairs in (("R", -1, both), ("L", 1, [twin[t] for t in both])):
            for (dist, base, length), t in zip(spots, pairs + alone[s]):
                rail(t, sign * dist, base, length, caption(t))
    for i, role in enumerate(emotions):
        rail(pick(role), (i - (len(emotions) - 1) / 2) * 6, 21.9, 3.5, role[4:].upper())
    return actions


def orient(plan, screen_left):
    """Reflect directional positions before drawing. Text and phoneme order stay readable."""
    if screen_left != "L":
        return
    x2 = 2 * plan["head_cx"]

    def flip_axes(bind):
        return {{"neg_x": "pos_x", "pos_x": "neg_x"}.get(key, key): value for key, value in bind.items()}

    for key in ("m_bind", "r_eye_bind", "l_eye_bind"):
        plan[key] = flip_axes(plan[key])
    plan["gaze_boxes"] = [(s, x2 - x, y, flip_axes(b)) for s, x, y, b in plan["gaze_boxes"]]

    flipped_brows = []
    for item in plan["brow_actions"]:
        kind = item[0]
        if kind == "brow" and len(item) == 7:
            _, t, x, y, a, length, label = item
            nx = x2 - x if abs(y - plan["head_cy"]) < 21 else x
            flipped_brows.append((kind, t, nx, y, a, length, label))
        elif kind == "1d" and len(item) == 6:
            _, t, x, y, a, length = item
            nx = x2 - x if abs(y - plan["head_cy"]) < 21 else x
            na = (180.0 - a) % 360.0 if abs(y - plan["head_cy"]) < 21 else a
            flipped_brows.append((kind, t, nx, y, na, length))
        elif kind == "bipolar" and len(item) == 7:
            _, tp, tn, x, y, ax, hl = item
            nx = x2 - x if abs(y - plan["head_cy"]) < 21 else x
            flipped_brows.append((kind, tp, tn, nx, y, ax, hl))
        else:
            flipped_brows.append(item)
    plan["brow_actions"] = flipped_brows

    for key in ("eye_temple_actions", "eye_sub_actions", "nose_actions", "lip_corner_actions"):
        plan[key] = [
            (t, x2 - x, y, (180 - angle) % 360, length, *rest) for t, x, y, angle, length, *rest in plan[key]
        ]
    plan["lip_detail"] = [(t, x2 - x - length, y, length) for t, x, y, length in plan["lip_detail"]]
