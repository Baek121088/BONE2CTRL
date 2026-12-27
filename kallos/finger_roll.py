# -*- coding: utf-8 -*-
"""Finger roll: one hand controller that curls, relaxes and spreads every finger at once.

Works on top of finger controls the user already made (FK Controls page or Auto Biped):
each finger control gets an extra rotation through its offsetParentMatrix, so the
animator's own channels stay at 0 and can still be keyed on top of the grip.
Fingers without a control are driven on the joint itself (same matrix trick).

Hand controller attributes
    Fist   0..10    close the whole hand (thumb follows at a lower weight)
    Relax  -10..10  natural cascade: pinky curls most, index least
    Spread -10..10  fan the fingers apart / together
    <Finger>Curl    per-finger curl, -10..10
    FistAngle / CurlAngle / SpreadAngle / RelaxAngle   degrees at value 10
"""

import json
import math

import maya.api.OpenMaya as om
from maya import cmds

from . import bone_sense, character
from .character import bone_name
from .i18n import T
from .layers import sort_after
from .stretch_layer import paused
from .math_utils import (
    in_root_namespace,
    get_str_attr,
    joint_children,
    nodes_with_attr,
    resolve_data,
    resolve_path,
    set_curve_color,
    set_curve_width,
    short_name,
    undoable,
    unique_name,
    world_pos,
)

META = "rtFingerRoll"
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Pinky")
FINGER_LABELS = {"Thumb": "Thumb", "Index": "Index finger", "Middle": "Middle finger",
                 "Ring": "Ring finger", "Pinky": "Pinky"}
_NAME_TOKENS = {
    "Thumb": ("thumb", "oyayubi", "親指", "拇指", "엄지"),
    "Index": ("index", "hitosashi", "人指", "人差", "食指", "검지", "pointer"),
    "Middle": ("middle", "nakayubi", "中指", "중지"),
    "Ring": ("ring", "kusuriyubi", "薬指", "無名", "无名", "약지"),
    "Pinky": ("pinky", "pinkie", "little", "koyubi", "小指", "소지"),
}
_TIP_TOKENS = ("先", "tip", "end", "nub")
_FIST_THUMB = (0.25, 0.55)  # thumb base joint, other thumb joints
_RELAX_W = {"Thumb": 0.0, "Index": 0.25, "Middle": 0.5, "Ring": 0.75, "Pinky": 1.0}
_SPREAD_W = {"Thumb": 0.8, "Index": 1.0, "Middle": 0.0, "Ring": 0.7, "Pinky": 1.3}
DEFAULT_ANGLES = (("FistAngle", 85.0), ("CurlAngle", 90.0), ("SpreadAngle", 12.0), ("RelaxAngle", 35.0))
SIDE_COLORS = {"L": (1.0, 0.45, 0.30), "R": (0.35, 0.68, 1.0), "C": (1.0, 0.88, 0.18)}


# ---------------------------------------------------------------------------
# small vector helpers (tuples)
# ---------------------------------------------------------------------------
def _v(p):
    return om.MVector(p[0], p[1], p[2])


def _unit(v, fallback=(1, 0, 0)):
    return v.normal() if v.length() > 1e-9 else _v(fallback)


def _perp(v, axis):
    """Component of v perpendicular to unit axis."""
    return v - axis * (v * axis)


# ---------------------------------------------------------------------------
# detection
# ---------------------------------------------------------------------------
def _clean_children(j):
    from .limb_rig import _is_helper_joint, _is_rig_internal_joint

    return [c for c in joint_children(j) if not _is_rig_internal_joint(c) and not _is_helper_joint(c)]


def _labels(j):
    return (bone_name(j) + " " + get_str_attr(j, "namae", "")).lower()


def _is_tip_like(j):
    low = _labels(j)
    return any(t in low for t in _TIP_TOKENS) or bone_name(j).lower().rstrip("_lrc").endswith("4")


def _chain(root):
    out = [root]
    cur = root
    for _ in range(6):
        kids = _clean_children(cur)
        if not kids:
            break
        # several children: follow the longest branch (ignores small helpers)
        kids.sort(key=lambda k: -(_v(world_pos(k)) - _v(world_pos(cur))).length())
        cur = kids[0]
        out.append(cur)
    return out


def _finger_roots(hand):
    roots = _clean_children(hand)
    for _ in range(2):  # descend through a single palm / metacarpal holder
        if len(roots) == 1 and len(_clean_children(roots[0])) >= 3:
            roots = _clean_children(roots[0])
        else:
            break
    return roots


def _match_name(chain):
    text = " ".join(_labels(j) for j in chain[:2])
    for f in FINGERS:
        if any(tok.lower() in text for tok in _NAME_TOKENS[f]):
            return f
    return None


def _side_of(hand):
    x = world_pos(hand)[0] - character.center_x()
    low = _labels(hand).strip()
    if "左" in low or "hidari" in low or low.endswith("_l") or "left" in low:
        return "L"
    if "右" in low or "migi" in low or low.endswith("_r") or "right" in low:
        return "R"
    return "L" if x > 1e-4 else ("R" if x < -1e-4 else "C")


def _assign_fingers(chains, hand):
    named, rest = {}, []
    for ch in chains:
        f = _match_name(ch)
        if f and f not in named:
            named[f] = ch
        else:
            rest.append(ch)
    if rest and len(named) < len(FINGERS):  # numbered fingers (Finger0 … Finger4), or no names at all
        known = bone_sense.fingers(hand)
        for ch in list(rest):
            f = next((known[j] for j in ch if j in known), None)
            if f in FINGERS and f not in named:
                named[f] = ch
                rest.remove(ch)
    if not rest:
        return named, "name"

    def base_dir(ch):
        return _unit(_v(world_pos(ch[1])) - _v(world_pos(ch[0])))

    # thumb = the chain pointing furthest away from the average finger direction
    if "Thumb" not in named and len(chains) >= 4:
        others = [c for c in chains if c not in rest] + rest
        mean = _unit(sum((base_dir(c) for c in others), om.MVector()))
        cand = max(rest, key=lambda c: math.acos(max(-1.0, min(1.0, base_dir(c) * mean))))
        if math.degrees(math.acos(max(-1.0, min(1.0, base_dir(cand) * mean)))) > 25.0:
            named["Thumb"] = cand
            rest.remove(cand)
    # the others in order of distance from the thumb (index nearest)
    ref = _v(world_pos(named["Thumb"][0])) if "Thumb" in named else None
    if ref is not None:
        rest.sort(key=lambda c: (_v(world_pos(c[0])) - ref).length())
    free = [f for f in FINGERS if f not in named and f != "Thumb"]
    extra = 1
    for ch in rest:
        if free:
            named[free.pop(0)] = ch
        else:
            named["Finger{}".format(len(FINGERS) + extra)] = ch
            extra += 1
    return named, "name + geometry" if len(rest) < len(chains) else "geometry"


def _driven_target(j):
    """(node to drive, mode) for a finger joint, or (None, reason)."""
    from .orient_fk import find_existing_control_for_joint

    ctrl = find_existing_control_for_joint(j)
    if ctrl:
        return ctrl, "control"
    busy = [p for p in ("rotate", "rotateX", "rotateY", "rotateZ")
            if cmds.listConnections("{}.{}".format(j, p), source=True, destination=False)]
    if busy:
        return None, "driven"
    return j, "joint"


def _real_fingers(fingers):
    """The fingers that show the shape of the hand: no thumb, no weapon or dummy bones."""
    return ([f for f in fingers if f in FINGERS and f != "Thumb"] or [f for f in fingers if f != "Thumb"]
            or list(fingers))


def _palm_frame(fingers, flip=False):
    """Average finger direction D, lateral axis A (index → pinky) and palm normal N."""
    non_thumb = _real_fingers(fingers)
    bases = [_v(world_pos(fingers[f][0])) for f in non_thumb]
    dirs = [_unit(_v(world_pos(fingers[f][1])) - _v(world_pos(fingers[f][0]))) for f in non_thumb]
    D = _unit(sum(dirs, om.MVector()))
    order = [f for f in FINGERS if f in fingers and f != "Thumb"] or non_thumb
    if len(order) >= 2:
        A = _unit(_perp(_v(world_pos(fingers[order[-1]][0])) - _v(world_pos(fingers[order[0]][0])), D))
    else:
        A = _unit(_perp(om.MVector(0, 0, 1), D), (0, 0, 1))
    N = _unit(D ^ A)

    method, sign = "", 0.0
    # 1) the fingers' own rest bend points to the palm
    bend, total = 0.0, 0.0
    for f in non_thumb:
        chain = fingers[f]  # an end bone may point anywhere, so it says nothing about the bend
        pts = [_v(world_pos(j)) for j in (chain[:-1] if len(chain) > 3 else chain)]
        if len(pts) < 3:
            continue
        seg = _unit(pts[1] - pts[0])
        for p in pts[2:]:
            bend += _perp(p - pts[0], seg) * N
        total += (pts[-1] - pts[0]).length()
    down = N * om.MVector(0, -1, 0)
    # nearly straight fingers are a weak hint: believe them only when the palm is not facing down
    if total > 1e-6 and abs(bend) / total > (0.1 if abs(down) > 0.35 else 0.03):
        sign, method = (1.0 if bend > 0 else -1.0), "rest bend of the fingers"
    # 2) palms usually face down in a T / A pose
    if not sign:
        if abs(down) > 0.35:
            sign, method = (1.0 if down > 0 else -1.0), "palm faces down (T / A pose)"
    # 3) the thumb sits on the palm side
    if not sign and "Thumb" in fingers:
        centre = sum(bases, om.MVector()) / float(len(bases))
        s = (_v(world_pos(fingers["Thumb"][-1])) - centre) * N
        if abs(s) > 1e-4:
            sign, method = (1.0 if s > 0 else -1.0), "thumb position"
    if not sign:
        sign, method = 1.0, "default"
    N = N * sign
    if flip:
        N = -N
    return D, A, N, method


def detect_fingers(hand):
    with character.scope_of(hand):
        return _detect_fingers(hand)


def _detect_fingers(hand):
    """Find the finger chains under `hand` and how each one will be driven."""
    res = {"ok": False, "hand": hand, "side": "C", "fingers": {}, "targets": [], "report": [],
           "warnings": [], "method": ""}
    if not hand or not cmds.objExists(hand) or cmds.nodeType(hand) != "joint":
        res["warnings"].append(T("Pick the hand (wrist) joint first."))
        return res
    hand = cmds.ls(hand, long=True)[0]
    res["hand"] = hand
    res["side"] = _side_of(hand)
    chains = [c for c in (_chain(r) for r in _finger_roots(hand)) if len(c) >= 2]
    if not chains:
        res["warnings"].append(T("No finger chains (2+ joints) were found under {}.").format(short_name(hand)))
        return res
    fingers, how = _assign_fingers(chains, hand)
    ordered = {f: fingers[f] for f in list(FINGERS) + sorted(k for k in fingers if k not in FINGERS) if f in fingers}

    targets, n_ctrl, n_joint = [], 0, 0
    for f, chain in ordered.items():
        found = [_driven_target(j) for j in chain]
        chain_has_ctrl = any(m == "control" for _, m in found)
        for i, j in enumerate(chain):
            node, mode = found[i]
            if i == len(chain) - 1 and mode != "control" and (chain_has_ctrl or _is_tip_like(j)):
                continue  # finger tip without a control: nothing to animate
            if node is None:
                res["warnings"].append(T("{} is driven by something else and is skipped.").format(short_name(j)))
                continue
            targets.append({"finger": f, "joint": j, "node": node, "mode": mode, "index": i})
            n_ctrl += mode == "control"
            n_joint += mode == "joint"
    res.update(fingers=ordered, targets=targets, ok=bool(targets))
    res["report"].append(T("Hand: {}  (side {})").format(short_name(hand), res["side"]))
    for f, chain in ordered.items():
        res["report"].append("  {}: {}".format(T(FINGER_LABELS.get(f, f)), " → ".join(short_name(j) for j in chain)))
    res["report"].append(T("Found by: {}").format(T(how)))
    res["report"].append(T("Drives {} finger controls and {} joints directly").format(n_ctrl, n_joint))
    if n_joint and n_ctrl:
        res["warnings"].append(T("Some fingers have no control; those joints are driven directly."))
    elif n_joint:
        res["warnings"].append(T("No finger controls found: joints are driven directly. If you want finger "
                                 "controls, make them first (FK Controls page), then build the finger roll."))
    if len(ordered) < 5:
        res["warnings"].append(T("Only {} fingers found.").format(len(ordered)))
    if find_finger_roll(hand):
        res["warnings"].append(T("This hand already has a finger roll."))
    return res


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------
def _mm(m):
    return [m[i] for i in range(16)]


def _parent_space(node):
    """Matrix that takes the node's local matrix to world: offsetParentMatrix * parentMatrix."""
    opm = om.MMatrix(cmds.getAttr(node + ".offsetParentMatrix"))
    pm = om.MMatrix(cmds.getAttr(node + ".parentMatrix[0]"))
    return opm, opm * pm


def _frame_matrices(node, k_world, n_world):
    """Constant matrices so that  pre * Rotate(frame) * post  rotates about the node's own pivot."""
    opm, space = _parent_space(node)
    inv = space.inverse()
    k = _unit(k_world * inv)
    n = _unit(_perp(n_world * inv, k))
    m = _unit(k ^ n)
    t = cmds.getAttr(node + ".translate")[0]
    F = om.MMatrix([k.x, k.y, k.z, 0, n.x, n.y, n.z, 0, m.x, m.y, m.z, 0, 0, 0, 0, 1])
    Tp = om.MMatrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, t[0], t[1], t[2], 1])
    Tn = om.MMatrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -t[0], -t[1], -t[2], 1])
    pre = Tn * F.transpose()
    post = F * Tp * opm
    return pre, post, opm


def _hand_shape_points(centre, A, D, up, width):
    """Palm-only plate on the back of the hand. The fingers have their own FK rings, so no
    finger strokes are drawn here."""
    def P(a, d, u=0.0):
        p = centre + A * (a * width) + D * (d * width) + up * (u * width)
        return (p.x, p.y, p.z)

    return [P(-0.5, -0.45), P(0.5, -0.45), P(0.55, 0.0), P(0.5, 0.3), P(-0.5, 0.3), P(-0.55, 0.0)]


def _make_controller(name, centre, A, D, up, width, rgb):
    ctrl = cmds.group(empty=True, name=unique_name(name))
    ctrl = cmds.ls(ctrl, long=True)[0]
    palm = _hand_shape_points(centre, A, D, up, width)
    crv = cmds.curve(degree=3, periodic=True, point=palm + palm[:3],
                     knot=list(range(-2, len(palm) + 3)))
    for shp in cmds.listRelatives(crv, shapes=True, fullPath=True) or []:
        cmds.parent(shp, ctrl, shape=True, relative=True)
    cmds.delete(crv)
    for i, shp in enumerate(cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []):
        cmds.rename(shp, short_name(ctrl) + "Shape" + ("" if i == 0 else str(i)))
    set_curve_color(ctrl, rgb)
    set_curve_width(ctrl, 2.0)
    return ctrl


def _add_float(node, name, lo, hi, dv=0.0, keyable=True):
    kw = dict(longName=name, attributeType="double", defaultValue=dv)
    if lo is not None:
        kw["minValue"] = lo
    if hi is not None:
        kw["maxValue"] = hi
    cmds.addAttr(node, **kw)
    plug = "{}.{}".format(node, name)
    if keyable:
        cmds.setAttr(plug, keyable=True)
    else:
        cmds.setAttr(plug, keyable=False, channelBox=True)
    return plug


def _add_divider(node, name, label):
    cmds.addAttr(node, longName=name, niceName="______", attributeType="enum", enumName=label)
    cmds.setAttr("{}.{}".format(node, name), keyable=False, channelBox=True, lock=True)


def _node(kind, name, created):
    n = cmds.createNode(kind, name=unique_name(name), skipSelect=True)
    created.append(n)
    return n


@undoable
@sort_after
@paused()
@in_root_namespace
def build_finger_roll(hand, size=1.0, flip=False, values=None):
    """Create the hand controller and wire every finger. Returns a result dict."""
    info = detect_fingers(hand)
    if not info["ok"]:
        raise RuntimeError(info["warnings"][0] if info["warnings"] else T("No fingers found."))
    hand = info["hand"]
    if find_finger_roll(hand):
        raise RuntimeError(T("This hand already has a finger roll. Remove it first."))
    for t in info["targets"]:
        if cmds.listConnections(t["node"] + ".offsetParentMatrix", source=True, destination=False):
            raise RuntimeError(T("{} already has an input on offsetParentMatrix.").format(short_name(t["node"])))

    fingers, side = info["fingers"], info["side"]
    D, A, N, method = _palm_frame(fingers, flip)
    non_thumb = _real_fingers(fingers)
    bases = [_v(world_pos(fingers[f][0])) for f in non_thumb]
    knuckles = sum(bases, om.MVector()) / float(len(bases))
    flen = sum((_v(world_pos(fingers[f][-1])) - _v(world_pos(fingers[f][0]))).length()
               for f in non_thumb) / float(len(non_thumb))
    span = max((bases[-1] - bases[0]).length() if len(bases) > 1 else flen * 0.6, flen * 0.4, 1e-3)

    created = []
    tag = "Fingers_" + side
    grp = cmds.ls(cmds.group(empty=True, name=unique_name(tag + "_roll_grp")), long=True)[0]
    off = cmds.ls(cmds.group(empty=True, name=unique_name(tag + "_ctrl_offset"), parent=grp), long=True)[0]
    cmds.matchTransform(off, hand, position=True, rotation=True)
    centre = knuckles - N * (flen * 0.55 * size) - D * (flen * 0.1)
    ctrl = _make_controller(tag + "_ctrl", centre, A, D, -N, span * 1.15 * size, SIDE_COLORS.get(side, SIDE_COLORS["C"]))
    cmds.xform(ctrl, worldSpace=True, pivots=(centre.x, centre.y, centre.z))
    ctrl = cmds.ls(cmds.parent(ctrl, off)[0], long=True)[0]
    cmds.makeIdentity(ctrl, apply=True, translate=True, rotate=True, scale=True)
    pc = cmds.parentConstraint(hand, off, maintainOffset=True)[0]
    cmds.parent(pc, grp)
    for a in ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v"):
        cmds.setAttr("{}.{}".format(ctrl, a), lock=True, keyable=False, channelBox=False)

    # ---- attributes ----
    _add_divider(ctrl, "handSep", "Hand")
    fist = _add_float(ctrl, "Fist", 0.0, 10.0)
    relax = _add_float(ctrl, "Relax", -10.0, 10.0)
    spread = _add_float(ctrl, "Spread", -10.0, 10.0)
    _add_divider(ctrl, "fingerSep", "Fingers")
    curl_plugs = {f: _add_float(ctrl, f + "Curl", -10.0, 10.0) for f in fingers}
    _add_divider(ctrl, "angleSep", "Angles")
    ang = {n: _add_float(ctrl, n, 0.0, 180.0, dv, keyable=False) for n, dv in DEFAULT_ANGLES}

    # ---- shared: Fist/Spread/Relax in degrees ----
    g1 = _node("multiplyDivide", tag + "_angle_md", created)
    for ax, src, a in (("X", fist, "FistAngle"), ("Y", spread, "SpreadAngle"), ("Z", relax, "RelaxAngle")):
        cmds.connectAttr(src, "{}.input1{}".format(g1, ax))
        cmds.connectAttr(ang[a], "{}.input2{}".format(g1, ax))
    g2 = _node("multiplyDivide", tag + "_deg_md", created)
    cmds.connectAttr(g1 + ".output", g2 + ".input1")
    cmds.setAttr(g2 + ".input2", 0.1, 0.1, 0.1, type="double3")
    fist_deg, spread_deg, relax_deg = g2 + ".outputX", g2 + ".outputY", g2 + ".outputZ"

    # spread sign reference: the middle finger (or the knuckle centre)
    mid_ref = _v(world_pos(fingers["Middle"][0])) if "Middle" in fingers else knuckles
    pinky_side = _v(world_pos(fingers[non_thumb[-1]][0])) if non_thumb else knuckles

    targets_meta = []
    for f, chain in fingers.items():
        fc = _node("multiplyDivide", "{}_{}_curl_md".format(tag, f), created)
        cmds.connectAttr(curl_plugs[f], fc + ".input1X")
        cmds.connectAttr(ang["CurlAngle"], fc + ".input2X")
        f_targets = [t for t in info["targets"] if t["finger"] == f]
        for t in f_targets:
            j, node, i = t["joint"], t["node"], t["index"]
            nxt = chain[i + 1] if i + 1 < len(chain) else None
            prv = chain[i - 1] if i > 0 else None
            p = _v(world_pos(j))
            d = _unit(_v(world_pos(nxt)) - p) if nxt else _unit(p - _v(world_pos(prv)))
            n = N
            if f == "Thumb":  # the thumb closes across the palm, toward the pinky
                across = _unit(_perp(pinky_side - p, d), (0, 0, 0))
                n = _unit(N + across * 0.6)
            n = _unit(_perp(n, d))
            k = _unit(d ^ n)
            pre, post, opm0 = _frame_matrices(node, k, n)

            md = _node("multiplyDivide", "{}_{}{}_md".format(tag, f, i), created)
            cmds.connectAttr(fist_deg, md + ".input1X")
            cmds.connectAttr(fc + ".outputX", md + ".input1Y")
            cmds.connectAttr(relax_deg, md + ".input1Z")
            if f == "Thumb":
                wf = _FIST_THUMB[0] if (i == 0 and len(f_targets) >= 3) else _FIST_THUMB[1]
            else:
                wf = 1.0
            cmds.setAttr(md + ".input2", wf, 0.1, _RELAX_W.get(f, 1.0), type="double3")
            pma = _node("plusMinusAverage", "{}_{}{}_sum".format(tag, f, i), created)
            for slot, ax in enumerate("XYZ"):
                cmds.connectAttr("{}.output{}".format(md, ax), "{}.input1D[{}]".format(pma, slot))
            cm = _node("composeMatrix", "{}_{}{}_rot".format(tag, f, i), created)
            cmds.connectAttr(pma + ".output1D", cm + ".inputRotateX")
            if t is f_targets[0] and _SPREAD_W.get(f, 1.0):
                ref = _v(world_pos(fingers["Index"][0])) if f == "Thumb" and "Index" in fingers else mid_ref
                away = p - ref
                sgn = 1.0 if (away * (-k)) > 0 else -1.0
                sp = _node("multiplyDivide", "{}_{}_spread_md".format(tag, f), created)
                cmds.connectAttr(spread_deg, sp + ".input1X")
                cmds.setAttr(sp + ".input2X", sgn * _SPREAD_W.get(f, 1.0))
                cmds.connectAttr(sp + ".outputX", cm + ".inputRotateY")
            mm = _node("multMatrix", "{}_{}{}_mm".format(tag, f, i), created)
            cmds.setAttr(mm + ".matrixIn[0]", *_mm(pre), type="matrix")
            cmds.connectAttr(cm + ".outputMatrix", mm + ".matrixIn[1]")
            cmds.setAttr(mm + ".matrixIn[2]", *_mm(post), type="matrix")
            cmds.connectAttr(mm + ".matrixSum", node + ".offsetParentMatrix", force=True)
            targets_meta.append({"node": node, "opm": _mm(opm0)})

    data = {"targets": targets_meta, "nodes": [cmds.ls(n, long=True)[0] for n in created],
            "fingers": {f: [short_name(j) for j in c] for f, c in fingers.items()}}
    for attr, val in ((META, "1"), ("rtFingerHand", hand), ("rtFingerGrp", grp),
                      ("rtFingerFlip", "1" if flip else "0"), ("rtFingerSize", str(size)),
                      ("rtFingerData", json.dumps(data))):
        cmds.addAttr(ctrl, longName=attr, dataType="string")
        cmds.setAttr("{}.{}".format(ctrl, attr), val, type="string")
    if values:
        for a, v in values.items():
            if cmds.attributeQuery(a, node=ctrl, exists=True):
                try:
                    cmds.setAttr("{}.{}".format(ctrl, a), v)
                except Exception:
                    pass
    cmds.select(ctrl, replace=True)
    return {"ctrl": ctrl, "grp": grp, "fingers": list(fingers), "driven": len(targets_meta),
            "method": method, "side": side}


# ---------------------------------------------------------------------------
# maintenance
# ---------------------------------------------------------------------------
def list_finger_rolls():
    return [n for n in nodes_with_attr(META) if cmds.objExists(n)]


def find_finger_roll(hand):
    hand_l = cmds.ls(hand, long=True)
    for c in list_finger_rolls():
        if hand_l and resolve_path(get_str_attr(c, "rtFingerHand"), c) in (hand_l[0], hand):
            return c
    return None


def _data(ctrl):
    try:
        data = json.loads(get_str_attr(ctrl, "rtFingerData", "{}"))
    except ValueError:
        return {}
    for t in data.get("targets", []):
        t["node"] = resolve_path(t.get("node"), ctrl)
    data["nodes"] = resolve_data(data.get("nodes", []), ctrl)
    return data


def keyable_values(ctrl):
    vals = {}
    for a in cmds.listAttr(ctrl, userDefined=True) or []:
        if a.startswith("rt") or a.endswith("Sep"):
            continue
        try:
            vals[a] = cmds.getAttr("{}.{}".format(ctrl, a))
        except Exception:
            pass
    return vals


@undoable
@paused()
def remove_finger_roll(ctrl):
    """Delete the controller and its nodes; fingers return to their own controls."""
    data = _data(ctrl)
    for t in data.get("targets", []):
        node = t.get("node")
        if not node or not cmds.objExists(node):
            continue
        plug = node + ".offsetParentMatrix"
        for src in cmds.listConnections(plug, source=True, destination=False, plugs=True) or []:
            cmds.disconnectAttr(src, plug)
        try:
            cmds.setAttr(plug, *(t.get("opm") or _mm(om.MMatrix())), type="matrix")
        except Exception:
            pass
    nodes = [n for n in data.get("nodes", []) if cmds.objExists(n)]
    if nodes:
        cmds.delete(nodes)
    grp = resolve_path(get_str_attr(ctrl, "rtFingerGrp"), ctrl)
    if grp and cmds.objExists(grp):
        cmds.delete(grp)
    elif cmds.objExists(ctrl):
        cmds.delete(ctrl)
    return True


def _bends_as_detected(ctrl, hand):
    """Does this roll bend the way a new one would? Rolls of earlier versions could be reversed."""
    fingers = detect_fingers(hand)["fingers"]
    _D, _A, N, _how = _palm_frame(fingers)
    for f in _real_fingers(fingers):
        chain = fingers[f]
        node = _driven_target(chain[0])[0] or chain[0]
        mm = cmds.listConnections(node + ".offsetParentMatrix", source=True, destination=False, type="multMatrix")
        up = cmds.listRelatives(node, parent=True, fullPath=True)
        if mm and up:
            hinge = om.MVector(*cmds.getAttr(mm[0] + ".matrixIn[2]")[:3])  # bend axis next to the control
            hinge = hinge * om.MMatrix(cmds.getAttr(up[0] + ".worldMatrix[0]"))
            along = _unit(_v(world_pos(chain[1])) - _v(world_pos(chain[0])))
            return hinge * (along ^ N) > 0.0
    return get_str_attr(ctrl, "rtFingerFlip") != "1"


@undoable
@paused()
def flip_finger_roll(ctrl):
    """Rebuild with the palm side reversed (use when Fist bends the fingers backward)."""
    hand = resolve_path(get_str_attr(ctrl, "rtFingerHand"), ctrl)
    flip = _bends_as_detected(ctrl, hand)
    size = float(get_str_attr(ctrl, "rtFingerSize", "1") or 1)
    vals = keyable_values(ctrl)
    remove_finger_roll(ctrl)
    return build_finger_roll(hand, size=size, flip=flip, values=vals)


def _rest_axes(rest, ctrl, joint):
    """Axes of a finger control in the bind pose, whatever the pose is now."""
    now = om.MMatrix(cmds.getAttr(joint + ".worldMatrix[0]"))
    bind = rest.bind(joint)
    rel = om.MMatrix(cmds.getAttr(ctrl + ".worldMatrix[0]")) * now.inverse()
    m = rel * (bind if bind is not None else now)
    return om.MTransformationMatrix(m).asRotateMatrix()


def _turn(node):
    order = cmds.getAttr(node + ".rotateOrder")
    e = om.MEulerRotation([math.radians(v) for v in cmds.getAttr(node + ".rotate")[0]], order)
    return e.asMatrix()


@undoable
def copy_grip(source, target):
    """Give the other hand the same grip: the sliders and every finger ring.

    Each pair of rings is mirrored through its own axes, so fingers whose left and right
    bones do not point the same way come out right too. Returns the number of rings.
    """
    from .orient_fk import find_existing_control_for_joint
    from .stretch_layer import _Rest

    for k, v in keyable_values(source).items():
        if (k in ("Fist", "Relax", "Spread") or k.endswith("Curl")) and cmds.attributeQuery(k, node=target, exists=True):
            try:
                cmds.setAttr("{}.{}".format(target, k), v)
            except RuntimeError:
                pass  # locked or keyed on another layer
    hands = [resolve_path(get_str_attr(n, "rtFingerHand", ""), n) for n in (source, target)]
    if not all(h and cmds.objExists(h) for h in hands):
        return 0
    here, there = [detect_fingers(h)["fingers"] for h in hands]
    rest = _Rest([j for side in (here, there) for ch in side.values() for j in ch])
    pos = []
    for h in hands:
        b = rest.bind(cmds.ls(h, long=True)[0])
        pos.append(om.MVector(b[12], b[13], b[14]) if b is not None else _v(world_pos(h)))
    side = _unit(pos[0] - pos[1])
    flip = om.MMatrix([[(1.0 if r == c else 0.0) - 2.0 * side[r] * side[c] if r < 3 and c < 3 else float(r == c)
                        for c in range(4)] for r in range(4)])
    done = 0
    for f in here:
        for a, b in zip(here[f], there.get(f) or []):
            ca, cb = find_existing_control_for_joint(a), find_existing_control_for_joint(b)
            if not ca or not cb or ca == cb:
                continue
            swap = _rest_axes(rest, cb, b) * (_rest_axes(rest, ca, a) * flip).inverse()
            turn = om.MTransformationMatrix(swap * _turn(ca) * swap.inverse()).rotation()
            turn.reorderIt(cmds.getAttr(cb + ".rotateOrder"))
            now = om.MEulerRotation([math.radians(v) for v in cmds.getAttr(cb + ".rotate")[0]], turn.order)
            turn = turn.closestSolution(now)
            for ax, v in zip("XYZ", turn):
                plug = "{}.rotate{}".format(cb, ax)
                if cmds.getAttr(plug, settable=True):
                    cmds.setAttr(plug, math.degrees(v))
            done += 1
    return done


@undoable
def reset_finger_roll(ctrl):
    for a in ["Fist", "Relax", "Spread"] + [a for a in cmds.listAttr(ctrl, userDefined=True) or []
                                            if a.endswith("Curl")]:
        plug = "{}.{}".format(ctrl, a)
        if cmds.objExists(plug) and not cmds.getAttr(plug, lock=True):
            cmds.setAttr(plug, 0)
