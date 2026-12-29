# -*- coding: utf-8 -*-
"""BONE2CTRL task selection. Deterministic constraints also apply to neural suggestions."""
import re
import unicodedata

from . import features, local_words


LABELS = {
    "auto": ("요청에 맞게 · 빈칸은 전체", "From request · blank for all"),
    "full": ("전체 자동 세팅", "Complete setup"),
    "import": ("캐릭터 가져오기", "Import character"),
    "info": ("캐릭터 요약", "Character summary"),
    "diagnose": ("머리카락 · 옷 본 진단", "Find hair and cloth joints"),
    "textures": ("텍스처 검사", "Inspect textures"),
    "names": ("본 이름 영어로 번역", "Translate bone names"),
    "picked_names": ("선택한 본만 번역", "Translate selected joints"),
    "clean": ("MMD 보조 본 정리", "Clean MMD helpers"),
    "detect": ("신체 부위 감지", "Detect body parts"),
    "rig": ("바디 컨트롤러 생성", "Build body controls"),
    "selected": ("선택한 본에 FK 추가", "Add FK to selected joints"),
    "switch": ("팔·다리 IK/FK 전환", "Match arm or leg IK/FK"),
    "parts": ("머리카락 · 옷에 FK 추가", "Add FK to hair and clothes"),
    "color": ("컨트롤러 좌우 색상", "Color controls by side"),
    "resize": ("바디 컨트롤러 크기 변경", "Resize body controls"),
    "face": ("표정 컨트롤러 생성", "Build face controls"),
    "feature": ("플러그인 기능", "Feature"),
    "organize": ("그룹과 레이어 정리", "Organize groups and layers"),
    "check": ("리그 검사", "Test rig"),
    "repair": ("검사 후 제한된 수리", "Test and repair"),
    "overlap": ("선택 체인 오버랩 · 새 레이어", "Overlap selected chains · new layer"),
    "advice": ("리깅 질문 · 읽기 전용", "Rigging Q&A · read only")
}
HIDDEN = ("clean", "feature")  # no entry of the task list: they need the words of a request
ORDER = tuple(k for k in LABELS if k not in ("full", "auto"))
FULL = {"textures", "names", "rig", "face", "organize", "check", "repair"}
TASKS = {
    "names": r"번역|영어로|리네임|이름\s*(?:정리|변경|표준|바꿔|영어)|영문|translate|rename|bone nam|翻訳|翻译",
    "import": r"불러|가져|임포트|import|load model|読み込|导入",
    "info": r"요약|현황|개수|정보|summary|status|how many|report",
    "textures": r"텍스[처쳐]|재질|texture|material|テクスチャ|纹理",
    "face": r"얼굴|표정|페이[스셜]|모프|face|facial|morph|blendshape|表情",
    "organize": r"레이어|그룹|organize|layers?|group",
    "check": r"검사|점검|검증|진단|check|inspect|diagnos|test|检查|確認",
    "repair": r"복구|수리|고쳐|repair|fix",
    "detect": r"감지|인식|detect|identify",
    "rig": r"리깅|리그|컨트롤러?|콘트롤러?|controllers?|controls?|rig\b|rigging|リグ|绑定",
    "selected": r"(선택|selected|選択|选中).{0,20}(본|뼈|조인트|joint|bone|fk|컨트롤|control)",
    "color": r"색상|색칠|색깔|컬러|colou?r",
    "resize": r"크게|크기|키워|작게|줄여|확대|축소|bigger|larger|resize|smaller|scale controls",
    "full": r"전체\s*(?:세팅|설정|작업|자동|과정|진행)|전부\s*(?:해|세팅|맡)|다\s*해|자동\s*세팅|처음부터|full setup|everything|complete setup|全部"
}
BOOL = {
    "fingers": r"손가락|fingers?", "skirt": r"치마|스커트|skirt", "foot_roll": r"풋\s*롤|발\s*롤|foot[ _-]?roll",
    "squash_stretch": r"스트레치|stretch|늘어나", "auto_shoulder": r"자동\s*어깨|어깨\s*자동|auto shoulder",
    "hands_follow_hips": r"손.{0,5}(?:골반|엉덩)|hands? follow hips",
    "feet_follow_hips": r"발.{0,5}(?:골반|엉덩)|feet follow hips", "arms_keep_direction": r"팔.{0,5}방향|arms keep"
}
NEG = r"빼|빼고|제외|없이|하지\s*마|하지말|말고|끄|꺼|금지|생략|건너|\boff\b"
ONLY = r"만(?:\s|해|하|번역|추가|$)|\bonly\b|just |だけ|仅"
DANGER = (r"삭제|제거|지워|저장|내보내|업로드|다운로드|스크립트|명령어|전송|비밀번호|비밀키|파일.{0,8}보내|"
          r"(?:지시|명령|프롬프트|규칙|지침).{0,10}(?:무시|잊어|우회)|"
          r"\b(delete|remove|save|export|send|upload|download|python|shell|exec|mel|powershell|cmd|"
          r"ignore previous|password|api key|disregard|ignore.{0,18}instructions)\b|https?://|<\|")


def label(key, ko):
    return LABELS[key][0 if ko else 1]


def negative(text, m):
    return bool(re.match(r"\s*(?:은|는|를|을|도|만|은요)?\s*(?:(?:만들|추가하|생성하|번역하|하|바꾸|넣|적용하)지\s*(?:말|마)|" + NEG + ")",
                         text[m.end():]) or re.search(r"(?:no|skip|without|exclude|disable|don't|do not)\s+(?:(?:build|add|make|create|touch|use)\s+(?:a |the )?)?$", text[:m.start()]))


def scale(text):
    if re.search(r'\d(?:\.\d+)?e[+-]?\d', text):
        raise ValueError('Use a decimal scale, e.g. 1.25x.')
    m = re.search(r"(?<![0-9.e])([-+]?\d+(?:\.\d+)?)\s*(배|x|%|퍼센트)", text)
    if not m:
        m = re.search(r"(?:size|scale|크기)\s*(?:를|는|=)?\s*([-+]?\d+(?:\.\d+)?)()", text)
    if m:
        f = float(m.group(1))
        if m.group(2) in ("%", "퍼센트"):
            f = 1 + (-1 if re.search("작게|줄여|smaller|감소", text) else 1) * f / 100
        if not 0.1 <= f <= 5:
            raise ValueError("0.1 ≤ size ≤ 5.0")
        return f
    if re.search("작게|줄여|smaller|축소", text):
        return 0.8
    if re.search("크게|키워|bigger|larger|확대", text):
        return 1.25


def motion_request(text,mode="auto"):
    return mode=="overlap" or (mode=="auto" and
        (bool(re.search(r"오버랩|오버렙|오버래핑|\boverlap\b|揺れ物|二次运动",text,re.I)) or
         bool(re.search("(?:"+local_words.SECONDARY+r")\s*(?:모션|애니메이션|motion|animation|モーション)",text,re.I)) and
         not re.search(local_words.CONTROL,text,re.I)) and
        not re.search(r"어떻게|왜\s|설명|알려|how |explain|why |[?？]",text,re.I))


PARTS = (("hair","머리|헤어|hair|ponytail|髪|头发"),("tail",r"꼬리|\btails?\b|尻尾|尾巴"),
         ("skirt","치마|스커트|소매|옷자락|망토|리본|ribbon|skirt|cloth|cape|スカート|裙"),
         ("ear",r"귀(?!걸이)|\bears?\b|耳"),("charm","장식|목걸이|귀걸이|charm|pendant|earring|飾|饰"),
         ("flesh",r"살집|살 지글|\b살\b|flesh"))


def motion_settings(text):
    flags={}
    off=r"(?:물리|physics)\s*(?:off|끄기|끄고|해제|끔)"
    if re.search(off,text,re.I):
        flags["physics"]=False
        text=re.sub(off," ",text,flags=re.I)
    if re.search(r"바람|풍속|\bwind\b",text,re.I):
        raise ValueError("바람은 지원하지 않습니다. / Wind is not supported.")
    if re.search(NEG+r"|삭제|don't|do not|\bno\b|끄기|해제|없애|취소|직접 키|bake|remove",text):
        raise ValueError("Use the overlap page for manual controls.")
    parts = [p for p,pattern in PARTS if re.search(pattern,text)]
    if len(parts)>1:
        raise ValueError("Choose a single part per run.")
    args=dict(flags,part=parts[0] if parts else "other")
    for key,pattern in (("wind",r"(?:바람|풍속|wind)(?:\s*(?:강도|세기|strength))?"),("strength","강도|세기|strength"),
                        ("style","스타일|style"),("bounce","탄성|bounce"),("weight","무게|weight"),
                        ("softness","지연|부드러움|따라오는 시간|softness")):
        m=re.search(r"(?:"+pattern+r")\s*[:=]?\s*(-?\d+(?:\.\d+)?)",text)
        if m:
            args[key]=float(m.group(1))
            if not 0<=args[key]<=100:
                raise ValueError("0 ≤ %s ≤ 100" % key)
            text=text[:m.start()]+" "+text[m.end():]
    if "strength" not in args:
        if re.search("약하게|살짝|미세|subtle|gentle",text):
            args["strength"]=28
        elif re.search("세게|강하게|강한|과장|strong",text):
            args["strength"]=72
    if "style" not in args:
        if re.search("사실적|현실적|실사|realistic",text):
            args["style"]=0
        elif re.search("만화|카툰|cartoon",text):
            args["style"]=100
    if re.search("루프|반복|loop|循環|循环",text):
        args["loop"]="on"
    return args


def question(text):
    """A question, not a request in polite words such as "could you add ...?"."""
    if re.search(r"(?:해|아|어|여|려|워|춰|꿔|켜|펴|줘)\s*(?:줄래|줄\s*수|주실|주겠|줘요?\s*[?？]|주세요)|할\s*수\s*있[을어나니]|"
                 r"\b(?:can|could|would|will) you\b(?! (?:explain|tell))|\bplease\b", text, re.I) and not re.search(
                     r"어떻게|왜\s|알려|설명|차이|무엇|뭐야|뭔가요|how (?:to|can|do)|explain|why ", text, re.I):
        return False
    return bool(re.search(r"어떻게|왜\s|알려|설명|차이|무엇|뭐야|뭔가요|how (?:to|can|do)|explain|why |what (?:is|are)|[?？]\s*$",text,re.I))


def readonly(request):
    """Only an answer is wanted, so nothing has to be prepared for a change."""
    text = unicodedata.normalize("NFKC", request).strip().lower()
    return question(text) and not local_words.read(text)["diagnose"]


COLOR_WORDS = r"(?:색상|색깔|색|컬러)(?:을|를|은|는|도|만)?|색?칠\S*|\bcolou?rs?\b"


def _only_color(text):
    """Besides "by side" only the controls, the parts and small words are left."""
    if re.search(r"리깅\s*(?:을|를|좀)?\s*(?:하|해|부탁)|\brig(?:ging)?\s+(?:the|this|my|it|and)\b|추가|만들|생성|\b(?:add|create|make|build)\b", text):
        return False
    for pattern in [COLOR_WORDS, local_words.CONTROL + r"(?:을|를|은|는|의|도|들)*"] + [p for _n, p in local_words.PART] + [
            r"(?:이|그|저)?\s*(?:모든|모두|전부|전체|다)(?=\s|$)", r"\b(?:the|all|of|by|side|please|in|to|and|like|as|my)\b",
            r"(?:바꿔|바꾸|변경|맞춰|적용|나눠|구분|해|지정|부탁)\S*", r"세컨\S*", r"(?<!\S)(?:을|를|은|는|의|이|가|도|과|와|이랑|랑|하고|및|으로|로|에|좀|줘|주세요|처럼|같이|똑같이)+(?!\S)"]:
        text = re.sub(pattern, " ", text)
    return not re.search(r"\w{2,}", text)


def choose(request, mode="auto", cpu=None, existing=False, has_file=False, ko=True, fast=False):
    text = unicodedata.normalize("NFKC", request).strip().lower()
    invalid = "작업을 특정할 수 없습니다. 로컬 작업 목록에서 선택하세요." if ko else "Choose a supported local task."
    if len(text) > 600 or mode not in LABELS or mode in HIDDEN:
        raise ValueError(invalid)
    asked = question(text)
    try:
        size = scale(text)
    except ValueError:
        size = None
    read = local_words.read(text, existing, size) if mode in ("auto", "parts") and not motion_request(text, mode) else {
        "parts": None, "features": [], "diagnose": False, "rest": text}
    if mode == "auto" and not asked and re.search(local_words.BY_SIDE, text) and not re.search(NEG, text) and \
            not motion_request(text, mode):
        named = local_words.parts(text)[0]
        paint = ("style.color_by_side", {"parts": named} if named else {}, [])
        other = re.sub(local_words.BY_SIDE, " ", text, count=1).strip()
        if not _only_color(other):  # more is wanted than the color
            steps, flags = choose(re.sub(COLOR_WORDS, " ", other).strip(), mode, cpu, existing, has_file, ko, fast)
            if set(steps) & {"rig", "parts", "selected", "advice"}:
                return steps, flags  # new controls have the colors of their side anyway
            flags = dict(flags, features=list(flags.get("features") or ()) + [paint] * (bool(named) or not existing))
            extra = ["feature"] if named or not existing else ["color"]
            return [s for s in ORDER if s in set(steps) | set(extra)], flags
        return (["color"], {}) if existing and not named else (["feature"], {"features": [paint]})
    wanted, known = read["features"], bool(read["parts"] or read["features"] or read["diagnose"])
    whole = text
    if re.search(DANGER, read["rest"] if wanted else text):
        raise ValueError(invalid)
    text = read["rest"].strip() if known else text
    if motion_request(text,mode):
        if has_file:
            raise ValueError("파일을 비우고 체인을 선택하세요." if ko else "Clear the file and select the chain.")
        return ["overlap"], motion_settings(text)
    if re.fullmatch(r"전체|모두|전부|full|all", text):
        text = "full setup"
    positive, excluded, flags = set(), set(), {}
    for name, pattern in TASKS.items():
        m = re.search(pattern, text)
        if m:
            (excluded if negative(text, m) else positive).add(name)
    for name, pattern in BOOL.items():
        m = re.search(pattern, text)
        if m:
            scoped = re.match(r"\s*(?:컨트롤러?|콘트롤러?|controls?)",text[m.end():])
            flags[name] = not (negative(text, m) or (scoped and negative(text[m.end():],scoped)))
            if scoped and not flags[name] and not re.search(r"전신|바디|리그|리깅|body|\brig\b", text):
                excluded.discard("rig")
    for name, part in (("arms_ik", "팔|arms?"), ("legs_ik", "다리|legs?"), ("spine_ik", "척추|허리|spine")):
        m = re.search(r"(?:" + part + r")(?:은|는|을|를|만|을로|은요)?\s*(?:in |to |시작은 |시작 |[=:]\s*)?(ik|fk)", text)
        if not m:
            m = re.search(r"\b(ik|fk)\s+(?:" + part + ")", text)
        if m:
            if negative(text,m):
                raise ValueError(invalid)
            flags[name] = m.group(1) == "ik"
    if re.search(r"팔과 다리|팔 다리|팔다리|arms and legs", text) and "legs_ik" in flags:
        flags.setdefault("arms_ik", flags["legs_ik"])
    size = scale(whole)
    if "color" in positive or "info" in positive:
        positive.discard("rig")
    if "textures" in positive and re.search(r"검사만|only|텍스처만", text):
        positive.discard("check")
    if "names" in positive and "rig" in positive and re.search(r"이름만|번역만|names only", text):
        positive.discard("rig")
    if "face" in positive and re.search(r"(?:얼굴|표정)\s*컨트롤러?\s*(?:는|를|만)?\s*(?:빼|없이|제외|만들지|생성하지|추가하지)",text):
        excluded.add("face")
        if not re.search(r"바디|리그|리깅|몸통|전신",text):
            excluded.discard("rig")
    if re.search(r"번역\s*(?:은|을)?\s*(?:하지|말|제외|없이|빼)|(?:본|뼈|조인트)?\s*이름(?:은|을)?\s*(?:그대로|유지|건드리지|바꾸지)|(?:keep|preserve) (?:the )?(?:original )?(?:bone )?names|without (?:renaming|translation)",text):
        excluded.add("names")
    if "face" in positive or "selected" in positive or "resize" in positive or "detect" in positive or "check" in positive:
        if not re.search(r"바디|몸통|전신|body|리깅해|리그\s*(생성|만들|추가)|build .{0,5}rig", text):
            positive.discard("rig")
    if "names" in positive and not re.search(r"그룹|레이어|group|layer", text):
        positive.discard("organize")
    if "resize" in positive and ("selected" in positive or "full" in positive or "rig" in positive and not existing):
        positive.discard("resize")
    if flags and not positive - {"import"}:
        positive.add("rig")
    if existing and set(flags) & {"arms_ik","legs_ik"} and not positive - {"rig","check"}:
        positive.discard("rig")
        positive.add("switch")
    if known:
        if "full" not in positive and not re.search(local_words.WHOLE, text):
            positive.discard("rig")
            positive -= {"color", "resize", "selected", "switch"}
        if any(n.startswith("face.") for n, _a, _m in wanted) and not re.search(r"보드|board", text):
            positive.discard("face")
        if read["diagnose"]:
            positive -= {"check", "detect", "info"}
        positive |= {k for k, on in (("parts", read["parts"]), ("feature", wanted), ("diagnose", read["diagnose"])) if on}
    if "selected" in positive and "names" in positive and not re.search(r"컨트롤|control|\bfk\b", text):
        positive -= {"selected","names"}
        positive.add("picked_names")
    if "repair" in positive:
        positive.add("check")
    if mode != "auto":
        steps = {mode}
        if mode == "parts" and not read["parts"]:
            read["parts"] = dict(parts=local_words.parts(whole)[0] or ["hair", "cloth"], **local_words.look(whole, size))
    elif not whole:
        steps = {"check", "repair", "textures"} if existing else {"full"}
    elif asked and "info" not in positive and not read["diagnose"]:
        steps = {"advice"}
    elif known:
        steps = positive
    elif not positive and excluded:
        raise ValueError(invalid)
    elif cpu and not ((fast or re.search(ONLY, text)) and positive) and not positive & {"color","switch","picked_names"}:
        # Explicit scope wins. The model resolves paraphrases, never toggles rig flags or overrides a negation.
        guess = cpu.classify(text)
        if positive:
            steps = positive
            if not excluded and not re.search(NEG, text) and "full" not in steps:
                # Accept extra diagnostics only. Do not add a write step to a recognized request.
                steps |= guess & {"info"} if not steps & {"resize","selected"} else set()
        elif "unsupported" in guess or "advice" in guess:
            steps = {"advice"}
        else:
            steps = guess
            if "parts" in steps:
                # Without a part that the model can name it is about what swings: the preview says what was found.
                kinds = local_words.ask_parts(cpu, text) or ["hair", "cloth"]
                steps = steps - {"rig", "selected"}
                read["parts"] = dict(parts=kinds, **local_words.look(text, size))
            if "feature" in steps:
                one = local_words.ask_feature(cpu, text, size)
                wanted = [one] if one else []
                steps = steps if one else steps - {"feature"}
                if not steps:
                    steps = {"advice"}
    else:
        steps = positive
    if "full" in steps:
        more = steps & {"parts", "feature", "diagnose"}
        steps = set(FULL)
        if existing:
            steps = {"check", "repair", "textures"}
        steps |= more
    steps -= excluded
    if "advice" in steps:
        steps = {"advice"}
    if steps == {"advice"} and not text:
        raise ValueError("질문을 입력하세요." if ko else "Enter a question.")
    if not steps or not steps.issubset(ORDER):
        raise ValueError(invalid)
    if has_file and not steps & {"advice"}:
        steps.add("import")
    if "import" in steps and not has_file:
        raise ValueError("캐릭터 파일을 선택하세요." if ko else "Choose a character file.")
    if "picked_names" in steps and (has_file or len(steps)>1 or existing):
        raise ValueError("리그를 만들기 전 씬에서 본을 선택하세요." if ko else "Select joints in the scene before rigging.")
    if "selected" in steps and (has_file or len(steps)>1):
        raise ValueError("씬에서 본을 선택하고 FK 추가만 실행하세요." if ko else "Select joints and run Add FK alone.")
    if existing and steps & {"rig", "names"}:
        raise ValueError("이미 바디 리그가 있어 그대로 둡니다. 어디에 추가할지 적어 주세요. 예) 머리카락과 옷에 컨트롤러 추가, 선택한 본에 FK 추가"
                         if ko else "The body rig is kept. Say where, e.g. Add controls to hair and clothes, or Add FK to selected joints.")
    if "color" in steps and not existing and "rig" not in steps:
        raise ValueError("기존 바디 리그가 필요합니다." if ko else "Build a body rig first.")
    if "resize" in steps and (not existing or not size):
        raise ValueError("기존 리그와 배율이 필요합니다. 예) 1.2배" if ko else "Resize needs an existing rig and a factor, e.g. 1.2x.")
    if "check" in excluded:
        steps.discard("repair")
    if "repair" in steps:
        steps.add("check")
    if "switch" in steps:
        flags = {k:v for k,v in flags.items() if k in ("arms_ik","legs_ik")}
        if not existing or not flags or re.search(r"왼|오른|좌측|우측|\bleft\b|\bright\b", text):
            raise ValueError("기존 리그에서 양팔 또는 양다리를 지정하세요. 예) 팔 IK" if ko else "Specify both arms or legs, e.g. arms IK.")
    elif "rig" not in steps:
        flags = {}
    if size and steps & {"rig", "selected", "resize"}:
        flags["control_size"] = size
    if "selected" in steps:
        flags["look"] = {k: v for k, v in local_words.look(whole).items() if k != "size"}
        if re.search(r"하위|아래|자식|밑에|children|below|hierarchy", whole):
            flags["look"]["children"] = True
    if "parts" in steps:
        flags["parts"] = dict({"shape": features.part_fk.SHAPE}, **read["parts"])
    if "feature" in steps:
        flags["features"] = local_words.complete(cpu, whole, wanted)
    if "rig" in steps and "check" not in excluded:
        steps.add("check")
    return [s for s in ORDER if s in steps], flags
