# -*- coding: utf-8 -*-
"""What a short request means, by its words: which parts get FK controls, how they look, and which feature of the window is
meant. No model is needed for any of it; the model is only asked about requests without a known word."""

import re

from . import features

CREATE = r"追加|添加|作[成っ]|付け|加[上到]|추가|달아|달\s*[아어수]|만들|생성|넣|붙[여이]|심[어고]|세팅|셋업|설정|필요|\b(?:add|create|make|build|put|give|attach|set ?up|need|want)\b"
CONTROL = r"コントロー(?:ラー|ル)|控制器|绑定|リグ|컨트롤러?|콘트롤러?|컨틀롤러?|조종\s*(?:기|장치)|리깅|리그|(?<![a-z])fk(?![a-z])|controll?ers?|controls?|\brig(?:ging)?\b"
SECONDARY = r"세컨\s*(?:더|드|데)\s*리|\bsecondar(?:y|ies)\b|セカンダリー?|次级|次要"  # hair, clothes and all that hangs on a character
BONES = r"본|뼈|조인트|체인|bones?|joints?|chains?"
WHOLE = r"전체|바디|전신|온몸|몸통|리깅|리그|풀\s*세팅|body|full|whole|\brig(?:ging)?\b"
OFF = r"제거|삭제|지워|없애|\b(?:remove|delete)\b"
FIND = r"진단|분류|구분|찾아|판별|어떤|어느|어디|몇\s*개|목록|diagnos|find|which|where|list|how many"
SELECT = r"선택(?!\s*한|\s*된)|골라|\bselect\b(?!ed)"
PART = (  # the more special word first: what is found is taken out of the text
    ("bangs", r"앞머리|\bbangs\b|fringe|前髪|刘海"),
    ("hair", r"머리\s*카락|머릿결|옆머리|뒷머리|머리(?!\s*(?:본|뼈|통|카락))|헤어|포니\s*테일|트윈\s*테일|\bhairs?\b|ponytail|twintail|髪|头发|頭髮"),
    ("skirt", r"치마|스커트|드레스|\bskirts?\b|\bdress\b|スカート|裙"),
    ("sleeve", r"소매|\bsleeves?\b|袖"),
    ("cape", r"망토|케이프|\bcapes?\b|\bcloak\b|マント|披风"),
    ("ribbon", r"리본|끈|\bribbons?\b|リボン"),
    ("belt", r"벨트|허리띠|\bbelts?\b"),
    ("cloth", r"옷자락|옷|하의|상의|바지|셔츠|의상|의류|코트|재킷|자켓|\bclothe?s?\b|clothing|\boutfit\b|\bcoat\b|\bjacket\b|服|衣"),
    ("accessory", r"귀걸이|목걸이|장식|악세\S{0,3}리|액세\S{0,3}리|\baccessor(?:y|ies)\b|\bearrings?\b|necklace|飾り|饰"),
    ("ear", r"귀(?!엽|여)|\bears?\b|耳"),
    ("tail", r"꼬리|\btails?\b|尻尾|尾巴"),
    ("wing", r"날개|\bwings?\b|翼|翅"),
    ("flesh", r"가슴|살집|\bbreasts?\b|\bflesh\b|胸"),
)
REST = r"(?:나머지|남은|그\s*외|\brest\b|\bother\b).{0,10}(?:" + BONES + r")|(?:모든|전체|모두|\ball\b).{0,4}(?:" + BONES + r")"
JOIN = r"\s*(?:,|、|/|·|\+|&|이랑|랑|하고|와|과|및|그리고|and|,\s*and)\s*$"
NOT = r"\s*(?:에는|에|은|는|를|을|도|만)?\s*(?:빼|제외|말고|없이|하지\s*마|하지\s*말|건드리지|놔두|except)"
NOT_BEFORE = r"(?:no|not|without|except(?: for)?|skip|but not)\s+(?:the\s+|on\s+)*$"
SHAPE = (("Four Arrows", r"사방\s*화살표|four arrows"), ("Arrow", r"화살표|arrow"), ("Cube", r"큐브|상자|박스|정육면체|cube|\bbox\b"),
         ("Square", r"네모|사각형?|square"), ("Diamond", r"다이아(?:몬드)?|마름모|diamond"), ("Triangle", r"삼각형?|세모|triangle"),
         ("Cross", r"십자가?|cross"), ("Pin", r"핀(?:\s*모양)?|\bpin\b"), ("Foot", r"발\s*모양"), ("Circle", r"원형|동그라미|동그란|둥근|원\s*모양|circle"))
COLOR = (("red", r"빨간|빨강|빨갛|붉은|붉게|\bred\b|赤|红"), ("blue", r"파란|파랑|파랗|푸른|푸르|\bblue\b|青|蓝"), ("yellow", r"노란|노랑|노랗|yellow|黄"),
         ("green", r"초록|녹색|연두|green|緑|绿"), ("orange", r"주황|오렌지|orange"), ("purple", r"보라|자주|purple|violet|紫"),
         ("pink", r"분홍|핑크|pink"), ("cyan", r"하늘\s*색|청록|시안|cyan"), ("white", r"흰|하얀|하양|하얗|white|白"),
         ("black", r"검은|검정|까만|까맣|black|黒|黑"), ("gray", r"회색|gr[ae]y|灰"), ("brown", r"갈색|brown"))
# "Color by side", also said as the colors themselves
_BLUE, _GREEN, _L, _R = r"파랑|파란|파랗|블루|blue", r"초록|녹색|그린|green", r"왼\S*|좌측|left", r"오른\S*|우측|right"
BY_SIDE = (r"(?:좌우|양쪽|방향)\s*(?:별|에\s*맞\S*|따라|로|마다)\S*\s*(?:\S+\s*){0,2}?(?:색|칠|컬러)|(?:색|컬러)\S*\s*(?:\S+\s*)?좌우\s*(?:별|에\s*맞|따라|로|마다|구분)"
           r"|(?:색|컬러)\S*\s*(?:\S+\s*)?(?:3ds?\s*max|맥스)|(?:3ds?\s*max|맥스)\S*\s*(?:\S+\s*){0,2}?(?:색|컬러)|colou?r\S*\s.{0,20}by side"
           "|(?:%s).{0,12}(?:%s).{0,12}(?:%s).{0,12}(?:%s)|(?:%s).{0,12}(?:%s).{0,12}(?:%s).{0,12}(?:%s)" % (
               _L, _BLUE, _R, _GREEN, _R, _GREEN, _L, _BLUE))
STYLE = ("style.set", "style.shape", "style.color_by_side", "organize.lock")
BUILT_BY_RIG = ("skirt.follow", "limb.stretch", "limb.follow_hips", "limb.arm_switches", "fingers.auto", "fingers.build", "stretch.add",
                "limb.build", "spine.build", "limb.ik_follows")
ONE_OF = {"foot.shoes": ("shoe", "curve"), "style.set": ("color", "line_width"), "style.shape": ("shape", "scale", "rotate"),
          "limb.follow_hips": ("hands", "feet"), "fk.rotate_axes": ("x", "y", "z")}  # nothing to do without one of these
LEFT, RIGHT = r"왼|좌측|\bleft\b|左", r"오른|우측|\bright\b|右"
VALUE = {  # words for the choices of an argument, tried from top to bottom
    "copy_left_to_right": r"왼.{0,14}오른|left.{0,10}right", "copy_right_to_left": r"오른.{0,14}왼|right.{0,10}left",
    "copy_to_other": r"반대|다른|복사|copy", "look_at_soles": r"밑창|발바닥|sole", "clean_shapes": r"모양.{0,6}정리|clean",
    "unlock": r"해제|풀어|풀기|열어|unlock", "release": r"해제|풀어|풀기|그만|release|stop", "hide": r"숨|안\s*보|꺼|끄|hide",
    "show": r"보이|보여|표시|나타|켜|show", "reset": r"초기화|리셋|원래|제자리|reset", "remove": OFF, "apply": r"적용|반영|apply",
    "flip": r"뒤집|반대|flip", "mirror": r"좌우|미러|대칭|mirror", "restore": r"복원|불러|되돌|restore", "save": r"저장|save",
    "export": r"내보|export", "import": r"가져|불러|import", "rename": r"이름|rename", "delete": OFF,
    "key": r"키\s*(?:를|도)?\s*(?:찍|설정|잡|넣|추가|프레임)|\bkey", "camera": r"카메라|나를|날\s|저를|이쪽|camera|at me",
    "off": r"꺼|끄|off|없애", "on": r"켜|on\b|추가|만들", "fix_fit": r"fit", "fix_wrist": r"손목|wrist", "prepare": r"준비|prepare",
    "shapes": r"모양만|shape", "check": r"확인|검사|check", "fk": r"fk|이동", "scale": r"스케일|scale|비저빌",
    "world": r"월드|world", "root": r"루트|root", "parent": r"부모|parent", "main": r"메인|main", "chest": r"가슴|chest",
    "head": r"머리|head", "hips": r"골반|엉덩이|힙|hips?", "hand_or_foot": r"손|발|hand|foot", "original": r"원래|기본|original",
    "blender": r"블[렌랜]더|blender", "unreal": r"언리얼|unreal|\bue", "fbx": r"fbx|본\s*애니", "alembic": r"alembic|알렘빅|모양\s*그대로",
    "Heel": r"뒤꿈치|뒷꿈치|heel", "Ball": r"앞꿈치|볼\b|ball", "ToeTip": r"발끝|toe", "Full": r"고정|잠|lock|full",
    "Linear": r"직선|linear", "Smooth": r"부드|smooth", "Sharp": r"날카|sharp", "pole": r"폴|무릎|팔꿈치|pole", "ik": r"손|발|ik",
    "IK": r"(?<![a-z])ik(?![a-z])", "FK": r"(?<![a-z])fk(?![a-z])",
}
PAGE = {"import": r"가져오기|임포트|import", "bones": r"본\s*이름|bone names?", "fk": r"fk", "quick": r"퀵|quick", "limbs": r"팔|다리|limb",
        "spine": r"척추|spine", "stretch": r"스트레치|stretch", "face": r"얼굴|표정|face", "library": r"라이브러리|library",
        "mirror": r"미러|mirror", "style": r"스타일|style", "organize": r"정리|organize", "picker": r"피커|picker",
        "overlap": r"오버랩|overlap", "mocap": r"모캡|모션|mocap",
        "export": r"블[렌랜]더|언리얼|내보내기|blender|unreal|export"}
POSE = (("Fist", r"주먹|fist"), ("V", r"브이|\bv\b|peace"), ("Point", r"가리|point"), ("Heart", r"하트|heart"),
        ("Microphone", r"마이크|microphone"), ("Relax", r"편안|힘\s*빼|릴렉스|relax"), ("Happy", r"웃|행복|기쁜|happy|smil"),
        ("Angry", r"화난|화내|분노|angry"), ("Sad", r"슬[픈프퍼]|우울|sad"), ("Shy", r"부끄|수줍|shy"),
        ("Surprise", r"놀[란라]|surpris"), ("Serious", r"진지|serious"))
SHOE = (("High Heels", r"하이힐|힐|구두|heels"), ("Boots", r"부츠|boots"), ("Sneakers", r"운동화|스니커|sneakers"),
        ("Barefoot", r"맨발|barefoot"), ("Rigid Shoes", r"딱딱|rigid"))


INSTEAD = r"\S+\s*(?:말고|아니고|대신에?)\s+(?=\S)|\binstead of (?:an? |the )?\w+|\bnot (?:an? |the )?\w+(?= but)"  # "a circle, not a cube"


def _first(table, text):
    text = re.sub(INSTEAD, " ", text)
    return next((name for name, pattern in table if re.search(pattern, text)), None)


def is_not(text, m):
    return bool(re.match(NOT, text[m.end():]) or re.search(NOT_BEFORE, text[:m.start()]))


def _mask(text, spans):
    for a, b in spans:
        text = text[:a] + " " * (b - a) + text[b:]
    return text


def parts(text):
    """(parts that are asked for, parts that are not wanted, where they stand in the text)"""
    left, hits = text, []
    for name, pattern in PART:
        for m in re.finditer(pattern, left):
            hits.append((m.start(), m.end(), name))
        left = _mask(left, [(a, b) for a, b, n in hits if n == name])
    hits.sort()
    yes, no, after = [], [], None
    for a, b, name in reversed(hits):
        m = re.compile(re.escape(text[a:b])).match(text, a)
        # "hair and clothes excluded": what is joined to an excluded part is excluded as well
        out = is_not(text, m) or bool(after and after[1] and re.fullmatch(JOIN[:-1], text[b:after[0]]))
        (no if out else yes).insert(0, name)
        after = (a, out)
    yes = [p for p in dict.fromkeys(yes) if p not in no]
    return yes, list(dict.fromkeys(no)), [(a, b) for a, b, _n in hits]


def side(text):
    left, right = bool(re.search(LEFT, text)), bool(re.search(RIGHT, text))
    return "L" if left and not right else "R" if right and not left else ""


def look(text, size=None):
    """Options of a new control that are in the text."""
    out = {}
    shape, color = _first(SHAPE, text), _first(COLOR, text)
    m = re.search(r"#[0-9a-f]{6}\b", text)
    if shape:
        out["shape"] = shape
    if m or color:
        out["color"] = m.group(0) if m else color
    if size:
        out["size"] = size
    width = line_width(text)
    if width:
        out["line_width"] = width
    if re.search(r"스케일\s*(?:컨스트레인|구속|도|연결)|scale constraint", text):
        out["scale_constraint"] = True
    if re.search(r"부모.{0,8}(?:따라가지|안\s*따라|무시|없이)|not follow|no follow", text):
        out["follow_parent"] = False
    return out


def line_width(text):
    m = re.search(r"(?:굵기|두께|line width|width)\s*(?:를|는|은|=|:|to)?\s*(\d+(?:\.\d+)?)", text)
    if m:
        return min(10.0, max(.5, float(m.group(1))))
    if re.search(r"너무\s*(?:굵|두꺼)|(?:굵|두꺼)\S*\s*보|too thick", text):
        return 1.0
    if re.search(r"너무\s*(?:얇|가늘)|(?:얇|가늘)\S*\s*보|too thin", text):
        return 4.0
    return 4.0 if re.search(r"굵게|두껍게|굵은|두꺼운|thick", text) else 1.0 if re.search(r"얇게|가늘게|얇은|가는\s*선|thin", text) else None


def limb(text):
    s = side(text)
    arm, leg = re.search(r"팔(?!꿈치?\s*만)|손|\barms?\b|\bhands?\b", text), re.search(r"다리|발|무릎|\blegs?\b|\bfoot|\bfeet\b|knee", text)
    if arm and leg or not arm and not leg:
        return "all" if arm or re.search(r"전부|모두|전체|\ball\b", text) else None
    kind = "arm" if arm else "leg"
    return {"L": "left_", "R": "right_"}[s] + kind if s else kind + "s"


def arguments(row, text, size=None, found=(), masked=""):
    """(arguments of this feature that are in the text, needed ones that are not)"""
    out = {}
    for key, rule in row["schema"]["properties"].items():
        choice, value = rule.get("enum"), None
        if key == "limb":
            value = limb(text)
        elif key in ("hand", "foot", "source") and choice:
            value = {"L": "left", "R": "right"}.get(side(text), "both" if "both" in choice else None)
            a, b = re.search(LEFT, text), re.search(RIGHT, text)
            if key == "source" and a and b:  # from the one that is named first
                value = "left" if a.start() < b.start() else "right"
        elif key == "side":
            value = side(text) if found else None
        elif key == "parts":
            value = list(found) or None
        elif key == "shape":
            value = _first(SHAPE, text)
        elif key == "color":
            value = look(text).get("color")
        elif key == "line_width":
            value = line_width(text)
        elif key == "scale" and rule["type"] == "number":
            value = size
        elif key == "pose":
            value = _first(POSE, text)
        elif key == "shoe":
            value = _first(SHOE, text)
        elif key == "page":
            value = next((k for k, p in PAGE.items() if re.search(p, text)), None)
        elif key in ("show", "edit", "automatic"):
            value = not re.search(r"숨|안\s*보|꺼|끄|끝|나가|종료|수동|hide|off", text)
        elif key == "key":
            value = bool(re.search(VALUE["key"], text)) or None
        elif key in ("hands", "feet"):
            value = bool(re.search(r"손|hand" if key == "hands" else r"발|foot|feet", text))
        elif key == "name" and row["name"] != "organize.group":
            m = re.search(r"[\"'“‘「]([^\"'”’」]{1,60})[\"'”’」]", text)
            value = m.group(1) if m else None
        elif key in ("x", "y", "z") and rule["type"] == "number":
            m = re.search(r"(?<![a-z])" + key + r"\s*(?:축|axis)?\s*(?:으로|로|을|를|=|:|by)?\s*(-?\d+(?:\.\d+)?)", text)
            value = float(m.group(1)) if m else None
        elif choice and key in ("program", "file"):
            value = next((v for v in VALUE if v in choice and re.search(VALUE[v], text, re.I)), None)
        elif choice and key in ("action", "at", "to", "on_off", "what", "contact", "space", "curve", "control"):
            value = next((v for v in VALUE if v in choice and re.search(VALUE[v], masked or text)), None)
        if value is not None and value != "":
            out[key] = value
    missing = [k for k in row["schema"]["required"] if k not in out]
    one_of = ONE_OF.get(row["name"], ())
    if one_of and not any(out.get(k) for k in one_of):
        missing.append(one_of[0])
    return out, missing


def ask_parts(cpu, text):
    """The model says which parts are meant, when no known word is in the request."""
    got = cpu.pick("Which parts of a character does the request name? hair, bangs, skirt, cloth (any garment), sleeve, cape, "
                   "ribbon, belt, accessory (jewelry, props on the body), ear, tail, wing, flesh (breast). none if no part is named.",
                   text, [p for p, _pattern in PART] + ["none"], 4)
    return [p for p in got if p != "none"]


def ask_feature(cpu, text, size=None):
    """The model picks a page and then a feature, so that neither list is long. None when nothing fits."""
    pages = list(dict.fromkeys(r["page"] for r in features.ROWS))
    codes = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    about = "\n".join("{} = {}: {}".format(codes[i], p, ", ".join(
        r["en"].lower() for r in features.ROWS if r["page"] == p)[:210]) for i, p in enumerate(pages))
    got = cpu.pick("A Maya rigging tool has these pages. Answer with the letter of the page that does what the user asks. "
                   "Z if none does.\n" + about, text, list(codes[:len(pages)]) + ["Z"])[0]
    if got == "Z":
        return None
    rows = [r for r in features.ROWS if r["page"] == pages[codes.index(got)]][:25]
    about = "\n".join("{} = {} ({}). {}".format(codes[i], r["en"], r["ko"], r["text"][:90]) for i, r in enumerate(rows))
    got = cpu.pick("Answer with the letter of the feature that does what the user asks. Z if none does.\n" + about, text,
                   list(codes[:len(rows)]) + ["Z"])[0]
    if got == "Z":
        return None
    row = rows[codes.index(got)]
    if row["removes"] and not re.search(OFF, text):
        return None
    args, missing = arguments(row, text, size, parts(text)[0], text)
    return row["name"], args, missing


def complete(cpu, text, wanted):
    """The model fills in choices that are still missing. Returns the same list."""
    for name, args, missing in wanted:
        row = features.BY_NAME[name]
        for key in list(missing):
            choice = row["schema"]["properties"][key].get("enum")
            if cpu and choice:
                got = cpu.pick("The user asks for: {}. Which value of '{}' is meant? {} Answer unknown if the request does not "
                               "say.".format(row["en"], key, row["schema"]["properties"][key]["description"]), text,
                               list(choice) + ["unknown"])[0]
                if got != "unknown":
                    args[key] = got
                    missing.remove(key)
    return wanted


def _fitting(text):
    """Features whose words are in the text: [(row, match)], the longest match first, none that overlaps another one."""
    off, hits = bool(re.search(OFF, text)), []
    for row in features.ROWS:
        m = row["say"] and row["say"].search(text)
        if m and not row["removes"] and re.search(r"빼|제외|없이|말고|without|except", m.group(0)):
            continue
        if m and (row["removes"] or not off or re.search(OFF, row["say"].pattern)) and not is_not(text, m):
            hits.append((row, m))
    hits.sort(key=lambda h: (-h[0]["removes"], h[1].start() - h[1].end()))
    out = []
    for row, m in hits:
        # "make the controls red cubes" is two requests that share the word for control
        if all(m.end() <= o.start() or m.start() >= o.end() or {row["name"], r["name"]} == {"style.set", "style.shape"}
               for r, o in out):
            out.append((row, m))
    return sorted(out, key=lambda h: h[1].start())


def read(text, existing=False, size=None):
    """{"parts": arguments of add_part_fk or None, "features": [(name, arguments, missing)], "diagnose": bool, "rest": what is left
    of the text for the tasks, "without": parts that shall not get controls}"""
    out = {"parts": None, "features": [], "diagnose": False, "rest": text, "without": []}
    want, without, spans = parts(text)
    control, create = re.search(CONTROL, text), re.search(CREATE, text)
    hits, second = _fitting(text), re.search(SECONDARY, text)
    if second:  # the parts as a whole, or only the ones that are named with it
        spans += [m.span() for m in re.finditer(SECONDARY, text)]
        if is_not(text, second):
            without = without or list(features.part_fk.USUAL)
        else:
            want, control = want or [p for p in features.part_fk.USUAL if p not in without], control or second
    if (want or spans) and re.search(FIND, text) and re.search(BONES, text) and not (control and create):
        out.update(diagnose=True, rest=re.sub(FIND, " ", _mask(text, spans)))
        return out
    if not want and (without and re.search(r"나머지|전부|모두|다\s|rest|everything", text) or re.search(REST, text)) and (
            control and create) and not re.search(r"선택", text):
        want = [p for p in features.part_fk.USUAL if p not in without]
        spans += [m.span() for m in re.finditer(REST, text)]
    for row, m in hits:  # "the skirt follows the legs" is about the skirt itself, not about controls on it
        if not (row["on"] or "parts" in row["schema"]["properties"]):
            inside = {n for n in want for a, b in spans if m.start() <= a and b <= m.end() and parts(text[a:b])[0] == [n]}
            want = [w for w in want if w not in inside]
            spans = [(a, b) for a, b in spans if not (m.start() <= a and b <= m.end() and parts(text[a:b])[0][0] in inside)]
    others = [h for h in hits if h[0]["name"] not in STYLE]
    aimed = [h for h in others if h[0]["on"] or {"parts", "nodes"} & set(h[0]["schema"]["properties"])]
    make = want and (control and create or not hits and (control or create)) and not re.search(SELECT, text) and not re.search(OFF, text)
    if size and re.search(r"크게|크기|키워|작게|줄여|확대|축소|bigger|larger|smaller|resize", text) and not create:
        make = False
        if want and not hits:
            out["features"].append(("style.shape", dict(parts=want, scale=size, **({"side": side(text)} if side(text) else {})), []))
            spans += [m.span() for m in re.finditer(CONTROL, text)]
            out["rest"] = re.sub(r"크게|크기|키워|작게|줄여|확대|축소|bigger|larger|smaller|resize", " ", _mask(text, spans))
            return out
    if make and not aimed:
        hits, own = [h for h in others if not any(a < h[1].end() and h[1].start() < b for a, b in spans)], text
        out["parts"] = dict(parts=want, **look(own, size))
        if side(own):
            out["parts"]["side"] = side(own)
        out["without"] = without
        rest = _mask(text, spans)
        rig = not second and len(re.findall(CONTROL, text)) > 1 and re.search(r"리깅|리그|\brig", rest)
        if not rig and not re.search(r"바디|전신|온몸|몸통|전체|body|full|whole", rest):
            rest = re.sub(CONTROL, " ", rest)
        text = rest
    if re.search(r"선택\s*(?:한|된)|selected", text) and re.search(BONES, text) and create:
        hits = [h for h in hits if h[0]["name"] not in STYLE]
    taken = []
    for row, m in hits:
        rest = _mask(text, [m.span()])
        if row["name"] in ("style.set", "style.shape") and any(h[0]["name"] == "mirror.controls" for h in hits) and \
                not arguments(row, text, size, (), text)[0]:
            taken.append(m.span())  # "make the shape of both sides equal" is a request to mirror only
            continue
        if row["name"] in BUILT_BY_RIG and re.search(WHOLE, rest) and not existing:
            continue  # an option of the rig that is asked for with it
        args, missing = arguments(row, text, size, want if out["parts"] is None else (), text)
        out["features"].append((row["name"], args, missing))
        taken.append(m.span())
    if taken:
        rest = _mask(text, taken + (spans if out["parts"] is None else []))
        if not re.search(WHOLE, rest):
            rest = re.sub(CONTROL, " ", rest)
        for _name, pattern in COLOR + SHAPE:
            rest = re.sub(pattern, " ", rest)
        rest = re.sub(r"색\S{0,3}|" + OFF, " ", rest)
        text = rest
    out["rest"] = text
    return out
