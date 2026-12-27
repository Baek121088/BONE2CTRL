# -*- coding: utf-8 -*-
"""Two optional switches for the arms of a finished FK/IK rig. Both start at 0 and change nothing then.

    <upper arm FK control>.Global       0..1  1 = the arm keeps its direction when the body or the
                                              shoulder turns. It still follows Main and stays in its socket.
    <clavicle control>.AutoShoulder     0..2  1 = the shoulder rises and swings with the arm (FK and IK).
                                              The clavicle control can still be turned on top of it.

Everything is measured in the rest pose of the rig, so adding the switches to a posed or animated
rig gives the same result as adding them to a fresh one. The shoulder reads the arm controls and
never the arm bones, because the bones hang below the shoulder.
"""

import contextlib
import json
import math

import maya.api.OpenMaya as om
from maya import cmds

from . import character
from .character import bone_name
from .i18n import T
from .math_utils import get_str_attr, node_kind, parent_of, resolve_data, resolve_path, short_name, undoable, unique_name, world_matrix, rot3
from .stretch_layer import paused, _Rest

GLOBAL, AUTO = "Global", "AutoShoulder"
GLOBAL_META, AUTO_META = "rtArmGlobal", "rtAutoShoulder"
UP, DOWN, SWING = 20.0, 8.0, 20.0  # degrees of shoulder when the arm direction changes by its own length
NEAR = 0.3  # closer to the shoulder than this part of the arm, the hand steers it less and less


class Skip(Exception):
    """This arm cannot have the switch; the text says why."""


# -- small helpers ---------------------------------------------------------------------
def _m(plug):
    return om.MMatrix(cmds.getAttr(plug))


def _world(node):
    return _m(node + ".worldMatrix[0]")


def _turn(m):
    """Rotation part of a matrix."""
    q = om.MTransformationMatrix(m).rotation(asQuaternion=True)
    return q.asMatrix()


def _pos(m):
    return om.MVector(m[12], m[13], m[14])


def _rows(x, y, z):
    return om.MMatrix([x.x, x.y, x.z, 0, y.x, y.y, y.z, 0, z.x, z.y, z.z, 0, 0, 0, 0, 1])


def _move(v):
    return om.MMatrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, v.x, v.y, v.z, 1])


def _long(node):
    hits = cmds.ls(node, long=True) or [] if node else []
    return hits[0] if len(hits) == 1 else None


def _meta(node, attr):
    value = get_str_attr(node, attr, "") or ""
    return ",".join(resolve_path(v, node) for v in value.split(",")) if value.startswith("|") else value


def _parts(switch):
    out = {k: _long(_meta(switch, a)) for k, a in (("ik", "rtIkCtrl"), ("root", "rtRootGrp"))}
    out["name"] = _meta(switch, "rtLimbName") or short_name(switch)
    for k, a in (("bones", "rtBindJoints"), ("fk", "rtFkCtrls")):
        out[k] = [_long(n) for n in _meta(switch, a).split(",") if n]
    if not (out["ik"] and out["root"] and len(out["bones"]) >= 3 and len(out["fk"]) >= 3
            and all(out["bones"][:3]) and all(out["fk"][:3])):
        raise Skip(T("rig information is incomplete"))
    return out


class _RestPose(object):
    """Rest matrices of the bones as they were when the rig was built, whatever the pose is now."""

    def __init__(self, bone):
        line = [bone]
        while parent_of(line[-1]) and cmds.nodeType(parent_of(line[-1])) == "joint":
            line.append(parent_of(line[-1]))
        self.line, self.top = line, line[-1]
        self.rest = _Rest(line)

    def local(self, j):
        vals = self.rest.snap.get(short_name(j))
        if not vals:
            m = om.MMatrix(self.rest.local(j))
            t = self.rest.translate(j)
            m[12], m[13], m[14] = t.x, t.y, t.z
            return m
        e = lambda v, o=0: om.MEulerRotation([math.radians(a) for a in v], o).asMatrix()
        m = (e(cmds.getAttr(j + ".rotateAxis")[0]) * e(vals[1], cmds.getAttr(j + ".rotateOrder"))
             * e(cmds.getAttr(j + ".jointOrient")[0]))
        return m * _move(om.MVector(*vals[0]) * _unit_size())

    def below(self, a, b):
        """Rest matrix of bone b in the space of bone a above it."""
        m = om.MMatrix()
        while b and b != a:
            m = m * self.local(b)
            b = parent_of(b)
        return m

    def world(self, j):
        up = parent_of(self.top)
        m = self.below(self.top, j) * self.local(self.top)
        return m * _world(up) if up else m


def _unit_size():
    """Centimetres in one scene unit: matrices are in cm, translate values are not."""
    return om.MDistance(1.0, om.MDistance.uiUnit()).asCentimeters()


def _main_of(switch, bone):
    """(node that carries the whole character, its world matrix at rest)."""
    from . import limb_rig

    pose = _RestPose(bone)
    for rig in character.rigs_of(pose.line):
        main = _long(resolve_path(get_str_attr(rig, "rtQuickRigMain", ""), rig))
        if main and main != rig:
            return main, _m(main + ".parentMatrix[0]")
    if pose.top != _long(limb_rig.find_hips_joint() or ""):
        return pose.top, pose.world(pose.top)
    return None, om.MMatrix()


def _put(value, plug):
    if isinstance(value, str):
        cmds.connectAttr(value, plug, force=True)
    elif isinstance(value, om.MMatrix):
        cmds.setAttr(plug, *list(value), type="matrix")
    elif isinstance(value, (tuple, list, om.MVector)):
        cmds.setAttr(plug, *list(value)[:3], type="double3")
    else:
        cmds.setAttr(plug, value)


class _Graph(object):
    def __init__(self, name):
        self.name, self.nodes = name, []

    def node(self, kind, tag, **plugs):
        n = cmds.createNode(node_kind(kind), name=unique_name("{}_{}".format(self.name, tag)), skipSelect=True)
        self.nodes.append(n)
        for a, v in plugs.items():
            _put(v, n + "." + a)
        return n

    def product(self, items, tag):
        n = self.node("multMatrix", tag)
        for i, it in enumerate(items):
            _put(it, "{}.matrixIn[{}]".format(n, i))
        return n + ".matrixSum"

    def minus(self, a, b, tag):
        n = self.node("plusMinusAverage", tag, operation=2)
        _put(a, n + ".input3D[0]")
        if isinstance(b, str):
            _put(b, n + ".input3D[1]")
        else:
            for ax, v in zip("xyz", b):
                cmds.setAttr("{}.input3D[1].input3D{}".format(n, ax), v)
        return n + ".output3D"

    def mix(self, one, zero, weight, tag):
        return self.node("blendColors", tag, color1=one, color2=zero, blender=weight) + ".output"


def _unhook(nodes):
    """Delete helper nodes together with the unit conversions Maya put between them."""
    nodes = [n for n in nodes if n and cmds.objExists(n)]
    if nodes:
        nodes += cmds.listConnections(nodes, type="unitConversion") or []
        cmds.delete([n for n in dict.fromkeys(nodes) if cmds.objExists(n)])


def _store(node, attr, value):
    from .limb_rig import _add_meta_attr
    _add_meta_attr(node, attr, value)


def _data(node, attr):
    try:
        return resolve_data(json.loads(_meta(node, attr) or "{}"), node)
    except ValueError:
        return {}


def _slider(node, name, top, default):
    if not cmds.attributeQuery(name, node=node, exists=True):
        cmds.addAttr(node, longName=name, attributeType="double", minValue=0.0, maxValue=top,
                     defaultValue=float(default), keyable=True)
        cmds.setAttr("{}.{}".format(node, name), float(default))


# -- Global ----------------------------------------------------------------------------
def _follows(node, bone):
    """Is the node carried by the bone above the arm, or by the control that turns that bone?"""
    from .orient_fk import find_existing_control_for_joint

    if _rides_on(node, bone):
        return True
    for _ in range(4):
        if not bone or cmds.nodeType(bone) != "joint":
            break
        ctrl = _long(find_existing_control_for_joint(bone) or "")
        if ctrl:
            return _rides_on(node, ctrl)
        bone = parent_of(bone)
    return False


def _socket(ctrl, bone):
    """(group above the first FK control, the node that carries it, its three rotate inputs).

    Controls of the FK page hang below the clavicle control: their group has no inputs.
    """
    off = parent_of(ctrl)
    if not off or cmds.nodeType(off) != "transform":
        raise Skip(T("the FK control has no group of its own"))
    kids = [k for k in cmds.listRelatives(off, children=True, type="transform", fullPath=True) or []
            if not cmds.objectType(k, isAType="constraint")]
    plugs = [cmds.connectionInfo("{}.rotate{}".format(off, a), sourceFromDestination=True) for a in "XYZ"]
    cons = {p.split(".")[0] for p in plugs}
    carrier = None
    if len(kids) == 1 and len(cons) == 1:
        con = cons.pop()
        if not con:
            free = all(cmds.getAttr("{}.rotate{}".format(off, a), settable=True) for a in "XYZ")
            carrier = parent_of(off) if free and not cmds.connectionInfo(off + ".rotate", isDestination=True) else None
        elif cmds.nodeType(con) == "parentConstraint":
            body = cmds.parentConstraint(con, q=True, targetList=True) or []
            carrier = _long(body[0]) if len(body) == 1 else None
    if not carrier or not _follows(off, bone):
        raise Skip(T("the FK control has no group of its own"))
    return off, carrier, plugs


def _add_global(switch, main, default):
    p = _parts(switch)
    ctrl, name = p["fk"][0], p["name"]
    if _data(switch, GLOBAL_META):
        return False
    bone = parent_of(p["bones"][0])
    if not bone or cmds.nodeType(bone) != "joint":
        raise Skip(T("the FK control has no group of its own"))
    off, body, plugs = _socket(ctrl, bone)
    turn = list(cmds.getAttr(off + ".rotate")[0])
    ref, ref_rest = main or _main_of(switch, p["bones"][0])

    grp = _long(cmds.group(empty=True, name=unique_name(name + "_Global_grp"), parent=p["root"]))
    cmds.setAttr(grp + ".visibility", 0)
    nodes = [grp]
    now = _world(off)
    with_body, with_main = [_long(cmds.group(empty=True, name=unique_name(name + tag), parent=grp))
                            for tag in ("_withBody", "_withMain")]
    cmds.xform(with_body, ws=True, m=list(now))
    cmds.parent(cmds.parentConstraint(body, with_body, maintainOffset=True)[0], grp)
    rest = _turn(now * _world(bone).inverse()) * _turn(_RestPose(bone).world(bone))
    if ref:
        rest = rest * _turn(ref_rest).inverse() * _turn(_world(ref))
    cmds.xform(with_main, ws=True, m=list(rest))
    if ref:
        cmds.parent(cmds.orientConstraint(ref, with_main, maintainOffset=True)[0], grp)

    for a, plug in zip("XYZ", plugs):
        if plug:
            cmds.disconnectAttr(plug, "{}.rotate{}".format(off, a))
    oc = cmds.orientConstraint(with_body, with_main, off, maintainOffset=False)[0]
    cmds.setAttr(oc + ".interpType", 2)
    oc = _long(cmds.parent(oc, grp)[0])
    _slider(ctrl, GLOBAL, 1.0, default)
    w = cmds.orientConstraint(oc, q=True, weightAliasList=True)
    rev = cmds.createNode("reverse", name=unique_name(name + "_Global_rev"), skipSelect=True)
    nodes.append(rev)
    cmds.connectAttr(ctrl + "." + GLOBAL, rev + ".inputX")
    cmds.connectAttr(rev + ".outputX", "{}.{}".format(oc, w[0]), force=True)
    cmds.connectAttr(ctrl + "." + GLOBAL, "{}.{}".format(oc, w[1]), force=True)
    _store(switch, GLOBAL_META, json.dumps({"nodes": nodes, "main": with_main, "from": plugs, "turn": turn}))
    return True


def _drop_global(switch):
    data = _data(switch, GLOBAL_META)
    if not data:
        return
    fk = _long(_meta(switch, "rtFkCtrls").split(",")[0])
    off = parent_of(fk) if fk else None
    _unhook(data["nodes"])
    for a, plug, value in zip("XYZ", data["from"], data["turn"]):
        if off and plug and cmds.objExists(plug):
            cmds.connectAttr(plug, "{}.rotate{}".format(off, a), force=True)
        elif off and not plug:
            cmds.setAttr("{}.rotate{}".format(off, a), value)
    if fk and cmds.attributeQuery(GLOBAL, node=fk, exists=True):
        cmds.deleteAttr(fk, attribute=GLOBAL)
    _store(switch, GLOBAL_META, "")


# -- AutoShoulder ----------------------------------------------------------------------
def _clavicle(bone):
    """(clavicle bone, its control) above the upper arm."""
    from . import orient_fk, quick_rig

    j = parent_of(bone)
    for _ in range(4):
        if not j or cmds.nodeType(j) != "joint":
            break
        if quick_rig._is_clavicle_name(bone_name(j), get_str_attr(j, "namae", "")):
            ctrl = _long(orient_fk.find_existing_control_for_joint(j) or "")
            if ctrl:
                return j, ctrl
        j = parent_of(j)
    raise Skip(T("no clavicle control"))


def _rides_on(node, bone):
    """Does the node hang below the bone, directly or through constraints?"""
    seen, todo = set(), [node]
    while todo:
        n = todo.pop()
        if not n or n in seen:
            continue
        seen.add(n)
        if n == bone or n.startswith(bone + "|"):
            return True
        todo.append(parent_of(n))
        for con in set(cmds.listConnections(n, source=True, destination=False, type="constraint") or []):
            for plug in cmds.listConnections(con + ".target", source=True, destination=False) or []:
                if plug != con:
                    todo.append(_long(plug))
    return False


def _add_auto(switch, main, default):
    p = _parts(switch)
    bones, name = p["bones"], p["name"]
    if auto_control(switch):
        return False
    clav, ctrl = _clavicle(bones[0])
    old = _data(ctrl, AUTO_META)
    if old:  # left over from an arm rig that was deleted
        _clear_auto(ctrl, old)
    frame = parent_of(ctrl)
    if not frame or cmds.connectionInfo(ctrl + ".offsetParentMatrix", isDestination=True) \
            or not _m(ctrl + ".offsetParentMatrix").isEquivalent(om.MMatrix(), 1e-6):
        raise Skip(T("the clavicle control is already driven"))
    if _rides_on(p["ik"], clav):
        raise Skip(T("the IK hand follows the shoulder itself. Choose another 'IK follows' first"))

    # rest pose, in the space the clavicle control lives in
    pose = _RestPose(clav)
    held = _world(clav) * _world(ctrl).inverse()  # clavicle bone seen from its control: never changes
    held = _turn(held) * _move(_pos(held))
    shoulder, elbow, hand = [_pos(pose.below(clav, j) * held) for j in bones[:3]]
    _ref, ref_rest = main or _main_of(switch, bones[0])
    to_frame = (_turn(held).inverse() * _turn(pose.world(clav))).inverse()  # rest world -> control space
    up = (om.MVector(0, 1, 0) * _turn(ref_rest) * to_frame).normal()
    out = shoulder - _pos(held)
    out -= up * (out * up)
    if out.length() < 1e-3 * (hand - shoulder).length():
        out = (hand - shoulder) - up * ((hand - shoulder) * up)
    out = out.normal()
    axes = _rows(out, up, out ^ up)  # x outward, y up, z forward (left) or back (right)
    to_axes = axes.transpose()

    def heading(v):
        return (v * to_axes).normal()

    from .math_utils import ensure_matrix_nodes
    ensure_matrix_nodes()
    g = _Graph(name + "_autoShoulder")
    inv = frame + ".worldInverseMatrix[0]"
    # where the IK hand is, seen from the resting shoulder
    place = g.product([p["ik"] + ".worldMatrix[0]", inv, _move(shoulder * -1.0) * to_axes], "hand_mm")
    seen = g.node("decomposeMatrix", "hand", inputMatrix=place)
    far = g.node("distanceBetween", "hand_far", inMatrix1=place)
    near = NEAR * (hand - shoulder).length()
    size = g.node("clamp", "hand_size", minR=near, maxR=1e9, inputR=far + ".distance")
    ik = g.node("multiplyDivide", "hand_dir", operation=2, input1=seen + ".outputTranslate")
    fade = g.node("clamp", "hand_fade", minR=0.0, maxR=1.0)
    part = g.node("multiplyDivide", "hand_part", operation=2, input1X=far + ".distance")
    cmds.setAttr(part + ".input2X", near)
    cmds.connectAttr(part + ".outputX", fade + ".inputR")
    rest = g.node("multiplyDivide", "hand_rest", input1=heading(hand - shoulder))
    for ax in "XYZ":
        cmds.connectAttr(size + ".outputR", "{}.input2{}".format(ik, ax))
        cmds.connectAttr(fade + ".outputR", "{}.input2{}".format(rest, ax))
    d_ik = g.minus(ik + ".output", rest + ".output", "ik")

    # where the FK upper arm points, as if the shoulder were at rest
    fk = p["fk"][0]
    off = parent_of(fk)
    if not off or not _follows(off, parent_of(bones[0])):
        raise Skip(T("the FK arm does not follow the shoulder"))
    glob = _data(switch, GLOBAL_META)
    body = glob and _long(glob["main"].replace("_withMain", "_withBody"))
    with_bone = _turn(_world(body or off) * _world(parent_of(bones[0])).inverse())
    socket = with_bone * _turn(pose.below(clav, parent_of(bones[0])) * held)  # rest turn of the FK group
    bone_dir = ((elbow - shoulder) * socket.inverse()).normal()

    def arrow(items, tag):
        return g.node("vectorProduct", tag, operation=3, normalizeOutput=True, input1=bone_dir,
                      matrix=g.product([fk + ".matrix"] + items + [to_axes], tag + "_mm")) + ".output"

    aim = arrow([socket], "fk_dir")
    if glob:
        aim = g.mix(arrow([glob["main"] + ".worldMatrix[0]", inv], "fk_main"), aim, fk + "." + GLOBAL, "fk_mix")
    d_fk = g.minus(aim, heading(elbow - shoulder), "fk")

    move = g.mix(d_ik, d_fk, switch + ".FK_IK_Blend", "move")
    deg = g.node("multiplyDivide", "deg", input1X=move + "G", input1Y=move + "G", input1Z=move + "B",
                 input2=(UP, DOWN, -SWING))
    lift = g.node("condition", "lift", operation=2, firstTerm=move + "G",
                  colorIfTrueR=deg + ".outputX", colorIfFalseR=deg + ".outputY")
    _slider(ctrl, AUTO, 2.0, default)
    gate = g.node("multDoubleLinear", "gate", input1=ctrl + "." + AUTO, input2=1.0)
    turn = g.node("multiplyDivide", "turn", input1Y=deg + ".outputZ", input1Z=lift + ".outColorR",
                  input2Y=gate + ".output", input2Z=gate + ".output")
    rot = g.node("composeMatrix", "rot", inputRotateY=turn + ".outputY", inputRotateZ=turn + ".outputZ")
    cmds.connectAttr(g.product([to_axes, rot + ".outputMatrix", axes], "out"), ctrl + ".offsetParentMatrix")
    _store(ctrl, AUTO_META, json.dumps({"nodes": g.nodes, "gate": gate + ".input2"}))
    _store(switch, AUTO_META, ctrl)
    return True


def _clear_auto(ctrl, data):
    _unhook(data.get("nodes", []))
    for src in cmds.listConnections(ctrl + ".offsetParentMatrix", source=True, destination=False, plugs=True) or []:
        cmds.disconnectAttr(src, ctrl + ".offsetParentMatrix")
    _put(om.MMatrix(), ctrl + ".offsetParentMatrix")
    _store(ctrl, AUTO_META, "")


def auto_control(switch):
    """The clavicle control this arm steers, or None."""
    ctrl = _long(_meta(switch, AUTO_META))
    data = _data(ctrl, AUTO_META) if ctrl else {}
    return ctrl if data and cmds.objExists(data["gate"]) else None


def _drop_auto(switch):
    ctrl = _long(_meta(switch, AUTO_META))
    if ctrl:
        _clear_auto(ctrl, _data(ctrl, AUTO_META))
        if cmds.attributeQuery(AUTO, node=ctrl, exists=True):
            cmds.deleteAttr(ctrl, attribute=AUTO)
        _store(switch, AUTO_META, "")


# -- use -------------------------------------------------------------------------------
@undoable
@paused()
def add(switch, main=None, keep_world=0.0, auto=0.0):
    """Give one arm both switches. Returns the reasons for what could not be added."""
    if _meta(switch, "rtKind") != "arm":
        return []
    ref = (_long(main), _m(_long(main) + ".parentMatrix[0]")) if main else None
    out, picked = [], cmds.ls(selection=True, long=True) or []
    for step, value in ((_add_global, keep_world), (_add_auto, auto)):
        try:
            step(switch, ref, value)
        except Skip as why:
            out.append("{}: {}".format(short_name(switch), why))
    cmds.select([n for n in picked if cmds.objExists(n)], replace=True) if picked else cmds.select(clear=True)
    return out


@undoable
@paused()
def add_all():
    """Both switches, at 0, for every arm of the character. Returns (arms, reasons)."""
    from .limb_rig import list_fkik_switches

    arms, out = 0, []
    for sw in list_fkik_switches():
        if sw["kind"] == "arm":
            arms += 1
            out += add(sw["node"])
    return arms, out


@undoable
@paused()
def remove(switch):
    """Take both switches off. The arm works as it did before."""
    _drop_auto(switch)
    _drop_global(switch)


def make_way(switch):
    """The IK hand is about to follow the shoulder: take an unused AutoShoulder off.
    Returns False when it is in use (not 0, keyed or driven)."""
    ctrl = auto_control(switch)
    if ctrl:
        plug = ctrl + "." + AUTO
        if cmds.getAttr(plug) or cmds.connectionInfo(plug, isDestination=True):
            return False
        _drop_auto(switch)
    return True


@contextlib.contextmanager
def shoulder_held(switch):
    """Matching FK and IK: the two read the shoulder differently, so hold it still and let its
    own control take up the difference. Nothing jumps."""
    from .limb_rig import _set_ctrl_world_rotation

    ctrl = auto_control(switch)
    if (not ctrl or not cmds.getAttr(ctrl + "." + AUTO)
            or not all(cmds.getAttr("{}.rotate{}".format(ctrl, a), settable=True) for a in "XYZ")):
        yield
        return
    gate = _data(ctrl, AUTO_META)["gate"]
    pose = rot3(world_matrix(ctrl))
    cmds.setAttr(gate, 0.0)
    try:
        _set_ctrl_world_rotation(ctrl, pose)
        yield
    finally:
        cmds.setAttr(gate, 1.0)
        _set_ctrl_world_rotation(ctrl, pose)
