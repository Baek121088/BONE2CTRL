"""Reads what a controller or joint name says: side, body part, IK / FK, finger, number, foot pivot.

    read("L_arm_wrist_FK_CTRL")  -> side "l", part hand, mode {"fk"}
    read("hidarihitosashi2")     -> side "l", part finger, finger "index", numbers [2]
    read("左足ＩＫ")               -> side "l", limb "leg", mode {"ik"}

A name can be vague ("shoulder" is a clavicle in one rig and an upper arm in the next), so parts carry weights.
settle() decides the vague ones by looking at all names of the rig together. No Maya here.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, Iterable, List, Optional, Tuple

# concept | words. A word may be two words written together: "upper_arm" and "arm_upper" find "upperarm" too.
_TABLE = """
side l | l lf lt lft left hidari zuo izquierda gauche 左 왼쪽 왼 좌측 좌
side r | r rt rgt rg rh right migi derecha droite 右 오른쪽 오른 우측 우
side c | c m center centre cn mid_line 中央 中心 가운데
mode fk | fk forward
mode ik | ik inverse ikh
mode pole | pole pv polevector poletarget polvec polev upv upvector upvec poleik ikpole pvector 极向量 極ベクトル 폴벡터 폴
mode switch | switch switcher sw fkik ikfk ikblend fkblend settings setting options option attr attrs atr attribute attributes ui param params parameters config cfg iktofk toggle 切换 切り替え スイッチ 스위치 설정
part root | root main master global world placement general god trajectory allparent subetenooya 全ての親 全親 总控 主控 总控制 世界 全局 전체 루트 메인 월드 마스터 superroot walk fixe char character local layout
part cog | cog gravity rootx hips koshi waist sentaa sentā guruubu gurūbu groove body 腰 センター グルーブ 重心 무게중심 centerofgravity upperroot 臀 髋 허리 torsoroot hipmain
part pelvis | pelvis kahanshin lowerbody pelvic 下半身 骨盆 盆骨 골반 하체 hipswinger hipswing hipsway swinger
part spine | spine jouhanshin upperbody torso trunk tronc abdomen stomach vertebra vertebrae spn backbone 上半身 脊椎 脊柱 脊 척추 상체 배
part chest | chest upperchest thorax ribcage ribs sternum mune 胸 胸部 胸腔 가슴 흉부
part neck | neck kubi collumn 首 颈 頸 脖子 脖 목
part head | head atama skull 頭 头 머리
part clavicle | clavicle clav collar collarbone scapula scap clavicula clavical sakotsu kata 肩 鎖骨 锁骨 쇄골 肩胛
part shoulder? | shoulder shldr shoulda shld 肩膀 어깨
part upperarm | upperarm uparm uarm bicep biceps humerus armupper 上臂 大臂 上腕 상완 윗팔 위팔
part forearm | forearm lowerarm lowarm loarm larm elbow elb ulna radius hiji ひじ 肘 ヒジ 前臂 小臂 下臂 팔꿈치 전완 아래팔 아랫팔 팔뚝
part hand | hand wrist tekubi te 手首 手腕 手 손목 손
part thigh | thigh tigh upleg upperleg upleg hipjoint femur legupper momo 大腿 허벅지 넓적다리
part hip? | hip
part calf | calf shin knee lowerleg lowleg loleg tibia hiza legLower ひざ 膝 ヒザ 小腿 膝盖 무릎 종아리 정강이
part foot | foot ankle ashikubi feet ankl 足首 脚 脚踝 脚腕 발목 발
part toe | toe toes toebase ball ashisaki tsumasaki つま先 足先 爪先 脚趾 脚尖 발가락 발끝
limb arm | arm ude 腕 手臂 胳膊 팔
limb leg | leg ashi 足 腿 다리
finger thumb | thumb thumbfinger thmb oyayubi oya 親指 拇指 大拇指 엄지
finger index | index indexfinger pointer point hitosashi hitosashiyubi hito 人指 人差指 人差し指 食指 검지 집게
finger middle | middlefinger middle nakayubi 中指 중지 가운뎃
finger ring | ring ringfinger kusuriyubi kusuri 薬指 无名指 無名指 약지
finger pinky | pinky pinkie pinkyfinger little littlefinger pink koyubi 小指 尾指 새끼 소지
finger ? | finger fingers fing fngr digit yubi 指 手指 손가락
palm palm | palm fist cup curl fingersroll fingerroll fingerall allfinger allfingers fingersall handcup handpose 手掌 掌 손바닥 주먹
level 0 | metacarpal metacarpals metacarpus meta metacarp carpal
level 1 | proximal prox 第一
level 2 | intermediate inter 第二
level 3 | distal dist 第三
pivot heel | heel kakato かかと 踵 脚跟 脚后跟 뒤꿈치 뒷꿈치
pivot toetip | toetip rolltoesend rolltoeend tiproll toeend toesend toepivot tiptoe tip_toe toeedge 발가락끝
pivot toewiggle | toewiggle wiggle toebend toecurl toetap toeswiggle toelift toeflex
pivot ball | ballroll rollball ballpivot
pivot roll? | rolltoes toeroll toesroll rolltoe
pivot bankin | bankin bankinner tiltin innerbank rockin sidein insideedge
pivot bankout | bankout bankouter tiltout outerbank rockout sideout outsideedge
rev x | rf rfc reversefoot revfoot rvft footroll reverse rev bank tilt roll pivot piv
place in | in inner inside int
place out | out outer outside ext
place back | back rear
place front | front fwd
place up | up upper top high
place down | down lower low bot bottom btm base
place mid | mid
place tip | tip
tweak x | tweak tweaker twk bend bendy bow ribbon rbn twist twst corrective corr cv hybrid pin sub iso micro sec secondary tan tangent deform stretch squash volume push detail det soft inbetween float roller driver drv helper hlp support mover translate gimbal space follow offset ofs extra add spline wrinkle muscle swing part grip end marker_end iktweak nonroll
foreign x | hair bang bangs ponytail pony braid ahoge lock sidelock skirt cloth dress cape cloak coat jacket shirt tie ribbonbow strap belt buckle zipper zip chain rope scarf hood hat cap glasses glass mask helmet armor armour pad sleeve collarcloth pants pocket button bag backpack pouch boot shoe shoes ear ears eye eyes eyeball eyelid lid lids pupil iris brow brows eyebrow lash lashes blink nose nostril cheek cheeks mouth lip lips jaw chin teeth tooth tongue facial face facectrl faceboard emotion expression phoneme viseme smile blush tail wing wings feather horn antenna breast breasts bust boob boobs glute butt belly nipple weapon sword gun knife blade shield staff bow arrow prop item pencil pen note barrel stage camera cam light guide guides line label labels frame arrows text curve crv loc locator grid mustache beard aim lookat look sight antler fur cable wire hose tentacle fin gill saddle
noise x | ctrl ctl ctr cltr control controller controls con cnt cont anim animation jnt joint bone skin bind bnd env nul null grp group zero hdl handle icon shape geo rig biped bip j def mch org tgt cc curvectrl prn drive x n ex d obj node set hero char1
""".strip()

_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+|[^\W\d_]+")
_AMBIGUOUS_SINGLE = {"c", "m", "n", "x", "d", "j"}

WORDS: Dict[str, Tuple[str, str]] = {}
_CJK_WORDS: List[Tuple[str, Tuple[str, str]]] = []


def _load() -> None:
    for line in _TABLE.splitlines():
        head, _, words = line.partition("|")
        kind, value = head.split()
        for w in words.split():
            w = w.lower().replace("_", "")
            WORDS.setdefault(w, (kind, value))
            if _CJK.search(w):
                _CJK_WORDS.append((w, (kind, value)))
    _CJK_WORDS.sort(key=lambda kv: -len(kv[0]))


_load()
_BY_LENGTH: Dict[int, List[str]] = {}
for _w in WORDS:
    if len(_w) >= 4 and _w.isascii():
        _BY_LENGTH.setdefault(len(_w), []).append(_w)
_MAX_WORD = max(len(w) for w in WORDS)
_KANJI_DIGITS = {"一": "1", "二": "2", "三": "3"}


class Name:
    """What one name says. Weights are 0..1; an empty field means the name does not tell."""

    __slots__ = ("raw", "tokens", "side", "modes", "parts", "limb", "finger", "numbers", "level", "pivots", "places",
                 "rev", "palm", "tweak", "foreign", "unknown", "fing_no", "chain_no", "whole", "toe", "toe_no")

    def __init__(self, raw: str) -> None:
        self.raw = raw
        self.tokens: List[str] = []
        self.side = ""
        self.modes: set = set()
        self.parts: Dict[str, float] = {}
        self.limb = ""
        self.finger = ""
        self.numbers: List[int] = []
        self.level: Optional[int] = None
        self.pivots: Dict[str, float] = {}
        self.places: List[str] = []
        self.rev = False
        self.palm = False
        self.tweak = 0
        self.foreign = 0
        self.unknown = 0
        self.fing_no: Optional[int] = None
        self.chain_no: Optional[int] = None
        self.whole = False  # one control for a whole finger: IndexAll, thumbRoll
        self.toe = ""  # a single toe: big | index | middle | ring | pinky
        self.toe_no: Optional[int] = None  # its joint

    @property
    def main(self) -> str:
        """The surest body part, or ""."""
        if not self.parts:
            return ""
        return max(sorted(self.parts), key=lambda k: self.parts[k])

    @property
    def known(self) -> bool:
        return bool(self.parts or self.limb or self.finger or self.pivots or self.palm or self.modes)


def split(name: str) -> List[str]:
    """Lower-case words and numbers of a name: "FKIndexFinger2_L" -> fk index finger 2 l."""
    text = unicodedata.normalize("NFKC", name)
    out: List[str] = []
    for chunk in re.split(r"[\s_\-.:|]+", text):
        if not chunk:
            continue
        if _CJK.search(chunk):
            out += _split_cjk(chunk)
        else:
            out += [m.group(0).lower() for m in _CAMEL.finditer(chunk)]
    return out


def _split_cjk(chunk: str) -> List[str]:
    out: List[str] = []
    rest = chunk
    while rest:
        for w, _c in _CJK_WORDS:
            if rest.startswith(w):
                out.append(w)
                rest = rest[len(w):]
                break
        else:
            m = re.match(r"[A-Za-z]+|\d+", rest)
            if m:
                out.append(m.group(0).lower())
                rest = rest[m.end():]
            else:
                if rest[0] in _KANJI_DIGITS:
                    out.append(_KANJI_DIGITS[rest[0]])
                rest = rest[1:]
    return out


_SEGMENTS: Dict[str, Optional[List[str]]] = {}


def _segment(token: str) -> Optional[List[str]]:
    """Known words that make up one long word: "hidarihitosashi" -> hidari hitosashi. None if they do not fit."""
    if token in _SEGMENTS:
        return _SEGMENTS[token]
    n = len(token)
    best: List[Optional[Tuple[int, List[str]]]] = [None] * (n + 1)
    best[0] = (0, [])
    for i in range(n):
        here = best[i]
        if here is None:
            continue
        for k in range(2, min(_MAX_WORD, n - i) + 1):
            w = token[i:i + k]
            if w not in WORDS or (k == 2 and w not in ("fk", "ik", "pv", "te", "lf", "rt", "rf")):
                continue
            cand = (here[0] + 1, here[1] + [w])
            old = best[i + k]
            if old is None or cand[0] < old[0]:
                best[i + k] = cand
    found = best[n]
    # A leftover side letter at either end: "lhand", "handl"
    if found is None and n >= 5:
        for letter, w in ((token[0], token[1:]), (token[-1], token[:-1])):
            if letter in "lr" and w in WORDS and WORDS[w][0] in ("part", "limb", "finger"):
                found = (2, [letter, w])
                break
    result = found[1] if found else None
    _SEGMENTS[token] = result
    return result


def _near(a: str, b: str) -> bool:
    """One typing slip apart: a wrong, missing, doubled or swapped letter."""
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    i = 0
    while i < min(la, lb) and a[i] == b[i]:
        i += 1
    if la == lb:
        return a[i + 1:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])
    return a[i + 1:] == b[i:] if la > lb else a[i:] == b[i + 1:]


_FIXED: Dict[str, str] = {}


def _repair(token: str) -> str:
    """The known word a misspelt token stands for, or ""."""
    if token in _FIXED:
        return _FIXED[token]
    found = ""
    n = len(token)
    if n >= 4 and token.isalpha() and token.isascii():
        for size in (n, n - 1, n + 1) if n >= 5 else (n,):
            for w in _BY_LENGTH.get(size, ()):
                # Short words have too many neighbours: only swapped letters (haed) or a doubled one (kneee)
                if min(size, n) < 5 and not (sorted(w) == sorted(token) if size == n else set(w) == set(token)):
                    continue
                if w[0] == token[0] and _near(token, w):
                    if WORDS[w][0] not in ("noise",):
                        found = w
                        break
            if found:
                break
    _FIXED[token] = found
    return found


def _concepts(tokens: List[str]) -> List[Tuple[str, str, str]]:
    """[(kind, value, word)] with the longest known word at each place."""
    out: List[Tuple[str, str, str]] = []
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        if tok.isdigit():
            out.append(("number", tok, tok))
            i += 1
            continue
        hit = None
        for span in (3, 2):
            part = tokens[i:i + span]
            if len(part) < span or any(p.isdigit() for p in part):
                continue
            if any(p in ("l", "r", "c", "m") for p in part):
                continue  # "arm L" is not the word "larm"
            for joined in ("".join(part), "".join(reversed(part))):
                if joined in WORDS and WORDS[joined][0] != "noise":
                    hit = (WORDS[joined], joined, span)
                    break
            if hit:
                break
        if hit is None:
            if tok in WORDS:
                hit = (WORDS[tok], tok, 1)
            else:
                seg = _segment(tok)
                if seg:
                    out += _concepts(seg)
                    i += 1
                    continue
                fixed = _repair(tok)
                hit = (WORDS[fixed], fixed, 1) if fixed else (("unknown", ""), tok, 1)
        (kind, value), word, span = hit
        out.append((kind, value, word))
        i += span
    return out


def read(raw: str, drop: Iterable[str] = ()) -> Name:
    """Read one name. `drop` holds words every name of the rig carries (its title), which say nothing."""
    info = Name(raw)
    dropped = set(drop)
    info.tokens = [w for w in split(raw) if w not in dropped]
    found = _concepts(info.tokens)
    generic_finger = False
    after_finger: List[str] = []
    last_kind = ""
    for kind, value, word in found:
        if kind == "side":
            if word in _AMBIGUOUS_SINGLE or value == "c":
                if not info.side:
                    info.side = "c" if word not in ("n", "x", "d", "j") else ""
            else:
                info.side = value
        elif kind == "mode":
            info.modes.add(value)
            if word in ("fkik", "ikfk"):
                info.modes.add("switch")
        elif kind == "part":
            if value == "shoulder?":
                info.parts["clavicle"] = max(info.parts.get("clavicle", 0), 0.5)
                info.parts["upperarm"] = max(info.parts.get("upperarm", 0), 0.5)
            elif value == "hip?":
                info.parts["thigh"] = max(info.parts.get("thigh", 0), 0.6)
                info.parts["cog"] = max(info.parts.get("cog", 0), 0.55)
                info.parts["pelvis"] = max(info.parts.get("pelvis", 0), 0.5)
            else:
                info.parts[value] = 1.0
                if word == "ball":
                    info.pivots.setdefault("ball", 0.5)
        elif kind == "limb":
            info.limb = value
        elif kind == "finger":
            if value == "?":
                generic_finger = True
            else:
                info.finger = value
        elif kind == "palm":
            info.palm = True
        elif kind == "level":
            info.level = int(value)
        elif kind == "pivot":
            if value == "roll?":
                info.pivots.update({"ball": 0.6, "toetip": 0.6, "toewiggle": 0.3})
            else:
                info.pivots[value] = 1.0
        elif kind == "rev":
            info.rev = True
        elif kind == "place":
            info.places.append(value)
        elif kind == "tweak":
            info.tweak += 1
        elif kind == "foreign":
            info.foreign += 1
        elif kind == "number":
            # The number in "Bip001_Spine" belongs to the title, the one in "Spine1" to the bone
            if info.parts or info.limb or info.finger or generic_finger or len(value) < 3:
                info.numbers.append(int(value) if len(value) < 6 else 0)
            if generic_finger and last_kind != "level":
                after_finger.append(value)
        elif kind == "unknown" and len(word) > 1:
            info.unknown += 1
        last_kind = kind
    _finish(info, generic_finger, after_finger)
    return info


_TOE_WORDS = {"big": "big great hallux thumb first", "index": "index long second pointer point",
              "middle": "middle mid third", "ring": "ring fourth", "pinky": "pinky pinkie little small fifth baby"}
_TOE_OF = {w: toe for toe, words in _TOE_WORDS.items() for w in words.split()}
_TOE_OF.update({"親": "big", "人差し": "index", "人差": "index", "人": "index", "中": "middle", "薬": "ring", "小": "pinky"})
_TOE_NAME = re.compile(r"(?:^|_)(?:({0})_?toes?|toes?_?({0}))(?=_|$)|足_?(親|人差し|人差|人|中|薬|小)_?指".replace("{0}",
    "|".join(sorted((w for w in _TOE_OF if w.isascii()), key=len, reverse=True))))


def _single_toe(info: Name) -> None:
    """FKBigToe1_L, l_toes_pinky_2: which toe, and which joint of it."""
    m = _TOE_NAME.search("_".join(info.tokens)) or _TOE_NAME.search(unicodedata.normalize("NFKC", info.raw))
    if m is None or info.pivots or info.rev or info.modes & {"pole", "switch"}:
        return
    word = m.group(1) or m.group(2) or m.group(3)
    info.toe = _TOE_OF[word]
    info.toe_no = info.numbers[-1] if info.numbers else None
    if "toe" not in info.parts:  # "bigtoe" written as one word
        info.parts = {"toe": 0.6}
        info.unknown = max(0, info.unknown - 1)


def _finish(info: Name, generic_finger: bool, after_finger: List[str]) -> None:
    parts = info.parts
    # "hip" with a side is a thigh, without one the pelvis
    if "thigh" in parts and "cog" in parts and parts["thigh"] < 1.0:
        if info.side in ("l", "r") or info.limb == "leg":
            parts.pop("cog"), parts.pop("pelvis", None)
            parts["thigh"] = 1.0
        else:
            parts.pop("thigh")
    # "shoulder" together with the word arm or FK 0 is the arm itself
    if parts.get("upperarm") == 0.5 and info.limb == "arm" and "fk" in info.modes:
        parts["upperarm"], parts["clavicle"] = 0.9, 0.2
    if info.finger and "ring" == info.finger and not info.side and not info.numbers:
        info.finger = ""
    if info.finger == "middle" and set(parts) & {"forearm", "upperarm", "thigh", "calf", "spine", "chest", "clavicle",
                                                 "foot", "neck"}:
        info.finger = ""  # lowerArmMiddle is a place on the arm
        info.places.append("mid")
    if info.finger and set(info.tokens) & {"all", "roll", "curl", "spread", "master"}:
        info.whole = True
    if "toe" in parts and "mid" in info.places:
        info.tweak += 1
    if info.finger or generic_finger:
        toe = "toe" in parts
        for p in ("hand", "toe", "foot"):
            parts.pop(p, None)
        if toe:
            # A single toe is a detail of the foot, not a finger
            info.finger = ""
            info.tweak += 1
            parts["toe"] = 0.6
        elif info.finger:
            parts["finger"] = 1.0
            if info.numbers:
                info.chain_no = info.numbers[-1]
        elif after_finger:
            # finger1_2, Finger12 (3ds Max: finger 1, joint 2)
            nums = [int(v) for v in after_finger]
            if len(nums) == 1 and len(after_finger[0]) == 2:
                info.fing_no, info.chain_no = nums[0] // 10, nums[0] % 10
            else:
                info.fing_no = nums[0]
                info.chain_no = nums[1] if len(nums) > 1 else 0
            parts["finger"] = 0.8
        else:
            info.palm = True
    elif info.numbers:
        info.chain_no = info.numbers[-1]
    if info.finger and info.level is not None:
        info.chain_no = info.level
    # Reverse foot parts named by where they are
    if info.rev or info.pivots or ("foot" in parts and info.places):
        for word, key in (("back", "heel"), ("front", "toetip"), ("in", "bankin"), ("out", "bankout")):
            if word in info.places and (info.rev or "foot" in parts):
                info.pivots.setdefault(key, 0.9)
    if "tip" in info.places and ("foot" in parts or "toe" in parts):
        info.pivots["toetip"] = 1.0
    if info.pivots.get("ball") == 0.5:
        if info.rev:
            info.pivots["ball"] = 0.9
        else:
            info.pivots.pop("ball")
    if "ik" in info.modes and "target" in info.tokens and info.main in ("upperarm", "thigh", "forearm", "calf"):
        info.modes.add("pole")  # upper_arm_ik_target
    if info.pivots and info.tweak and set(info.tokens) & {"twist", "swing"}:
        info.tweak -= 1  # heelTwist and toeSwing are real foot controls
    if info.rev and "toe" in parts and not info.pivots:
        info.pivots["toewiggle"] = 0.7
        info.pivots["ball"] = 0.3
    if info.foreign and info.pivots and set(info.tokens) & {"loc", "locator"}:
        info.foreign -= 1  # left_heel_loc_ctrl is the heel pivot
    _single_toe(info)
    # Several parts in one name: the later, more exact one counts ("arm_wrist", "spine_chest", "head_neck")
    if len(parts) > 1:
        if "neck" in parts and "head" in parts:
            words = "".join(info.tokens)
            parts["neck" if words.rfind("head") > words.rfind("neck") else "head"] *= 0.35  # neck_head_ctl
        for weak, strong in (("spine", "chest"), ("spine", "neck"), ("spine", "cog"), ("spine", "pelvis"),
                             ("root", "cog"), ("root", "pelvis"), ("cog", "chest"), ("cog", "spine"),
                             ("hand", "forearm"), ("foot", "toe"), ("root", "head"), ("root", "neck"),
                             ("root", "hand"), ("root", "foot"), ("root", "clavicle"), ("root", "spine"),
                             ("root", "thigh"), ("root", "upperarm"), ("root", "chest"), ("cog", "pelvis")):
            if weak in parts and strong in parts:
                parts[weak] *= 0.35


def title_words(names: List[str]) -> set:
    """Words that nearly every name of the rig starts with, like the character's name."""
    if len(names) < 8:
        return set()
    count: Dict[str, int] = {}
    for n in names:
        for w in set(split(n)):
            count[w] = count.get(w, 0) + 1
    limit = 0.6 * len(names)
    return {w for w, k in count.items() if k >= limit and not w.isdigit()
            and w not in ("l", "r", "left", "right", "fk", "ik")}


def settle(names: List[Name]) -> None:
    """Decide vague words by the other names of the same rig."""
    clav = sum(1 for n in names if n.parts.get("clavicle", 0) == 1.0 and not n.foreign)
    upper = sum(1 for n in names if (n.parts.get("upperarm", 0) == 1.0 and not n.tweak)
                or (n.limb == "arm" and not n.parts and not n.finger
                    and not n.modes - {"fk"} and (n.chain_no is not None or not n.unknown)))
    # "body" is the body control once; in dozens of names it is only a layer
    if sum(1 for n in names if "body" in n.tokens) > 6:
        for n in names:
            if "body" in n.tokens and not set(n.tokens) & {"cog", "hips", "hip", "waist"}:
                n.parts.pop("cog", None)
    # "mid" is the middle finger between an index and a ring finger
    fingers = {n.finger for n in names if n.finger}
    if "middle" not in fingers and fingers & {"index", "ring"}:
        for n in names:
            if "mid" in n.places and n.side in ("l", "r") and n.numbers and not n.parts and not n.limb \
                    and not n.tweak and not n.foreign and not n.modes:
                n.finger, n.parts, n.chain_no = "middle", {"finger": 1.0}, n.numbers[-1]
    # A collar beside a clavicle is a piece of clothing
    if any(set(n.tokens) & {"clavicle", "clav", "scapula", "shoulder"} for n in names):
        for n in names:
            if "collar" in "".join(n.tokens[:3]) and n.main == "clavicle" and \
                    not set(n.tokens) & {"clavicle", "clav", "scapula", "shoulder", "collarbone"}:
                n.parts, n.foreign = {}, n.foreign + 1
    # The torso control is the body control where nothing else is (Rigify)
    if not any(n.parts.get("cog", 0) > 0.6 or n.parts.get("pelvis", 0) > 0.6 for n in names):
        for n in names:
            if "torso" in n.tokens and not n.modes and n.side not in ("l", "r") and not n.tweak:
                n.parts = {"cog": 0.9}
    # Beside a heel and an edge control, "ball" is the roll over the ball of the foot
    if len({k for n in names for k in n.pivots if k in ("heel", "bankin", "bankout", "toetip")}) >= 2:
        for n in names:
            if "ball" in n.tokens and "fk" not in n.modes and not n.pivots:
                n.pivots["ball"] = 0.9
    # One "toe_mid" or "long toe" alone is no single toe: they come in groups. A big toe may be the only one.
    if len({n.toe for n in names if n.toe}) < 2:
        for n in names:
            if n.toe and not set(n.tokens) & {"big", "hallux", "great", "bigtoe", "toebig"}:
                n.toe = ""
    # The controls foot_bk0, bk1, bk2 roll the foot from the toe tip back to the ball (mGear)
    for side in ("l", "r"):
        back = [n for n in names if n.side == side and "bk" in n.tokens and n.main == "foot" and n.numbers]
        if len(back) >= 2:
            back.sort(key=lambda n: n.numbers[-1])
            back[-1].pivots["ball"] = 0.9
    # bellyMarker beside chestMarker is a spine control, a belly on its own is soft flesh
    words = {tuple(n.tokens) for n in names}
    for n in names:
        if "belly" in n.tokens and n.foreign == 1 and not n.parts and n.side not in ("l", "r") and \
                any(tuple(w if k == "belly" else k for k in n.tokens) in words for w in ("chest", "spine", "pelvis")):
            n.parts, n.foreign = {"spine": 0.9}, 0
    vague = [n for n in names if n.parts.get("upperarm") == 0.5 and "clavicle" in n.parts]
    if vague:
        key = other = ""
        if clav and not upper:
            key, other = "upperarm", "clavicle"
        elif upper and not clav:
            key, other = "clavicle", "upperarm"
        for n in vague:
            if key:
                n.parts[key] = 0.95
                n.parts.pop(other)
    # HumanIK and Mixamo: LeftUpLeg is the thigh and LeftLeg the shin. MMD: 足 is the thigh, ひざ the shin.
    thighs = sum(1 for n in names if n.parts.get("thigh", 0) == 1.0)
    calves = sum(1 for n in names if n.parts.get("calf", 0) == 1.0)
    for n in names:
        if n.limb and not n.parts and not n.finger and not n.pivots:
            if n.limb == "leg":
                n.parts["calf" if thighs and not calves else "thigh"] = 0.6
            else:
                n.parts["upperarm"] = 0.6


_SWAP = {"l": "r", "r": "l", "lf": "rt", "rt": "lf", "lt": "rt", "lft": "rgt", "rgt": "lft", "left": "right",
         "right": "left", "hidari": "migi", "migi": "hidari", "左": "右", "右": "左", "왼쪽": "오른쪽", "오른쪽": "왼쪽",
         "왼": "오른", "오른": "왼", "좌": "우", "우": "좌", "lh": "rh", "rh": "lh"}


def mirror_key(raw: str) -> Tuple[str, ...]:
    """The words of a name without its side: equal for the left and the right control of a pair."""
    out = []
    for w in split(raw):
        if w in _SWAP:
            out.append("#")
            continue
        seg = None if w in WORDS or w.isdigit() else _segment(w)
        if seg and any(s in _SWAP for s in seg):
            out += ["#" if s in _SWAP else s for s in seg]
        else:
            out.append(w)
    return tuple(out)
