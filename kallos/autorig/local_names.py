# -*- coding: utf-8 -*-
"""Translate residual model labels after shape, skin, and standard-name matching."""
import re

PARTS = {
    "錘":"Weight", "锤":"Weight", "重り":"Weight", "補助":"Helper", "辅助":"Helper", "補正":"Corrective",
    "調整":"Adjust", "修正":"Corrective", "ダミー":"Dummy", "臀":"Glute", "尻":"Glute", "底":"Base",
    "外套":"Coat", "衣服":"Cloth", "袖":"Sleeve", "中":"Center", "亲":"Parent", "親":"Parent",
    "目光":"Gaze", "口中":"InnerMouth", "口":"Mouth", "舌":"Tongue", "歯下":"LowerTeeth", "歯上":"UpperTeeth",
    "齿下":"LowerTeeth", "齿上":"UpperTeeth", "顏":"Face", "顔":"Face", "鼻":"Nose", "顎":"Jaw",
    "髪":"Hair", "发":"Hair", "前髪":"Bangs", "髪飾り":"HairOrnament", "リボン":"Ribbon", "スカート":"Skirt",
    "先":"Tip", "上":"Upper", "下":"Lower", "人指":"Index", "ひざ":"Knee", "ひじ":"Elbow",
    "足首":"Ankle", "足":"Leg", "胸":"Bust", "おっぱい":"Bust", "腕":"Arm", "肩":"Shoulder", "手首":"Wrist",
    "耳":"Ear", "猫":"Cat", "尻尾":"Tail", "羽":"Wing", "腰":"Waist", "飾り":"Ornament", "前":"Front",
    "後":"Back", "裙":"Skirt", "尾巴":"Tail", "裙摆":"Hem", "辫":"Braid", "頭":"Head", "头":"Head",
    "머리카락":"Hair", "장식":"Ornament", "꼬리":"Tail", "치마":"Skirt", "리본":"Ribbon", "망토":"Cape",
    "귀":"Ear", "머리":"Head", "목":"Neck", "허리":"Waist", "다리":"Leg", "손":"Hand", "팔":"Arm",
    "매듭":"Knot", "蝶結び":"Bow", "ベルト":"Belt", "腰飾り":"WaistOrnament", "眼鏡":"Glasses",
    "골반":"Hips", "척추":"Spine", "가슴":"Chest", "쇄골":"Clavicle", "위팔":"UpperArm", "상완":"UpperArm",
    "아래팔":"LowerArm", "팔꿈치":"LowerArm", "전완":"LowerArm", "손목":"Hand", "손바닥":"Hand",
    "종아리":"Calf", "발목":"Foot", "발가락":"Toe", "엄지":"Thumb", "검지":"Index", "중지":"Middle",
    "약지":"Ring", "소지":"Pinky", "새끼손가락":"Pinky", "무릎관절":"Calf", "눈":"Eye", "눈썹":"Brow",
    "고양이":"Cat", "강아지":"Dog", "토끼":"Rabbit", "강아지귀":"DogEar", "여우":"Fox", "앞머리":"Bangs",
    "뒷머리":"BackHair", "끈":"Strap", "머리핀":"HairPin", "끝":"Tip", "회전":"Twist", "보조":"Helper",
    "어깨":"Shoulder", "발":"Foot", "무릎":"Knee", "허벅지":"Thigh", "날개":"Wing", "髮":"Hair",
}
TOKEN = re.compile("|".join(sorted(PARTS, key=len, reverse=True)) + r"|[A-Za-z]+")
SAFE = re.compile(r"[A-Za-z\u3041-\u30ff\u3400-\u9fff\uac00-\ud7a3]{1,24}")


def dictionary(word):
    tokens = TOKEN.findall(word)
    if "".join(tokens) != word:
        return ""
    result = "".join(PARTS.get(t, t) for t in tokens)
    return result if re.fullmatch("[A-Za-z]{1,48}", result) else ""


def translate(words, cpu):
    translated = {w: dictionary(w) for w in words if SAFE.fullmatch(w)}
    left = [w for w, v in translated.items() if not v and not re.search(r"[A-Za-z]{4,}", w)]
    if cpu:
        for i in range(0, min(len(left), 96), 12):
            translated.update(cpu.translate(left[i:i+12]))
    return [{"word": w, "english": v} for w,v in translated.items() if v]



def parts(raw):
    """Semantic label, numeric sequence, and character side without passing the raw name to the LLM."""
    import unicodedata
    text = unicodedata.normalize("NFKC", raw or "").rsplit(":",1)[-1]
    sides = {"左":"L","왼쪽":"L","왼":"L","좌측":"L","右":"R","오른쪽":"R","오른":"R","우측":"R"}
    side = {value for token,value in sides.items() if token in text}
    if len(side)>1:
        return "", "", ""
    for token in sides:
        text = text.replace(token,"")
    if re.search(r"[0-9]{6}", text):
        return "", "", ""
    numbers = "".join("_%02d"%int(n) for n in re.findall(r"[0-9]+",text))
    word = re.sub(r"[0-9_.+\s-]", "", text)
    return word if SAFE.fullmatch(word) else "", numbers, "_"+side.pop() if side else ""
