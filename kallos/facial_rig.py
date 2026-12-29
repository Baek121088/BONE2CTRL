# -*- coding: utf-8 -*-
"""Facial Rigging: Smart Mixer (works with or without GUI), Labeled Viewport GUI, Eye Aim, and Facial Joint Controls."""

import functools
import json
import re

from maya import cmds
from maya.api import OpenMaya as om

from . import side_colors
from . import character
from .math_utils import (
    char_unit,
    skeleton_bounds,
    top_joint_ancestor,
    get_str_attr,
    nodes_with_attr,
    dist,
    make_curve,
    set_curve_color,
    set_curve_width,
    set_outliner_color,
    short_name,
    undoable,
    unique_name,
    world_pos,
)
from .layers import sort_after

# Readable English display labels for MMD, ARKit 52, VRM/VRoid, VRChat, Korean & Chinese morphs
_FRIENDLY_MORPH_NAMES = {
    # --- MMD Romaji ---
    "mabataki": "Blink",
    "uinku": "Wink_L",
    "uinkuhidari": "Wink_L",
    "uinkumigi": "Wink_R",
    "uinku2": "Wink2_L",
    "uinku2hidari": "Wink2_L",
    "uinku2migi": "Wink2_R",
    "warai": "Smile",
    "niyari": "Grin",
    "nikkori": "MouthSmile",
    "jitome": "HalfEye",
    "nagomi": "CalmEye",
    "kiri": "SharpEye",
    "ikarime": "AngryEye",
    "ikarime2": "AngryEye2",
    "kanashimu": "SadEye",
    "bikkuri": "WideEye",
    "bikkurihidari": "Wide_L",
    "bikkurimigi": "Wide_R",
    "mihiraki": "WideEye",
    "gankakushita": "LowerLid",
    "shitamabutaage": "LowerLid",
    "shitameue": "LidUp",
    "hitomishou": "PupilSmall",
    "hitomi_s": "PupilSmall",
    "hitomidai": "PupilBig",
    "hitomi_l": "PupilBig",
    "haato": "HeartEye",
    "hoshime": "StarEye",
    "namida": "Tears",
    "shirome": "WhiteEye",
    "hairaitokeshi": "NoHighlight",
    "a": "A",
    "i": "I",
    "u": "U",
    "e": "E",
    "o": "O",
    "wa": "Wa",
    "a2": "A2",
    "i2": "I2",
    "u2": "U2",
    "e2": "E2",
    "o2": "O2",
    "haue": "TeethUp",
    "hashita": "TeethDn",
    "kuchimigi": "Mouth_R",
    "kuchihidari": "Mouth_L",
    "koujou": "MouthUp",
    "kuchishita": "MouthDn",
    "koukakuage": "CornerUp",
    "koukakuagehidari": "CornerUp_L",
    "koukakuagemigi": "CornerUp_R",
    "koukakusage": "CornerDn",
    "koukakusagehidari": "CornerDn_L",
    "koukakusagemigi": "CornerDn_R",
    "kuchiyokobiroge": "Wide",
    "kuchiyokobirogehidari": "Wide_L",
    "kuchiyokobirogemigi": "Wide_R",
    "kuchiyokohasame": "Narrow",
    "kuchiyokohasamehidari": "Narrow_L",
    "kuchiyokohasamemigi": "Narrow_R",
    "muu": "Pout",
    "henoji": "Frown",
    "neko": "CatMouth",
    "nekokuchi": "CatMouth",
    "puku": "CheekPuff",
    "bero": "Tongue",
    "pero": "TongueOut",
    "tere": "Blush",
    "majime": "Serious",
    "komaru": "SadBrow",
    "nikori": "HappyBrow",
    "ikari": "AngryBrow",
    "ue": "BrowUp",
    "shita": "BrowDn",
    "mae": "BrowFwd",
    "mayuue": "BrowUp",
    "mayushita": "BrowDn",
    "mayuuehidari": "BrowUp_L",
    "mayuuemigi": "BrowUp_R",
    "mayushitahidari": "BrowDn_L",
    "mayushitamigi": "BrowDn_R",
    "uehidari": "BrowUp_L",
    "uemigi": "BrowUp_R",
    # --- Apple ARKit 52 (MetaHuman / CC4 / LiveLink / Blender / Maya) ---
    "browdownleft": "BrowDn_L",
    "browdownright": "BrowDn_R",
    "browinnerup": "BrowInUp",
    "browinnerupleft": "BrowInUp_L",
    "browinnerupright": "BrowInUp_R",
    "browouterupleft": "BrowOutUp_L",
    "browouterupright": "BrowOutUp_R",
    "browupleft": "BrowUp_L",
    "browupright": "BrowUp_R",
    "eyeblinkleft": "Wink_L",
    "eyeblinkright": "Wink_R",
    "eyewideleft": "Wide_L",
    "eyewideright": "Wide_R",
    "eyesquintleft": "Squint_L",
    "eyesquintright": "Squint_R",
    "eyelookupleft": "LookUp_L",
    "eyelookupright": "LookUp_R",
    "eyelookdownleft": "LookDn_L",
    "eyelookdownright": "LookDn_R",
    "eyelookinleft": "LookIn_L",
    "eyelookinright": "LookIn_R",
    "eyelookoutleft": "LookOut_L",
    "eyelookoutright": "LookOut_R",
    "cheekpuff": "CheekPuff",
    "cheekpuffleft": "Puff_L",
    "cheekpuffright": "Puff_R",
    "cheeksquintleft": "CheekSq_L",
    "cheeksquintright": "CheekSq_R",
    "nosesneerleft": "Sneer_L",
    "nosesneerright": "Sneer_R",
    "jawopen": "JawOpen",
    "jawforward": "JawFwd",
    "jawleft": "Jaw_L",
    "jawright": "Jaw_R",
    "mouthclose": "LipSeal",
    "mouthfunnel": "Funnel",
    "mouthpucker": "Pucker",
    "mouthleft": "Mouth_L",
    "mouthright": "Mouth_R",
    "mouthsmileleft": "CornerUp_L",
    "mouthsmileright": "CornerUp_R",
    "mouthfrownleft": "CornerDn_L",
    "mouthfrownright": "CornerDn_R",
    "mouthdimpleleft": "Dimple_L",
    "mouthdimpleright": "Dimple_R",
    "mouthstretchleft": "Wide_L",
    "mouthstretchright": "Wide_R",
    "mouthrolllower": "RollLow",
    "mouthrollupper": "RollUp",
    "mouthshruglower": "ShrugLow",
    "mouthshrugupper": "ShrugUp",
    "mouthpressleft": "Press_L",
    "mouthpressright": "Press_R",
    "mouthlowerdownleft": "LipDn_L",
    "mouthlowerdownright": "LipDn_R",
    "mouthupperupleft": "LipUp_L",
    "mouthupperupright": "LipUp_R",
    "tongueout": "Tongue",
    # --- Japanese MMD morph names -> readable ASCII labels on the 3D Face Board ---
    "まばたき": "Blink",
    "ウィンク": "Wink_L",
    "ウィンク左": "Wink_L",
    "ｳｨﾝｸ": "Wink_L",
    "ウィンク右": "Wink_R",
    "ｳｨﾝｸ右": "Wink_R",
    "ウィンク2": "Wink2_L",
    "ウィンク２": "Wink2_L",
    "ｳｨﾝｸ2": "Wink2_L",
    "ｳｨﾝｸ２": "Wink2_L",
    "ウィンク2左": "Wink2_L",
    "ウィンク2右": "Wink2_R",
    "ウィンク２右": "Wink2_R",
    "ｳｨﾝｸ2右": "Wink2_R",
    "ｳｨﾝｸ２右": "Wink2_R",
    "笑い": "Smile",
    "なごみ": "CalmEye",
    "きりっ": "SharpEye",
    "じと目": "HalfEye",
    "びっくり": "WideEye",
    "びっくり左": "Wide_L",
    "びっくり右": "Wide_R",
    "見開き": "WideEye",
    "怒り目": "AngryEye",
    "悲し目": "SadEye",
    "悲しみ目": "SadEye",
    "下まぶた上げ": "LowerLid",
    "瞳小": "PupilSmall",
    "瞳大": "PupilBig",
    "はぁと": "HeartEye",
    "ハート": "HeartEye",
    "星目": "StarEye",
    "しいたけ": "StarEye",
    "涙": "Tears",
    "白目": "WhiteEye",
    "ハイライト消": "NoHighlight",
    "あ": "A",
    "い": "I",
    "う": "U",
    "え": "E",
    "お": "O",
    "ワ": "Wa",
    "わ": "Wa",
    "ん": "M",
    "あ2": "A2",
    "あ２": "A2",
    "にやり": "Grin",
    "にっこり": "MouthSmile",
    "むー": "Pout",
    "への字": "Frown",
    "猫口": "CatMouth",
    "ω": "Omega",
    "ω□": "OmegaOpen",
    "▲": "MouthTri",
    "∧": "MouthCaret",
    "□": "MouthBox",
    "困る": "SadBrow",
    "怒り": "AngryBrow",
    "真面目": "Serious",
    "にこり": "HappyBrow",
    "上": "BrowUp",
    "下": "BrowDn",
    "前": "BrowFwd",
    "眉上": "BrowUp",
    "眉下": "BrowDn",
    "眉前": "BrowFwd",
    "眉上左": "BrowUp_L",
    "眉上右": "BrowUp_R",
    "眉下左": "BrowDn_L",
    "眉下右": "BrowDn_R",
    "上左": "BrowUp_L",
    "上右": "BrowUp_R",
    "下左": "BrowDn_L",
    "下右": "BrowDn_R",
    "困り眉": "SadBrow",
    "怒り眉": "AngryBrow",
    "悲しみ眉": "SadBrow",
    "悲し眉": "SadBrow",
    "真面目眉": "Serious",
    "にこり眉": "HappyBrow",
    "下がり眉": "BrowDn",
    "吊り眉": "AngryBrow",
    "眉内上": "BrowInUp",
    "口角上げ": "CornerUp",
    "口角上げ左": "CornerUp_L",
    "口角上げ右": "CornerUp_R",
    "口角下げ": "CornerDn",
    "口角下げ左": "CornerDn_L",
    "口角下げ右": "CornerDn_R",
    "口広げ": "Wide",
    "口横広げ": "Wide",
    "口狭め": "Narrow",
    "口横狭め": "Narrow",
    "口上": "MouthUp",
    "口下": "MouthDn",
    "口左": "Mouth_L",
    "口右": "Mouth_R",
    "ぺろっ": "TongueOut",
    "舌": "Tongue",
    "歯上": "TeethUp",
    "歯下": "TeethDn",
    "ギザ歯": "Fangs",
    "八重歯": "Fangs",
    "照れ": "Blush",
    "赤面": "Blush",
    "ぷくっ": "CheekPuff",
    "頬膨らみ": "CheekPuff",
    "鼻しわ": "Sneer",
    # --- VRoid / VRM 0.x & 1.0 ---
    "fcl_eye_close": "Blink",
    "fcl_eye_close_l": "Wink_L",
    "fcl_eye_close_r": "Wink_R",
    "fcl_eye_joy": "Smile",
    "fcl_eye_joy_l": "Wink2_L",
    "fcl_eye_joy_r": "Wink2_R",
    "fcl_eye_angry": "AngryEye",
    "fcl_eye_sorrow": "SadEye",
    "fcl_eye_surprised": "WideEye",
    "fcl_eye_fun": "HalfEye",
    "fcl_brw_angry": "AngryBrow",
    "fcl_brw_sorrow": "SadBrow",
    "fcl_brw_joy": "HappyBrow",
    "fcl_brw_fun": "BrowUp",
    "fcl_brw_surprised": "BrowUp",
    "fcl_mth_a": "A",
    "fcl_mth_i": "I",
    "fcl_mth_u": "U",
    "fcl_mth_e": "E",
    "fcl_mth_o": "O",
    "fcl_mth_joy": "Grin",
    "fcl_mth_fun": "CornerUp",
    "fcl_mth_angry": "CornerDn",
    "fcl_mth_sorrow": "MouthDn",
    "fcl_mth_up": "MouthUp",
    "fcl_mth_down": "MouthDn",
    "fcl_mth_neutral": "Neutral",
    "fcl_ha_hide": "TeethHide",
    "blinkleft": "Wink_L",
    "blinkright": "Wink_R",
    # --- VRChat visemes ---
    "vrc_v_aa": "A",
    "vrc_v_ih": "I",
    "vrc_v_ou": "U",
    "vrc_v_e": "E",
    "vrc_v_oh": "O",
    # --- Chinese MMD morph names ---
    "眨眼": "Blink",
    "闭眼": "Blink",
    "眨眼左": "Wink_L",
    "左眨眼": "Wink_L",
    "眨眼右": "Wink_R",
    "右眨眼": "Wink_R",
    "笑眼": "Smile",
    "眯眼": "HalfEye",
    "睁大眼": "WideEye",
    "啊": "A",
    "张嘴": "A",
    "一": "I",
    "呜": "U",
    "诶": "E",
    "哦": "O",
    "微笑": "CornerUp",
    "嘴角上扬": "CornerUp",
    "嘴角下垂": "CornerDn",
    "皱眉": "AngryBrow",
    "悲伤": "SadBrow",
    "困": "SadBrow",
    "抬眉": "BrowUp",
    "挑眉": "BrowUp",
    "压眉": "BrowDn",
    "垂眉": "BrowDn",
    "怒眉": "AngryBrow",
    "生气眉": "AngryBrow",
    "委屈眉": "SadBrow",
    "悲伤眉": "SadBrow",
    "吐舌": "Tongue",
    "脸红": "Blush",
    "鼓腮": "CheekPuff",
    # --- Korean morph names ---
    "눈감기": "Blink",
    "깜빡임": "Blink",
    "눈깜빡": "Blink",
    "윙크": "Wink_L",
    "윙크좌": "Wink_L",
    "왼쪽눈감기": "Wink_L",
    "윙크우": "Wink_R",
    "오른쪽눈감기": "Wink_R",
    "웃음": "Smile",
    "눈웃음": "Smile",
    "웃는눈": "Smile",
    "반눈": "HalfEye",
    "지토메": "HalfEye",
    "놀람": "WideEye",
    "눈크게": "WideEye",
    "놀란눈": "WideEye",
    "동공축소": "PupilSmall",
    "동공확대": "PupilBig",
    "아": "A",
    "입벌림": "A",
    "이": "I",
    "우": "U",
    "에": "E",
    "오": "O",
    "미소": "CornerUp",
    "입꼬리올림": "CornerUp",
    "입꼬리올림좌": "CornerUp_L",
    "입꼬리올림우": "CornerUp_R",
    "입꼬리내림": "CornerDn",
    "입꼬리내림좌": "CornerDn_L",
    "입꼬리내림우": "CornerDn_R",
    "입벌려웃기": "Grin",
    "입모으기": "Pucker",
    "입술내밀기": "Pucker",
    "입넓히기": "Wide",
    "입좁히기": "Narrow",
    "화남": "AngryBrow",
    "화난눈썹": "AngryBrow",
    "눈썹찌푸림": "AngryBrow",
    "슬픔": "SadBrow",
    "슬픈눈썹": "SadBrow",
    "곤란": "SadBrow",
    "눈썹올림": "BrowUp",
    "눈썹위": "BrowUp",
    "눈썹내림": "BrowDn",
    "눈썹아래": "BrowDn",
    "눈썹안쪽올림": "BrowInUp",
    "눈썹바깥올림좌": "BrowOutUp_L",
    "눈썹바깥올림우": "BrowOutUp_R",
    "혀": "Tongue",
    "혀내밀기": "Tongue",
    "볼터치": "Blush",
    "홍조": "Blush",
    "볼부풀림": "CheekPuff",
    "볼빵빵": "CheekPuff",
    "코찡그림": "Sneer",
}

_COMPACT_RE = re.compile(r"[^a-z0-9\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]+")
_FRIENDLY_COMPACT = {}
for _fk, _fv in _FRIENDLY_MORPH_NAMES.items():
    _ck = _COMPACT_RE.sub("", _fk.lower())
    if _ck and _ck not in _FRIENDLY_COMPACT:
        _FRIENDLY_COMPACT[_ck] = _fv

_EYE_KEYS = (
    "mabataki", "uinku", "winku", "wink", "blink", "eye", "warai", "jitome",
    "bikkuri", "gankaku", "shitame", "hitomi", "metoji", "eyelid", "squint",
    "mihiraki", "nagomi", "pupil", "iris", "lash",
    "まばたき", "ウィンク", "ｳｨﾝｸ", "笑い", "じと目", "瞳", "目", "なごみ", "見開き",
    "眨眼", "闭眼", "眼", "눈", "윙크", "깜빡", "동공",
)
_BROW_KEYS = (
    "mayu", "brow", "brw", "ikari", "kanashi", "komari", "majime", "odoroki",
    "glabella", "furrow",
    "眉", "怒り", "悲し", "困", "真面目", "皱眉", "抬眉", "压眉", "눈썹", "곤란",
)
_MOUTH_KEYS = (
    "kuchi", "koukaku", "koujou", "mouth", "mth", "lip", "jaw", "haue", "hashita",
    "niyari", "nikkori", "bero", "shita", "omega", "pero", "smile", "frown",
    "pucker", "funnel", "dimple", "shrug", "pout", "henoji", "neko",
    "viseme", "vrc_v_", "vrc.v_", "teeth", "tongue", "fang", "fcl_ha",
    "口", "あ", "い", "う", "え", "お", "ワ", "わ", "ん", "にやり", "にっこり",
    "歯", "舌", "むー", "への字", "猫口", "ぺろ",
    "嘴", "唇", "牙", "微笑", "입", "혀", "이빨", "미소", "입꼬리", "입술",
)
_NOSE_CHEEK_KEYS = (
    "nose", "hana", "sneer", "nostril", "cheek", "hoho", "tere", "blush", "puff", "puku",
    "鼻", "頬", "照れ", "赤面", "ぷく", "脸红", "鼓腮", "볼", "홍조", "코찡",
)
_TEETH_TONGUE_KEYS = (
    "haue", "hashita", "teeth", "tooth", "fang", "bero", "tongue", "pero",
    "歯", "舌", "牙", "ぺろ", "吐舌", "혀", "이빨",
)
_MOUTH_EXACT = {
    "a", "i", "u", "e", "o", "wa", "aa", "ih", "ee", "ou", "oh",
    "a2", "i2", "u2", "e2", "o2", "n", "m",
    "아", "이", "우", "에", "오", "あ", "い", "う", "え", "お", "ワ", "わ", "ん",
}

# Common prefixes added by Maya / PMX / FBX exporters (e.g. Face_a, BS_mabataki, morph_01_uinku)
_STRIP_PREFIX_RE = re.compile(
    r"^(?:face|head|body|mesh|geo|bs|blendshape\d*|morph|m|f|chr|char|mdl|model|arkit)[\d_.:-]+",
    re.IGNORECASE,
)


def _lookup_friendly_single(text):
    """Try exact, prefix-stripped, compact, and L/R canonicalized lookups for one morph string."""
    raw = (text or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if low in _FRIENDLY_MORPH_NAMES:
        return _FRIENDLY_MORPH_NAMES[low]
    norm = low.replace(".", "_").replace("-", "_")
    if norm in _FRIENDLY_MORPH_NAMES:
        return _FRIENDLY_MORPH_NAMES[norm]
    stripped = _STRIP_PREFIX_RE.sub("", norm).strip("_")
    if stripped in _FRIENDLY_MORPH_NAMES:
        return _FRIENDLY_MORPH_NAMES[stripped]

    # Compact alphanumeric + CJK match (catches brow_outer_up_left, BrowOuterUpLeft, etc.)
    for cand in (norm, stripped):
        ck = _COMPACT_RE.sub("", cand)
        if ck in _FRIENDLY_COMPACT:
            return _FRIENDLY_COMPACT[ck]

    # Side-shorthand normalization: L_eyeBlink / eyeBlink_L / eyeBlinkL -> eyeblinkleft
    for cand_raw in (raw, _STRIP_PREFIX_RE.sub("", raw).strip("_.-")):
        if not cand_raw:
            continue
        side_word = None
        core = cand_raw
        m_pre = re.match(r"^(left|right|l|r)[_.\-\s]+(.+)$", core, re.IGNORECASE)
        m_suf = re.match(r"^(.+?)[_.\-\s]+(left|right|l|r)$", core, re.IGNORECASE)
        if m_suf:
            core = m_suf.group(1)
            side_word = "left" if m_suf.group(2).lower().startswith("l") else "right"
        elif m_pre:
            core = m_pre.group(2)
            side_word = "left" if m_pre.group(1).lower().startswith("l") else "right"
        elif re.search(r"[a-z][LR]$", core):
            side_word = "left" if core[-1] == "L" else "right"
            core = core[:-1]
        if side_word:
            ck_side = _COMPACT_RE.sub("", core.lower()) + side_word
            if ck_side in _FRIENDLY_COMPACT:
                return _FRIENDLY_COMPACT[ck_side]
            # Also try base without side and append _L / _R
            ck_base = _COMPACT_RE.sub("", core.lower())
            if ck_base in _FRIENDLY_COMPACT:
                base_lbl = _FRIENDLY_COMPACT[ck_base]
                if not base_lbl.endswith(("_L", "_R")):
                    return "{}_{}".format(base_lbl, "L" if side_word == "left" else "R")
    return None


def _clean_morph_stem(target_name):
    """Strip common exporter mesh/morph prefixes so 'Face_mabataki' matches 'mabataki'."""
    low = (target_name or "").lower().strip()
    if low in _FRIENDLY_MORPH_NAMES:
        return low
    norm = low.replace(".", "_")
    if norm in _FRIENDLY_MORPH_NAMES:
        return norm
    stripped = _STRIP_PREFIX_RE.sub("", norm).strip("_")
    if stripped in _FRIENDLY_MORPH_NAMES:
        return stripped
    return norm


def friendly_morph_label(target_name, jp_hint=""):
    """Return short human-readable ASCII label for a blendShape target (with optional PMX jp_hint)."""
    raw = (target_name or "").strip()
    if jp_hint:
        hit_jp = _lookup_friendly_single(jp_hint)
        if hit_jp:
            return hit_jp
    hit = _lookup_friendly_single(raw)
    if hit:
        return hit
    norm = raw.lower().replace(".", "_")
    # Cleanly shorten VRoid Fcl_EYE_*/Fcl_BRW_*/Fcl_MTH_* prefixes if unmapped
    m = re.match(r"^fcl_(?:eye|brw|mth|all|ha)_(.+)$", norm)
    if m:
        return m.group(1)
    stripped = _STRIP_PREFIX_RE.sub("", norm).strip("_")
    if stripped and stripped != norm and len(stripped) >= 2:
        return stripped
    return raw


# MMD brow-panel morphs (真面目 / 困る / にこり / 怒り / 上 / 下 / 前), matched on the stem
_BROW_EXACT = {"majime", "komaru", "komari", "nikori", "ikari", "okori", "ue", "shita", "mae",
               "真面目", "困る", "にこり", "怒り", "上", "下", "前"}
_EYE_EXTRA = ("ikarime", "shitame", "gankaku", "hitomi", "shiroime", "shirome", "guruguru", "haato",
              "hosi", "hoshi", "kanashi", "nagomi", "kiri", "namida", "pupil", "iris",
              "瞳", "白目", "星目", "はぁと", "涙", "なごみ", "きりっ")

_PANEL_TO_4WAY = {
    1: "Brow", "1": "Brow", "eyebrow": "Brow", "brow": "Brow",
    2: "Eye", "2": "Eye", "eye": "Eye",
    3: "Mouth", "3": "Mouth", "mouth": "Mouth",
}

_NON_BROW_EXPLICIT = (
    "mouth", "lip", "jaw", "kuchi", "koukaku", "koujou", "tongue", "teeth", "tooth", "fang",
    "eye", "blink", "wink", "pupil", "iris", "lash", "cheek", "nose", "blush", "sneer",
    "口", "舌", "歯", "齿", "目", "眼", "瞳", "鼻", "頬", "입", "혀", "이빨", "눈", "볼", "코",
)


def infer_morph_region(name, jp_hint="", panel_hint=""):
    """Infer anatomical 6-region face board placement:
    'Brow', 'Eye', 'NoseCheek', 'Mouth', 'TeethTongue', or 'Other'.
    """
    raw = (name or "").strip()
    jp = (jp_hint or "").strip()
    low = raw.lower().replace(".", "_").replace("-", "_")
    stripped = _STRIP_PREFIX_RE.sub("", low).strip("_")
    stem = re.sub(r"[\d_]+$", "", stripped or low)

    fl = friendly_morph_label(raw, jp_hint=jp).lower()
    fl_stem = re.sub(r"[\d_]+$", "", fl)
    combined = " ".join(x for x in (low, jp.lower(), fl) if x)
    panel_region = (
        _PANEL_TO_4WAY.get(panel_hint if isinstance(panel_hint, int) else str(panel_hint).lower())
        if panel_hint
        else None
    )

    # 1) Explicit Teeth / Tongue first (e.g. tongueOut, haue, 歯上, 舌, 혀)
    if any(k in combined for k in _TEETH_TONGUE_KEYS):
        return "TeethTongue"

    # 2) Explicit Nose / Cheek (must precede Eye so cheekSquint doesn't get stolen by 'squint'!)
    if any(k in combined for k in _NOSE_CHEEK_KEYS):
        return "NoseCheek"

    # 3) Exact vowels / single-syllable mouth morphs
    if (
        low in _MOUTH_EXACT or stripped in _MOUTH_EXACT or stem in _MOUTH_EXACT
        or fl_stem in _MOUTH_EXACT or jp in _MOUTH_EXACT
    ):
        return "Mouth"

    # 4) Explicit Mouth prefix/token (must precede Eye so mouthSmileLeft -> Mouth, not Eye!)
    if any(k in low for k in ("mouth", "mth", "lip", "jaw", "kuchi", "koukaku", "koujou", "口", "입")):
        return "Mouth"

    # 5) Explicit Eyebrow (plus explicit PMX eyebrow panel unless clearly another part)
    if (
        stem in _BROW_EXACT or jp in _BROW_EXACT
        or any(
            k in combined
            for k in (
                "mayu", "brow", "brw", "glabella", "furrow",
                "眉", "まゆ", "マユ", "눈썹", "meimao", "meitou", "meizhong", "meiwei",
            )
        )
        or any(k in fl for k in ("brow", "serious"))
        or (
            panel_region == "Brow"
            and not any(k in (low + " " + jp.lower()) for k in _NON_BROW_EXPLICIT)
        )
    ):
        return "Brow"

    # 6) Explicit Eye
    if (
        any(k in combined for k in _EYE_EXTRA)
        or any(k in combined for k in _EYE_KEYS)
        or any(k in fl for k in ("blink", "wink", "eye", "wide", "shock", "lid", "pupil", "squint", "look", "tear", "highlight"))
    ):
        # Guard against mouth 'Wide' / 'Wide_L' / 'Wide_R' when raw had mouth/stretch/kuchi
        if fl_stem in ("wide", "wide_l", "wide_r") and not any(
            k in combined for k in ("eye", "bikkuri", "mihiraki", "目", "눈", "眼")
        ):
            return "Mouth"
        return "Eye"

    # 7) General Mouth keywords
    if (
        any(k in combined for k in _MOUTH_KEYS)
        or any(k in fl for k in (
            "mouth", "corner", "grin", "wide", "narrow", "jaw", "lip",
            "funnel", "pucker", "dimple", "roll", "shrug", "press", "pout", "frown", "omega", "catmouth",
        ))
    ):
        return "Mouth"

    # 8) Fallback emotional brow words
    if any(k in combined for k in ("komari", "komaru", "ikari", "sad", "angry", "화남", "슬픔")):
        return "Brow"

    # 9) PMX panel metadata fallback (panel 1=eyebrow, 2=eye, 3=mouth)
    if panel_region:
        return panel_region
    return "Other"


def classify_morph_name(name, jp_hint="", panel_hint=""):
    """Classify a blendShape target into 4-way 'Eye', 'Brow', 'Mouth', or 'Other'."""
    reg = infer_morph_region(name, jp_hint=jp_hint, panel_hint=panel_hint)
    if reg in ("Brow", "Eye", "Mouth"):
        return reg
    if reg == "TeethTongue":
        return "Mouth"
    return "Other"


def get_blendshape_targets(bs_node):
    """Return list of target alias names for a blendShape node in weight order.

    Falls back to `weight[i]` if a blendShape node has unaliased target weights.
    """
    if not bs_node or not cmds.objExists(bs_node):
        return []
    aliases = cmds.aliasAttr(bs_node, q=True) or []
    pairs = []
    aliased_indices = set()
    for i in range(0, len(aliases) - 1, 2):
        alias_name = aliases[i]
        plug_name = aliases[i + 1]
        idx = i
        if "[" in plug_name and "]" in plug_name:
            try:
                idx = int(plug_name.split("[")[1].split("]")[0])
            except ValueError:
                idx = i
        aliased_indices.add(idx)
        pairs.append((idx, alias_name))
    # Also include any unaliased weight[i] targets so no morphs are silently skipped
    try:
        indices = cmds.getAttr(bs_node + ".weight", multiIndices=True) or []
        for idx in indices:
            if idx not in aliased_indices:
                pairs.append((idx, "weight[{}]".format(idx)))
    except Exception:
        pass
    pairs.sort(key=lambda p: p[0])
    return [name for _, name in pairs]


def _strip_ns(name):
    return short_name(name).split(":")[-1]


# ---------------------------------------------------------------------------
# Whose face: with several characters in the scene only one is built, read or replaced
# ---------------------------------------------------------------------------
ALL_BS = "__ALL__"  # every blendShape; "__ALL__<node>" = all of the character that wears <node>


_ANSWERS = {}  # telling characters apart takes a while; sliders ask with every move


def _remember(question, find_out):
    """Answer kept until bones, skins, blendShapes or rigs are added, removed or renamed."""
    scene = tuple(tuple(cmds.ls(type=t, long=True) or []) for t in ("joint", "skinCluster", "blendShape"))
    scene += (tuple(character._rig_groups()),)
    if _ANSWERS.get("scene") != scene:
        _ANSWERS.clear()
        _ANSWERS["scene"] = scene
    if question not in _ANSWERS:
        _ANSWERS[question] = find_out()
    return list(_ANSWERS[question])


def _id(node):
    return (cmds.ls(node, uuid=True) or [node])[0]


def _other_joints():
    """Bones of everybody but the active character."""
    from . import limb_rig

    mine = set(character.scan_joints())
    return {j for j in cmds.ls(type="joint", long=True) or []
            if j not in mine and not limb_rig._is_rig_internal_joint(j)}


def _wearer(node, mine, others):
    """True: `node` belongs to the active character. False: to another one. None: cannot tell."""
    node = cmds.ls(node, long=True)[0]
    known = mine | others
    meant = set(character._joints_meant(node)) & known
    if not meant:
        meant = {j for j in known if node.startswith(j + "|")}
    if not meant:
        top = "|" + node.split("|")[1] + "|"
        meant = {j for j in known if j.startswith(top)}
    return bool(meant & mine) if meant else None


def _bs_wearer(bs, mine, others):
    found = [_wearer(g, mine, others) for g in cmds.blendShape(bs, q=True, geometry=True) or []]
    return True if True in found else False if False in found else None


def scene_blendshapes():
    """blendShape nodes, without those of other characters while one character is active."""
    nodes = cmds.ls(type="blendShape") or []
    others = _other_joints()
    if not others:
        return nodes
    mine = set(character.scan_joints())
    return [b for b in nodes if _bs_wearer(b, mine, others) is not False]


def _is_my_root(root):
    """Was this generated face group built for the active character?"""
    others = _other_joints()
    if not others:
        return True
    root = cmds.ls(root, long=True)[0]
    below = [root] + (cmds.listRelatives(root, allDescendents=True, fullPath=True) or [])
    linked = set(cmds.ls(cmds.listConnections(below, type="joint") or [], long=True) or [])
    mine = set(character.scan_joints())
    if linked & (mine | others):
        return bool(linked & mine)
    shapes = scene_blendshapes()
    past = cmds.ls(cmds.listHistory(shapes) or [], long=True, dagObjects=False) if shapes else []
    return any(n.startswith(root + "|") for n in past)


def _face_roots():
    return [cmds.ls(n, long=True)[0] for n in nodes_with_attr("rtFacialControlRoot")]


def selected_character(people=None, limit=None):
    """Bones of the character whose body, bone, rig or face control is selected, or None."""
    people = people if people is not None else character.find()
    if len(people) < 2:
        return None
    mine = character.selected(people, limit)
    if mine:
        return mine
    chosen = character.thinned(cmds.ls(selection=True, long=True, objectsOnly=True) or [], limit)
    roots = [r for r in _face_roots() if any(n == r or n.startswith(r + "|") for n in chosen)]

    def owners(root):
        out = []
        for p in people:
            with character.unlimited(), character.scope(p):
                if _is_my_root(root):
                    out.append(character.top_of(p))
        return out

    # By id: a board that is built after another one was deleted gets the same name.
    tops = {t for r in roots for t in _remember(("root", _id(r)), lambda: owners(r))}
    found = [p for p in people if tops & set(p)]
    return found[0] if len(found) == 1 else None


def meant_character():
    """Bones of the character to work on. Asks when that is unclear."""
    people = character.find()
    if len(people) < 2:
        return people[0]
    return selected_character(people) or character.choose(guess=False)


def character_of(target):
    """Bones of the character that wears a blendShape node ("" or "__ALL__": the selected one)."""
    people = character.find()
    if len(people) < 2:
        return people[0]
    bs = target[len(ALL_BS):] if (target or "").startswith(ALL_BS) else target
    if bs and cmds.objExists(bs):
        for p in people:
            with character.unlimited(), character.scope(p):
                if _bs_wearer(bs, set(p), _other_joints()):
                    return p
    return meant_character()


def blendshapes_of(target):
    """The nodes a target of the face page stands for, largest first."""
    if not (target or "").startswith(ALL_BS):
        return [target] if target and cmds.objExists(target) else []
    def of_wearer():
        with character.unlimited(), character.scope(character_of(target)):
            return scene_blendshapes()

    nodes = scene_blendshapes() if target == ALL_BS else _remember(target, of_wearer)
    return sorted(nodes, key=lambda b: len(get_blendshape_targets(b)), reverse=True)


def board_masters(target):
    """Master controls of the face boards that belong to the character of `target`."""
    return owned_by(target, cmds.ls("*.rtRoles", objectsOnly=True, long=True) or [])


def owned_by(target, controls):
    """Those of the generated face `controls` that belong to the character of `target`."""
    if not controls:
        return []

    def find_out():
        if len(character.find()) < 2:
            return controls
        with character.unlimited(), character.scope(character_of(target)):
            return _my_masters(controls)

    bs = target[len(ALL_BS):] if (target or "").startswith(ALL_BS) else target
    if not bs or not cmds.objExists(bs):
        return find_out()  # depends on the selection
    ids = tuple(cmds.ls(controls, uuid=True) or [])
    return _remember((target, tuple(controls), ids), find_out)


def _my_masters(masters):
    roots = {m: next((r for r in _face_roots() if m.startswith(r + "|")), None) for m in masters}
    return [m for m in masters if roots[m] is None or _is_my_root(roots[m])]


def _one_face(fn):
    """Build on one character: the one that wears the given blendShape, else the selected one."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        target = kwargs.get("bs_node", args[0] if args else None)
        if isinstance(target, str):
            person = character_of(target)
        else:
            person = meant_character()
        with character.scope(person):
            return fn(*args, **kwargs)
    return wrapper


def find_head_joint(bs_node=None):
    """Locate the head joint robustly across MMD, VRoid, Mixamo, Unreal, and translated rigs."""
    all_joints = character.scan_joints()

    # 1) Exact match (ignoring namespace)
    exact_names = {
        "head", "atama", "head_jnt", "head_bone", "head_bn", "head_def",
        "j_bip_c_head", "bip001_head", "bip01_head", "mixamorig_head", "tou",
    }
    for j in all_joints:
        if _strip_ns(j).lower() in exact_names:
            return j

    # 2) MMD .namae attribute
    for j in all_joints:
        if cmds.attributeQuery("namae", node=j, exists=True):
            try:
                if (cmds.getAttr(j + ".namae") or "").strip() in ("頭", "头", "Head", "head", "머리"):
                    return j
            except Exception:
                pass

    # 3) Token regex match (excluding headTop / head_end / headset / headband / forehead)
    exclude_re = re.compile(r"(top|end|tip|nub|forehead|phone|band|gear|set|hat|hair|acc)", re.IGNORECASE)
    head_re = re.compile(r"(?:^|[_\-\s])head(?:[_\-\s]?(?:jnt|bone|bn|def|0*1))?$", re.IGNORECASE)
    candidates = []
    for j in all_joints:
        sn = _strip_ns(j)
        if exclude_re.search(sn):
            continue
        if head_re.search(sn) or "頭" in sn or "头" in sn or "머리" in sn:
            candidates.append(j)
    if candidates:
        # Prefer the highest-in-hierarchy (fewest children depth / central X)
        candidates.sort(key=lambda j: (abs(world_pos(j)[0]), j.count("|")))
        return candidates[0]

    # 4) Geometric fallback from blendShape mesh if present
    if bs_node and cmds.objExists(bs_node) and all_joints:
        geos = cmds.blendShape(bs_node, q=True, geometry=True) or []
        if geos:
            try:
                bb = cmds.exactWorldBoundingBox(geos[0])
                mx = (bb[0] + bb[3]) * 0.5
                y_top = bb[4]
                y_min = bb[1]
                # Pick a central joint near the upper 20% of the mesh (typical head position)
                near = [
                    j for j in all_joints
                    if abs(world_pos(j)[0] - mx) < max((bb[3] - bb[0]) * 0.25, 1.0)
                    and y_min <= world_pos(j)[1] <= y_top
                    and not exclude_re.search(_strip_ns(j))
                ]
                if near:
                    target_y = y_top - (y_top - y_min) * 0.10
                    near.sort(key=lambda j: abs(world_pos(j)[1] - target_y))
                    return near[0]
            except Exception:
                pass
    return None


_BROW_JOINT_EXCLUDE = (
    "hair", "bang", "glass", "shadow", "eyelash", "lash", "eyelid", "lid",
    "cheek", "mouth", "lip", "tongue", "teeth", "jaw", "neck", "spine",
    "clavicle", "shoulder", "arm", "leg", "finger", "toe", "skirt", "ribbon",
    "髪", "前髪", "まつ毛", "まぶた", "頬", "口", "舌", "歯", "齿",
)


def _is_brow_joint(sn, namae, orig_name=""):
    low = (sn or "").lower()
    nm = (namae or "").strip()
    orig = (orig_name or "").strip()
    combined = " ".join(x for x in (low, nm.lower(), orig.lower()) if x)
    if not combined:
        return False
    if any(ex in combined for ex in _BROW_JOINT_EXCLUDE):
        return False
    if any(
        tok in combined
        for tok in (
            "brow", "eyebrw", "mayu", "眉", "まゆ", "マユ", "눈썹",
            "meimao", "meitou", "meizhong", "meiwei",
        )
    ):
        return True
    pieces = re.sub(r"([a-z])([A-Z])", r"\1_\2", sn or "").lower()
    if re.search(r"(?:^|[_\-\s])brw(?:[_\-\s\d]|$)", pieces):
        return True
    if re.search(r"(?:^|[_\-\s])eb[_\-\s]?(?:in|mid|out|inner|outer|l|r|left|right|\d)", pieces):
        return True
    return False


def _is_eye_joint(sn, namae):
    low = sn.lower()
    if namae in ("左目", "右目", "両目", "左眼", "右眼", "왼쪽눈", "오른쪽눈"):
        return True
    if low in ("eye_l", "eye_r", "eyes_master", "hidarime", "migime", "ryoume", "lefteye", "righteye",
               "l_eye", "r_eye", "eye_left", "eye_right", "j_adj_l_faceeye", "j_adj_r_faceeye"):
        return True
    if re.search(r"(?:^|_)eye(?:_[lr]|_left|_right|left|right)?$", low):
        return True
    if re.search(r"(?:^|[_\-])(?:left|right|l|r)[_\-]?eye(?:_jnt|_bone)?$", low):
        return True
    return False


def inspect_facial_rig():
    """BlendShapes and facial joints of the active character, else of the whole scene."""
    from . import facial_ai

    bs_nodes = scene_blendshapes() if character.active() else cmds.ls(type="blendShape") or []
    blendshapes = []
    total_morphs = 0
    for bs in bs_nodes:
        targets = get_blendshape_targets(bs)
        info = facial_ai.morph_info(bs) or {}
        categorized = {"Eye": [], "Brow": [], "Mouth": [], "Other": []}
        for t in targets:
            meta = info.get(t, {}) if isinstance(info.get(t), dict) else {}
            jp = meta.get("jp", "")
            panel = facial_ai.PANELS.get(meta.get("panel"), "")
            categorized[classify_morph_name(t, jp_hint=jp, panel_hint=panel)].append(t)
        total_morphs += len(targets)
        blendshapes.append({"node": bs, "targets": targets, "categorized": categorized})
    # Sort largest blendShape first so Face_BS is always picked ahead of small Eyelash/Teeth BS!
    blendshapes.sort(key=lambda b: len(b["targets"]), reverse=True)

    primary_bs = blendshapes[0]["node"] if blendshapes else None
    head = find_head_joint(primary_bs)
    facial_joints = {"eyes": [], "brows": [], "teeth_jaw": [], "tongue": []}
    all_joints = character.scan_joints()

    for j in all_joints:
        sn = _strip_ns(j).lower()
        namae = ""
        orig_name = ""
        if cmds.attributeQuery("namae", node=j, exists=True):
            try:
                namae = cmds.getAttr(j + ".namae") or ""
            except Exception:
                pass
        if cmds.attributeQuery("mmdOrigName", node=j, exists=True):
            try:
                orig_name = cmds.getAttr(j + ".mmdOrigName") or ""
            except Exception:
                pass
        if _is_brow_joint(sn, namae, orig_name):
            facial_joints["brows"].append(j)
        elif _is_eye_joint(sn, namae):
            facial_joints["eyes"].append(j)
        elif sn in ("teethupper", "teethlower", "ue_", "shita_", "jaw", "ago") or "jaw" in sn or any(
            k in namae for k in ("上齿", "下齿", "歯", "顎", "턱", "이빨")
        ):
            facial_joints["teeth_jaw"].append(j)
        elif "tongue" in sn or (sn.startswith("shita") and sn != "shita_") or "舌" in namae or "혀" in namae:
            facial_joints["tongue"].append(j)

    joint_count = sum(len(v) for v in facial_joints.values())
    has_facial = (total_morphs > 0) or (joint_count > 0)

    return {
        "has_facial": has_facial,
        "head_joint": head,
        "blendshapes": blendshapes,
        "total_morphs": total_morphs,
        "facial_joints": facial_joints,
        "total_facial_joints": joint_count,
        "has_gui_board": cmds.objExists("Facial_GUI_grp"),
    }


# ---------------------------------------------------------------------------
# FIXED BlendShape Mixer: Traces Connected Viewport GUI Sliders Automatically!
# ---------------------------------------------------------------------------
def _resolve_writable_driver(bs_node, target):
    """Find the actual writable plug driving `bs_node.target`.

    Returns `(plug_str, scale_multiplier)`:
      - Unconnected blendShape target -> (`bs_node.target`, 1.0)
      - Connected to `Facial_Master_ctrl.<attr>` -> (`Facial_Master_ctrl.<attr>`, 1.0)
      - Connected to Viewport GUI slider (`handle.translateY -> facMap -> master -> bs`)
        -> (`handle.translateX` or `handle.translateY`, rail_length) so setting the Mixer moves BOTH the
           viewport slider AND the blendShape seamlessly!
    """
    plug = "{}.{}".format(bs_node, target)
    if not cmds.objExists(plug):
        return None, 1.0

    cur_plug = plug
    scale = 1.0
    visited = set()

    for _ in range(20):
        if cur_plug in visited:
            break
        visited.add(cur_plug)

        cur_node = cur_plug.split(".")[0]
        cur_type = cmds.nodeType(cur_node)
        if cur_type == "clamp":
            in_c = cmds.listConnections(cur_node + ".inputR", source=True, destination=False, plugs=True) or []
            if in_c:
                cur_plug = in_c[0]
                continue
            break
        if cur_type == "unitConversion":
            in_c = cmds.listConnections(cur_node + ".input", source=True, destination=False, plugs=True) or []
            if in_c:
                cur_plug = in_c[0]
                continue
            break
        # 2D Eye Box closing-sum normalization pass-through (keeps static rail scale intact)
        if cur_type == "multiplyDivide" and cmds.attributeQuery("rtNormPass", node=cur_node, exists=True):
            in_c = cmds.listConnections(cur_node + ".input1X", source=True, destination=False, plugs=True) or []
            if in_c:
                cur_plug = in_c[0]
                continue
            break

        if cur_type=="multiplyDivide" and cur_plug.endswith(".outputX"):
            scale*=cmds.getAttr(cur_node+".input2X")
            cur_plug=cmds.connectionInfo(cur_node+".input1X",sfd=True)
            continue
        if cur_type=="blendWeighted" and cmds.objExists(cur_node+".rtFaceRaw"):
            cur_plug=cmds.connectionInfo(cur_node+".input[0]",sfd=True)
            continue
        conns = cmds.listConnections(cur_plug, source=True, destination=False, plugs=True) or []
        if not conns:
            return cur_plug, scale

        src_plug = conns[0]
        src_node = src_plug.split(".")[0]
        src_type = cmds.nodeType(src_node)

        if src_type=="blendWeighted" and cmds.objExists(src_node+".rtFaceRaw"):
            raw=cmds.connectionInfo(src_node+".input[0]",sfd=True)
            if raw:
                cur_plug=raw
                continue
        # AnimCurve directly on this plug -> this plug IS the writable/keyable plug
        if src_type.startswith("animCurve"):
            return cur_plug, scale

        # UnitConversion -> step through transparently
        if src_type == "unitConversion":
            in_c = cmds.listConnections(src_node + ".input", source=True, destination=False, plugs=True) or []
            if in_c:
                cur_plug = in_c[0]
                continue
            break

        # 2D Eye Box normalization pass-through -> step straight to raw input1X without changing scale
        if src_type == "multiplyDivide" and cmds.attributeQuery("rtNormPass", node=src_node, exists=True):
            in_c = cmds.listConnections(src_node + ".input1X", source=True, destination=False, plugs=True) or []
            if in_c:
                cur_plug = in_c[0]
                continue
            break

        # MultiplyDivide maps either horizontal (X) or legacy vertical (Y) viewport rails to 0..1.
        if src_type == "multiplyDivide":
            op = cmds.getAttr(src_node + ".operation")
            if op == 2:  # Divide
                divisor = cmds.getAttr(src_node + ".input2X")
                if abs(divisor) > 1e-6:
                    scale *= float(divisor)
            elif op == 1:  # Multiply
                mult = cmds.getAttr(src_node + ".input2X")
                if abs(mult) > 1e-6:
                    scale /= float(mult)
            in_c = cmds.listConnections(src_node + ".input1X", source=True, destination=False, plugs=True) or []
            if in_c:
                cur_plug = in_c[0]
                continue
            break

        # Clamp node -> step through inputR
        if src_type == "clamp":
            in_c = cmds.listConnections(src_node + ".inputR", source=True, destination=False, plugs=True) or []
            if in_c:
                cur_plug = in_c[0]
                continue
            break

        # Transform/controller attribute (e.g. Facial_Master_ctrl.mabataki or GUI handle.ty)
        if src_type == "transform":
            cur_plug = src_plug
            continue

        break

    return cur_plug, scale


def set_morph_weight(bs_node, target, value):
    """Set blendShape target weight strictly clamped to [0.0, 1.0] (synced with Viewport GUI)."""
    if not bs_node or not cmds.objExists(bs_node):
        return False
    # Clamp strictly to valid blendShape [0.0, 1.0] range so morphs never blow past max!
    clamped = max(0.0, min(1.0, float(value)))
    try:
        if cmds.getAttr(bs_node + ".envelope") < 0.001 and not cmds.getAttr(bs_node + ".envelope", lock=True):
            cmds.setAttr(bs_node + ".envelope", 1.0)
    except Exception:
        pass

    driver_plug, scale = _resolve_writable_driver(bs_node, target)
    if not driver_plug or not cmds.objExists(driver_plug):
        return False

    try:
        if cmds.getAttr(driver_plug, lock=True):
            return False
        cmds.setAttr(driver_plug, clamped * scale)
        return True
    except Exception as exc:
        cmds.warning("Facial Mixer: could not set {}: {}".format(driver_plug, exc))
        return False


def morph_setter(bs_node, target):
    """Return a fast setter for one morph. The driver chain (bs <- master attr <- slider)
    is resolved once instead of on every slider tick."""
    driver = list(_resolve_writable_driver(bs_node, target))

    def _set(value):
        for attempt in (0, 1):
            plug, scale = driver
            try:
                cmds.setAttr(plug, max(0.0, min(1.0, float(value))) * scale)
                return
            except Exception:
                if attempt:
                    return
                # The face board was built or removed since (also by Ctrl+Z): look the driver up again
                driver[:] = _resolve_writable_driver(bs_node, target)

    return _set


def get_morph_weight(bs_node, target):
    plug = "{}.{}".format(bs_node, target)
    if cmds.objExists(plug):
        try:
            return float(cmds.getAttr(plug))
        except Exception:
            return 0.0
    return 0.0


@undoable
def key_morph(bs_node, target):
    driver_plug, _scale = _resolve_writable_driver(bs_node, target)
    if driver_plug and cmds.objExists(driver_plug):
        cmds.setKeyframe(driver_plug)
        return True
    return False


@undoable
def key_all_morphs(bs_node):
    targets = get_blendshape_targets(bs_node)
    count = 0
    for t in targets:
        if key_morph(bs_node, t):
            count += 1
    return count


@undoable
def reset_all_morphs(bs_node):
    targets = get_blendshape_targets(bs_node)
    count = 0
    for t in targets:
        if set_morph_weight(bs_node, t, 0.0):
            count += 1
    return count


@undoable
def mirror_lr_morphs(bs_node):
    """Swap / mirror Left <-> Right morph weights on a blendShape node."""
    targets = get_blendshape_targets(bs_node)
    tset = set(targets)
    swapped = set()
    count = 0

    for t in targets:
        if t in swapped:
            continue
        partner = None
        if "hidari" in t:
            cand = t.replace("hidari", "migi")
            if cand in tset:
                partner = cand
        elif "migi" in t:
            cand = t.replace("migi", "hidari")
            if cand in tset:
                partner = cand
            else:
                cand2 = t.replace("migi", "")
                if cand2 in tset:
                    partner = cand2
        elif t + "migi" in tset:
            partner = t + "migi"
        elif t.endswith("_L") and (t[:-2] + "_R") in tset:
            partner = t[:-2] + "_R"

        if partner and partner != t and partner not in swapped:
            v1 = get_morph_weight(bs_node, t)
            v2 = get_morph_weight(bs_node, partner)
            set_morph_weight(bs_node, t, v2)
            set_morph_weight(bs_node, partner, v1)
            swapped.add(t)
            swapped.add(partner)
            count += 1
    return count


# ---------------------------------------------------------------------------
# Builder 1: Eye Aim Rig (Standard Eye_L/R + MMD hidarime/migime)
# ---------------------------------------------------------------------------
def _disconnect_rotate(node):
    for ax in ("rotate", "rotateX", "rotateY", "rotateZ"):
        plug = "{}.{}".format(node, ax)
        for src in cmds.listConnections(plug, source=True, destination=False, plugs=True) or []:
            try:
                cmds.disconnectAttr(src, plug)
            except Exception:
                pass


@undoable
@_one_face
@sort_after
def build_eye_aim_rig(aim_distance=30.0, ctrl_size=1.0):
    """Create Eye Aim controls driving Left & Right eye joints with Head/World space blend."""
    info = inspect_facial_rig()
    head = info["head_joint"]
    eyes = info["facial_joints"]["eyes"]

    left_eye = None
    right_eye = None
    unclassified = []
    for j in eyes:
        sn = _strip_ns(j).lower()
        namae = ""
        if cmds.attributeQuery("namae", node=j, exists=True):
            try:
                namae = (cmds.getAttr(j + ".namae") or "").strip()
            except Exception:
                pass
        if (
            sn in ("eye_l", "hidarime", "lefteye", "l_eye", "eye_left", "j_adj_l_faceeye")
            or namae in ("左目", "左眼", "왼쪽눈")
            or re.search(r"(?:^|[_\-])(?:l|left|hidari)(?:[_\-]|$)", sn)
        ):
            left_eye = left_eye or j
        elif (
            sn in ("eye_r", "migime", "righteye", "r_eye", "eye_right", "j_adj_r_faceeye")
            or namae in ("右目", "右眼", "오른쪽눈")
            or re.search(r"(?:^|[_\-])(?:r|right|migi)(?:[_\-]|$)", sn)
        ):
            right_eye = right_eye or j
        else:
            unclassified.append(j)
    # Fallback: distinguish Left (+X) vs Right (-X) by world X if two eye joints exist
    if (not left_eye or not right_eye) and len(eyes) >= 2:
        pair = [j for j in eyes if "master" not in _strip_ns(j).lower() and "ryou" not in _strip_ns(j).lower()]
        if len(pair) >= 2:
            pair.sort(key=lambda j: world_pos(j)[0])
            right_eye = right_eye or pair[0]
            left_eye = left_eye or pair[-1]

    if not left_eye or not right_eye:
        raise RuntimeError(
            "Could not find both Left and Right eye joints (Eye_L/Eye_R or hidarime/migime)."
        )

    # Rebuild instead of stacking: running this twice used to leave the first aim
    # constraints alive (disconnected) and create a second, overlapping eye rig.
    old_roots = _tagged_facial_roots("eye_aim")
    rest = [(0.0,) * 3, (0.0,) * 3]
    for old in old_roots:
        if cmds.attributeQuery("rtEyeRest", node=old, exists=True):
            rest = json.loads(cmds.getAttr(old + ".rtEyeRest"))
        try:
            cmds.delete(old)
        except Exception as exc:
            cmds.warning("Could not remove previous Eye Aim rig '{}': {}".format(old, exc))
    if old_roots:
        # The deleted constraints leave the eyes at their last aimed rotation; return
        # them to rest so the new maintain-offset aim does not bake that rotation in.
        for eye, turn in zip((left_eye, right_eye), rest):
            for ax, value in zip("XYZ", turn):
                plug = "{}.rotate{}".format(eye, ax)
                try:
                    if not cmds.getAttr(plug, lock=True) and not cmds.listConnections(
                        plug, source=True, destination=False
                    ):
                        cmds.setAttr(plug, value)
                except Exception:
                    pass
    rest = [cmds.getAttr(eye + ".rotate")[0] for eye in (left_eye, right_eye)]

    p_l = world_pos(left_eye)
    p_r = world_pos(right_eye)
    mid = [(p_l[0] + p_r[0]) * 0.5, (p_l[1] + p_r[1]) * 0.5, (p_l[2] + p_r[2]) * 0.5]
    unit = char_unit(left_eye)  # aim_distance is given for a 175 cm character
    eye_span = max(dist(p_l, p_r), 3.0 * unit)
    z_aim = mid[2] + max(aim_distance * unit, eye_span * 3.5)

    root_grp = cmds.group(empty=True, name=unique_name("Facial_EyeAim_grp"))
    _mark_facial_control_root(root_grp, "eye_aim")
    cmds.addAttr(root_grp, longName="rtEyeRest", dataType="string")
    cmds.setAttr(root_grp + ".rtEyeRest", json.dumps(rest), type="string")
    cons_grp = cmds.group(empty=True, name=unique_name("Facial_EyeAim_constraints_grp"), parent=root_grp)
    cmds.setAttr(cons_grp + ".visibility", 0)
    set_outliner_color(root_grp, (0.4, 0.9, 1.0))

    half_w = eye_span * 0.95 * ctrl_size
    half_h = eye_span * 0.45 * ctrl_size
    frame_pts = [
        (-half_w, -half_h, 0), (half_w, -half_h, 0),
        (half_w, half_h, 0), (-half_w, half_h, 0), (-half_w, -half_h, 0),
    ]
    master_ctrl = cmds.curve(degree=1, point=frame_pts, name=unique_name("Eyes_Aim_ctrl"))
    set_curve_color(master_ctrl, (1.0, 0.90, 0.20))
    set_curve_width(master_ctrl, 2.2)

    master_off = cmds.group(empty=True, name=unique_name("Eyes_Aim_ctrl_offset"), parent=root_grp)
    cmds.xform(master_off, ws=True, t=[mid[0], mid[1], z_aim])
    master_ctrl = cmds.parent(master_ctrl, master_off, relative=True)[0]

    l_ctrl = make_curve("Circle", normal="Z", radius=eye_span * 0.22 * ctrl_size, name=unique_name("Eye_L_Aim_ctrl"))
    r_ctrl = make_curve("Circle", normal="Z", radius=eye_span * 0.22 * ctrl_size, name=unique_name("Eye_R_Aim_ctrl"))
    set_curve_color(l_ctrl, side_colors.LEFT)
    set_curve_color(r_ctrl, side_colors.RIGHT)
    set_curve_width(l_ctrl, 2.0)
    set_curve_width(r_ctrl, 2.0)

    l_off = cmds.group(empty=True, name=unique_name("Eye_L_Aim_offset"), parent=master_ctrl)
    r_off = cmds.group(empty=True, name=unique_name("Eye_R_Aim_offset"), parent=master_ctrl)
    cmds.xform(l_off, ws=True, t=[p_l[0], p_l[1], z_aim])
    cmds.xform(r_off, ws=True, t=[p_r[0], p_r[1], z_aim])
    l_ctrl = cmds.parent(l_ctrl, l_off, relative=True)[0]
    r_ctrl = cmds.parent(r_ctrl, r_off, relative=True)[0]

    _disconnect_rotate(left_eye)
    _disconnect_rotate(right_eye)

    up_kwargs = (
        {"worldUpType": "objectrotation", "worldUpVector": (0, 1, 0), "worldUpObject": head}
        if head
        else {"worldUpType": "scene"}
    )
    ac_l = cmds.aimConstraint(
        l_ctrl, left_eye, aimVector=(0, 0, 1), upVector=(0, 1, 0), maintainOffset=True, **up_kwargs
    )[0]
    ac_r = cmds.aimConstraint(
        r_ctrl, right_eye, aimVector=(0, 0, 1), upVector=(0, 1, 0), maintainOffset=True, **up_kwargs
    )[0]
    cmds.parent(ac_l, ac_r, cons_grp)

    if head:
        cmds.addAttr(
            master_ctrl,
            longName="FollowHead",
            attributeType="double",
            minValue=0.0,
            maxValue=1.0,
            defaultValue=1.0,
            keyable=True,
        )
        world_loc = cmds.group(empty=True, name=unique_name("Eyes_Aim_worldSpace"), parent=root_grp)
        cmds.xform(world_loc, ws=True, t=[mid[0], mid[1], z_aim])
        pc = cmds.parentConstraint(world_loc, head, master_off, maintainOffset=True)[0]
        w_attrs = cmds.parentConstraint(pc, q=True, weightAliasList=True)
        rev = cmds.createNode("reverse", name=unique_name("Eyes_FollowHead_rev"))
        cmds.connectAttr(master_ctrl + ".FollowHead", rev + ".inputX", force=True)
        cmds.connectAttr(rev + ".outputX", "{}.{}".format(pc, w_attrs[0]), force=True)
        cmds.connectAttr(master_ctrl + ".FollowHead", "{}.{}".format(pc, w_attrs[1]), force=True)
        cmds.parent(pc, cons_grp)

    from .expressions import gaze_controls
    gaze_controls(master_ctrl,l_ctrl,r_ctrl)
    cmds.select(master_ctrl, replace=True)
    return {
        "root_grp": root_grp,
        "master_ctrl": master_ctrl,
        "left_ctrl": l_ctrl,
        "right_ctrl": r_ctrl,
    }


# ---------------------------------------------------------------------------
# Facial controller display-layer management
# ---------------------------------------------------------------------------
def select_facial_control_roots():
    """Select generated facial controller root groups."""
    roots = []
    for node in nodes_with_attr("rtFacialControlRoot"):
        try:
            if cmds.getAttr(node + ".rtFacialControlRoot"):
                roots.append(node)
        except Exception:
            pass
    if roots:
        cmds.select(roots, replace=True)
    else:
        cmds.select(clear=True)
    return len(roots)


def _tagged_facial_roots(role):
    """Generated face groups of this kind that belong to the active character."""
    out = []
    for node in nodes_with_attr("rtFacialControlRoot"):
        try:
            if cmds.getAttr(node + ".rtFacialControlRoot") and get_str_attr(
                node, "rtFacialControlRole"
            ) == role:
                out.append(node)
        except Exception:
            pass
    return [n for n in out if _is_my_root(n)]


def _mark_facial_control_root(root, role):
    """Tag generated roots so rebuild and selection never affect user groups."""
    try:
        if not cmds.attributeQuery("rtFacialControlRoot", node=root, exists=True):
            cmds.addAttr(root, longName="rtFacialControlRoot", attributeType="bool")
        cmds.setAttr(root + ".rtFacialControlRoot", True)
        if not cmds.attributeQuery("rtFacialControlRole", node=root, exists=True):
            cmds.addAttr(root, longName="rtFacialControlRole", dataType="string")
        cmds.setAttr(root + ".rtFacialControlRole", role, type="string")
    except Exception:
        pass


def _safe_morph_attr_name(target, used, node=None):
    """Convert any blendShape alias into a legal, unique Maya attribute name.

    Also avoids names that already exist on `node` (built-in transform attributes such
    as `v`, `t`, `s`, `tx`, `visibility`). Previously a morph called e.g. `v` reused the
    master's visibility attribute and wired it straight into the blendShape.
    """
    base = re.sub(r"[^A-Za-z0-9_]", "_", str(target or "Morph"))
    if not base or not base[0].isalpha():
        base = "m_" + base
    candidate = base
    suffix = 2
    while candidate in used or (
        node is not None and cmds.attributeQuery(candidate, node=node, exists=True)
    ):
        candidate = "{}_{}".format(base, suffix)
        suffix += 1
    used.add(candidate)
    return candidate


def _detach_morph_animation(bs_node, targets):
    """Detach animation curves driving each morph (directly on the blendShape weight or
    on the old viewport slider) so they survive a board build/rebuild.

    Returns {target: (animCurve, scale)} where curve values = weight * scale.
    Without this, building the board overwrote imported VMD facial keys and a rebuild
    deleted every keyed slider together with the old board.
    """
    saved = {}
    for target in targets:
        try:
            driver_plug, scale = _resolve_writable_driver(bs_node, target)
        except Exception:
            continue
        if not driver_plug or not cmds.objExists(driver_plug):
            continue
        srcs = cmds.listConnections(driver_plug, source=True, destination=False, plugs=True) or []
        for src in srcs:
            node = src.split(".")[0]
            if cmds.nodeType(node).startswith("animCurve"):
                try:
                    cmds.disconnectAttr(src, driver_plug)
                    saved[target] = (node, float(scale) if scale else 1.0)
                except Exception:
                    pass
                break
    return saved


def _reattach_morph_animation(curve, old_scale, new_plug, new_scale):
    """Connect a saved animCurve to `new_plug`, rescaling values from old to new units."""
    if not cmds.objExists(curve) or not cmds.objExists(new_plug):
        return False
    factor = float(new_scale) / float(old_scale or 1.0)
    try:
        if abs(factor - 1.0) > 1e-6:
            cmds.scaleKey(curve, valueScale=factor, valuePivot=0.0)
        cmds.connectAttr(curve + ".output", new_plug, force=True)
        return True
    except Exception as exc:
        cmds.warning("Facial: could not restore animation {} -> {}: {}".format(curve, new_plug, exc))
        return False


def _curve_reader(curve):
    """value(time) of an animation curve, or None when it is not driven by time."""
    from maya.api import OpenMayaAnim as oma

    if not cmds.nodeType(curve).startswith("animCurveT"):
        return None
    fn = oma.MFnAnimCurve(om.MSelectionList().add(curve).getDependNode(0))
    unit = om.MTime.uiUnit()
    return lambda t: fn.evaluate(om.MTime(t, unit))


def _plays(curve, sign):
    """Does the curve reach values of this sign (between its keys too)?"""
    if any(v * sign > 1e-5 for v in cmds.keyframe(curve, q=True, valueChange=True) or []):
        return True
    value, times = _curve_reader(curve), cmds.keyframe(curve, q=True) or []
    return bool(value) and any(value(a + (b - a) * k / 8.0) * sign > 1e-5
                               for a, b in zip(times, times[1:]) for k in range(1, 8))


def _split_curve(curve):
    """Two morphs shared one curve, one above and one below zero. `curve` keeps what is above, the returned copy gets
    what is below, each with zero in between. The shape of the kept parts does not change."""
    value, times = _curve_reader(curve), cmds.keyframe(curve, q=True) or []
    if value is None:
        return None
    crossings = []
    for a, b in zip(times, times[1:]):
        steps = [t for t in (a + (b - a) * k / 24.0 for k in range(25)) if abs(value(t)) > 1e-9]
        for lo, hi in zip(steps, steps[1:]):
            if value(lo) * value(hi) < 0:
                for _ in range(40):
                    mid = (lo + hi) * 0.5
                    lo, hi = (mid, hi) if value(lo) * value(mid) > 0 else (lo, mid)
                crossings.append((lo + hi) * 0.5)
    for t in crossings:
        cmds.setKeyframe(curve, insert=True, time=(t, t))
    cmds.keyTangent(curve, lock=False)
    times = cmds.keyframe(curve, q=True) or []
    spots = [value(t) for t in times]
    middles = [value((a + b) * 0.5) for a, b in zip(times, times[1:])]
    shapes = list(zip(cmds.keyTangent(curve, q=True, inTangentType=True), cmds.keyTangent(
        curve, q=True, outTangentType=True)))
    for i, (into, out) in enumerate(shapes):
        # the slope of a smooth key depends on its neighbours, which are going to change
        how = {}
        if not into.startswith("step"):
            how["inTangentType"] = "fixed"
        if not out.startswith("step"):
            how["outTangentType"] = "fixed"
        if how:
            cmds.keyTangent(curve, index=(i, i), **how)
    below = cmds.duplicate(curve)[0]
    for node, sign in ((curve, 1), (below, -1)):
        for i, v in enumerate(spots):
            if v * sign < 1e-7:
                cmds.keyframe(node, index=(i, i), valueChange=0.0, absolute=True)
        for i, v in enumerate(middles):
            if v * sign < 1e-7:
                if not shapes[i][1].startswith("step"):
                    cmds.keyTangent(node, index=(i, i), outTangentType="flat")
                cmds.keyTangent(node, index=(i + 1, i + 1), inTangentType="flat")
    return below


# ---------------------------------------------------------------------------
# Builder 2: UNREAL-INSPIRED HORIZONTAL FACIAL CONTROL BOARD
# ---------------------------------------------------------------------------
def _estimate_head_frame(bs_nodes, head_joint):
    """Robustly estimate (head_pos, shoulder_y, char_height) for any model scale or rig layout.

    Handles full-body MMD rigs, 1.6m VRoid/Unity rigs, head-only meshes, translated rigs,
    and scenes with stray distant physics/camera joints.
    """
    # Collect deformed geometry bounding boxes across the target blendShape node(s)
    mesh_bb = None
    for bs in (bs_nodes or []):
        if not bs or not cmds.objExists(bs):
            continue
        for geo in cmds.blendShape(bs, q=True, geometry=True) or []:
            try:
                bb = cmds.exactWorldBoundingBox(geo)
                if mesh_bb is None:
                    mesh_bb = list(bb)
                else:
                    mesh_bb[0] = min(mesh_bb[0], bb[0])
                    mesh_bb[1] = min(mesh_bb[1], bb[1])
                    mesh_bb[2] = min(mesh_bb[2], bb[2])
                    mesh_bb[3] = max(mesh_bb[3], bb[3])
                    mesh_bb[4] = max(mesh_bb[4], bb[4])
                    mesh_bb[5] = max(mesh_bb[5], bb[5])
            except Exception:
                pass

    # Filter joints for height estimation (ignore extreme outliers far outside mesh bounds)
    all_joints = cmds.ls(type="joint", long=True) or []
    if head_joint and cmds.objExists(head_joint):
        # Only this character's skeleton: other characters / props must not change the size.
        head_long = cmds.ls(head_joint, long=True)[0]
        top = top_joint_ancestor(head_long) or head_long
        all_joints = [top] + (cmds.listRelatives(top, allDescendents=True, type="joint", fullPath=True) or [])
    j_ys = [world_pos(j)[1] for j in all_joints]
    joint_h = (max(j_ys) - min(j_ys)) if len(j_ys) >= 2 else None
    bounds = skeleton_bounds(head_joint) if head_joint and cmds.objExists(head_joint) else None
    if bounds and joint_h is not None:
        joint_h = bounds[1][1] - bounds[1][0]  # without weapon / vine bones
    # Legs tell a full body from a head bust. The mesh outline cannot: a body with its
    # arms out is as wide as it is tall, and a separate face mesh looks like a bust.
    has_body = any(k in _strip_ns(j).lower() for j in all_joints
                   for k in ("knee", "hiza", "ashi", "leg", "calf", "thigh", "foot", "ankle"))
    if mesh_bb is not None:
        mesh_h = max(mesh_bb[4] - mesh_bb[1], 1e-4)
        # If stray joints blow joint_h far past the mesh, trust mesh_h
        if joint_h is None or (not has_body and joint_h > mesh_h * 2.5):
            joint_h = mesh_h

    if head_joint and cmds.objExists(head_joint):
        head_pos = list(world_pos(head_joint))
    elif mesh_bb is not None:
        # Head-only or jointless mesh: place head center in upper region of mesh
        mesh_h = max(mesh_bb[4] - mesh_bb[1], 1e-4)
        mesh_w = max(mesh_bb[3] - mesh_bb[0], 1e-4)
        is_head_only = (mesh_h / max(mesh_w, 1e-4)) < 2.2
        hy = (mesh_bb[1] + mesh_bb[4]) * 0.5 if is_head_only else (mesh_bb[4] - mesh_h * 0.08)
        head_pos = [(mesh_bb[0] + mesh_bb[3]) * 0.5, hy, (mesh_bb[2] + mesh_bb[5]) * 0.5]
    else:
        head_pos = [0.0, 148.0, 0.0]

    # Estimate character height H cleanly (or derive equivalent H from head-only mesh!)
    H = joint_h
    if mesh_bb is not None:
        mesh_h = max(mesh_bb[4] - mesh_bb[1], 1e-4)
        mesh_w = max(mesh_bb[3] - mesh_bb[0], 1e-4)
        if not all_joints or (not has_body and H is not None and H < mesh_h * 1.15 and (mesh_h / max(mesh_w, 1e-4)) < 2.2):
            # Head-only bust mesh -> equivalent full character height is ~5.5x head height
            H = mesh_h * 5.5
    if not H or H < 1e-4:
        H = max(abs(head_pos[1]) * 1.08, 1e-3)

    shoulder_y = head_pos[1] - 0.10 * H
    for j in all_joints:
        sn = _strip_ns(j).lower()
        if any(k in sn for k in ("upperarm", "clavicle", "shoulder", "ude", "kata")):
            jy = world_pos(j)[1]
            if head_pos[1] - 0.25 * H <= jy <= head_pos[1]:
                shoulder_y = max(shoulder_y, jy)
    return head_pos, shoulder_y, H


def _prioritize_facial_targets(targets, max_sliders, classify_fn=None):
    """Keep anatomical Brow/Eye/Mouth/Nose/Teeth morphs ahead of Other when capping sliders."""
    limit = max(1, int(max_sliders))
    if len(targets) <= limit:
        return list(targets)
    fn = classify_fn or classify_morph_name
    primary = []
    other = []
    for t in targets:
        if fn(t) != "Other":
            primary.append(t)
        else:
            other.append(t)
    return (primary + other)[:limit]


def _is_joint_translate_free(joint):
    """Return True if at least one translate axis on `joint` can be driven safely."""
    if not joint or not cmds.objExists(joint):
        return False
    free_axes = 0
    for ax in "XYZ":
        plug = "{}.translate{}".format(joint, ax)
        try:
            if cmds.getAttr(plug, lock=True):
                continue
            srcs = cmds.listConnections(plug, source=True, destination=False) or []
            blocked = False
            for src in srcs:
                if cmds.attributeQuery("rtFaceBoardJointBrow", node=src, exists=True):
                    continue
                if cmds.attributeQuery("rtFaceBoardUtil", node=src, exists=True):
                    continue
                blocked = True
                break
            if not blocked:
                free_axes += 1
        except Exception:
            continue
    return free_axes > 0


def _parent_local_up_delta(joint, travel):
    """Return local-space displacement on `joint` corresponding to world +Y * `travel`."""
    try:
        parents = cmds.listRelatives(joint, parent=True, fullPath=True) or []
        if parents and cmds.objExists(parents[0]):
            inv = om.MMatrix(cmds.getAttr(parents[0] + ".worldInverseMatrix[0]"))
            vec = om.MVector(0.0, float(travel), 0.0) * inv
            if vec.length() > 1e-8:
                return (float(vec.x), float(vec.y), float(vec.z))
    except Exception:
        pass
    return (0.0, float(travel), 0.0)


def _joint_rest_translate(joint):
    """Read or initialize persistent rest local translate on a brow joint."""
    if cmds.attributeQuery("rtBrowRestTranslate", node=joint, exists=True):
        try:
            rest = cmds.getAttr(joint + ".rtBrowRestTranslate")[0]
            return (float(rest[0]), float(rest[1]), float(rest[2]))
        except Exception:
            pass
    cur = cmds.getAttr(joint + ".translate")[0]
    rest = (float(cur[0]), float(cur[1]), float(cur[2]))
    try:
        cmds.addAttr(joint, longName="rtBrowRestTranslate", attributeType="double3")
        for sub in ("X", "Y", "Z"):
            cmds.addAttr(joint, longName="rtBrowRestTranslate" + sub, attributeType="double", parent="rtBrowRestTranslate")
        cmds.setAttr(joint + ".rtBrowRestTranslate", rest[0], rest[1], rest[2], type="double3")
    except Exception:
        pass
    return rest


def _detect_board_screen_left(eye_joints, default="R"):
    """Match Face Board viewer left/right to the actual character face in Maya front view.

    When a character faces +Z (Maya standard), character Left (+X) appears on screen right
    and character Right (-X) appears on screen left -> returns 'R'.
    If eye joints are mirrored (character facing -Z, Left at -X), returns 'L'.
    """
    eye_l_pos = None
    eye_r_pos = None
    for ej in eye_joints or ():
        if not cmds.objExists(ej):
            continue
        sn = _strip_ns(ej).lower()
        nm = ""
        if cmds.attributeQuery("namae", node=ej, exists=True):
            try:
                nm = (cmds.getAttr(ej + ".namae") or "").strip()
            except Exception:
                pass
        if nm in ("左目", "左眼", "왼쪽눈") or re.search(r"(?:^|[_\-])(?:l|left|hidari)(?:[_\-]|$)", sn) or sn.endswith("_l"):
            eye_l_pos = eye_l_pos or world_pos(ej)
        elif nm in ("右目", "右眼", "오른쪽눈") or re.search(r"(?:^|[_\-])(?:r|right|migi)(?:[_\-]|$)", sn) or sn.endswith("_r"):
            eye_r_pos = eye_r_pos or world_pos(ej)
    if eye_l_pos and eye_r_pos and abs(eye_l_pos[0] - eye_r_pos[0]) > 1e-4:
        return "R" if eye_l_pos[0] > eye_r_pos[0] else "L"
    return default


def _collect_brow_joint_specs(brow_joints, head_joint, head_pos, eye_joints, char_h):
    """Classify detected brow joints into anatomical (side, zone) specs with scale-aware travel."""
    from . import brow_layout

    if not brow_joints:
        return []

    raw_candidates = [j for j in brow_joints if _is_joint_translate_free(j)]
    if not raw_candidates:
        return []

    def _is_end_tip(j):
        sn = _strip_ns(j).lower()
        nm = ""
        if cmds.attributeQuery("namae", node=j, exists=True):
            try:
                nm = (cmds.getAttr(j + ".namae") or "").strip()
            except Exception:
                pass
        if nm.endswith("先"):
            return True
        if re.search(r"(?:^|[_\-])(?:end|tip|nub)(?:[_\-]?[lr])?$", sn):
            return True
        return False

    non_tips = [j for j in raw_candidates if not _is_end_tip(j)]
    candidates = non_tips if non_tips else raw_candidates

    # Determine character facing so geometric Left/Right matches anatomical L/R
    left_sign = 1.0
    eye_l_pos = None
    eye_r_pos = None
    for ej in eye_joints or ():
        if not cmds.objExists(ej):
            continue
        sn = _strip_ns(ej).lower()
        nm = ""
        if cmds.attributeQuery("namae", node=ej, exists=True):
            try:
                nm = (cmds.getAttr(ej + ".namae") or "").strip()
            except Exception:
                pass
        if nm in ("左目", "左眼", "왼쪽눈") or re.search(r"(?:^|[_\-])(?:l|left|hidari)(?:[_\-]|$)", sn) or sn.endswith("_l"):
            eye_l_pos = eye_l_pos or world_pos(ej)
        elif nm in ("右目", "右眼", "오른쪽눈") or re.search(r"(?:^|[_\-])(?:r|right|migi)(?:[_\-]|$)", sn) or sn.endswith("_r"):
            eye_r_pos = eye_r_pos or world_pos(ej)
    if eye_l_pos and eye_r_pos and abs(eye_l_pos[0] - eye_r_pos[0]) > 1e-4:
        left_sign = 1.0 if eye_l_pos[0] > eye_r_pos[0] else -1.0

    # Compute scale-proportional vertical brow travel
    H = max(float(char_h or 150.0), 1.0)
    if eye_l_pos and eye_r_pos:
        eye_span = dist(eye_l_pos, eye_r_pos)
        travel = max(eye_span * 0.22, H * 0.006)
    else:
        xs = [world_pos(j)[0] for j in candidates]
        brow_span = (max(xs) - min(xs)) if len(xs) >= 2 else 0.0
        travel = max(brow_span * 0.14, H * 0.009)

    cand_set = set(candidates)

    def _has_brow_ancestor(j):
        cur = j
        while True:
            pars = cmds.listRelatives(cur, parent=True, fullPath=True) or []
            if not pars:
                return False
            p = pars[0]
            if p in cand_set:
                return True
            cur = p

    def _has_brow_descendant(j):
        for other in candidates:
            if other != j and other.startswith(j + "|"):
                return True
        return False

    tol = max(H * 0.003, 1e-3)
    parsed = []
    for j in candidates:
        sn = _strip_ns(j)
        nm = ""
        orig = ""
        if cmds.attributeQuery("namae", node=j, exists=True):
            try:
                nm = (cmds.getAttr(j + ".namae") or "").strip()
            except Exception:
                pass
        if cmds.attributeQuery("mmdOrigName", node=j, exists=True):
            try:
                orig = (cmds.getAttr(j + ".mmdOrigName") or "").strip()
            except Exception:
                pass
        fields = [brow_layout._parts(s) for s in (nm, orig, sn)]
        side = next((v[0] for v in fields if v[0]), "")
        zone = next((v[1] for v in fields if v[1]), "")
        pos = world_pos(j)
        dx = (pos[0] - head_pos[0]) * left_sign
        if not side:
            if dx > tol:
                side = "L"
            elif dx < -tol:
                side = "R"
            else:
                side = "C"
        parsed.append({
            "joint": j,
            "short": sn,
            "namae": nm,
            "side": side,
            "zone": zone,
            "abs_dx": abs(pos[0] - head_pos[0]),
            "is_top": not _has_brow_ancestor(j),
            "has_brow_child": _has_brow_descendant(j),
        })

    # Assign zones cleanly per side (respect explicit names, then sort geometrically Inner -> Mid -> Outer)
    for side in ("L", "R"):
        group = [item for item in parsed if item["side"] == side]
        if not group:
            continue
        taken = set()
        # Explicit zones first (first-come by inner-to-outer order if duplicates)
        for item in sorted(group, key=lambda it: it["abs_dx"]):
            if item["zone"] and item["zone"] not in taken:
                taken.add(item["zone"])
            elif item["zone"]:
                item["zone"] = ""
        # Parent brow root owning child brow segments -> Whole
        for item in group:
            if not item["zone"] and item["has_brow_child"] and "Whole" not in taken:
                item["zone"] = "Whole"
                taken.add("Whole")
        unassigned = sorted([item for item in group if not item["zone"]], key=lambda it: it["abs_dx"])
        if len(unassigned) == 1 and not taken:
            unassigned[0]["zone"] = "Whole"
            taken.add("Whole")
        elif unassigned:
            free_zones = [z for z in ("Inner", "Mid", "Outer") if z not in taken]
            if len(unassigned) == 2 and set(free_zones) >= {"Inner", "Outer"}:
                pick_order = ["Inner", "Outer"]
            else:
                pick_order = free_zones
            for item in unassigned:
                if pick_order:
                    z = pick_order.pop(0)
                    item["zone"] = z
                    taken.add(z)
                elif "Whole" not in taken:
                    item["zone"] = "Whole"
                    taken.add("Whole")
                else:
                    item["zone"] = "Extra"

    center_group = [item for item in parsed if item["side"] == "C"]
    center_taken = set()
    for item in center_group:
        if item["zone"] and item["zone"] not in center_taken:
            center_taken.add(item["zone"])
        elif "Whole" not in center_taken:
            item["zone"] = "Whole"
            center_taken.add("Whole")
        else:
            item["zone"] = "Extra"

    for item in parsed:
        item["up_delta"] = _parent_local_up_delta(item["joint"], travel)
        item["rest_translate"] = _joint_rest_translate(item["joint"])

    return parsed


def _build_joint_brow_channels(specs, face_board_mod):
    """Create non-destructive DG drivers for brow joints and return Face Board channel definitions."""
    from . import brow_layout

    if not specs:
        return [], {}, {}, {}, {}, [], {}

    jb_targets = []
    jb_sources = {}
    jb_roles = {}
    jb_labels = {}
    jb_meta = {}
    jb_range_nodes = []
    jb_joint_map = {}

    joint_pma = {}  # joint -> (pma_pos, pma_neg, pos_idx, neg_idx)

    def _tag_jb(node, is_final=False):
        face_board_mod._tag_util(node)
        if is_final:
            try:
                if not cmds.attributeQuery(face_board_mod._JOINT_BROW_UTIL_TAG, node=node, exists=True):
                    cmds.addAttr(node, longName=face_board_mod._JOINT_BROW_UTIL_TAG, attributeType="bool", defaultValue=True)
            except Exception:
                pass
        return node

    extra_idx = 0
    for spec in specs:
        j = spec["joint"]
        side = spec["side"]
        zone = spec["zone"]
        suffix = ("_" + side) if side in ("L", "R") else ""
        base_tag = re.sub(r"[^A-Za-z0-9_]", "_", spec["short"] or "Brow")

        pma_pos = _tag_jb(cmds.createNode("plusMinusAverage", name=unique_name("facJntBrowPos_" + base_tag)))
        pma_neg = _tag_jb(cmds.createNode("plusMinusAverage", name=unique_name("facJntBrowNeg_" + base_tag)))
        cmds.setAttr(pma_pos + ".input1D[0]", 0.0)
        cmds.setAttr(pma_neg + ".input1D[0]", 0.0)

        pma_net = _tag_jb(cmds.createNode("plusMinusAverage", name=unique_name("facJntBrowNet_" + base_tag)))
        cmds.setAttr(pma_net + ".operation", 2)  # Subtract
        cmds.connectAttr(pma_pos + ".output1D", pma_net + ".input1D[0]", force=True)
        cmds.connectAttr(pma_neg + ".output1D", pma_net + ".input1D[1]", force=True)

        md_range = _tag_jb(cmds.createNode("multiplyDivide", name=unique_name("facJntBrowRng_" + base_tag)))
        cmds.setAttr(md_range + ".operation", 1)
        cmds.connectAttr(pma_net + ".output1D", md_range + ".input1X", force=True)
        cmds.setAttr(md_range + ".input2X", 1.0)
        jb_range_nodes.append(md_range)

        ux, uy, uz = spec["up_delta"]
        md_vec = _tag_jb(cmds.createNode("multiplyDivide", name=unique_name("facJntBrowVec_" + base_tag)))
        cmds.setAttr(md_vec + ".operation", 1)
        for ax in "XYZ":
            cmds.connectAttr(md_range + ".outputX", md_vec + ".input1" + ax, force=True)
        cmds.setAttr(md_vec + ".input2", ux, uy, uz, type="double3")

        rx, ry, rz = spec["rest_translate"]
        pma_final = _tag_jb(cmds.createNode("plusMinusAverage", name=unique_name("facJntBrowOut_" + base_tag)), is_final=True)
        cmds.setAttr(pma_final + ".operation", 1)
        cmds.setAttr(pma_final + ".input3D[0]", rx, ry, rz, type="double3")
        cmds.connectAttr(md_vec + ".output", pma_final + ".input3D[1]", force=True)

        for ax, comp in (("X", "x"), ("Y", "y"), ("Z", "z")):
            dst_plug = "{}.translate{}".format(j, ax)
            try:
                if not cmds.getAttr(dst_plug, lock=True):
                    cmds.connectAttr("{}.output3D{}".format(pma_final, comp), dst_plug, force=True)
            except Exception as exc:
                cmds.warning("Face Board: could not drive brow joint '{}.translate{}': {}".format(j, ax, exc))

        joint_pma[j] = [pma_pos, pma_neg, 1, 1]

        j_disp = spec["short"] + ((" (" + spec["namae"] + ")") if spec["namae"] and spec["namae"] != spec["short"] else "")
        if zone in ("Inner", "Mid", "Outer"):
            t_up = "JntBrow{}Up{}".format(zone, suffix)
            t_dn = "JntBrow{}Down{}".format(zone, suffix)
            r_up = "Brow{}Up{}".format(zone, suffix)
            r_dn = "Brow{}Down{}".format(zone, suffix)
            l_up = brow_layout.LABEL[zone].title() + "Up" + suffix
            l_dn = brow_layout.LABEL[zone].title() + "Dn" + suffix
        elif zone == "Whole":
            t_up = "JntBrowUp" + suffix
            t_dn = "JntBrowDown" + suffix
            r_up = "BrowUp" + suffix
            r_dn = "BrowDown" + suffix
            l_up = "BrowUp" + suffix
            l_dn = "BrowDn" + suffix
        else:
            extra_idx += 1
            t_up = "JntBrowExtra{}Up{}".format(extra_idx, suffix)
            t_dn = "JntBrowExtra{}Down{}".format(extra_idx, suffix)
            r_up = "BrowExtra" + suffix
            r_dn = "BrowExtra" + suffix
            l_up = (spec["short"][:8] + "Up" + suffix)
            l_dn = (spec["short"][:8] + "Dn" + suffix)

        for key, role, lbl, pma_node, dir_tag in (
            (t_up, r_up, l_up, pma_pos, "Up"),
            (t_dn, r_dn, l_dn, pma_neg, "Down"),
        ):
            jb_targets.append(key)
            jb_sources[key] = [(pma_node, "input1D[0]")]
            jb_roles[key] = role
            jb_labels[key] = lbl
            jb_meta[key] = {"jp": spec["namae"] or spec["short"], "panel": 1}
            jb_joint_map[key] = "{} [Joint {}]".format(j_disp, dir_tag)

    # Global BOTH Up/Down driving all top-level brow joints when >=2 top-level brow joints exist
    top_specs = [s for s in specs if s["is_top"]]
    if len(top_specs) >= 2 and "BrowUp" not in jb_roles.values() and "BrowDown" not in jb_roles.values():
        up_srcs, dn_srcs = [], []
        for s in top_specs:
            pma_pos, pma_neg, pos_i, neg_i = joint_pma[s["joint"]]
            cmds.setAttr("{}.input1D[{}]".format(pma_pos, pos_i), 0.0)
            cmds.setAttr("{}.input1D[{}]".format(pma_neg, neg_i), 0.0)
            up_srcs.append((pma_pos, "input1D[{}]".format(pos_i)))
            dn_srcs.append((pma_neg, "input1D[{}]".format(neg_i)))
            joint_pma[s["joint"]][2] = pos_i + 1
            joint_pma[s["joint"]][3] = neg_i + 1
        for key, role, lbl, srcs, dir_tag in (
            ("JntBrowUp", "BrowUp", "BrowUp", up_srcs, "Up"),
            ("JntBrowDown", "BrowDown", "BrowDn", dn_srcs, "Down"),
        ):
            jb_targets.append(key)
            jb_sources[key] = srcs
            jb_roles[key] = role
            jb_labels[key] = lbl
            jb_meta[key] = {"jp": "Both Brows", "panel": 1}
            jb_joint_map[key] = "All Brow Joints [{}]".format(dir_tag)

    # Multi-segment brow rigs (Inner + Outer) get composite emotion sliders too (Angry / Sad / Serious / Joy)
    seg_specs = [
        s for s in specs
        if s["zone"] in ("Inner", "Mid", "Outer")
        and not any(
            o["joint"] != s["joint"]
            and s["joint"].startswith(o["joint"] + "|")
            and o["zone"] in ("Inner", "Mid", "Outer")
            for o in specs
        )
    ]
    seg_zones = {s["zone"] for s in seg_specs}
    if {"Inner", "Outer"} <= seg_zones:
        emo_recipes = (
            ("JntBrowAngry", "BrowAngry", "Angry", {"Inner": -0.85, "Mid": -0.30, "Outer": 0.35}),
            ("JntBrowSad", "BrowSad", "Sad", {"Inner": 0.80, "Mid": 0.20, "Outer": -0.50}),
            ("JntBrowSerious", "BrowSerious", "Serious", {"Inner": -0.60, "Mid": -0.45, "Outer": -0.25}),
            ("JntBrowJoy", "BrowJoy", "Joy", {"Inner": 0.45, "Mid": 0.65, "Outer": 0.25}),
        )
        for key, role, lbl, weights in emo_recipes:
            emo_srcs = []
            for s in seg_specs:
                w = weights.get(s["zone"], 0.0)
                if abs(w) < 1e-6:
                    continue
                md = _tag_jb(cmds.createNode("multiplyDivide", name=unique_name("facJntBrowEmo_" + lbl)))
                cmds.setAttr(md + ".operation", 1)
                cmds.setAttr(md + ".input2X", abs(w))
                pma_pos, pma_neg, pos_i, neg_i = joint_pma[s["joint"]]
                if w > 0:
                    cmds.connectAttr(md + ".outputX", "{}.input1D[{}]".format(pma_pos, pos_i), force=True)
                    joint_pma[s["joint"]][2] = pos_i + 1
                else:
                    cmds.connectAttr(md + ".outputX", "{}.input1D[{}]".format(pma_neg, neg_i), force=True)
                    joint_pma[s["joint"]][3] = neg_i + 1
                emo_srcs.append((md, "input1X"))
            if emo_srcs:
                jb_targets.append(key)
                jb_sources[key] = emo_srcs
                jb_roles[key] = role
                jb_labels[key] = lbl
                jb_meta[key] = {"jp": lbl, "panel": 1}
                jb_joint_map[key] = "Brow {} [Joint Combo]".format(lbl)

    return jb_targets, jb_sources, jb_roles, jb_labels, jb_meta, jb_range_nodes, jb_joint_map


@undoable
@_one_face
@sort_after
def build_facial_gui_board(
    bs_node,
    max_sliders=0,
    follow_head=True,
    show_hud_annotations=False,
    rebuild_existing=True,
    placement="right_head",
    board_scale=1.0,
    sync_other_blendshapes=True,
    ai_plan="auto",
):
    """Build the transparent pure-curve anatomical Human-Head Face Board.

    `max_sliders`: 0 = every morph of the face gets a control.
    `ai_plan`: "auto" uses the AI layout saved on the blendShape node (facial_ai), a dict uses
    that plan, None ignores any plan and guesses from morph names.

    Supports:
      - `bs_node == "__ALL__"`: merges all BlendShape nodes in the scene onto one board.
      - `sync_other_blendshapes=True`: same-name morphs on secondary BlendShape nodes
        (e.g. Eyelash_BS, Teeth_BS, Brow_BS) are driven automatically from the same knob,
        and brow-only secondary BlendShape nodes are auto-included when the primary BS has no brows.
      - Automatic eyebrow-joint binding when no eyebrow morphs exist on the blendShape(s).
      - Preserves current weights and existing VMD/slider animation curves across rebuilds.
    """
    from . import face_board
    from . import face_scene
    from . import facial_ai

    face_scene.forget()  # a morph may have been sculpted since the last look
    all_bs = scene_blendshapes()
    merge_all = (bs_node or "").startswith(ALL_BS)
    scene_info = inspect_facial_rig()
    brow_joints_scene = scene_info["facial_joints"]["brows"]
    eye_joints_scene = scene_info["facial_joints"]["eyes"]

    if merge_all:
        if all_bs:
            # Sort largest first so the primary face mesh leads
            all_bs.sort(key=lambda b: len(get_blendshape_targets(b)), reverse=True)
            primary_bs = all_bs[0]
            target_sources = {}  # target_name -> list of (bs, target)
            targets = []
            for b in all_bs:
                for t in get_blendshape_targets(b):
                    if t not in target_sources:
                        target_sources[t] = []
                        targets.append(t)
                    target_sources[t].append((b, t))
            active_bs_list = list(all_bs)
            board_label = "ALL_BS ({})".format(len(all_bs))
        elif brow_joints_scene:
            primary_bs = None
            target_sources = {}
            targets = []
            active_bs_list = []
            board_label = "JOINTS"
        else:
            raise RuntimeError("No BlendShape nodes or brow joints found in the scene.")
    else:
        if bs_node and cmds.objExists(bs_node):
            primary_bs = bs_node
            targets = get_blendshape_targets(bs_node)
            if not targets and not brow_joints_scene:
                raise RuntimeError("BlendShape '{}' has no targets.".format(bs_node))
            target_sources = {t: [(bs_node, t)] for t in targets}
            active_bs_list = [bs_node]
            if sync_other_blendshapes:
                # Auto-link matching morph names on secondary BlendShape nodes (eyelashes, teeth, brows)
                norm_lookup = {}
                for t in targets:
                    norm_lookup.setdefault(t.lower(), t)
                for other_bs in all_bs:
                    if other_bs == bs_node:
                        continue
                    for ot in get_blendshape_targets(other_bs):
                        matched = norm_lookup.get(ot.lower())
                        if matched:
                            target_sources[matched].append((other_bs, ot))
                            if other_bs not in active_bs_list:
                                active_bs_list.append(other_bs)
                # If the primary BS has no brow morphs, auto-include brow morphs from secondary BS nodes
                prim_meta = {}
                for b in active_bs_list:
                    for tk, mv in (facial_ai.morph_info(b) or {}).items():
                        if tk not in prim_meta and isinstance(mv, dict):
                            prim_meta[tk] = mv
                has_brow_in_primary = any(
                    infer_morph_region(
                        t,
                        jp_hint=prim_meta.get(t, {}).get("jp", ""),
                        panel_hint=facial_ai.PANELS.get(
                            prim_meta.get(t, {}).get("panel"), prim_meta.get(t, {}).get("panel", "")
                        ),
                    ) == "Brow"
                    for t in targets
                )
                if not has_brow_in_primary:
                    for other_bs in all_bs:
                        if other_bs == bs_node:
                            continue
                        o_info = facial_ai.morph_info(other_bs) or {}
                        for ot in get_blendshape_targets(other_bs):
                            if ot in target_sources:
                                continue
                            ometa = o_info.get(ot, {}) if isinstance(o_info.get(ot), dict) else {}
                            ojp = ometa.get("jp", "")
                            opanel = facial_ai.PANELS.get(ometa.get("panel"), ometa.get("panel", ""))
                            if infer_morph_region(ot, jp_hint=ojp, panel_hint=opanel) == "Brow":
                                targets.append(ot)
                                target_sources[ot] = [(other_bs, ot)]
                                if other_bs not in active_bs_list:
                                    active_bs_list.append(other_bs)
            board_label = short_name(bs_node)
        elif brow_joints_scene:
            primary_bs = None
            target_sources = {}
            targets = []
            active_bs_list = []
            board_label = "JOINTS"
        else:
            raise RuntimeError("No BlendShape node selected or found.")

    if not targets and not brow_joints_scene:
        raise RuntimeError("No BlendShape targets or brow joints found in the scene.")

    # Ensure every target blendShape has envelope enabled
    for b in active_bs_list:
        try:
            if cmds.getAttr(b + ".envelope") < 0.001 and not cmds.getAttr(b + ".envelope", lock=True):
                cmds.setAttr(b + ".envelope", 1.0)
        except Exception:
            pass

    extra={}
    extra_plugs={}
    board_offset=None
    joint_brow_snapshot = {}
    saved_joint_anim = {}
    old_master=_my_masters(sorted(set(cmds.ls("*.rtRoles","*.JawInput","*.BothBlink",objectsOnly=True,long=True) or [])))
    from .expressions import Marks
    marks=Marks()
    if rebuild_existing and len(old_master)==1:
        marks=Marks(old_master[0],active_bs_list)
        board_offset=[cmds.getAttr(old_master[0]+"."+channel)[0] for channel in ("translate","rotate")]
        for k in ("LipNormalize","BothBlink","JawInput","JawGain","FaceSymmetry","BrowJointRange"):
            plug=old_master[0]+"."+k
            if cmds.objExists(plug):
                plug,scale=_resolve_writable_driver(old_master[0],k)
                src=cmds.connectionInfo(plug,sfd=True)
                extra[k]=(cmds.getAttr(plug)/scale,src,scale)
                extra_plugs[plug]=k
                if src and cmds.nodeType(src.split(".")[0]).startswith("animCurve"):
                    cmds.disconnectAttr(src,plug)
        if cmds.attributeQuery("rtJointBrowAttrs", node=old_master[0], exists=True):
            try:
                old_jb = json.loads(cmds.getAttr(old_master[0] + ".rtJointBrowAttrs") or "{}")
            except ValueError:
                old_jb = {}
            # Resolve all joint-brow drivers first so shared bipolar plugs keep Up (+scale) as curve owner
            jb_resolved = []
            for jb_key, jb_attr in old_jb.items():
                if not cmds.objExists(old_master[0] + "." + jb_attr):
                    continue
                try:
                    drv, sc = _resolve_writable_driver(old_master[0], jb_attr)
                except Exception:
                    drv, sc = None, 1.0
                jb_resolved.append((jb_key, jb_attr, drv, sc))
            # Process positive-scale channels before negative-scale ones on shared bipolar plugs
            jb_resolved.sort(key=lambda item: (0 if (item[3] or 0) >= 0 else 1, item[0]))
            detached_jb_plugs = set()
            for jb_key, jb_attr, drv, sc in jb_resolved:
                if drv and drv in detached_jb_plugs:
                    # Opposite half of an already-detached bipolar curve: do not freeze current-frame value
                    joint_brow_snapshot[jb_key] = 0.0
                    continue
                try:
                    val = cmds.getAttr(drv) / sc if drv and sc else cmds.getAttr(old_master[0] + "." + jb_attr)
                    joint_brow_snapshot[jb_key] = max(0.0, min(1.0, float(val)))
                except Exception:
                    joint_brow_snapshot[jb_key] = 0.0
                sub = _detach_morph_animation(old_master[0], [jb_attr])
                if jb_attr in sub:
                    saved_joint_anim[jb_key] = sub[jb_attr]
                    if drv:
                        detached_jb_plugs.add(drv)

    weight_snapshot = {}
    morph_drivers = {}
    for target in targets:
        b0, t0 = target_sources[target][0]
        try:
            driver, scale = _resolve_writable_driver(b0, t0)
            morph_drivers[target] = (driver, scale)
            val = cmds.getAttr(driver) / scale if driver and scale else get_morph_weight(b0, t0)
            weight_snapshot[target] = max(0.0, min(1.0, val))
        except Exception:
            morph_drivers[target] = (None, 1.0)
            weight_snapshot[target] = 0.0

    # Keep existing morph animation (VMD facial keys or keyed sliders of a previous board).
    saved_anim = {}
    detached_morph_plugs = {}
    extra_partners = {}
    partners = {}  # morph: the morph that owns the curve both are played by
    ordered_targets = sorted(
        targets, key=lambda t: (0 if (morph_drivers.get(t, (None, 1.0))[1] or 0) >= 0 else 1)
    )
    for target in ordered_targets:
        driver, _scale = morph_drivers.get(target, (None, 1.0))
        if driver and driver in detached_morph_plugs:
            weight_snapshot[target] = 0.0
            owner = detached_morph_plugs[driver]
            if (_scale or 0) < 0 < (morph_drivers[owner][1] or 0) and _plays(saved_anim[owner][0], -1):
                partners[target] = owner
            continue
        b0, t0 = target_sources[target][0]
        if driver in extra_plugs:
            # one handle opens the mouth down and moves this morph up: the curve is kept with the other value
            src, other_scale = extra[extra_plugs[driver]][1:]
            curve = (src or "").split(".")[0]
            if curve and cmds.nodeType(curve).startswith("animCurve") and (_scale or 0) * other_scale < 0 and _plays(
                    curve, _scale):
                extra_partners[target] = (extra_plugs[driver], curve, _scale)
            continue
        sub = _detach_morph_animation(b0, [t0])
        if t0 in sub:
            saved_anim[target] = sub[t0]
            if driver:
                detached_morph_plugs[driver] = target

    if rebuild_existing:
        face_board.close_face_board_view()
        old_roots = _tagged_facial_roots(face_board.BOARD_ROLE)
        legacy = cmds.ls("Facial_GUI_grp", long=True, type="transform") or []
        old_roots.extend(n for n in legacy if n not in old_roots and _is_my_root(n))
        for old in old_roots:
            if cmds.objExists(old):
                try:
                    cmds.delete(old)
                except Exception as exc:
                    cmds.warning("Could not replace previous Facial GUI '{}': {}".format(old, exc))
        face_board.cleanup_joint_brow_drivers(keep=_other_joints())
        face_board.cleanup_unused_board_shaders()
        face_board.cleanup_unused_board_utils()

    head = find_head_joint(primary_bs)
    head_pos, shoulder_y, char_h = _estimate_head_frame(active_bs_list, head)

    # Automatically load PMX Japanese name + panel metadata (eyebrow/eye/mouth/other)
    # from all active blendShapes so models with romaji or numeric aliases classify accurately.
    meta_map = {}
    for b in active_bs_list:
        for t_key, m_val in (facial_ai.morph_info(b) or {}).items():
            if t_key not in meta_map and isinstance(m_val, dict):
                meta_map[t_key] = m_val

    def _auto_label(t):
        meta = meta_map.get(t, {})
        return friendly_morph_label(t, jp_hint=meta.get("jp", ""))

    def _auto_classify(t):
        meta = meta_map.get(t, {})
        panel_name = facial_ai.PANELS.get(meta.get("panel"), meta.get("panel", ""))
        return infer_morph_region(t, jp_hint=meta.get("jp", ""), panel_hint=panel_name)

    plan = (facial_ai.load_plan(bs_node) if primary_bs else {}) if ai_plan == "auto" else (ai_plan or {})
    plan = {t: v for t, v in plan.items() if t in target_sources}
    from . import expressions as ex
    profile = ex.profile(bs_node) if primary_bs else "MMD Anime"
    seats, loose = None, None
    if profile != "Classic":
        # Where a morph goes is measured from what it moves, names and the AI layout add the meaning.
        busy = set(saved_anim) | set(partners) | set(extra_partners) | {t for t, w in weight_snapshot.items() if w > 1e-4}
        seats = ex.seats(active_bs_list, plan, busy, set(targets))
        on = {k for k, (value, src, _s) in extra.items() if src or value > 1e-4}
        if "JawGain" in on and not extra["JawGain"][1] and abs(extra["JawGain"][0] - 1.0) < 1e-6:
            on.discard("JawGain")  # as it comes
        ex.keep_owners(marks, seats, ex.used_roles(on), busy, plan)
        roles = {t: seats[t].role for t in targets}
        loose = ex.loose_morphs(marks, roles, busy | on)
    else:
        roles = {
            t: ex.brow_layout.resolve(
                plan.get(t, {}),
                ex.guess(t, meta_map.get(t, {}).get("jp", ""), _auto_label(t), _auto_classify(t)),
            )
            for t in targets
        }

    # Automatic fallback: if no eyebrow morphs exist on the blendShape(s), bind detected brow joints!
    has_brow_role = any(r.startswith("Brow") and r != "skip" for r in roles.values())
    jb_specs = []
    jb_targets = []
    jb_labels = {}
    jb_range_nodes = []
    jb_joint_map = {}
    jb_target_set = set()
    if not has_brow_role and brow_joints_scene:
        jb_specs = _collect_brow_joint_specs(brow_joints_scene, head, head_pos, eye_joints_scene, char_h)
        if jb_specs:
            (
                jb_targets,
                jb_sources,
                jb_roles,
                jb_labels,
                jb_meta,
                jb_range_nodes,
                jb_joint_map,
            ) = _build_joint_brow_channels(jb_specs, face_board)
            for jt in jb_targets:
                targets.append(jt)
                target_sources[jt] = jb_sources[jt]
                roles[jt] = jb_roles[jt]
                meta_map[jt] = jb_meta[jt]
                weight_snapshot[jt] = joint_brow_snapshot.get(jt, 0.0)
                if jt in saved_joint_anim:
                    saved_anim[jt] = saved_joint_anim[jt]
                jb_target_set.add(jt)
                if seats is not None:
                    from .face_plan import Seat
                    seat = seats[jt] = Seat(jt, None)
                    seat.role, seat.part = jb_roles[jt], "Brow"
                    seat.side = jb_roles[jt][-1] if jb_roles[jt].endswith(("_L", "_R")) else "C"
                    seat.label = re.sub(r"_[LR]$", "", jb_labels[jt])

    if not targets:
        raise RuntimeError("No BlendShape targets or drivable brow joints found in the scene.")

    def _label_with_jnt(t):
        if t in jb_labels:
            return jb_labels[t]
        return _auto_label(t)

    def _classify_with_jnt(t):
        if t in jb_target_set:
            return "Brow"
        return _auto_classify(t)

    if plan:
        shown, label_fn, classify_fn, region_ov, side_ov = facial_ai.board_inputs(
            plan, targets, _label_with_jnt, _classify_with_jnt)
        for jt in jb_target_set:
            if jt not in shown:
                shown.insert(0, jt)
        shown = shown[:max(1, int(max_sliders or len(shown)))]
    else:
        shown = _prioritize_facial_targets(targets, max_sliders or len(targets), classify_fn=_classify_with_jnt)
        label_fn, classify_fn, region_ov, side_ov = _label_with_jnt, _classify_with_jnt, {}, {}

    if profile!="Classic":
        shown = [t for t in targets if seats[t].shown]
        if max_sliders and len(shown) > max_sliders:
            keep = set(ex.prioritized(shown, roles, plan, profile, saved_anim, max_sliders))
            for t in shown:
                if t not in keep:
                    seats[t].shown, seats[t].why = False, "limit"
            shown = [t for t in shown if t in keep]
    auto_screen_left = _detect_board_screen_left(eye_joints_scene, default="R")
    saved_screen_left = ex.meta(facial_ai.plan_host(bs_node) if primary_bs else None, "rtBoardScreenLeft", "")
    resolved_screen_left = saved_screen_left if saved_screen_left in ("L", "R") else auto_screen_left
    face_board.set_plan_override(region_ov, side_ov)
    try:
        root, master, knobs, attr_map, size = face_board.build_face_board(
            primary_bs,
            targets,
            weight_snapshot,
            classify=classify_fn,
            label_of=label_fn,
            make_attr_name=lambda t, used, node: _safe_morph_attr_name(t, used, node=node),
            placement=placement,
            board_scale=board_scale,
            follow_head=follow_head,
            head_joint=head,
            head_pos_override=head_pos,
            shoulder_y=shoulder_y,
            char_height=char_h,
            slider_targets=shown,
            animated_targets=dict({t: t for t in list(saved_anim) + list(extra_partners)}, **partners),
            target_sources=target_sources,
            board_title_sub=board_label,
            morph_meta=meta_map, roles=roles, profile=profile,
            screen_left=resolved_screen_left,
            seats=seats, loose=loose,
        )
    finally:
        face_board.set_plan_override()
    _mark_facial_control_root(root, face_board.BOARD_ROLE)

    # Wire BrowJointRange sensitivity control & store joint-brow metadata on master
    jb_attrs_map = {}
    if jb_range_nodes:
        if not cmds.attributeQuery("BrowJointRange", node=master, exists=True):
            cmds.addAttr(
                master,
                longName="BrowJointRange",
                attributeType="double",
                minValue=0.1,
                maxValue=5.0,
                defaultValue=1.0,
                keyable=True,
            )
            cmds.setAttr(master + ".BrowJointRange", channelBox=True)
        for md_rng in jb_range_nodes:
            if cmds.objExists(md_rng):
                cmds.connectAttr(master + ".BrowJointRange", md_rng + ".input2X", force=True)
        for jt in jb_targets:
            if jt in attr_map:
                jb_attrs_map[jt] = attr_map[jt].split(".", 1)[1]
        if not cmds.attributeQuery("rtJointBrowAttrs", node=master, exists=True):
            cmds.addAttr(master, longName="rtJointBrowAttrs", dataType="string")
        cmds.setAttr(master + ".rtJointBrowAttrs", json.dumps(jb_attrs_map, ensure_ascii=False), type="string")
        if not cmds.attributeQuery("rtJointBrowMap", node=master, exists=True):
            cmds.addAttr(master, longName="rtJointBrowMap", dataType="string")
        cmds.setAttr(master + ".rtJointBrowMap", json.dumps(jb_joint_map, ensure_ascii=False), type="string")

    if board_offset:
        for channel,vec in zip(("translate","rotate"),board_offset):
            cmds.setAttr(master+"."+channel,*vec)
    attached_plugs = set()
    for k in extra:
        if not cmds.objExists(master+"."+k):
            cmds.addAttr(master,ln=k,at="double",k=True)
    for target, (k, curve, scale) in extra_partners.items():
        mine, other = _resolve_writable_driver(*target_sources[target][0]), _resolve_writable_driver(master, k)
        if not (mine[0] == other[0] and (mine[1] or 0) * (other[1] or 0) < 0):
            below = _split_curve(curve)
            if below:
                own, rest = (curve, below) if scale > 0 else (below, curve)
                saved_anim[target] = (own, scale)
                extra[k] = (extra[k][0], rest + ".output", extra[k][2])
    for k,(v,src,scale) in extra.items():
        plug,new_scale=_resolve_writable_driver(master,k)
        try:
            now=cmds.getAttr(plug)/new_scale
            if now<-1e-6 and v>=-1e-6 and (v>1e-6 or src):
                # its handle stands on the opposite morph now: both values stay, this one without the handle
                here=cmds.connectionInfo(master+"."+k,sfd=True)
                if here:
                    cmds.disconnectAttr(here,master+"."+k)
                plug,new_scale,now=master+"."+k,1.0,0.0
            if v>1e-6 or v>=0 and now>=-1e-6:  # below zero the handle was on its other morph, which has its value
                cmds.setAttr(plug,v*new_scale)
        except Exception:
            pass
        if src and cmds.objExists(src) and cmds.nodeType(src.split(".")[0]).startswith("animCurve"):
            if _reattach_morph_animation(src.split(".")[0],scale,plug,new_scale):
                attached_plugs.add(plug)
    for target, owner in partners.items():
        # still on one axis: one curve plays both. On two handles now: a curve each.
        ends = [_resolve_writable_driver(*target_sources[t][0]) for t in (target, owner)]
        if owner in saved_anim and not (ends[0][0] == ends[1][0] and (ends[0][1] or 0) * (ends[1][1] or 0) < 0):
            below = _split_curve(saved_anim[owner][0])
            if below:
                saved_anim[target] = (below, morph_drivers[target][1])
    restored = 0
    for target, (curve, old_scale) in list(saved_anim.items()):
        if target in jb_attrs_map:
            new_plug, new_scale = _resolve_writable_driver(master, jb_attrs_map[target])
        else:
            b0, t0 = target_sources[target][0]
            new_plug, new_scale = _resolve_writable_driver(b0, t0)
        if not new_plug or new_plug in attached_plugs:
            new_plug, new_scale = attr_map.get(target), 1.0
        if new_plug and cmds.objExists(new_plug):
            ok = _reattach_morph_animation(curve, old_scale, new_plug, new_scale)
        else:
            ok = False
        if ok:
            restored += 1
            attached_plugs.add(new_plug)
            saved_anim.pop(target)
    for target, (curve, _s) in saved_anim.items():
        cmds.warning("Facial: animation curve '{}' for '{}' left unconnected.".format(curve, target))

    face_board.cleanup_unused_board_utils()
    cmds.select(master, replace=True)
    return {
        "root_grp": root,
        "master_ctrl": master,
        "slider_count": len({k for k in knobs.values() if k}),
        "shown": len(shown),
        "attr_count": len(targets),
        "synced_bs_count": len(active_bs_list),
        "joint_brows": len(jb_specs),
        "restored_animation": restored,
        "board_size": size,
        "ai_plan": len(plan),
        "left_out": _left_out(seats, targets, shown),
        "places": _places(seats, shown),
    }


# why a morph has no control on the board, in words an animator understands
LEFT_OUT = {
    "copy": "same movement as another morph",
    "body": "moves the body, not the face",
    "still": "moves nothing",
    "ai": "left out by the AI layout",
    "chosen": "left out by you",
    "limit": "over the slider limit",
}


def _left_out(seats, targets, shown):
    if seats is None:
        missing = [t for t in targets if t not in set(shown)]
        return {"limit": missing} if missing else {}
    from .face_plan import left_out
    return left_out(seats)


def _places(seats, shown):
    out = {}
    for t in shown if seats else ():
        part = "Effect" if seats[t].effect else seats[t].part or "Other"
        out[part] = out.get(part, 0) + 1
    return out


# ---------------------------------------------------------------------------
# Builder 3: Facial Joint FK Controls (Eyebrows, Teeth, Tongue)
# ---------------------------------------------------------------------------
@undoable
@_one_face
@sort_after
def build_facial_joint_controls(ctrl_size=1.0):
    """Create compact color-coded FK controls for detected Eyebrow, Teeth, and Tongue joints."""
    info = inspect_facial_rig()
    head = info["head_joint"]
    fj = info["facial_joints"]
    targets = fj["brows"] + fj["teeth_jaw"] + fj["tongue"]
    if not targets:
        raise RuntimeError("No Eyebrow, Teeth, or Tongue facial joints were detected in the scene.")

    # Skip joints that already have a control: stacking a second parentConstraint
    # on the same joint made both controls fight at 50% weight each.
    from .orient_fk import find_existing_control_for_joint

    already = [j for j in targets if find_existing_control_for_joint(j)]
    targets = [j for j in targets if j not in already]
    if not targets:
        raise RuntimeError(
            "All {} detected facial joints already have controls.".format(len(already))
        )

    root_grp = cmds.group(empty=True, name=unique_name("Facial_Joint_Controls_grp"))
    _mark_facial_control_root(root_grp, "joint_controls")
    cons_grp = cmds.group(empty=True, name=unique_name("Facial_Joint_Constraints_grp"), parent=root_grp)
    cmds.setAttr(cons_grp + ".visibility", 0)
    set_outliner_color(root_grp, (0.95, 0.72, 0.35))

    ctrl_of = {}
    made = []
    targets.sort(key=lambda n: n.count("|"))

    unit = char_unit(head or targets[0])
    for j in targets:
        sn = short_name(j)
        low = sn.lower()
        rad = 0.85 * ctrl_size * unit
        if "hidari" in low or low.endswith("_l"):
            rgb = side_colors.LEFT
        elif "migi" in low or low.endswith("_r"):
            rgb = side_colors.RIGHT
        elif "tongue" in low or (low.startswith("shita") and low != "shita_"):
            rgb = (1.0, 0.45, 0.72)
            rad = 0.65 * ctrl_size * unit
        else:
            rgb = (1.0, 0.88, 0.25)

        ctrl = make_curve("Circle", normal="Z", radius=rad, name=unique_name(sn + "_fac_ctrl"))
        set_curve_color(ctrl, rgb)
        set_curve_width(ctrl, 1.8)
        off = cmds.group(empty=True, name=short_name(ctrl) + "_offset")
        cmds.matchTransform(off, j, position=True, rotation=True)
        ctrl = cmds.parent(ctrl, off, relative=True)[0]

        par_list = cmds.listRelatives(j, parent=True, type="joint", fullPath=True) or []
        pj = par_list[0] if par_list else None
        dest = ctrl_of[pj] if (pj and pj in ctrl_of) else root_grp
        off = cmds.parent(off, dest)[0]
        ctrl_long = cmds.ls(off + "|" + short_name(ctrl), long=True)[0]
        ctrl_of[j] = ctrl_long

        if dest == root_grp and head:
            fc = cmds.parentConstraint(head, off, maintainOffset=True)[0]
            cmds.parent(fc, cons_grp)

        pc = cmds.parentConstraint(ctrl_long, j, maintainOffset=True)[0]
        cmds.parent(pc, cons_grp)
        made.append(ctrl_long)

    cmds.select(made, replace=True)
    return {"root_grp": root_grp, "controls": made, "skipped_existing": len(already)}
