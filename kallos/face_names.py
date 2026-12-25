"""What a morph name says: body part, meaning, side and number, in the languages characters come in.

    read("Eye_Close01_L")  -> region Eye, words ["Close"], side L, variant "01"
    read("口角上げ２左")     -> region Mouth, words ["Corner", "Up"], side L, variant "2"

A name is only half of the answer. Where a morph really sits comes from face_motion, which also
teaches this module the shorthand of one character (B_ = brow, M_ = mouth ...). No Maya here.
"""
import re
import unicodedata

# "Region | Meaning | words". A region with "?" is a habit of MMD files (a bare 怒り is a brow), so it only
# counts when nothing else in the name says where the morph belongs. The meaning "-" names only the part.
_TABLE = """
Brow  | -         | eyebrow eyebrows brow brows brw mayu mayuge 眉毛 眉 まゆげ まゆ マユ 눈썹 meimao
Brow  | Inner     | mayugashira 眉頭 眉头 眉内 眉根
Brow  | Outer     | mayujiri 眉尻 眉尾 眉外 眉梢
Brow  | Arch      | 眉山 眉峰
Brow  | Glabella  | glabella 眉間 眉间 미간
Eye   | -         | eye eyes eyeball eyelid eyelids lid lids lash lashes eyelash mabuta blephar 目 眼睛 眼 瞼 まぶた 睫 まつげ 눈 눈꺼풀
Eye   | Pupil     | pupil pupils iris hitomi 瞳孔 瞳 黒目 眼珠 눈동자 동공
Eye   | LowerLid  | lowerlid 下眼 下瞼 下まぶた 下眼睑 gankakushita
Eye   | EyeCorner | 眼角 目尻 目頭
Eye   | Highlight | highlight highlights hairaito ハイライト HL 高光 하이라이트
Eye   | White     | 白目 shirome 恐ろしい子 osoroshiiko
Eye   | Close     | まばたき 瞬き mabataki 眨眼 闭眼 閉眼 目閉じ metoji 깜빡 깜박 eyesclosed
Eye   | Wink      | wink ウィンク ウインク uinku winku 윙크
Eye   | Blink     | blink
Eye   | Half      | じと目 ジト目 じとめ jitome 半目 半眼 half
Eye   | Calm      | なごみ 和み nagomi
Eye   | Surprise  | びっくり ビックリ bikkuri
Eye   | Wide      | 見開く 見開き 見開 mihiraki 睁大 睁眼
Eye   | Squeeze   | はぅ hau
Eye   | Shock     | はちゅ目 はちゅ hachume hachu
Eye   | Sharp     | キリッ きりっ kiritsu kiri
Eye   | Droop     | たれ目 垂れ目 tareme
Eye   | Upturn    | つり目 吊り目 tsurime
Eye   | ToCamera  | カメラ目線 カメラ目 kamerame
Eye   | Smile     | 笑い目 笑目 笑眼
?Eye  | Smile     | 笑い 笑い warai
Eye   | Heart     | はぁと はあと ハート haato 爱心 心形 하트
Eye   | Star      | 星目 hoshime hosime しいたけ shiitake 星星眼
Eye   | Spiral    | ぐるぐる guruguru
Eye   | Squint    | squint
Eye   | Stare     | stare
Eye   | Look      | look gaze 視線 视线 시선
Cheek | Nose      | nose nostril hana 鼻 코
Cheek | Sneer     | sneer
Cheek | Cheek     | cheek cheeks hoho hoppe 頬 ほほ ほっぺ 脸颊 臉頰 볼 뺨
Cheek | Puff      | puff ぷく puku 頬を膨 膨 鼓腮 부풀
Cheek | Blush     | blush blushing tere 照れ 赤面 sekimen facered 脸红 臉紅 홍조
Mouth | -         | mouth mth viseme vrc phoneme kuchi 口 嘴 입 くち
Mouth | Lip       | lip lips kuchibiru 唇 입술
Mouth | Corner    | corner koukaku 口角 嘴角 입꼬리
Mouth | Jaw       | jaw chin ago 顎 齶 あご 下巴 턱
Mouth | Open      | openmouth mouthopen 张嘴 張嘴 大口
Mouth | Grin      | にやり ニヤリ niyari grin
Mouth | Smile     | にっこり ニッコリ nikkori 微笑 미소
Mouth | Cat       | ω omega 猫口 nekoguchi 고양이입
Mouth | Peak      | ∧ henoji への字
Mouth | Triangle  | ▲ △
Mouth | Square    | □
Mouth | Shout     | д Д
Mouth | Wa        | ワ わ wa
Mouth | Pout      | pout むー ムッ むっ むぅ
Mouth | Pucker    | pucker
Mouth | Funnel    | funnel
Mouth | Dimple    | dimple
Mouth | Bite      | bite 噛
Mouth | Heh       | へへへ へへ
Teeth | Teeth     | teeth tooth 歯 齿 齒 門牙 牙齿 이빨
Teeth | Fang      | fang fangs fung 牙 八重歯 송곳니
Teeth | Tongue    | tongue bero 舌 べろ 혀
Teeth | Lick      | ぺろっ ぺろ ペロ pero てへぺろ tehepero 吐舌
!     | Tears     | tear tears tearful namida 涙 眼泪 眼淚 눈물
!     | Sweat     | sweat ase 汗颜 汗 땀
!     | Shadow    | shadow 影 青ざめ 그림자
?Brow | Angry     | 怒り ikari
?Brow | Trouble   | 困る 困り komaru komari
?Brow | Joy       | にこり nikori
?Brow | Serious   | 真面目 majime 认真 認真 严肃
?Brow | Flat      | 平行 heikou
?Brow | Doubt     | 怪訝 kegen
?Brow | Forward   | 手前 temae
?Brow | Worry     | やっかい
?Brow | Up        | 上
?Brow | Down      | 下
?Brow | In        | 入 内
?Brow | Center    | 中
?Brow | Forward   | 前
Eye   | Sad       | 悲しい目
.     | Question  | ? 疑問
.     | Exclaim   | !
.     | AngerMark | #
.     | Dots      | …… …
.     | Angry     | angry anger mad 怒った 怒 生气 生氣 愤怒 憤怒 okori 화남 화난 화
.     | Rage      | rage fury furious
.     | Hate      | hate disgust disgusted 嫌
.     | Sad       | sad sorrow grief 悲しむ 悲しい 悲し 悲 伤心 傷心 难过 kanashii kanashimi kanashimu kanashi 슬픔 슬픈
.     | Cry       | cry crying 泣き 泣 哭 울음
.     | Trouble   | trouble troubled 困 곤란
.     | Distress  | distressed distress
.     | Worry     | worry worried 心配する 心配 担心 걱정
.     | Joy       | joy happy cheerful fun 喜び 喜 高兴 高興 开心 開心 기쁨 행복
.     | Smile     | smile smily smiling 笑顔 笑 웃음 웃는
.     | Laugh     | laugh laughing
.     | Kind      | 慈愛 kind
.     | Surprise  | surprise surprised 驚かす 驚き 驚 惊讶 驚訝 惊 놀람 놀란
.     | Shock     | shock shocked なぬ
.     | Scared    | scared fear afraid 怖 害怕 무서
.     | Fearless  | fearless
.     | Serious   | serious stern solemn 진지
.     | Focus     | focus
.     | Expect    | expect
.     | Shy       | shy embarrassed 害羞 부끄
.     | Doubt     | puzzled puzzle doubt confused 疑惑 의문
.     | Think     | think thinking
.     | Silent    | silent speechless
.     | Bored     | ennui bored insipid tired sleepy 眠 졸림
.     | Calm      | calm relax relaxed
.     | Pain      | pain 痛み 痛 아픔
.     | Neutral   | neutral natural 普通
.     | Hollow    | hollow
.     | Neko      | neko meow cat 猫
.     | Silly     | nutcracker
.     | Twist     | twisted twist
.     | Frown     | frown furrow
.     | Squeeze   | squeeze
.     | Special   | special
.     | Flat      | flat 平口
.     | Hide      | none hide off 無 无 消し 消す 消 没
.     | Show      | show 現
.     | Up        | up raise raised ue age 上げ 위 올림
.     | Down      | down dn lower lowerer shita sage 下げ 아래 내림
.     | Forward   | forward fwd mae 앞
.     | Back      | back 後 后 뒤
.     | In        | in inside inward uchi 안쪽
.     | Out       | out outside outward soto 外 바깥
.     | Inner     | inner
.     | Outer     | outer
.     | Wide      | wide stretch long 横広げ 広げ 広い yokohiroge hiroge 넓
.     | Narrow    | narrow short 横狭め 横狭げ 横縮小 横縮げ 横缩げ 縮小 狭め 狭げ 縮 缩 短 yokosebame sebame 좁
.     | Small     | small shrink shou 小 작
.     | Big       | big large dai 大 큰
.     | Thin      | thin 薄
.     | Thick     | thick 厚
.     | Squash    | 縦潰れ 潰れ
.     | Size      | scale size
.     | Open      | open opened 開 开 벌림
.     | Close     | close closed shut seal 閉じ 閉 闭 감
.     | Lift      | lift
.     | Roll      | roll
.     | Press     | press
.     | Shrug     | shrug
.     | Center    | center centre mid middle midpoint
.     | Tilt      | tilt 斜
.     | Move      | move shift
"""

_SIDES = (
    ("L", ("left", "hidari", "左", "왼쪽", "왼", "좌측", "좌")),
    ("R", ("right", "migi", "右", "오른쪽", "오른", "우측")),
)
# sounds: spelling -> label. Only believed where a name has nothing else to say.
_SOUNDS = {
    "a": "A", "i": "I", "u": "U", "e": "E", "o": "O", "aa": "A", "ih": "I", "ou": "U", "ee": "E", "oh": "O",
    "n": "N", "m": "M", "nn": "N", "bmp": "BMP", "fv": "FV", "pp": "PP", "ff": "FF", "th": "TH", "dd": "DD",
    "kk": "KK", "ch": "CH", "ss": "SS", "rr": "RR", "sil": "Sil",
    "あ": "A", "い": "I", "う": "U", "え": "E", "お": "O", "ん": "N", "ああ": "A", "いい": "I", "うう": "U",
    "ええ": "E", "おお": "O", "えー": "E", "ア": "A", "イ": "I", "ウ": "U", "エ": "E", "オ": "O", "ン": "N",
    "아": "A", "이": "I", "우": "U", "에": "E", "오": "O",
}
VOWELS = ("A", "I", "U", "E", "O")
EMOTIONS = frozenset(
    "Angry Rage Hate Sad Cry Trouble Distress Worry Joy Smile Laugh Kind Surprise Shock Scared Fearless Serious "
    "Focus Expect Shy Doubt Think Silent Bored Calm Pain Neutral Hollow Neko Silly Special Frown Grin".split())
DIRECTIONS = frozenset("Up Down In Out Forward Back Left Right".split())
OPPOSITE = {"Up": "Down", "Down": "Up", "In": "Out", "Out": "In", "Left": "Right", "Right": "Left",
            "Wide": "Narrow", "Narrow": "Wide", "Forward": "Back", "Back": "Forward", "Big": "Small",
            "Small": "Big", "Open": "Close", "Close": "Open", "Thin": "Thick", "Thick": "Thin"}
# exporter words that say nothing
_NOISE = frozenset("output blendshape morph target face head mesh geo bs fcl all chr char mdl model arkit add part sp "
                   "switch view fix 組合".split())

_LATIN, _CJK = {}, {}
for _line in _TABLE.strip().splitlines():
    _region, _word, _spell = (x.strip() for x in _line.split("|"))
    for _s in _spell.split():
        _k = unicodedata.normalize("NFKC", _s).lower()
        (_LATIN if re.match(r"[a-z]+$", _k) else _CJK).setdefault(_k, (_region, "" if _word == "-" else _word))
for _side, _spell in _SIDES:
    for _s in _spell:
        (_LATIN if re.match(r"[a-z]+$", _s) else _CJK)[_s] = ("side", _side)
_CJK_LONGEST = max(map(len, _CJK))
_LATIN_LONGEST = max(map(len, _LATIN))


class Name(object):
    """One name taken apart. `region` is "" when the name does not say where the morph belongs."""

    __slots__ = ("raw", "region", "habit", "effect", "words", "side", "sound", "variant", "unknown", "prefix", "stem")

    def __init__(self, raw):
        self.raw = raw
        self.region = self.habit = self.side = self.sound = self.variant = self.prefix = self.stem = ""
        self.effect = False
        self.words, self.unknown = [], []

    def __repr__(self):
        return "Name(%s)" % ", ".join("%s=%r" % (k, getattr(self, k)) for k in self.__slots__ if getattr(self, k))


def _split_compound(token):
    """'eyeblinkleft' -> ['eye', 'blink', 'left'] when known words fill the token completely."""
    best = {0: []}
    for end in range(1, len(token) + 1):
        for start in range(max(0, end - _LATIN_LONGEST), end):
            if start not in best:
                continue
            part = token[start:end]
            if (len(part) > 2 and part in _LATIN) or part in ("up", "dn", "in") or (
                    part in ("l", "r") and end == len(token) and start > 3):
                found = best[start] + [part]
                if end not in best or len(found) < len(best[end]):
                    best[end] = found
    return best.get(len(token))


def _pieces(text):
    """Split a name into latin words, numbers and runs of other scripts."""
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Z])([A-Z][a-z]{2,})", r"\1 \2", text)
    return re.findall(r"[A-Za-z]+|\d+|[!?#]+|[^\sA-Za-z\d_.\-:|/\\()\[\]{}+~,、。*'\"!?#]+", text)


def _scan_cjk(run):
    out, i, odd = [], 0, ""
    if len(run) > 2 and run.endswith("우"):  # 입꼬리올림우: right. 우 alone is the sound U
        return _scan_cjk(run[:-1]) + [("우", ("side", "R"))]
    if len(set(run)) == 1 and run[0] in _CJK:
        run = run[0]  # !! ??
    while i < len(run):
        for n in range(min(_CJK_LONGEST, len(run) - i), 0, -1):
            if run[i:i + n] in _CJK:
                if odd:
                    out.append((odd, None))
                    odd = ""
                out.append((run[i:i + n], _CJK[run[i:i + n]]))
                i += n
                break
        else:
            odd += run[i]
            i += 1
    if odd:
        out.append((odd, None))
    return out


def read(name, jp="", prefixes=None):
    """Read a name. `jp` is the original name an importer saved. `prefixes` maps a leading shorthand of this
    character to a region, for example {"b": "Brow"} (face_motion finds it out)."""
    raw = unicodedata.normalize("NFKC", (jp or name or "").split(":")[-1]).strip()
    r = Name(name)
    tokens = []  # (text, entry or None)
    for piece in _pieces(raw):
        low = piece.lower()
        if piece.isdigit():
            tokens.append((piece, "number"))
        elif re.match(r"[a-z]+$", low):
            if low in ("l", "r"):
                tokens.append((low, ("side", low.upper())))
            elif re.match(r"[lr]move$", low):  # P_M_RMove
                tokens.append((low[0], ("side", low[0].upper())))
            elif low in _NOISE:
                tokens.append((low, "noise"))
            elif low in _LATIN:
                tokens.append((low, _LATIN[low]))
            else:
                parts = _split_compound(low) if len(low) > 4 else None
                if parts:
                    tokens += [(p, _LATIN.get(p) or ("side", p.upper())) for p in parts]
                else:
                    tokens.append((low, None))
        elif low in _SOUNDS:
            tokens.append((low, None))
        else:
            tokens += _scan_cjk(low)
    prefixes = prefixes or {}
    if len(tokens) > 1 and tokens[0][1] is None and re.match(r"[a-z]{1,2}$", tokens[0][0]):
        r.prefix = tokens[0][0]
        if r.prefix in prefixes:
            r.region = prefixes[r.prefix]
            tokens = tokens[1:]
    sounds = []
    for i, (text, entry) in enumerate(tokens):
        if entry == "number":
            r.variant += ("-" if r.variant else "") + (text.lstrip("0") or "0")
        elif entry == "noise":
            continue
        elif entry is None:
            if text == "m" and any(e != "number" for _t, e in tokens[i + 1:]):
                r.region = r.region or "Mouth"  # P_M_Up: M is short for mouth
            elif text in _SOUNDS:
                sounds.append((i, text))
            else:
                r.unknown.append(text)
        else:
            region, word = entry
            if region == "side":
                r.side = r.side or word
                continue
            if region == "!":
                r.effect = True
            elif region.startswith("?"):
                r.habit = r.habit or region[1:]
            elif region != "." and (not r.region or r.region == "Eye" and region in ("Cheek", "Teeth")):
                r.region = region
            if word and word not in r.words:
                r.words.append(word)
    if len(r.words) > 1:  # 恐ろしい子！ is not an exclamation mark
        r.words = [w for w in r.words if w not in ("Question", "Exclaim", "AngerMark", "Dots")] or r.words[:1]
    if sounds and not r.words and (r.region or not r.unknown):
        text = sounds[-1][1]
        if len(sounds) == 1 or r.region in ("", "Mouth"):
            r.sound = _SOUNDS[text]
            if r.prefix and r.prefix == text:
                r.sound = ""
    if r.sound and r.region in ("", "Mouth"):
        r.region = "Mouth"
    elif r.sound:
        r.sound = ""
    # にこりA / Pain_B: a last lone letter is a version, not a sound
    last = tokens[-1] if tokens else ("", "")
    if r.words and last[1] is None and re.match(r"[a-z]$", last[0]):
        r.variant += last[0].upper()
        if last[0] in r.unknown:
            r.unknown.remove(last[0])
    r.stem = " ".join([r.region or r.habit] + r.words + [r.sound] + r.unknown).strip().lower()
    return r


def label(r, region="", keep_part=False):
    """Short ASCII label. The part is left out because the control already sits next to it."""
    words = list(r.words)
    if r.sound:
        words = [r.sound]
    words += [u.title() for u in r.unknown if re.match(r"[a-z]{3,}$", u) and len(words) < 2]
    if words == ["Corner"] or keep_part and region and region not in words:
        words = [region] + words
    text = "".join(words[:3])
    return (text + r.variant) if text else ""
