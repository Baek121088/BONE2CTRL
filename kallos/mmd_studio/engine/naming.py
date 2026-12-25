# -*- coding: utf-8 -*-
"""Clean-room Maya-safe ASCII identifier generator and Japanese Kana/MMD transliterator."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Dict, Iterable, List, Optional, Set

# Common MMD bone / morph / material terms so Maya node names stay readable
# without requiring any third-party transliteration package.
_MMD_TERMS: Dict[str, str] = {
    # Core & spine
    "全ての親": "subetenooya",
    "すべての親": "subetenooya",
    "操作中心": "sousachuushin",
    "センター": "sentaa",
    "グルーブ": "guruubu",
    "腰": "koshi",
    "上半身": "jouhanshin",
    "上半身2": "jouhanshin2",
    "上半身3": "jouhanshin3",
    "下半身": "kahanshin",
    "首": "kubi",
    "頭": "atama",
    # Eyes / face
    "両目": "ryoume",
    "左目": "hidarime",
    "右目": "migime",
    "顎": "ago",
    "舌": "shita",
    # Arms
    "左肩": "hidarikata",
    "右肩": "migikata",
    "左肩P": "hidarikataP",
    "右肩P": "migikataP",
    "左肩C": "hidarikataC",
    "右肩C": "migikataC",
    "左腕": "hidariude",
    "右腕": "migiude",
    "左腕捩": "hidariudenejiri",
    "右腕捩": "migiudenejiri",
    "左ひじ": "hidarihiji",
    "右ひじ": "migihiji",
    "左肘": "hidarihiji",
    "右肘": "migihiji",
    "左手捩": "hidaritenejiri",
    "右手捩": "migitenejiri",
    "左手首": "hidaritekubi",
    "右手首": "migitekubi",
    "左ダミー": "hidaridamii",
    "右ダミー": "migidamii",
    # Legs
    "左足": "hidariashi",
    "右足": "migiashi",
    "左足D": "hidariashiD",
    "右足D": "migiashiD",
    "左ひざ": "hidarihiza",
    "右ひざ": "migihiza",
    "左膝": "hidarihiza",
    "右膝": "migihiza",
    "左ひざD": "hidarihizaD",
    "右ひざD": "migihizaD",
    "左足首": "hidariashikubi",
    "右足首": "migiashikubi",
    "左足首D": "hidariashikubiD",
    "右足首D": "migiashikubiD",
    "左つま先": "hidaritsumasaki",
    "右つま先": "migitsumasaki",
    "左足先EX": "hidariashisakiEX",
    "右足先EX": "migiashisakiEX",
    "左足ＩＫ": "hidariashiIK",
    "右足ＩＫ": "migiashiIK",
    "左足IK": "hidariashiIK",
    "右足IK": "migiashiIK",
    "左つま先ＩＫ": "hidaritsumasakiIK",
    "右つま先ＩＫ": "migitsumasakiIK",
    "左つま先IK": "hidaritsumasakiIK",
    "右つま先IK": "migitsumasakiIK",
    "腰キャンセル左": "koshikyanseruhidari",
    "腰キャンセル右": "koshikyanserumigi",
    # Common morphs
    "まばたき": "mabataki",
    "笑い": "warai",
    "ウィンク": "uinku",
    "ウィンク右": "uinkumigi",
    "ウィンク左": "uinkuhidari",
    "ウィンク2": "uinku2",
    "ウィンク2右": "uinku2migi",
    "ウィンク2左": "uinku2hidari",
    "じと目": "jitome",
    "なごみ": "nagomi",
    "びっくり": "bikkuri",
    "困る": "komaru",
    "怒り": "ikari",
    "真面目": "majime",
    "にこり": "nikori",
    "上": "ue",
    "下": "shita",
    "前": "mae",
    "照れ": "tere",
    "赤面": "sekimen",
    "にやり": "niyari",
    "瞳小": "hitomishou",
    "瞳大": "hitomidai",
    "口角上げ": "koukakuage",
    "口角下げ": "koukakusage",
    "口広げ": "kuchihiroge",
    "口狭め": "kuchisabame",
    "ぺろっ": "pero",
    "涙": "namida",
}

_KANJI_PARTS: Tuple[Tuple[str, str], ...] = (
    ("親指", "oyayubi"),
    ("人指", "hitosashi"),
    ("人差", "hitosashi"),
    ("中指", "nakayubi"),
    ("薬指", "kusuriyubi"),
    ("小指", "koyubi"),
    ("つま先", "tsumasaki"),
    ("足先", "ashisaki"),
    ("足首", "ashikubi"),
    ("手首", "tekubi"),
    ("腕捩", "udenejiri"),
    ("手捩", "tenejiri"),
    ("上半身", "jouhanshin"),
    ("下半身", "kahanshin"),
    ("スカート", "sukaato"),
    ("前髪", "maegami"),
    ("後髪", "ushirogami"),
    ("横髪", "yokogami"),
    ("両目", "ryoume"),
    ("眉頭", "mayugashira"),
    ("眉山", "mayuyama"),
    ("眉尻", "mayujiri"),
    ("口角", "koukaku"),
    ("左", "hidari"),
    ("右", "migi"),
    ("肩", "kata"),
    ("腕", "ude"),
    ("肘", "hiji"),
    ("手", "te"),
    ("指", "yubi"),
    ("足", "ashi"),
    ("膝", "hiza"),
    ("腰", "koshi"),
    ("胸", "mune"),
    ("首", "kubi"),
    ("頭", "atama"),
    ("髪", "kami"),
    ("目", "me"),
    ("瞳", "hitomi"),
    ("眉", "mayu"),
    ("口", "kuchi"),
    ("歯", "ha"),
    ("舌", "shita"),
    ("鼻", "hana"),
    ("頬", "hoho"),
    ("耳", "mimi"),
    ("尾", "o"),
    ("羽", "hane"),
    ("先", "saki"),
    ("上", "ue"),
    ("下", "shita"),
    ("前", "mae"),
    ("後", "ushiro"),
    ("中", "naka"),
    ("外", "soto"),
    ("内", "uchi"),
    ("大", "dai"),
    ("小", "shou"),
)

_KANA_DIGRAPHS: Dict[str, str] = {
    "きゃ": "kya", "きゅ": "kyu", "きょ": "kyo",
    "しゃ": "sha", "しゅ": "shu", "しょ": "sho",
    "ちゃ": "cha", "ちゅ": "chu", "ちょ": "cho",
    "にゃ": "nya", "にゅ": "nyu", "にょ": "nyo",
    "ひゃ": "hya", "ひゅ": "hyu", "ひょ": "hyo",
    "みゃ": "mya", "みゅ": "myu", "みょ": "myo",
    "りゃ": "rya", "りゅ": "ryu", "りょ": "ryo",
    "ぎゃ": "gya", "ぎゅ": "gyu", "ぎょ": "gyo",
    "じゃ": "ja", "じゅ": "ju", "じょ": "jo",
    "びゃ": "bya", "びゅ": "byu", "びょ": "byo",
    "ぴゃ": "pya", "ぴゅ": "pyu", "ぴょ": "pyo",
    "ふぁ": "fa", "ふぃ": "fi", "ふぇ": "fe", "ふぉ": "fo",
    "てぃ": "ti", "でぃ": "di", "うぃ": "ui", "うぇ": "ue", "うぉ": "uo",
    "ゔぁ": "va", "ゔぃ": "vi", "ゔぇ": "ve", "ゔぉ": "vo",
}

_KANA_SINGLE: Dict[str, str] = {
    "あ": "a", "い": "i", "う": "u", "え": "e", "お": "o",
    "か": "ka", "き": "ki", "く": "ku", "け": "ke", "こ": "ko",
    "さ": "sa", "し": "shi", "す": "su", "せ": "se", "そ": "so",
    "た": "ta", "ち": "chi", "つ": "tsu", "て": "te", "と": "to",
    "な": "na", "に": "ni", "ぬ": "nu", "ね": "ne", "の": "no",
    "は": "ha", "ひ": "hi", "ふ": "fu", "へ": "he", "ほ": "ho",
    "ま": "ma", "み": "mi", "む": "mu", "め": "me", "も": "mo",
    "や": "ya", "ゆ": "yu", "よ": "yo",
    "ら": "ra", "り": "ri", "る": "ru", "れ": "re", "ろ": "ro",
    "わ": "wa", "を": "wo", "ん": "n",
    "が": "ga", "ぎ": "gi", "ぐ": "gu", "げ": "ge", "ご": "go",
    "ざ": "za", "じ": "ji", "ず": "zu", "ぜ": "ze", "ぞ": "zo",
    "だ": "da", "ぢ": "ji", "づ": "zu", "で": "de", "ど": "do",
    "ば": "ba", "び": "bi", "ぶ": "bu", "べ": "be", "ぼ": "bo",
    "ぱ": "pa", "ぴ": "pi", "ぷ": "pu", "ぺ": "pe", "ぽ": "po",
    "ぁ": "a", "ぃ": "i", "ぅ": "u", "ぇ": "e", "ぉ": "o",
    "ゃ": "ya", "ゅ": "yu", "ょ": "yo", "ゔ": "v",
}

_DIGIT_WORDS = ("rei", "ichi", "ni", "san", "shi", "go", "roku", "shichi", "hachi", "kyuu")


def _kata_to_hira(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60))
        else:
            out.append(ch)
    return "".join(out)


def _kana_to_romaji(text: str) -> str:
    hira = _kata_to_hira(text)
    out: List[str] = []
    i = 0
    n = len(hira)
    while i < n:
        ch = hira[i]
        if ch == "っ" and i + 1 < n:
            nxt = _KANA_DIGRAPHS.get(hira[i + 1 : i + 3]) or _KANA_SINGLE.get(hira[i + 1], "")
            if nxt and nxt[0].isalpha():
                out.append(nxt[0])
            i += 1
            continue
        if ch == "ー":
            if out and out[-1] and out[-1][-1] in "aeiou":
                out.append(out[-1][-1])
            i += 1
            continue
        if i + 1 < n and hira[i : i + 2] in _KANA_DIGRAPHS:
            out.append(_KANA_DIGRAPHS[hira[i : i + 2]])
            i += 2
            continue
        if ch in _KANA_SINGLE:
            out.append(_KANA_SINGLE[ch])
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def to_maya_identifier(name: str, fallback: str = "node") -> str:
    """Convert any Unicode MMD name into a clean, legal Maya ASCII identifier."""
    norm = unicodedata.normalize("NFKC", (name or "").strip())
    if not norm:
        return fallback

    if norm in _MMD_TERMS:
        base = _MMD_TERMS[norm]
    else:
        work = norm
        for jp, rom in _KANJI_PARTS:
            if jp in work:
                work = work.replace(jp, rom)
        work = _kana_to_romaji(work)
        # Keep ASCII letters/digits/underscore; collapse separators
        cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", work).strip("_")
        # If unrecognized CJK characters were stripped leaving nothing or only digits,
        # append a short deterministic hash so distinct CJK names stay distinct.
        if not cleaned or not re.search(r"[A-Za-z]", cleaned):
            digest = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:6]
            prefix = f"{fallback}_{cleaned}" if cleaned else fallback
            base = f"{prefix}_{digest}"
        else:
            base = cleaned

    if base[0].isdigit():
        base = _DIGIT_WORDS[int(base[0])] + "_" + base[1:]
    base = re.sub(r"[^A-Za-z0-9_]", "_", base)
    if not base or not (base[0].isalpha() or base[0] == "_"):
        base = fallback
    return base[:64]


def unique_identifiers(names: Iterable[str], fallback: str = "item", reserved: Optional[Set[str]] = None) -> List[str]:
    """Generate unique Maya-safe ASCII identifiers preserving input order."""
    used: Set[str] = set(reserved or ())
    result: List[str] = []
    for idx, raw in enumerate(names):
        base = to_maya_identifier(raw, fallback=f"{fallback}_{idx}")
        cand = base
        suffix = 1
        while cand in used:
            cand = f"{base}_{suffix}"
            suffix += 1
        used.add(cand)
        result.append(cand)
    return result
