# -*- coding: utf-8 -*-
"""Follow-ups: what "the skirt too", "bigger", "undo that" or "how many?" mean after the request before.

Every run leaves a record:
    request  what was asked for, as a whole
    steps    tasks that ran
    flags    their settings, as local_plan.choose returns them
    state    done, cancelled (the user said no to the plan), failed, stopped or undone
    error    why it failed
    lines    what the user was told at the end
    needs    (feature, arguments, missing ones) when an argument was missing
    offer    a request that was proposed at the end
    chunks   entries in the undo list of Maya, the last one at the end
    joints   ids of the bones it was about, when the user had selected them
    picked   ids of what was selected then
follow() never touches the scene. Without a rule that fits it returns None, and the request is read on its own."""

import re

from . import features, local_plan, local_words as words

FILL = (  # says nothing about what to do; taken away before a rule decides that a message holds nothing else
    r"부탁\S*|만들\S*|만든|추가\S*|생성\S*|적용\S*|바꾸\S*|바꿔\S*|바꿀\S*|변경\S*|설정\S*|수정\S*|넣\S*|달아\S*|붙여\S*|작업\S*|진행\S*|실행\S*|처리\S*|칠\S*|(?<=[해어])\s*(?:볼까\S*|보자|볼래\S*|봅시다)|해볼까\S*|해보자",
    r"(?:아까|방금|전|이전|먼저)\s*(?:랑|하고|와|과|거랑|것처럼|처럼)|같은\s*(?:걸로|것으로|거로|방식으로|식으로)?|같게|처럼|똑같이|똑같은|마찬가지로|동일하게|비슷하게|이번엔|이번에는|이번에|그러면|그럼|그리고|이제|다음|다시|방금|아까|직전|전부|모두|한\s*번|조금만|조금|훨씬|아주|많이|살짝|역시",
    r"[해하][서여]?\s*(?:주세요|주실래요?|줄래요?|줘요?|줄\s*수\s*있\S*|봐요?|달라\S*|야\s*\S?지)|주세요|줄래|줘요?|할래|해요|하자|할게|하고|해|돼|될까요?|되나요?|싶어요?|좋겠\S*|어때요?|어떨까요?",
    r"으로|에도|에는|에다가?|에게|한테|쪽|것|거|걸|건|게|좀|더|도|만|은|는|을|를|이|가|에|의|로|랑|하고|과|와|및|다|요|야|또|그|저|이거|번|용|색깔?|모양|크기|사이즈|굵기|선",
    r"\b(?:please|the|an?|to|it|its|them|they|that|those|this|these|also|too|and|or|what|how|about|same|for|on|with|make|do|can|could|would|you|"
    r"now|then|again|just|as|well|in|of|my|add|change|set|give|put|be|should|i|want|more|a|bit|little|much|even|ones?|there|colou?r|size|"
    r"shape|let's|lets|ok|okay|so|but|side)\b",
    r"[もはをにでがの]|ください|して|也|呢|吗|给|把|的", r"[\s?？!！.,。、·~…'\"“”‘’()ㅋㅎㅠㅜ^]+")
SCALE = r"(?:\d+(?:\.\d+)?\s*(?:배|x\b|%|퍼센트|퍼)|크게|키워\S*|키우\S*|작게|줄여\S*|줄이\S*|확대\S*|축소\S*|커\S{0,3}|작아\S{0,3}|작은|큰|bigger|larger|smaller|double|half)"
WIDTH = r"(?:\d+(?:\.\d+)?(?:\s*(?:px|픽셀))?|굵게|두껍게|굵은|두꺼운|얇게|가늘게|얇은|굵어\S*|두꺼워\S*|얇아\S*|가늘어\S*|thick(?:er)?|thin(?:ner)?)"
TOO = r"너무|지나치게|\btoo\b"
UNDO = r"되돌\S*|돌려\s*(?:놔|놓|줘)\S*|원래\s*대로|원상\s*복구|취소\S*|언두|무르\S*|물러\S*|\bundo\b|\brevert\b|take (?:it|that) back|元に戻\S*|撤销|取消"
AWAY = r"지워\S*|지우\S*|없애\S*|삭제\S*|제거\S*|\b(?:remove|delete)\b"
THIS = (r"방금\s*(?:만든|추가한|한|바꾼|작업한)?\s*(?:거|것|건|걸|컨트롤러?)들?|아까\s*(?:만든|추가한|한|바꾼)?\s*(?:거|것|건|걸|컨트롤러?)들?|"
        r"(?<!\S)(?:그|이|저)\s*(?:컨트롤러?|본|뼈|부위|부분)(?:들)?|(?<!\S)(?:그|이|저)\s?(?:거|것|건|걸|게)(?:들)?|(?<!\S)거기|(?<!\S)걔(?:네|들)?|\b(?:them|those|these|it|that|this)\b(?!\s+(?:character|model|scene)\b)")
BACK = (r"방금|아까|조금\s*전|직전|전에\s*(?:한|만든|바꾼)|이전\s*(?:거|것|작업)|같은\s*(?:걸|것|거|방식|식)|(?<=[가-힣])처럼|"
        r"\b(?:same|too|also|as well|you just)\b|(?:" + "|".join(p for _n, p in words.PART) + r")\s*(?:쪽|부분)?\s*에?도(?=[\s?.,!]|$)")
YES = r"(?:응|어|네|넵|넹|예|그래|그래요|좋아|좋아요|좋습니다|맞아|오케이|ㅇㅇ|ㅇㅋ|ㄱㄱ|ㄱ|고고|ok|okay|yes|yep|yeah|sure|go ahead|do it|はい|好的?|是)"
NO = r"(?:아니|아니요|아니오|아냐|됐어|됐어요|괜찮아|괜찮아요|노|ㄴㄴ|no|nope|never mind|nevermind)"
AGAIN = r"다시|재시도|한\s*번\s*더|\b(?:again|retry|redo)\b"
COUNT = r"몇\s*개\S*|개수\S*|갯수\S*|how many"
WHY = r"왜\S*|이유\S*|원인\S*|안\s*[되돼됐]\S*|못\s*[했하]\S*|실패\S*|\bwhy\b|\bfail(?:ed)?\b|not work\S*"
WHAT = r"(?:뭐|뭘|무엇|무얼|어떻게|어떤)\s*\S{0,2}\s*(?:했|한|됐|된|바뀌|바꿨|만들었|추가했)\S*|결과\S*|다\s*됐\S*|다\s*했\S*|끝났\S*|what (?:did|have) you|what happened|\bdone\b|result"
MOTION = (("strength", r"세게|강하게|강한|강해\S*|약하게|약한|약해\S*|강도|stronger|weaker", r"약|weak"),
          ("softness", r"부드럽\S*|느리게|천천히|뻣뻣\S*|빠르게|softer|stiffer|slower", r"뻣뻣|빠르|stiff"),
          ("weight", r"무겁\S*|무거\S*|가볍\S*|가벼\S*|heavier|lighter", r"가[볍벼]|light"),
          ("bounce", r"탄력\S*|통통\S*|출렁\S*|bouncier", r"$^"))
KOREAN = {"hair": "머리카락", "skirt": "치마", "cloth": "옷", "ear": "귀", "tail": "꼬리", "wing": "날개", "accessory": "장식", "flesh": "가슴",
          "bangs": "앞머리", "sleeve": "소매", "cape": "망토", "ribbon": "리본", "belt": "벨트"}
OPEN = ("cancelled", "failed", "undone")  # nothing of it is in the scene


def rest(text, *known):
    """What is left of a message without these patterns and without filler."""
    for pattern in known + FILL:
        text = re.sub(pattern, " ", text)
    return text.strip()


def _asked(rec):
    """(kind of work, parts, side) of a record."""
    flags, steps = rec.get("flags") or {}, rec.get("steps") or []
    if flags.get("parts"):
        return "make", list(flags["parts"]["parts"]), flags["parts"].get("side", "")
    for _name, args, _missing in flags.get("features") or ():
        if args.get("parts"):
            return "feature", list(args["parts"]), args.get("side", "")
    if "overlap" in steps:
        return "overlap", [], ""
    if flags.get("features"):
        return "feature", [], ""
    return ("selected" if "selected" in steps else steps[0] if len(steps) == 1 else ""), [], ""


def target(past):
    """{"parts", "side"} or {"joints"} of the controls that were made or changed last. Questions in between do not count."""
    for rec in reversed(past):
        if rec["state"] in OPEN:
            continue
        kind, parts, side = _asked(rec)
        if parts:
            return dict({"parts": parts}, **({"side": side} if side else {}))
        if kind == "selected" and rec.get("joints"):
            return {"joints": rec["joints"]}
        if kind and kind not in ("info", "advice", "diagnose", "check", "textures"):
            return None  # the last thing was about something else
    return None


def _size(text):
    small = re.search(r"작아|작은|작게", text)
    if re.search(TOO, text):  # "too big" asks for less
        return 1.25 if small or re.search(r"\bsmall", text) else .8 if re.search(r"커|크|큰|\b(?:big|large)", text) else None
    if re.search(r"\bdouble\b", text):
        return 2.0
    if re.search(r"\bhalf\b|절반|반으로", text):
        return .5
    return local_plan.scale(text)


def _look(text):
    """(shape, color, size and line width in the text, patterns of the words that said it)"""
    line = re.search(r"굵|두꺼|두껍|얇|가늘|선\s|thick|thin|line", text)
    size = None if line else _size(text)
    out = words.look(text, size)
    if line and "line_width" not in out:
        out["line_width"] = 1.0 if re.search(TOO, text) and re.search(r"굵|두꺼|두껍|thick", text) else 4.0 if re.search(
            r"굵|두꺼|두껍|thick", text) or re.search(TOO, text) else 1.0
    known = [p for key, table in (("shape", words.SHAPE), ("color", words.COLOR)) if key in out for _n, p in table]
    known += [r"#[0-9a-f]{6}\b", r"색상?|colou?r"] if "color" in out else []
    known += [SCALE, TOO, r"\b(?:big|large|small)\b", r"절반|반으로"] if "size" in out else []
    known += [WIDTH, TOO] if "line_width" in out else []
    known = [words.INSTEAD, r"\bbut\b"] + known if known else []
    return out, known


def style(look, where):
    """The features that give controls which exist this look."""
    out = []
    a = {k: look[k] for k in ("color", "line_width") if k in look}
    b = dict({"shape": look["shape"]} if "shape" in look else {}, **({"scale": look["size"]} if "size" in look else {}))
    for name, args in (("style.set", a), ("style.shape", b)):
        if args:
            out.append((name, dict(where, **args), []))
    return out


def _plan(steps, **flags):
    return {"plan": (list(steps), flags)}


def _others(row, args, text):
    """New arguments for the same feature that a short message names: "the right one too", "a V instead"."""
    new, _missing = words.arguments(row, text, _size(text), words.parts(text)[0], text)
    here, known = bool(words.side(text) or re.search(r"양\s*(?:쪽|손|발|팔)|둘\s*다|both", text)), [words.LEFT, words.RIGHT, r"양\s*쪽|양(?=\s*[손발팔다])|둘\s*다|both"]
    out = {}
    for key, value in new.items():
        if key in ("hand", "foot", "source", "side") and not here or key in ("show", "edit", "automatic", "key"):
            continue
        if args.get(key) != value:
            out[key] = value
        known += [p for name, table in (("pose", words.POSE), ("shoe", words.SHOE), ("shape", words.SHAPE), ("color", words.COLOR))
                  if key == name for _n, p in table]
        known += [words.VALUE[value]] if value in list(words.VALUE) else []
        known += [r"팔|다리|손|발|\b(?:arm|leg|hand|foot|feet)s?\b"] if key in ("limb", "hand", "foot") else []
        known += [p for _n, p in words.PART] if key == "parts" else []
    limb = args.get("limb", "")
    if "limb" in row["schema"]["properties"] and "limb" not in out and "_" in limb and words.side(text):
        out["limb"] = {"L": "left_", "R": "right_"}[words.side(text)] + limb.split("_")[1]
    return out, known


def _count(rec, ko):
    lines = [x for x in rec.get("lines") or () if x]
    return "\n".join(lines) or ("남은 기록이 없습니다." if ko else "There is no record of it.")


def _again(rec):
    """The same once more."""
    if rec["state"] == "failed" or not rec.get("steps"):
        return {"request": rec["request"]} if rec["request"] else None
    return dict(_plan(rec["steps"], **(rec.get("flags") or {})), joints=rec.get("joints"))


def follow(request, past, picked=(), ko=True):
    """What a message means after the runs in `past`, or None when it stands on its own.
    {"undo": record} | {"answer": text} | {"plan": (steps, flags)} | {"request": a whole request}, for a plan also
    "undo": the record that has to be taken back first, "joints": bones it works on"""
    if not past or not request.strip():
        return None
    text = local_plan.unicodedata.normalize("NFKC", request).strip().lower()
    if len(text) > 80 or re.search(words.BY_SIDE, text) and not re.search(local_plan.NEG, text):
        return None  # left blue, right green: a request of its own, and not one color for the last controls
    last, say = past[-1], (lambda a, b: a if ko else b)
    # A question in between changes nothing, and neither does a message that was not understood.
    act = next((r for r in reversed(past) if r.get("steps") != ["advice"] and (
        r.get("steps") or r["state"] == "failed" and re.search(words.CONTROL, r["request"]))), None)
    done = next((r for r in reversed(past) if r.get("chunks")), None)
    this = re.search(THIS, text)
    short = lambda *known: not rest(text, *known)

    # -- take it back, yes, no, once more ---------------------------------------------------------------
    if act and (re.search(UNDO, text) and short(UNDO, THIS) or re.search(AWAY, text) and short(AWAY, THIS, words.CONTROL) and (
            this or act["state"] == "done")):
        if done:
            return {"undo": done}
        return {"answer": say("되돌릴 작업이 없습니다.", "There is nothing to take back.")}
    if re.match(YES + r"(?![가-힣a-z])", text) and short(YES, AGAIN) or act and re.search(AGAIN, text) and short(AGAIN, YES, r"시도\S*|\btry\b"):
        if not re.search(AGAIN, text) and (last.get("offer") or last is not act):
            return {"request": last["offer"]} if last.get("offer") else None
        if act and act["state"] != "done":
            return _again(act)
        return {"answer": say("이미 끝난 작업입니다. 더 할 일을 적어 주세요.", "That is done already. Write what to do next.")} if act else None
    if re.match(NO + r"(?![가-힣a-z])", text) and short(NO):
        return {"answer": say("알겠습니다. 씬은 그대로입니다.", "All right. The scene stays as it is.")}
    so = r"그렇게|이렇게|[되된]\S*|그런\S*|거야|건가\S*|건데"
    if re.search(WHY, text) and short(WHY, THIS, so) and last.get("error"):
        return {"answer": last["error"]}
    if act is None:
        return None

    # -- about the result -------------------------------------------------------------------------------
    if re.search(WHY, text) and short(WHY, THIS, so):
        if act["state"] == "cancelled":
            return {"answer": say("계획 창에서 취소해서 실행하지 않았습니다.", "The plan was cancelled, so nothing was run.")}
        return {"answer": say("직전 작업은 오류 없이 끝났습니다.\n", "The last task ended without an error.\n") + _count(act, ko)}
    if (re.search(COUNT, text) and short(COUNT, THIS, words.CONTROL, r"했\S*|있\S*|만들\S*") or
            re.search(WHAT, text) and short(WHAT, THIS)):
        if act["state"] == "done":
            return {"answer": _count(act, ko)}
        return {"answer": {"cancelled": say("계획 창에서 취소해서 바뀐 것이 없습니다.", "The plan was cancelled. Nothing was changed."),
                           "undone": say("직전 작업은 되돌렸습니다.", "The last task was taken back.")}.get(act["state"]) or act.get("error") or _count(act, ko)}

    if act["state"] == "failed" and act["steps"] and not act.get("needs"):  # nothing came of it: the one before is meant
        act = next((r for r in reversed(past) if r["state"] == "done" and r.get("steps") and r["steps"] != ["advice"]), act)
    kind, parts, side = _asked(act)
    flags, new, open_ = act.get("flags") or {}, words.parts(text), act["state"] in OPEN
    named, spots = new[0], [p for _n, p in words.PART]
    control, sides = re.search(words.CONTROL, text), [words.LEFT, words.RIGHT, r"양\s*쪽|both"]

    # -- the answer to what was missing -----------------------------------------------------------------
    if act["state"] == "failed" and act.get("needs"):
        name, args, missing = act["needs"]
        filled = lambda new, left: _plan(act["steps"], **dict(flags, features=[
            (name, dict(args, **new), left) if n == name else (n, a, m) for n, a, m in flags["features"]]))
        got, known = _others(features.BY_NAME[name], args, text)
        if missing and set(missing) & set(got) and short(*known):
            return filled(got, [k for k in missing if k not in got])
        if not missing and named and short(*spots + sides):  # it only did not know where
            return filled(dict({"parts": named}, **({"side": words.side(text)} if words.side(text) else {})), [])
    if act["state"] == "failed" and not act.get("steps") and named and short(*spots + sides):
        return {"request": "{} {}".format(request.strip(), act["request"])}

    if act.get("offer") and named and short(*spots + sides):  # "Joints without a control: hair, clothes."
        return _plan(["parts"], parts=dict({"shape": features.part_fk.SHAPE, "parts": named}, **(
            {"side": words.side(text)} if words.side(text) else {})))

    look, by = ({}, []) if control and named else _look(text)
    # "bigger" is about what was made; "controls 1.2x" without a word that compares is a request of its own
    if control and not (this or re.search(r"더\s|좀|조금|너무|\b(?:too|more|even|\w+er)\b", text)):
        look, by = {}, []
    back = False
    # It points back in so many words, so what else it says ("... would be nice") does not matter.
    if re.search(BACK, text) and not (control and named) and not words._fitting(text) and not re.search(
            words.WHOLE + "|" + AWAY + "|" + WHY + r"|어떻게|설명|알려|차이|뭐|\bhow\b|" + local_plan.DANGER, text):
        short, back = (lambda *known: True), True
    of = spots + sides + by + [THIS, words.CONTROL]

    # -- without this part ------------------------------------------------------------------------------
    if kind == "make" and new[1] and not named and set(new[1]) & set(parts) and short(words.NOT.strip(), *spots):
        left = [p for p in parts if p not in new[1]]
        if left:
            return dict(_plan(act["steps"], **dict(flags, parts=dict(flags["parts"], parts=left))),
                        undo=act if act["state"] == "done" and act.get("chunks") else None)

    # -- another look -----------------------------------------------------------------------------------
    if look and short(*of) and (kind != "overlap" or "color" in look or "shape" in look):
        where = dict({"parts": named or parts}, **({"side": words.side(text) or side} if words.side(text) or side and not named else {}))
        if kind == "make" and (open_ or named and not set(named) <= set(parts)):
            return _plan(["parts"], parts=dict(flags["parts"], **dict(where, **look)))
        if kind == "selected" and open_:
            return dict(_plan(["selected"], look=dict(flags.get("look") or {}, **{k: v for k, v in look.items() if k != "size"}),
                              **({"control_size": look["size"]} if "size" in look else {})), joints=act.get("joints"))
        place = where if where["parts"] else target(past)
        if picked and not named:
            place = {}  # the user selected something since, so that is meant
        if place is not None:
            joints = place.pop("joints", None) if "joints" in place else None
            return dict(_plan(["feature"], features=style(look, place)), joints=joints)

    # -- the same somewhere else ------------------------------------------------------------------------
    other = re.search(r"(\S+)\s*(?:말고|아니고|대신에?)\s+(?=\S)", text)  # "the skirt, not the clothes"
    if kind == "make" and other and act["state"] == "done" and act.get("chunks") and set(words.parts(other.group(1))[0] or new[1]) & set(parts):
        named = [p for p in named if p not in new[1]]
        if named and short(words.INSTEAD, *spots + sides):
            return dict(_plan(["parts"], parts=dict(flags["parts"], parts=named)), undo=act)
    if named and not control and short(*spots + sides) and (kind == "make" or back or not re.search(words.CREATE, text)):
        where = dict({"parts": named}, **({"side": words.side(text)} if words.side(text) else {}))
        if kind == "make":
            return _plan(["parts"], parts=dict({k: v for k, v in flags["parts"].items() if k != "side"}, **where))
        if kind == "feature" and parts:
            return _plan(["feature"], features=[(n, dict({k: v for k, v in a.items() if k != "side"}, **where) if a.get("parts") else a, [])
                                                for n, a, _m in flags["features"]])
        if kind == "overlap":
            part = next((p for p, pattern in local_plan.PARTS if re.search(pattern, text)), None)
            if part:
                return _plan(["overlap"], **dict(flags, part=part))
        if kind == "diagnose":
            return _plan(["diagnose"])
    if words.side(text) and not named and not control and short(*sides) and kind == "make":
        return _plan(["parts"], parts=dict(flags["parts"], side=words.side(text)))

    # -- the same with another setting ------------------------------------------------------------------
    if kind == "overlap" and not named:
        flip = dict(flags)
        for key, more, less in MOTION:
            number = re.search(r"(\d+(?:\.\d+)?)", text)
            if re.search(more, text) and short(more, TOO, r"\d+(?:\.\d+)?", r"오버랩|overlap"):
                low = bool(re.search(less, text)) != bool(re.search(TOO, text))
                flip[key] = float(number.group(1)) if number else min(100., max(5., flags.get(key, 50.) + (-20 if low else 20)))
        if re.search(r"루프|반복|\bloop\b", text) and short(r"루프\S*|반복\S*|\bloop\b"):
            flip["loop"] = "on"
        if flip != flags and 0 <= flip.get("strength", 50) <= 100:
            return dict(_plan(["overlap"], **flip), undo=act if act.get("chunks") else None)
    if kind == "switch":
        flip = {k: v for k, v in flags.items() if k in ("arms_ik", "legs_ik")}
        m = re.search(r"(?<![a-z])(ik|fk)(?![a-z])", text)
        limbs = [k for k, p in (("arms_ik", r"팔|\barms?\b"), ("legs_ik", r"다리|\blegs?\b")) if re.search(p, text)]
        if (m or limbs) and short(r"(?<![a-z])(?:ik|fk)(?![a-z])", r"팔|다리|\b(?:arm|leg)s?\b"):
            value = m.group(1) == "ik" if m else next(iter(flip.values()), True)
            return _plan(["switch"], **{k: value for k in limbs or flip})
    if kind == "feature" and len(flags.get("features") or ()) == 1 and not named:
        name, args, _missing = flags["features"][0]
        got, known = _others(features.BY_NAME[name], args, text)
        if got and short(*known):
            return _plan(["feature"], features=[(name, dict(args, **got), [])])

    # -- "select those": the words of the part instead of the pronoun -------------------------------------
    place = target(past)
    if this and place and place.get("parts"):
        names = [KOREAN[p] if re.search(r"[가-힣]", text) else p for p in place["parts"]]
        there = ("{} 컨트롤러" if re.search(r"[가-힣]", text) else "the {} controls").format(", ".join(names))
        return {"request": re.sub(THIS, " " + there + " ", text, count=1).strip()}
    return None


def aim(steps, flags, past, now=()):
    """A feature that needs to know where and was not told works on what was made last. `now`: what the user selected since."""
    if now or "feature" not in steps:
        return False
    place, hit = target(past), False  # what the skirt or a hand does has its own settings
    if not place or not place.get("parts"):
        return False
    for name, args, missing in flags.get("features") or ():
        if features.BY_NAME[name]["on"] and not args.get("parts") and not missing:
            args.update(place)
            hit = True
    return hit


def told(past, limit=3):
    """The conversation so far for the model: [[what the user wrote, what came of it]]"""
    return [[r["request"][:120], ({"cancelled": "(cancelled) ", "failed": "(failed) ", "undone": "(taken back) "}.get(r["state"], "") + (
        r.get("error") or " ".join(r.get("lines") or ())))[:220]] for r in past[-limit:]]


def rewrite(cpu, request, past):
    """The model makes a whole request out of one that leans on the ones before. None when it does not or when it makes things up."""
    got = cpu.infer(
        "The user talks to a Maya rigging assistant. Rewrite the last message as one complete, short request in the same language, "
        "so that it can be understood without the messages before. Take only what is in the messages. Add nothing. If the last "
        "message is complete already or starts something new, answer exactly SAME.\n"
        "Example: before: Add red cube controls to the hair. last: now for the tail -> Add red cube controls to the tail.",
        "before:\n{}\nlast: {}".format("\n".join("- {} => {}".format(a, b) for a, b in told(past)), request[:160]), 70).strip().split("\n")[0].strip(" \"'")
    if not got or got.upper().startswith("SAME") or len(got) > 160:
        return None
    new = local_plan.unicodedata.normalize("NFKC", got).lower()
    old = local_plan.unicodedata.normalize("NFKC", " ".join([request] + [r["request"] for r in past[-3:]])).lower()
    if new.strip(" .") == request.strip(" .").lower() or re.search(local_plan.DANGER, new) and not re.search(local_plan.DANGER, old):
        return None
    for table in (words.PART, words.SHAPE, words.COLOR, words.POSE, words.SHOE):  # nothing that nobody wrote
        if any(re.search(p, new) and not re.search(p, old) for _n, p in table):
            return None
    return None if set(re.findall(r"\d+", new)) - set(re.findall(r"\d+", old)) else got
