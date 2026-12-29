# -*- coding: utf-8 -*-
"""Which bones of a character are hair, a skirt, clothes, ears, a tail … and which belong to its body.

    find()  -> Parts of the active character (see character.scope): every bone has a kind, and a chain of bones is one strand
    sort()  -> the same from plain rows, without Maya

A bone is judged by the first of these that says something:
    1. it is one of the bones the rig detection found: body
    2. a word in its name, in the name of the model file as well (hair, 髪, 发, 머리카락 …)
    3. what it hangs on: an unknown bone below a hair bone is hair
    4. the material, the texture and the mesh it moves
    5. a ring of chains around the hips: skirt
    6. where it hangs: a loose chain on the head is hair, on the body it is clothes. Such a strand is a guess and says so
"""

import functools
import re
import unicodedata

KINDS = ("hair", "skirt", "cloth", "ear", "tail", "wing", "accessory", "flesh", "face", "prop", "body", "other")
SOFT = KINDS[:8]  # what gets FK controls of its own when somebody asks for it
CLOTHES = ("skirt", "cloth")

# concept | kind | whole words | Japanese, Chinese and Korean words. The first line that fits a name wins.
_TABLE = """
prop      | prop      | weapon wp sword gun blade knife katana scabbard sheath rifle pistol spear shield staff bag camera cam cm horse bike wheel vehicle prop buki | 刀 剑 剣 武器 銃 枪 槍 鞘 包 盾 法杖 弓 カメラ 칼 무기 검집 가방 방패
bangs     | hair      | bang bangs fringe forelock maegami | 前髪 前髮 前发 刘海 瀏海 앞머리
hair      | hair      | hair hairs ponytail twintail pigtail braid plait ahoge sidelock hairlock kami sidehair backhair | 髪 髮 发 頭髪 头发 辫 辮 鬓 ヘア ポニーテール ポニテ ツインテール ツインテ アホ毛 おさげ もみあげ 머리카락 뒷머리 옆머리 머리칼 헤어 땋은머리 포니테일
skirt     | skirt     | skirt dress coattail coathem hem miniskirt petticoat sukaato sukato | スカート 裙 裾 치마 스커트 드레스
sleeve    | cloth     | sleeve sleeves cuff cuffs sode | 袖 소매
cape      | cloth     | cape cloak mantle poncho manto | マント ケープ 披风 披風 斗篷 망토 케이프
ribbon    | cloth     | ribbon ribbons bowknot bow necktie tie rbn ribon streamer tassel liusu | リボン 蝶结 蝴蝶结 飘带 飄帶 丝带 流苏 领带 領帶 ネクタイ 带 帯 帶 结 리본 넥타이 매듭
belt      | cloth     | belt strap girdle beruto | ベルト 腰带 腰帶 皮带 벨트
cloth     | cloth     | cloth clothes cloths coat jacket collar trousers pants shirt scarf hood apron fur gusset robe uniform garment hakama kimono lace frill glove gloves drape fabric muffler vest hoodie flap shawl kerchief corset corselet corselect rope ropes shoelace shoelaces wristband binding sash obi piao | 服 衣 外套 领 領 襟 布 マフラー 围巾 圍巾 フード 兜帽 手套 口袋 羽织 羽織 袴 飘 飄 绳 繩 ひも 紐 鞋带 エプロン コート ジャケット 옷 코트 자켓 재킷 바지 후드 목도리 앞치마
accessory | accessory | earring earrings eardrop eardrops hairpin hairband hairclip headband necklace pendant badge bead beads hat cap glasses goggles ornament ornaments accessory accessories acc charm chain bell flower jewel gem crown gourd rabbit halo headset armring legring waistring bracelet anklet band key coin coins coppercoins brooch | 耳坠 耳墜 耳环 耳環 耳飾 耳饰 イヤリング ピアス 坠 墜 飾 饰 珠 环 環 鈴 铃 帽 眼鏡 眼镜 メガネ 花 簪 项链 項鍊 ネックレス 耳机 徽章 장식 목걸이 귀걸이 모자 안경 머리핀 머리띠
ear       | ear       | ear ears mimi rabbitears catear catears | 耳 귀
tail      | tail      | tail tails shippo | 尻尾 尾巴 尾 しっぽ シッポ 꼬리
wing      | wing      | wing wings feather feathers hane tsubasa | 翼 羽 翅 날개 깃털
flesh     | flesh     | breast breasts boob boobs bust oppai mune chichi glute glutes butt buttock buttocks | おっぱい 胸 乳 臀 尻 가슴 엉덩이
face      | face      | eye eyes eyeball eyelid eyelash lash brow brows eyebrow iris pupil highlight mouth lip lips jaw cheek tongue tooth teeth nose face facial angulusoris chin | 眉尾 眉尻 目尻 目 眼 眉 睫 瞳 口 嘴 唇 舌 歯 齿 齒 牙 鼻 颊 頬 臉 脸 顔 颜 顏 二重 顎 얼굴 눈 입술 혀
""".strip()
_IGNORED = ("发光", "上半身", "下半身", "目標", "目标")  # contain one of the words above and mean something else
_NOT_IN = ("chair", "escape", "forearm", "coated", "armchair", "shapes")
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")

KIND_OF, _WORDS, _SIGNS, _ORDER = {}, {}, [], {}
for _i, _line in enumerate(_TABLE.splitlines()):
    _concept, _kind, _latin, _cjk = (x.strip() for x in _line.split("|"))
    KIND_OF[_concept], _ORDER[_concept] = _kind, _i
    for _w in _latin.split():
        _WORDS.setdefault(_w, _concept)
    _SIGNS += [(_w, _concept) for _w in _cjk.split()]
_SIGNS = sorted(_SIGNS + [(w, "") for w in _IGNORED], key=lambda r: -len(r[0]))
_INSIDE = sorted((w for w in _WORDS if len(w) >= 5 or w in ("hair", "coat", "cape")), key=len, reverse=True)


@functools.lru_cache(maxsize=8192)
def concept(name):
    """The most telling concept of one name, or ""."""
    text = unicodedata.normalize("NFKC", name or "").rsplit("|", 1)[-1].rsplit(":", 1)[-1]
    hits, rest = set(), text
    if _CJK.search(text):
        for sign, what in _SIGNS:
            if sign in rest:
                rest = rest.replace(sign, " ")
                hits.add(what)
    tokens = [t.lower() for t in _CAMEL.findall(rest)]
    words = [t for t in tokens if t.isalpha()]
    pairs = [a + b for a, b in zip(words, words[1:]) if len(a) > 1 and len(b) > 1]
    joined = {p for p in pairs if p in _WORDS}
    for token in words + sorted(joined):
        if token in _WORDS:
            # "ear" + "ring" is an earring, no ear
            if token in joined or not any(token in p and p != token for p in joined):
                hits.add(_WORDS[token])
        elif token not in _NOT_IN and len(token) >= 4:
            hits.update(_WORDS[w] for w in _INSIDE if w in token)
    hits.discard("")
    return min(hits, key=_ORDER.get) if hits else ""


class Strand(object):
    """A chain, with its branches, of one kind."""

    __slots__ = ("top", "joints", "kind", "concepts", "guess", "why")

    def __init__(self, top, kind, why):
        self.top, self.kind, self.why = top, kind, why
        self.joints, self.concepts, self.guess = [], set(), why == "place"


def sort(rows, core=(), evidence=None, ring=None):
    """[(kind, concept, why)] per row and [Strand] with row numbers.

    rows      [{"names": [..], "parent": row or -1, "skin": bool}], parents before their children
    core      rows the rig detection found
    evidence  evidence(row) -> concept of the materials and meshes this bone moves, or ""
    ring      rows that form a skirt around the hips, or a function that finds them
    """
    from .picker.ai import lexicon

    core, out, depth = set(core), [], {}
    kids = {}
    for i, r in enumerate(rows):
        kids.setdefault(r["parent"], []).append(i)

    def length(i):  # bones from here to the end of the longest branch that still moves something
        if i not in depth:
            below = max([length(k) for k in kids.get(i, ())] or [0])
            depth[i] = below + 1 if below or rows[i]["skin"] else 0
        return depth[i]

    def body_name(names):
        read = [lexicon.read(n) for n in names]
        return next((r for r in read if r.known or r.tweak and r.side), None)

    where = {}  # row -> body part it hangs on
    for i, r in enumerate(rows):
        up = r["parent"]
        above = out[up] if up >= 0 else ("body", "", "")
        found = next((c for c in map(concept, r["names"]) if c), "")
        name = body_name(r["names"])
        part = (name.main or ("arm" if name.finger else name.limb)) if name else ""
        where[i] = (part if i in core or (above[0] == "body" and part) else "") or where.get(up, "")
        if i in core:
            out.append(("body", "", "found"))
        elif found:
            out.append((KIND_OF[found], found, "name"))
        elif above[0] not in ("body", "other", "flesh"):
            out.append((above[0], above[1], above[2]))
        elif part == "chest" and name.side in ("l", "r") and above[0] == "body":
            out.append(("flesh", "flesh", "name"))
        elif name and above[0] == "body":
            out.append(("body", "", "name"))
        elif not length(i):
            out.append(above if above[0] == "flesh" else ("other", "", ""))
        else:
            seen = evidence(i) if evidence else ""
            if callable(ring):
                ring = ring()
            anchor = where[i]
            if ring and i in ring:
                out.append(("skirt", "skirt", "ring"))
            elif seen and KIND_OF[seen] in SOFT:
                out.append((KIND_OF[seen], seen, "material"))
            elif above[0] == "flesh":
                out.append(above)
            elif length(i) < 2 or seen or not anchor or anchor == "root":
                out.append(("face" if seen and KIND_OF[seen] == "face" else "other", "", ""))
            elif anchor == "head":
                out.append(("hair", "hair", "place"))
            else:
                out.append(("cloth", "cloth", "place"))
    if callable(ring):  # nothing asked for it: a wing on the hips may still be a skirt
        ring = ring() if any(o[0] == "wing" for o in out) else ()
    if ring:
        for i, o in enumerate(out):
            if i in ring and o[0] in ("wing", "tail", "other"):
                out[i] = ("skirt", "skirt", "ring")
    strands, member = [], {}
    for i, (kind, what, why) in enumerate(out):
        if kind in ("body", "other", "face"):
            continue
        up = rows[i]["parent"]
        s = member.get(up)
        if s is None or s.kind != kind:
            s = Strand(i, kind, why)
            strands.append(s)
        s.joints.append(i)
        s.concepts.add(what)
        member[i] = s
    return out, strands


# -- Maya -------------------------------------------------------------------------------------------
class Parts(object):
    """kind, concept and side of every joint of one character."""

    def __init__(self, joints, kinds, strands):
        self.joints = joints
        self.kind = {j: k for j, (k, _c, _w) in zip(joints, kinds)}
        self.concept = {j: c for j, (_k, c, _w) in zip(joints, kinds)}
        self.strands = strands
        self.guessed = {j for s in strands if s.guess for j in s.joints}

    def pick(self, kinds=(), side="", words=(), guesses=True):
        """Joints of these kinds or concepts, parents first. Clothes are the skirt as well. A side or a word in the name
        counts for everything that hangs on the bone that has it."""
        want = set(kinds)
        if "cloth" in want:
            want.add("skirt")
        words = [w.lower() for w in words if w]
        out = []
        for s in self.strands:
            if s.guess and not guesses:
                continue
            sides, named = {}, set()
            for j in s.joints:
                up = j.rpartition("|")[0]
                if side:
                    sides[j] = _side(j) or sides.get(up, "")
                if words and (up in named or any(w in n.lower() for w in words for n in _names(j))):
                    named.add(j)
                if want and s.kind not in want and self.concept[j] not in want:
                    continue
                if side and sides[j] != side or words and j not in named:
                    continue
                out.append(j)
        return out


def _names(joint):
    from . import character
    from .math_utils import get_str_attr

    # The name of the model file first: the one in the scene may only be its sound in Latin letters
    names = [get_str_attr(joint, "namae", ""), get_str_attr(joint, "mmdOrigName", ""), character.bone_name(joint)]
    return [n for i, n in enumerate(names) if n and n not in names[:i]]


def _side(joint):
    from .picker.ai import lexicon

    for n in _names(joint):
        side = lexicon.read(n).side
        if side in ("l", "r"):
            return side.upper()
    return ""


def sides(joints):
    """{joint: "L" / "R" / "C"}: by its name or that of a bone above it, else by where its chain is. A lock of hair or a ribbon
    rarely has a side in its name. The character may stand anywhere and face any way."""
    from maya import cmds

    tops = dict.fromkeys("|" + j.split("|")[1] for j in joints)
    if len(tops) != 1:
        out = {}
        for top in tops:
            out.update(sides([j for j in joints if j.startswith(top + "|") or j == top]))
        return out
    root = next(iter(tops))
    every = cmds.ls(root, dag=True, type="joint", long=True) or []
    named = {j: _side(j) for j in every}
    at = {j: cmds.xform(j, query=True, worldSpace=True, translation=True) for j in every}
    mean = lambda rows: [sum(v) / len(rows) for v in zip(*rows)]
    left, right = ([at[j] for j in every if named[j] == s] for s in "LR")
    out, across = {}, None
    if left and right:
        a, b = mean(left), mean(right)
        way = [x - y for x, y in zip(a, b)]
        wide = sum(v * v for v in way) ** .5
        if wide > 1e-4:
            across = [v / wide for v in way], [(x + y) / 2 for x, y in zip(a, b)]
    below = {}
    for j in every:
        below.setdefault(j.rpartition("|")[0], []).append(j)
    chain = {}
    for j in every:  # parents first
        up = j.rpartition("|")[0]
        named[j] = named[j] or named.get(up, "")
        chain[j] = chain[up] if up in chain and len(below[up]) == 1 else j
    members = {}
    for j in every:
        members.setdefault(chain[j], []).append(j)
    for j in joints:
        side = named.get(j, "")
        if not side and across and j in chain:
            off = mean([[sum((p - m) * w for p, m, w in zip(at[k], across[1], across[0]))] for k in members[chain[j]]])[0]
            side = "C" if abs(off) < wide * .06 else "L" if off > 0 else "R"
        out[j] = side or "C"
    return out


def _core(joints):
    """Bones the rig is built on, and everything above them."""
    from . import limb_rig, spine_rig, quick_rig

    spine = spine_rig.detect_spine()
    found = [spine.get(k) for k in ("waist", "chest", "neck", "head")] + list(spine.get("spine") or ())
    for name in ("Left Arm", "Right Arm", "Left Leg", "Right Leg"):
        limb = limb_rig.detect_mmd_limb(name)
        if not limb:
            continue
        found += [limb.get(k) for k in ("start", "mid", "end", "ball")]
        if "Arm" in name:
            hand = quick_rig._inspect_hand_fingers(limb["end"]) or {}
            found += [j for chain in (hand.get("anim_joints") or {}).values() for j in chain]
    found = {j for j in found if j}
    for j in list(found):
        while j.count("|") > 1:
            j = j.rpartition("|")[0]
            found.add(j)
    return found & set(joints), spine.get("waist")


def _evidence(joints):
    """row -> concept of the material, texture or mesh that carries most of the weight of this bone."""
    import maya.api.OpenMaya as om
    import maya.api.OpenMayaAnim as oma
    from maya import cmds
    from .math_utils import get_str_attr

    faces = {}

    def texts(shape):
        """For each vertex the shader it belongs to, and {shader: concept}."""
        if shape not in faces:
            dag = om.MSelectionList().add(shape).getDagPath(0)
            mesh = om.MFnMesh(dag)
            engines, ids = mesh.getConnectedShaders(dag.instanceNumber())
            counts, verts = mesh.getVertices()
            of, at = [-1] * mesh.numVertices, 0
            for f, n in enumerate(counts):
                for v in verts[at:at + n]:
                    of[v] = ids[f]
                at += n
            said = []
            for e in engines:
                sg = om.MFnDependencyNode(e).name()
                names = []
                for mat in cmds.listConnections(sg + ".surfaceShader", source=True, destination=False) or []:
                    names += [get_str_attr(mat, "mmdOrigName", ""), mat]
                    for tex in (cmds.listHistory(mat) or [])[:40]:
                        if cmds.nodeType(tex) == "file":
                            path = cmds.getAttr(tex + ".fileTextureName") or ""
                            names.append(re.split(r"[\\/]", path)[-1].rsplit(".", 1)[0])
                said.append(next((c for c in map(concept, names) if c), ""))
            whole = concept(cmds.listRelatives(shape, parent=True)[0])
            faces[shape] = of, said, whole
        return faces[shape]

    def judge(i):
        votes = {}
        clusters = cmds.listConnections(joints[i] + ".worldMatrix[0]", source=False, destination=True,
                                        type="skinCluster") or []
        for cluster in dict.fromkeys(clusters):
            fn = oma.MFnSkinCluster(om.MSelectionList().add(cluster).getDependNode(0))
            path = om.MSelectionList().add(joints[i]).getDagPath(0)
            touched, weights = fn.getPointsAffectedByInfluence(path)
            weights, at = list(weights), 0
            for k in range(touched.length()):
                dag, comp = touched.getComponent(k)
                if not dag.hasFn(om.MFn.kMesh) or comp.isNull():
                    continue
                of, said, whole = texts(dag.fullPathName())
                for v in om.MFnSingleIndexedComponent(comp).getElements():
                    if at < len(weights) and v < len(of):
                        what = (said[of[v]] if 0 <= of[v] < len(said) else "") or whole
                        votes[what] = votes.get(what, 0.0) + weights[at]
                    at += 1
        total = sum(votes.values())
        best = max(votes, key=votes.get) if votes else ""
        return best if total and votes[best] >= 0.5 * total else ""

    def safe(i):
        try:
            return judge(i)
        except (RuntimeError, TypeError, ValueError):  # not a mesh, or a cluster that cannot be read
            return ""
    return safe


def _ring(waist, at):
    """Rows of a skirt whose names say nothing (skirt_follow knows the shape)."""
    from . import skirt_follow as sf

    try:
        pelvis, legs = sf._leg_pair(None)
        hips = [sf._pos(sf._bind(legs[k][0])) for k in ("l", "r")]
        knees = [sf._pos(sf._bind(legs[k][1])) for k in ("l", "r")]
    except (RuntimeError, TypeError, AttributeError, KeyError):
        return set()
    origin = (hips[0] + hips[1]) * .5
    up = origin - (knees[0] + knees[1]) * .5
    x = (hips[0] - hips[1]).normal()
    z = (x ^ up).normal()
    y = (z ^ x).normal()
    if up.length() < 1e-6 or z.length() < .9:
        return set()
    return {at[j] for j in sf._ring(pelvis, legs, origin, x, y, z, up.length()) if j in at}


def _find():
    from maya import cmds
    from . import character, limb_rig

    joints = sorted((j for j in character.scan_joints() if not limb_rig._is_rig_internal_joint(j)),
                    key=lambda j: (j.count("|"), j))
    at = {j: i for i, j in enumerate(joints)}
    skinned = limb_rig._get_skinned_joint_set()
    rows = []
    for j in joints:
        up = j.rpartition("|")[0]
        while up and up not in at:
            up = up.rpartition("|")[0]
        rows.append({"names": _names(j), "parent": at.get(up, -1), "skin": j in skinned})
    core, waist = _core(joints)
    with_ring = []

    def ring():
        if not with_ring:
            with_ring.append(_ring(waist, at))
        return with_ring[0]
    kinds, strands = sort(rows, [at[j] for j in core], _evidence(joints), ring)
    order = {}  # as in the Outliner, so that names of groups and reports read well
    for n, j in enumerate(cmds.ls(joints, long=True, dagObjects=True, type="joint") or []):
        order.setdefault(j, n)
    for s in strands:
        s.top = joints[s.top]
        s.joints = [joints[i] for i in s.joints]
    strands.sort(key=lambda s: order.get(s.top, 0))
    return Parts(joints, kinds, strands)


def find():
    """Parts of the active character. The answer is kept while a tool works on it."""
    from . import character

    return character.scope_cache("parts", _find)
