# -*- coding: utf-8 -*-
"""Motion capture for a rigged character.

export_character : the character as an FBX whose body bones carry the Mixamo names a capture tool asks for.
apply            : the motion of an FBX as keys on the controls.

The scene keeps nothing but the keys. Whatever is needed on the way (proxies, constraints, bones without
their controls) is made and removed again with undo switched off, so one undo takes back the keys alone.
"""
import contextlib
import math
import re

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
from maya import cmds

from . import character, limb_rig, spine_rig
from .fbx_motion import Motion, Unreadable
from .i18n import T
from .math_utils import get_str_attr, resolve_path, short_name, undoable, world_pos
from .stretch_layer import paused

BODY = ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head") + tuple(
    side + part for side in ("Left", "Right")
    for part in ("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase"))
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Pinky")
HAND = tuple("{}Hand{}{}".format(s, f, i) for s in ("Left", "Right") for f in FINGERS for i in (1, 2, 3))
# A bone and the one its length points at. These are turned so that they point the same way as in the
# file, also when one character rests with the arms out and the other with the arms down.
_AIMS = {}
for _s in ("Left", "Right"):
    _AIMS.update({_s + "Arm": _s + "ForeArm", _s + "ForeArm": _s + "Hand", _s + "UpLeg": _s + "Leg",
                  _s + "Leg": _s + "Foot", _s + "Hand": _s + "HandMiddle1"})
    for _f in FINGERS:
        for _i in (1, 2):
            _AIMS["{}Hand{}{}".format(_s, _f, _i)] = "{}Hand{}{}".format(_s, _f, _i + 1)

_TR = ("translateX", "translateY", "translateZ", "rotateX", "rotateY", "rotateZ")
_ROLL = ("FootRoll", "BallRoll", "ToeRoll", "ToeWiggle", "HeelRoll", "FootBank", "HeelTwist", "ToeTwist")


# -- names in the file ----------------------------------------------------------------------
def _known_names():
    """{role: names other kinds of characters use for it, best first}."""
    out = {r: [r] for r in BODY + HAND}

    def add(role, *names):
        out[role].extend(names)

    add("Hips", "J_Bip_C_Hips", "pelvis", "下半身", "Bip001 Pelvis", "Bip001Pelvis")
    add("Spine", "J_Bip_C_Spine", "spine_01", "上半身", "Bip001 Spine", "Bip001Spine")
    add("Spine1", "J_Bip_C_Chest", "spine_02", "上半身1", "上半身１", "上半身3", "上半身３", "Bip001 Spine1", "Bip001Spine1")
    add("Spine2", "J_Bip_C_UpperChest", "spine_03", "上半身2", "上半身２", "Bip001 Spine2", "Bip001Spine2")
    add("Neck", "J_Bip_C_Neck", "neck_01", "首", "Bip001 Neck", "Bip001Neck")
    add("Head", "J_Bip_C_Head", "head", "頭", "Bip001 Head", "Bip001Head")
    parts = (("Shoulder", "Shoulder", "clavicle", "肩", "Clavicle"), ("Arm", "UpperArm", "upperarm", "腕", "UpperArm"),
             ("ForeArm", "LowerArm", "lowerarm", "ひじ", "Forearm"), ("Hand", "Hand", "hand", "手首", "Hand"),
             ("UpLeg", "UpperLeg", "thigh", "足", "Thigh"), ("Leg", "LowerLeg", "calf", "ひざ", "Calf"),
             ("Foot", "Foot", "foot", "足首", "Foot"), ("ToeBase", "ToeBase", "ball", "つま先", "Toe0"))
    japanese = {"Thumb": "親指", "Index": "人指", "Middle": "中指", "Ring": "薬指", "Pinky": "小指"}
    for side, s, kanji in (("Left", "L", "左"), ("Right", "R", "右")):
        for part, vrm, ue, jp, biped in parts:
            add(side + part, "J_Bip_{}_{}".format(s, vrm), "{}_{}".format(ue, s.lower()), kanji + jp, jp + "." + s,
                "Bip001 {} {}".format(s, biped), "Bip001{}{}".format(s, biped))
        for f in FINGERS:
            for i in (1, 2, 3):
                role = "{}Hand{}{}".format(side, f, i)
                add(role, "J_Bip_{}_{}{}".format(s, "Little" if f == "Pinky" else f, i),
                    "{}_0{}_{}".format(f.lower(), i, s.lower()))
                n = i - 1 if f == "Thumb" else i
                for digit in ("０１２３"[n], "0123"[n]):
                    for word in (japanese[f],) + (("人差指",) if f == "Index" else ()):
                        add(role, "{}{}{}".format(kanji, word, digit), "{}{}.{}".format(word, digit, s))
    return out


def _plain(name):
    """Name without namespace, the 'mixamorig' prefix, separators and case."""
    name = re.sub(r"(?i)^mixamorig\d*[:_]", "", name).split(":")[-1]
    return re.sub(r"[\s_]", "", name).lower()


def _aliases(joint):
    """What one bone of the scene may be called in a file."""
    out = [character.bone_name(joint), short_name(joint)]
    original = get_str_attr(joint, "namae", "")  # name in the VRM / MMD file it came from
    if original:
        out.append(original)
        if original[0] in "左右":
            out.append("{}.{}".format(original[1:], "L" if original[0] == "左" else "R"))
    return out


# -- the character --------------------------------------------------------------------------
class _Body(object):
    """The bones of one character by role, and the control of each."""

    def __init__(self, joints):
        from . import quick_rig

        self.joints, self.root = list(joints), character.top_of(joints)
        mine = set(joints)
        found = quick_rig.detect_quick_rig()
        sp = found["spine"]
        self.limbs = [sw["node"] for sw in limb_rig.list_fkik_switches()
                      if self._meta(sw["node"], "rtBindJoints")[:1] and self._meta(sw["node"], "rtBindJoints")[0] in mine]
        self.spines = [sw["node"] for sw in spine_rig.list_spine_rigs()
                       if set(self._meta(sw["node"], "rtSpineJoints")) & mine]
        self.waist, pelvis, spine = sp.get("waist"), sp.get("pelvis"), list(sp.get("spine") or [])
        neck, head = sp.get("neck"), sp.get("head")
        if self.spines:
            sw = self.spines[0]
            self.waist, spine = self._one(sw, "rtSpineWaist") or self.waist, self._meta(sw, "rtSpineJoints") or spine
            neck, head = self._one(sw, "rtSpineNeckJoint") or neck, self._one(sw, "rtSpineHeadJoint") or head
        self.spine = spine
        roles = {"Hips": pelvis or self.waist, "Neck": neck, "Head": head}
        if spine:
            roles["Spine"] = spine[0]
        if len(spine) > 1:
            roles["Spine2"] = spine[-1]
        if len(spine) > 2:
            roles["Spine1"] = spine[len(spine) // 2]
        for s, side in (("L", "Left"), ("R", "Right")):
            roles[side + "Shoulder"] = found["clavicles"].get(s)
            arm, leg = found["arms"].get(s) or {}, found["legs"].get(s) or {}
            for part, key in (("Arm", "start"), ("ForeArm", "mid"), ("Hand", "end")):
                roles[side + part] = arm.get(key)
            for part, key in (("UpLeg", "start"), ("Leg", "mid"), ("Foot", "end"), ("ToeBase", "ball")):
                roles[side + part] = leg.get(key)
        for sw in self.limbs:  # what the rig was really built on
            bones, arm = self._meta(sw, "rtBindJoints"), limb_rig._get_meta_attr(sw, "rtKind") == "arm"
            side = "Left" if character.side_sign(bones[0]) >= 0 else "Right"
            for part, bone in zip(("Arm", "ForeArm", "Hand") if arm else ("UpLeg", "Leg", "Foot", "ToeBase"), bones):
                roles[side + part] = bone
        for s, side in (("L", "Left"), ("R", "Right")):
            hand = found["fingers"].get(s) or {}
            for f, chain in (hand.get("anim_joints") or {}).items():
                if len(chain) > 3 and self._is_palm(chain[0]):
                    chain = chain[1:]
                for i, bone in enumerate(chain[:3]):
                    roles["{}Hand{}{}".format(side, f, i + 1)] = bone
        self.roles = {r: cmds.ls(j, long=True)[0] for r, j in roles.items()
                      if j and r in BODY + HAND and cmds.objExists(j)}

    @staticmethod
    def _meta(node, attr):
        return [x for x in limb_rig._get_meta_attr(node, attr).split(",") if x and cmds.objExists(x)]

    def _one(self, node, attr):
        return (self._meta(node, attr) or [None])[0]

    @staticmethod
    def _is_palm(bone):
        return bool(re.search(r"(?i)metacarpal|0$|０$", character.bone_name(bone))
                    or re.search(r"[0０]$", get_str_attr(bone, "namae", "")))

    def controls(self):
        """{bone: its FK control}."""
        from .orient_fk import find_existing_control_for_joint

        out = {}
        for sw in self.limbs:
            out.update(zip(self._meta(sw, "rtBindJoints"), self._meta(sw, "rtFkCtrls")))
        for sw in self.spines:
            out.update(zip(self._meta(sw, "rtSpineJoints"), self._meta(sw, "rtSpineFkCtrls")))
            for bone, ctrl in (("rtSpineNeckJoint", "rtSpineNeckCtrl"), ("rtSpineHeadJoint", "rtSpineHeadCtrl"),
                               ("rtSpineWaist", "rtSpineHips")):
                bone, ctrl = self._one(sw, bone), self._one(sw, ctrl)
                if bone and ctrl:
                    out[bone] = ctrl
            own, hips = self._one(sw, "rtSpinePelvis"), self.roles.get("Hips")
            if own and hips and hips not in out:
                out[hips] = own
        by_name = {}
        for j in [self.waist] + list(self.roles.values()):
            if not j or j in out:
                continue
            ctrl = find_existing_control_for_joint(j)
            if not ctrl:  # an Auto Shoulder control reaches its bone through helper nodes
                by_name = by_name or {get_str_attr(n, "rtDrivenJoint"): n for n in cmds.ls(
                    "*.rtDrivenJoint", objectsOnly=True, long=True, recursive=True) or []}
                ctrl = by_name.get(short_name(j))
            if ctrl:
                out[j] = ctrl
        return {j: cmds.ls(k, long=True)[0] for j, k in out.items()}

    def main(self):
        for rig in character.rigs_of(self.joints):
            node = resolve_path(get_str_attr(rig, "rtQuickRigMain", ""), rig)  # Organize moves the rig
            if node and node != rig and cmds.objExists(node):
                return node
        return None


# -- scene state ----------------------------------------------------------------------------
@contextlib.contextmanager
def _unrecorded():
    """Work that leaves the scene as it was does not belong in the undo queue."""
    on = cmds.undoInfo(q=True, state=True)
    auto = cmds.autoKeyframe(q=True, state=True)
    if on:
        cmds.undoInfo(stateWithoutFlush=False)
    cmds.autoKeyframe(state=False)
    try:
        yield
    finally:
        cmds.autoKeyframe(state=auto)
        if on:
            cmds.undoInfo(stateWithoutFlush=True)


def _curve_into(plug):
    """Output plug of the animation curve on `plug`, or None."""
    src = cmds.listConnections(plug, source=True, destination=False, plugs=True, skipConversionNodes=True) or []
    return src[0] if src and cmds.objectType(src[0].split(".")[0], isAType="animCurve") else None


def _others(plug):
    """Does something other than keys move this plug?"""
    return bool(cmds.listConnections(plug, source=True, destination=False)) and not _curve_into(plug)


def _refuse(ctrl):
    raise RuntimeError(T("{} is driven by something other than keys (a constraint or an animation layer, for "
                         "example). Bake or remove that first.").format(short_name(ctrl)))


class _Zeroed(object):
    """Every control in its rest position, with its keys unplugged; put back plug by plug."""

    def __init__(self, controls):
        self.kept, self.wires = {}, []
        for ctrl in controls:
            names = list(_TR) + ["scaleX", "scaleY", "scaleZ"] + (cmds.listAttr(ctrl, userDefined=True, keyable=True,
                                                                              scalar=True) or [])
            for a in names:
                plug = "{}.{}".format(ctrl, a)
                try:
                    if cmds.getAttr(plug, lock=True):
                        continue
                    src = _curve_into(plug)
                    if not src and (not cmds.getAttr(plug, settable=True) or _others(plug)):
                        continue  # a layer would take the new value for itself
                    now, rest = cmds.getAttr(plug), (cmds.attributeQuery(a, node=ctrl, listDefault=True) or [0.0])[0]
                except (RuntimeError, ValueError):
                    continue
                if not src and now == rest:
                    continue
                self.kept[plug] = (src, now)
                if src:
                    cmds.disconnectAttr(src, plug)
                cmds.setAttr(plug, rest)

    def remember(self, plugs):
        """These are about to be driven: whatever they hold now comes back at the end."""
        for plug in plugs:
            self.kept.setdefault(plug, (None, cmds.getAttr(plug)))

    def set(self, plug, value):
        """Another value for the time being."""
        if cmds.getAttr(plug, settable=True):
            self.remember([plug])
            cmds.setAttr(plug, value)

    def unplug(self, plug, kind):
        src = cmds.listConnections(plug, source=True, destination=False, plugs=True, type=kind) or []
        if src:
            cmds.disconnectAttr(src[0], plug)
            cmds.setAttr(plug, list(om.MMatrix()), type="matrix")
            self.wires.append((src[0], plug))

    def back(self, but=()):
        """Restore everything except the plugs in `but`."""
        while self.wires and not but:
            cmds.connectAttr(*self.wires.pop())
        for plug in [p for p in self.kept if p not in but]:
            src, value = self.kept.pop(plug)
            if not cmds.listConnections(plug, source=True, destination=False):
                cmds.setAttr(plug, value)
                if src:
                    cmds.connectAttr(src, plug, force=True)


# -- matching the file to the character ------------------------------------------------------
def _turn(m):
    return om.MTransformationMatrix(m).rotation(asQuaternion=True)


def _spot(m):
    return om.MVector(m[12], m[13], m[14])


def _axes(place):
    """Rotation whose rows are left, up and front of a body."""
    pair = next((p for p in (("LeftUpLeg", "RightUpLeg"), ("LeftArm", "RightArm")) if p[0] in place and p[1] in place), None)
    top = next((r for r in ("Head", "Neck", "Spine2", "Spine") if r in place), None)
    if not pair or not top:
        return None
    left, up = place[pair[0]] - place[pair[1]], place[top] - place["Hips"]
    up = (up - left * ((up * left) / (left * left))).normal()
    left = left.normal()
    front = left ^ up
    return om.MMatrix([left[0], left[1], left[2], 0, up[0], up[1], up[2], 0, front[0], front[1], front[2], 0, 0, 0, 0, 1])


def _between(source, target):
    """Rotation that brings the file's directions to those of the scene. Rounded to right angles when it is near one."""
    m = source.transpose() * target
    snapped = [round(m[i]) if i % 4 < 3 and i < 12 else m[i] for i in range(16)]
    near = max(abs(snapped[i] - m[i]) for i in range(11)) < 0.25
    square = all(sum(abs(snapped[r * 4 + k]) for k in range(3)) == 1 for r in range(3))
    return om.MMatrix(snapped) if near and square else m


def _leg(place):
    total, n = 0.0, 0
    for s in ("Left", "Right"):
        for a, b in (("UpLeg", "Leg"), ("Leg", "Foot")):
            if s + a in place and s + b in place:
                total, n = total + (place[s + b] - place[s + a]).length(), n + 1
    return total if n == 4 else 0.0


class _Match(object):
    """Which bone of the file moves which bone of the character, and how the two bodies compare."""

    def __init__(self, motion, body):
        by_name = {}
        for b in motion.bones:
            by_name.setdefault(_plain(b.name), []).append(b)
        for hits in by_name.values():
            hits.sort(key=lambda b: not b.curves)
        self.file = {}  # role -> bone of the file
        used = set()
        known = _known_names()
        for role in BODY + HAND:
            names = [role] + (_aliases(body.roles[role]) if role in body.roles else []) + known[role]
            hits = [by_name[_plain(n)][0] for n in names if _plain(n) in by_name]
            hits = [b for b in hits if b not in used]
            pick = next((b for b in hits if b.curves), hits[0] if hits else None)
            if pick:
                self.file[role] = pick
                used.add(pick)
        moving = [r for r in BODY if r in self.file and self.file[r].curves]
        if not motion.animated:
            raise Unreadable(T("There is no motion in this FBX."))
        if len(moving) < 8 or not {"Hips", "Spine"} & set(moving):
            raise Unreadable(T("The body bones in this file were not recognised. Use an FBX made from a character that "
                               "was exported here, or one with Mixamo bone names."))
        if "Hips" not in self.file or "Hips" not in body.roles:
            raise Unreadable(T("The hips were not found, so the motion cannot be placed."))
        self.pairs = {body.roles[r]: b for r, b in self.file.items() if r in body.roles and b.curves}
        waist = [by_name[_plain(n)][0] for n in _aliases(body.waist) if _plain(n) in by_name] if body.waist else []
        if body.waist and body.waist not in self.pairs:
            self.pairs[body.waist] = next((b for b in waist if b.curves), self.file["Hips"])
        for j in body.spine:  # spine bones between the named ones
            if j not in self.pairs:
                hit = next((by_name[_plain(n)][0] for n in _aliases(j) if _plain(n) in by_name), None)
                if hit and hit.curves and hit not in self.pairs.values():
                    self.pairs[j] = hit
        self.missing = [r for r in BODY if r in body.roles and r not in moving]

        needed = list(dict.fromkeys(list(self.file.values()) + list(self.pairs.values())))
        self.rest = motion.rest(needed)
        src = {r: _spot(self.rest[b]) for r, b in self.file.items()}
        tgt = {r: om.MVector(*world_pos(j)) for r, j in body.roles.items()}
        a, b = _axes(src), _axes({r: p for r, p in tgt.items() if r in src} if src else tgt)
        self.axes = _between(a, b) if a and b else om.MMatrix()
        la, lb = _leg(src), _leg(tgt)
        self.scale = lb / la if la > 1e-6 and lb > 1e-6 else 1.0
        self.src_hips, self.tgt_hips = src["Hips"], tgt["Hips"]

        # Bones that rest in another direction than those of the file are turned into it first.
        role_of = {j: r for r, j in body.roles.items()}
        self.swing, swings = {}, {}
        for role in BODY + HAND:
            aim = _AIMS.get(role)
            if role in src and aim in src and role in tgt and aim in tgt:
                d_src, d_tgt = (src[aim] - src[role]) * self.axes, tgt[aim] - tgt[role]
                if d_src.length() > 1e-6 and d_tgt.length() > 1e-6 and d_src.angle(d_tgt) > math.radians(1.5):
                    swings[role] = om.MQuaternion(d_tgt, d_src)
            elif role[:-1] + "2" in swings and role.endswith("3"):
                swings[role] = swings[role[:-1] + "2"]
            elif role.endswith("Hand") and role.replace("Hand", "ForeArm") in swings:
                swings[role] = swings[role.replace("Hand", "ForeArm")]
        for j in self.pairs:
            self.swing[j] = swings.get(role_of.get(j), om.MQuaternion())


def _sample(motion, match, body, frames, fps, start, tell):
    """{bone: [rotation]} and [position of the waist], in the space of the main control at rest."""
    bones = list(dict.fromkeys(match.pairs.values()))
    inv = {b: _turn(match.rest[b]).inverse() for b in bones}
    axes = _turn(match.axes)
    back = axes.inverse()
    rest = {j: _turn(om.MMatrix(cmds.getAttr(j + ".worldMatrix[0]"))) for j in match.pairs}
    lead = {j: rest[j] * match.swing[j] * back for j in match.pairs}
    turns, places = {j: [] for j in match.pairs}, []
    waist = body.waist or body.roles["Hips"]
    carrier = match.pairs[waist]
    # the waist seen from the bone of the file that carries it
    at = (om.MVector(*world_pos(waist)) - match.tgt_hips) * match.axes.transpose() * (1.0 / match.scale) + match.src_hips
    local = om.MPoint(at) * match.rest[carrier].inverse()
    for i in range(frames):
        now = motion.world(bones, motion.start + i / fps)
        delta = {b: inv[b] * _turn(now[b]) for b in bones}
        for j, b in match.pairs.items():
            turns[j].append(lead[j] * delta[b] * axes)
        p = om.MVector(local * now[carrier])
        places.append((p - match.src_hips) * match.axes * match.scale + match.tgt_hips)
        if tell and not i % 100:
            tell(10 + int(35.0 * i / frames), T("Reading the motion"))
    return turns, places, waist


# -- proxies ----------------------------------------------------------------------------------
def _curve(plug, kind, values, start):
    unit = om.MTime.uiUnit()
    node = cmds.createNode(kind, skipSelect=True)
    fn = oma.MFnAnimCurve(om.MSelectionList().add(node).getDependNode(0))
    flat = oma.MFnAnimCurve.kTangentLinear
    fn.addKeys([om.MTime(start + i, unit) for i in range(len(values))], values, flat, flat)
    if plug:
        cmds.connectAttr(node + ".output", plug, force=True)
    return node


@contextlib.contextmanager
def _stepping():
    """Go through time without drawing and without evaluating what nobody asks for (the meshes)."""
    now, mode = cmds.currentTime(q=True), cmds.evaluationManager(q=True, mode=True)[0]
    cmds.refresh(suspend=True)
    cmds.evaluationManager(mode="off")
    try:
        yield
    finally:
        cmds.evaluationManager(mode=mode)
        cmds.currentTime(now, update=True)
        cmds.refresh(suspend=False)


def _record(plugs, first, frames, tell):
    """{plug: (kind of curve, values)} of the driven channels, frame by frame.

    cmds.bakeResults is not used: it evaluates single channels at other times, and a control whose parent is
    turned by a blended constraint (Global on the arms) then gets its rotation from an outdated parent.
    """
    sel, order = om.MSelectionList(), {}
    for i, p in enumerate(plugs):
        sel.add(p)
        ctrl, attr = p.rsplit(".", 1)
        order.setdefault(ctrl, {})[attr] = i
    get = [sel.getPlug(i) for i in range(len(plugs))]
    parents = []
    for ctrl in order:
        node = om.MFnDependencyNode(om.MSelectionList().add(ctrl).getDependNode(0))
        parents.append(node.findPlug("parentInverseMatrix", False).elementByLogicalIndex(0))
    out = [[] for _ in plugs]
    with _stepping():
        for i in range(-1, frames):  # the first frame twice: nothing may be left over from the frame before
            cmds.currentTime(first + max(i, 0), update=True)
            for p in parents:
                p.asMObject()
            row = [p.asDouble() for p in get]
            if i >= 0:
                for values, v in zip(out, row):
                    values.append(v)
            if tell and not i % 100:
                tell(50 + int(40.0 * max(i, 0) / frames), T("Writing the keys"))
    for ctrl, attrs in order.items():  # no jumps of a full turn between two frames
        if all(a in attrs for a in _TR[3:]):
            xyz, last = [out[attrs[a]] for a in _TR[3:]], None
            kind = cmds.getAttr(ctrl + ".rotateOrder")
            for i in range(frames):
                e = om.MEulerRotation(xyz[0][i], xyz[1][i], xyz[2][i], kind)
                last = e.closestSolution(last) if last is not None else e
                for k in range(3):
                    xyz[k][i] = last[k]
    return {p: ("animCurveTA" if ".rotate" in p else "animCurveTL", v) for p, v in zip(plugs, out)}


def _turn_curves(node, turns, start):
    last, out = None, ([], [], [])
    for q in turns:
        e = q.asEulerRotation()
        if last is not None:
            e = e.closestSolution(last)
        last = e
        for k in range(3):
            out[k].append(e[k])
    return [_curve("{}.rotate{}".format(node, a), "animCurveTA", v, start) for a, v in zip("XYZ", out)]


def _move_curves(node, places, start):
    return [_curve("{}.translate{}".format(node, a), "animCurveTL", [v[k] for v in places], start)
            for k, a in enumerate("XYZ")]


def _bend_direction(turns, rest_dirs):
    """Where the elbow or knee points in every frame. A nearly straight limb has no bend to read, there the
    upper bone tells it."""
    upper, lower, pole = rest_dirs
    out = []
    for a, b in turns:
        u, w = upper.rotateBy(a), lower.rotateBy(b)
        line = u + w
        size = u.length() + w.length()
        axis = line.normal() if line.length() > size * 1e-4 else u.normal()
        flat = lambda v: v - axis * (axis * v)
        bend, guess = flat(u), flat(pole.rotateBy(a))
        guess = guess.normal() if guess.length() > 1e-6 else bend.normal()
        amount = min(max((bend.length() / size - 0.01) / 0.04, 0.0), 1.0)
        amount = amount * amount * (3 - 2 * amount)
        mix = bend.normal() * amount + guess * (1.0 - amount) if bend.length() > size * 1e-5 else guess
        out.append(mix.normal() if mix.length() > 1e-6 else (bend.normal() if amount > 0.5 else guess))
    return out


def _free(ctrl, attrs):
    return [a for a in attrs if not cmds.getAttr("{}.{}".format(ctrl, a), lock=True)
            and cmds.getAttr("{}.{}".format(ctrl, a), settable=True)]


def _tie(rest, source, ctrl, move=False, turn=True):
    """Let `source` carry the free channels of `ctrl`. Returns (constraints, driven plugs)."""
    pos = _free(ctrl, _TR[:3]) if move else []
    rot = _free(ctrl, _TR[3:]) if turn else []
    skip = lambda have, letters: [a.lower() for a in "XYZ" if letters + a not in have] or "none"
    made, driven = [], ["{}.{}".format(ctrl, a) for a in pos + rot]
    # Keys cannot replace a constraint or a layer. Maya would also add our source to a constraint that is
    # there already, and the user's constraint would go away together with ours.
    if any(_others(p) for p in driven):
        _refuse(ctrl)
    rest.remember(driven)
    if len(pos) == 3 and len(rot) == 3:
        made += cmds.parentConstraint(source, ctrl, maintainOffset=True)
    else:
        if pos:
            made += cmds.pointConstraint(source, ctrl, maintainOffset=True, skip=skip(pos, "translate"))
        if rot:
            made += cmds.orientConstraint(source, ctrl, maintainOffset=True, skip=skip(rot, "rotate"))
    return made, driven


# -- character to the capture tool --------------------------------------------------------------
# Bones a capture tool asks for and a character may do without. They are added for the file only, at the
# end of a bone: nothing hangs on them, so nothing else moves.
def _stand_ins(body, temp):
    """{role: helper joint} for missing bones of the spine, the shoulders and the toes."""
    at = {r: om.MVector(*world_pos(j)) for r, j in body.roles.items()}
    lost = {r for r in BODY if r not in at}
    out = {}

    def add(role, parent, place):
        cmds.select(clear=True)
        node = cmds.createNode("joint", parent=parent, name=role, skipSelect=True)
        node = cmds.ls(node, long=True)[0]
        temp.add(node)
        cmds.xform(node, ws=True, t=list(place))
        out[role] = node

    top = next((r for r in ("Spine2", "Neck", "Head") if r in at), None)
    if "Spine" in at and top:
        gap = at[top] - at["Spine"]
        for role, part in (("Spine1", 0.5 if top == "Spine2" else 0.33), ("Spine2", 0.66)):
            if role in lost:
                add(role, body.roles["Spine"], at["Spine"] + gap * part)
    chest = body.roles.get("Spine2") or body.roles.get("Spine")
    if "Neck" in lost and "Head" in at and chest:
        add("Neck", chest, at["Head"] + (_spot(om.MMatrix(cmds.getAttr(chest + ".worldMatrix[0]"))) - at["Head"]) * 0.3)
    for side in ("Left", "Right"):
        if side + "Shoulder" in lost and side + "Arm" in at and chest:
            mid = (at["LeftArm"] + at["RightArm"]) * 0.5 if "LeftArm" in at and "RightArm" in at else at[side + "Arm"]
            add(side + "Shoulder", chest, at[side + "Arm"] + (mid - at[side + "Arm"]) * 0.7)
        if side + "ToeBase" in lost and side + "Foot" in at and side + "Leg" in at:
            axes = _axes(at)
            if axes:
                front, up = om.MVector(axes[8], axes[9], axes[10]), om.MVector(axes[4], axes[5], axes[6])
                size = (at[side + "Foot"] - at[side + "Leg"]).length()
                add(side + "ToeBase", body.roles[side + "Foot"], at[side + "Foot"] + front * size * 0.3 - up * size * 0.12)
    return out


class _BindPose(object):
    """Bones that carry their own keys, for the moment where the mesh was bound to them."""

    def __init__(self, joints):
        self.kept = []
        moving = [j for j in joints if any(_curve_into("{}.{}".format(j, a)) for a in _TR)]
        if not moving:
            return
        bind = {}
        for sk in cmds.ls(type="skinCluster") or []:
            for i in cmds.getAttr(sk + ".matrix", multiIndices=True) or []:
                j = cmds.ls(cmds.listConnections("{}.matrix[{}]".format(sk, i), type="joint") or [], long=True)
                if j and j[0] not in bind:
                    bind[j[0]] = om.MMatrix(cmds.getAttr("{}.bindPreMatrix[{}]".format(sk, i))).inverse()
        for j in sorted(moving, key=lambda n: n.count("|")):
            for a in _TR:
                plug = "{}.{}".format(j, a)
                src = _curve_into(plug)
                if src and not cmds.getAttr(plug, lock=True):
                    self.kept.append((src, plug, cmds.getAttr(plug)))
                    cmds.disconnectAttr(src, plug)
            if j in bind and all(cmds.getAttr("{}.{}".format(j, a), settable=True) for a in _TR):
                self.kept += [(None, "{}.{}".format(j, a), cmds.getAttr("{}.{}".format(j, a))) for a in _TR]
                cmds.xform(j, ws=True, m=list(bind[j]))

    def back(self):
        for src, plug, value in reversed(self.kept):
            if not cmds.listConnections(plug, source=True, destination=False):
                cmds.setAttr(plug, value)
                if src:
                    cmds.connectAttr(src, plug, force=True)
        self.kept = []


def _fbx(command):
    from maya import mel
    return mel.eval(command)


def _write_fbx(path, nodes, animation=False):
    if not cmds.pluginInfo("fbxmaya", q=True, loaded=True):
        cmds.loadPlugin("fbxmaya", quiet=True)
    _fbx("FBXPushSettings")
    try:
        _fbx("FBXResetExport")
        for name, value in (("Skins", 1), ("Shapes", 1), ("SmoothingGroups", 1), ("SmoothMesh", 0), ("Cameras", 0),
                            ("Lights", 0), ("Constraints", 0), ("SkeletonDefinitions", 0), ("InputConnections", 0),
                            ("IncludeChildren", 1), ("EmbeddedTextures", 0), ("BakeComplexAnimation", 0),
                            ("InAscii", 0)):
            _fbx("FBXExport{} -v {}".format(name, value))
        _fbx("FBXProperty Export|IncludeGrp|Animation -v {}".format(int(animation)))
        cmds.select(nodes, replace=True)
        _fbx('FBXExport -f "{}" -s'.format(path.replace("\\", "/")))
    finally:
        _fbx("FBXPopSettings")


def export_character(path, progress=None):
    """Write the character for a capture tool. Bone names change in the file only. Returns a report."""
    from . import stretch_layer

    with character.scope(character.choose(guess=False)) as who:
        if stretch_layer.layers():
            with paused():
                return _export(path, who.joints, progress)
        return _export(path, who.joints, progress)


def _shown(node):
    """Not hidden itself or through a parent. Display layers do not matter: they stay in Maya."""
    parts = cmds.ls(node, long=True)[0].split("|")
    nodes = ["|".join(parts[:i]) for i in range(2, len(parts) + 1)]
    shapes = cmds.listRelatives(node, shapes=True, noIntermediate=True, fullPath=True) or []
    return (all(cmds.getAttr(n + ".visibility") for n in nodes)
            and (not shapes or any(cmds.getAttr(n + ".visibility") for n in shapes)))


def _export(path, joints, tell):
    import os
    import shutil
    import tempfile

    from . import layers, organizer

    tell = tell or (lambda pct, msg: None)
    tell(5, T("Preparing the character"))
    picked, folder, temp = cmds.ls(selection=True, long=True) or [], tempfile.mkdtemp(prefix="b2c_"), _Temporary()
    dirty = cmds.file(q=True, modified=True)
    with _unrecorded():
        rest = pose = None
        try:
            rest = _Zeroed(organizer.character_controllers() if character.rigs_of(joints) or len(character.find()) < 2
                           else [n for k in layers.CONTROLS for n in layers._collect(meshes=False)[k]])
            pose = _BindPose(joints)
            body = _Body(joints)
            carriers = list(body.controls().values()) + [body.main()]
            for sw in body.limbs:
                carriers += [body._one(sw, "rtIkCtrl"), body._one(sw, "rtPvCtrl")]
            for ctrl in carriers:  # such a control cannot be put at rest, so the file would hold a pose
                if ctrl and any(_others("{}.{}".format(ctrl, a)) for a in _TR):
                    _refuse(ctrl)
            added = _stand_ins(body, temp)
            roles = dict(body.roles, **added)
            lost = [r for r in BODY if r not in roles]
            if lost:
                raise RuntimeError(T("These body bones were not found on this character: {}").format(", ".join(lost)))
            if len(set(roles[r] for r in BODY)) < len(BODY):
                raise RuntimeError(T("One bone was found for two body parts. Check the bones in Quick Menu."))
            found = layers._collect()
            if not found["mesh"]:
                raise RuntimeError(T("No skinned mesh was found on this character."))
            # RGBMoCap reads hidden meshes 100 times too large and then puts the floor in the wrong place.
            meshes = [m for m in found["mesh"] if _shown(m)]
            if not meshes:
                raise RuntimeError(T("The meshes of this character are hidden. Show them and try again."))
            tell(30, T("Writing the FBX"))
            draft = os.path.join(folder, "character.fbx").replace("\\", "/")
            _write_fbx(draft, found["bones"] + meshes)
            if not os.path.isfile(draft):
                raise RuntimeError(T("Maya could not write the FBX."))
            tell(80, T("Naming the bones"))
            _name(draft, path, roles)
        finally:
            temp.delete()
            if pose:
                pose.back()
            if rest:
                rest.back()
            shutil.rmtree(folder, ignore_errors=True)
            cmds.select([n for n in picked if cmds.objExists(n)], replace=True)
            if not dirty:
                cmds.file(modified=False)
    return {"path": path, "bones": len(BODY), "fingers": sum(r in roles for r in HAND), "added": sorted(added),
            "meshes": len(meshes)}


def _name(draft, path, roles):
    """Mixamo names for the body in the file. Another bone that has such a name already steps aside."""
    from .fbx_motion import bone_paths, rename_bones

    ids = bone_paths(draft)
    names = {}
    for role, joint in roles.items():
        parts = tuple(joint.strip("|").split("|"))
        hit = next((ids[parts[i:]] for i in range(len(parts)) if parts[i:] in ids), None)
        if hit is None:
            if role in HAND:
                continue
            raise RuntimeError(T("Maya left the bone {} out of the FBX.").format(short_name(joint)))
        names[hit] = role
    wanted = set(BODY + HAND)
    for parts, uid in ids.items():
        if uid not in names and parts[-1].split(":")[-1] in wanted:
            names[uid] = parts[-1].split(":")[-1] + "_b2c"
    rename_bones(draft, path, names)


# -- mocap to controls -----------------------------------------------------------------------
def _fps():
    return om.MTime(1.0, om.MTime.kSeconds).asUnits(om.MTime.uiUnit())


def look(path):
    """What is in a motion file, before it is used: {seconds, bones}."""
    motion = Motion(path)
    if not motion.animated:
        raise Unreadable(T("There is no motion in this FBX."))
    return {"seconds": motion.seconds, "bones": len(motion.animated)}


def _write(plug, curve, first, last):
    """Keys of `curve` onto `plug`; keys before and after the motion stay."""
    if _curve_into(plug):
        cmds.cutKey(plug, time=(first, last), clear=True)
    cmds.copyKey(curve)
    cmds.pasteKey(plug, option="merge")


def _hold(plug, value, first, last):
    """`plug` stays at `value` during the motion."""
    if not cmds.objExists(plug) or cmds.getAttr(plug, lock=True):
        return
    if _curve_into(plug):
        cmds.cutKey(plug, time=(first, last), clear=True)
        if _curve_into(plug):
            for t in (first, last):
                cmds.setKeyframe(plug, time=t, value=value)
            return
    if cmds.getAttr(plug, settable=True) and abs(cmds.getAttr(plug) - value) > 1e-9:
        cmds.setAttr(plug, value)


def apply(path, start=1, fingers=True, progress=None):
    """Put the motion of an FBX file on the controls of the character. Returns a report.

    start    frame on which the motion begins
    fingers  use finger motion when the file has it
    """
    with character.scope(character.choose(guess=False)) as who:
        return _apply(path, float(start), fingers, progress, who.joints)


@undoable
@paused()
def _apply(path, start, fingers, tell, joints):
    tell = tell or (lambda pct, msg: None)
    tell(2, T("Reading the motion"))
    motion = Motion(path)
    fps = _fps()
    frames = int(math.floor(motion.seconds * fps + 1e-3)) + 1
    first, last = start, start + frames - 1
    picked = cmds.ls(selection=True, long=True) or []
    temp, baked, plugs, curves, held = _Temporary(), _Temporary(), [], {}, []
    with _unrecorded():
        rest, done_well = None, False
        try:
            from . import organizer
            controls = organizer.character_controllers()
            if not controls:
                raise RuntimeError(T("This character has no controls yet. Build the rig in Quick Menu first."))
            rest = _Zeroed(controls)
            body = _Body(joints)
            owner = body.controls()
            match = _Match(motion, body)
            if not fingers:
                hand = {body.roles[r] for r in HAND if r in body.roles}
                match.pairs = {j: b for j, b in match.pairs.items() if j not in hand}
            if not [j for j in match.pairs if j in owner]:
                raise RuntimeError(T("This character has no controls yet. Build the rig in Quick Menu first."))
            turns, places, waist = _sample(motion, match, body, frames, fps, first, tell)

            tell(48, T("Preparing the controls"))
            space = cmds.ls(cmds.createNode("transform", name="b2c_mocap_tmp", skipSelect=True), long=True)[0]
            temp.add(space)
            main = body.main()
            keyed = []  # (node, function that puts its keys on), after everything is tied at rest

            def proxy(parent, where=None):
                node = cmds.createNode("transform", parent=parent, name="b2c_mocap_tmp", skipSelect=True)
                node = cmds.ls(node, long=True)[0]
                if where:
                    cmds.xform(node, ws=True, m=cmds.xform(where, q=True, ws=True, m=True))
                return node

            def tie(source, ctrl, **how):
                made, driven = _tie(rest, source, ctrl, **how)
                temp.add(made)
                plugs.extend(p for p in driven if p not in plugs)

            if main:
                temp.add(cmds.parentConstraint(main, space, maintainOffset=True))
                temp.add(cmds.scaleConstraint(main, space, maintainOffset=True))
            done = set()
            for j in sorted(match.pairs, key=lambda n: n.count("|")):
                ctrl = owner.get(j)
                if not ctrl or ctrl in done:
                    continue
                done.add(ctrl)
                node = proxy(space, j)
                keyed.append((node, turns[j], places if j == waist else None))
                tie(node, ctrl, move=j == waist)
            for j, ctrl in owner.items():  # the rest of the body does not move against its parent
                finger = any(body.roles.get(r) == j for r in HAND)
                if ctrl not in done and not finger:
                    held += [("{}.{}".format(ctrl, a), 0.0) for a in _TR[3:]]
            for sw in body.limbs:
                bones, fk = body._meta(sw, "rtBindJoints"), body._meta(sw, "rtFkJoints")
                ik, pv = body._one(sw, "rtIkCtrl"), body._one(sw, "rtPvCtrl")
                if not set(bones[:2]) <= set(match.pairs):
                    continue
                for ctrl in body._meta(sw, "rtFkCtrls"):
                    held += [("{}.{}".format(ctrl, a), 0.0) for a in _TR[:3]]
                tie(fk[2], ik, move=True)
                held += [("{}.{}".format(ik, a), 0.0) for a in _ROLL]
                for piv in limb_rig.foot_pivot_controls(ik):
                    if limb_rig._get_meta_attr(piv, "rtFootPivot") == "ToeWiggle" and len(fk) > 3:
                        tie(fk[3], piv)
                    else:
                        held += [("{}.{}".format(piv, a), 0.0) for a in _TR[3:]]
                p = [om.MVector(*world_pos(b)) for b in bones[:3]]
                pole = om.MVector(*world_pos(pv)) - p[1]
                base = [_turn(om.MMatrix(cmds.getAttr(b + ".worldMatrix[0]"))).inverse() for b in bones[:2]]
                ways = _bend_direction([(base[0] * a, base[1] * b) for a, b in zip(turns[bones[0]], turns[bones[1]])],
                                       (p[1] - p[0], p[2] - p[1], pole))
                elbow = proxy(space)
                temp.add(cmds.pointConstraint(fk[1], elbow, maintainOffset=False))
                goal = proxy(elbow)
                cmds.xform(goal, ws=True, t=world_pos(pv))
                tie(goal, pv, move=True, turn=False)
                keyed.append((goal, None, [w * pole.length() for w in ways]))
                held += [("{}.{}".format(pv, a), 0.0) for a in ("PoleTwist", "Pin", "KneeGuard", "UpperTwist", "LowerTwist")]
                held.append((sw + ".AutoShoulder", 0.0))
                shoulder = owner.get(body.roles.get("LeftShoulder" if character.side_sign(bones[0]) >= 0 else "RightShoulder"))
                if shoulder:
                    held.append((shoulder + ".AutoShoulder", 0.0))
            for sw in body.spines:
                held.append((sw + ".FK_IK_Blend", 0.0))
                pelvis = body._one(sw, "rtSpinePelvis")
                if pelvis and pelvis not in owner.values():  # turns the same bone as the Hips control
                    held += [("{}.{}".format(pelvis, a), 0.0) for a in _TR[3:]]
                if set(body._meta(sw, "rtSpineJoints")) & set(match.pairs):
                    for ctrl, goal, how in (("rtSpineChestIk", "rtSpineChestSnap", True),
                                            ("rtSpineMidIk", "rtSpineMidSnap", False)):
                        ctrl, goal = body._one(sw, ctrl), body._one(sw, goal)
                        if ctrl and goal:
                            tie(goal, ctrl, move=True, turn=how)

            for node, turn, place in keyed:
                if turn:
                    temp.add(_turn_curves(node, turn, first))
                if place:
                    temp.add(_move_curves(node, place, first))
            held = [(p, v) for p, v in dict(held).items() if cmds.objExists(p) and p not in plugs]
            for p, _ in held:
                if _others(p):
                    _refuse(p.split(".")[0])
            rest.back(but=set(plugs) | {p for p, _ in held})
            for p, v in held:
                rest.set(p, v)
            # Auto Shoulder reads the arm controls, which are tied to the arm it moves: a circle. It is off
            # during the motion, so its wire can come out for the moment.
            for ctrl in owner.values():
                rest.unplug(ctrl + ".offsetParentMatrix", "multMatrix")

            for p, (kind, values) in _record(plugs, first, frames, tell).items():
                curves[p] = _curve(None, kind, values, first)
                baked.add(curves[p])
            done_well = True
        finally:
            temp.delete()
            if not done_well:
                baked.delete()
            if rest:
                rest.back()
    try:
        tell(92, T("Writing the keys"))
        for p, curve in curves.items():
            _write(p, curve, first, last)
        for p, v in held:
            _hold(p, v, first, last)
    finally:
        with _unrecorded():
            baked.delete()
    if cmds.playbackOptions(q=True, maxTime=True) < last:
        cmds.playbackOptions(animationEndTime=max(last, cmds.playbackOptions(q=True, animationEndTime=True)), maxTime=last)
    if cmds.playbackOptions(q=True, minTime=True) > first:
        cmds.playbackOptions(animationStartTime=min(first, cmds.playbackOptions(q=True, animationStartTime=True)),
                             minTime=first)
    cmds.select([n for n in picked if cmds.objExists(n)], replace=True)
    return {"first": int(first), "last": int(last), "seconds": motion.seconds, "controls": len({p.split(".")[0] for p in curves}),
            "missing": match.missing, "fingers": any(r in body.roles and body.roles[r] in match.pairs for r in HAND),
            "scale": match.scale, "more_layers": motion.more_layers,  # goal: what the bones were asked to do
            "goal": (turns, places, waist, main)}


class _Temporary(object):
    """Helper nodes. Remembered by id: their names change while others come and go."""

    def __init__(self):
        self.ids = []

    def add(self, nodes):
        self.ids += cmds.ls(nodes, uuid=True)

    def delete(self):
        nodes = [n for i in self.ids for n in cmds.ls(i, long=True)]
        if nodes:
            cmds.delete(nodes)
